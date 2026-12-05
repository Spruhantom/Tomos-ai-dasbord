"""Windows coding sandbox using a restricted access token and Job Objects.

This is an opt-in Windows containment layer. It does not provide network
isolation and is not claimed to be equivalent to Linux bubblewrap.
"""
from __future__ import annotations

import os
import json
import platform
import subprocess
import tempfile
import time
from pathlib import Path


class WindowsSandboxUnavailable(RuntimeError):
    """The Windows host cannot provide the configured isolation boundary."""


class WindowsSandboxRunner:
    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = Path(data_dir or os.getenv("TOMOS_DATA_DIR", Path.home() / "AppData/Local/TomOS"))
        self.data_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _api():
        if platform.system() != "Windows":
            raise WindowsSandboxUnavailable("The Windows restricted-token sandbox is available on Windows only.")
        try:
            import win32api
            import win32con
            import win32event
            import win32file
            import win32job
            import win32process
            import win32security
        except ImportError as exc:
            raise WindowsSandboxUnavailable("Install the optional pywin32 Windows sandbox dependency.") from exc
        return win32api, win32con, win32event, win32file, win32job, win32process, win32security

    def status(self) -> dict:
        enabled = os.getenv("TOMOS_WINDOWS_SANDBOX_ENABLED", "0").strip().lower() in {"1", "true", "yes"}
        if platform.system() != "Windows":
            return {"platform": platform.system().lower(), "runtime": None, "enabled": enabled,
                    "available": False, "ready": False, "network": "not isolated",
                    "reason": "Windows restricted-token sandbox is available on Windows only."}
        try:
            self._api()
            available, reason = True, None
        except WindowsSandboxUnavailable as exc:
            available, reason = False, str(exc)
        ready = enabled and available
        return {"platform": "windows", "runtime": "restricted-token+job-object" if available else None,
                "enabled": enabled, "available": available, "ready": ready,
                "network": "not isolated", "source_access": "read-only ACL snapshot",
                "output_access": "separate writable directory",
                "resource_limits": {"wall_seconds": 300, "processes": 64, "memory_bytes": 2147483648},
                "reason": reason if reason else (None if ready else "Set TOMOS_WINDOWS_SANDBOX_ENABLED=1 to opt in.")}

    @staticmethod
    def _protect_tree(path: Path, writable: bool) -> None:
        """Apply explicit Users ACLs; the restricted token also carries Users as a restricting SID."""
        import subprocess
        mode = "(OI)(CI)(M)" if writable else "(OI)(CI)(RX)"
        command = ["icacls.exe", str(path), "/inheritance:r", "/grant:r",
                   "*S-1-5-32-545:" + mode, "/grant:r", "*S-1-5-18:(OI)(CI)(F)", "/T", "/C"]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30, shell=False)
        if result.returncode != 0:
            raise WindowsSandboxUnavailable("Could not apply restrictive ACLs to sandbox data: " + (result.stderr or result.stdout)[-1000:])

    def run(self, argv, workspace: Path, timeout: int = 300, runtime: str | None = None,
            read_only_source: bool = True, output_dir: Path | None = None) -> subprocess.CompletedProcess:
        state = self.status()
        if not state["ready"]:
            raise WindowsSandboxUnavailable("Windows sandbox unavailable: " + (state["reason"] or "not ready"))
        if not 1 <= timeout <= 300 or not argv or not all(isinstance(x, str) and x and "\\x00" not in x for x in argv):
            raise WindowsSandboxUnavailable("Invalid Windows sandbox command or timeout.")
        if not read_only_source or output_dir is None:
            raise WindowsSandboxUnavailable("Windows sandbox requires a read-only source snapshot and separate output directory.")
        from app.sandbox_runner import SandboxRunner
        try:
            source = SandboxRunner._validate_no_symlink_components(workspace)
            output = SandboxRunner._validate_no_symlink_components(output_dir)
        except Exception as exc:
            raise WindowsSandboxUnavailable(str(exc)) from exc
        if not source.is_dir() or output == source or source in output.parents or output in source.parents:
            raise WindowsSandboxUnavailable("Source and output paths must be separate existing directories.")
        output.mkdir(parents=True, exist_ok=True)
        win32api, win32con, win32event, win32file, win32job, win32process, win32security = self._api()
        snapshot_context = tempfile.TemporaryDirectory(prefix="tomos-win-source-")
        snapshot = Path(snapshot_context.name) / "source"
        process_info = None
        job = None
        audit_runner = None
        audit_started = False
        stdout_file = tempfile.NamedTemporaryFile(prefix="tomos-win-out-", delete=False)
        stderr_file = tempfile.NamedTemporaryFile(prefix="tomos-win-err-", delete=False)
        stdout_path, stderr_path = Path(stdout_file.name), Path(stderr_file.name)
        stdout_file.close()
        stderr_file.close()
        handles = []
        token_handles = []
        try:
            SandboxRunner._prepare_source_snapshot(source, snapshot)
            self._protect_tree(snapshot, writable=False)
            self._protect_tree(output, writable=True)

            current_token = win32security.OpenProcessToken(
                win32api.GetCurrentProcess(), win32con.TOKEN_DUPLICATE | win32con.TOKEN_QUERY | win32con.TOKEN_ASSIGN_PRIMARY
            )
            token_handles.append(current_token)
            users_sid = win32security.CreateWellKnownSid(win32security.WinBuiltinUsersSid, None)
            restricted_token = win32security.CreateRestrictedToken(
                current_token, win32security.DISABLE_MAX_PRIVILEGE, [], [], [users_sid]
            )
            token_handles.append(restricted_token)
            job = win32job.CreateJobObject(None, None)
            limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
            basic = limits["BasicLimitInformation"]
            basic["LimitFlags"] = (win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE |
                                   win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS |
                                   win32job.JOB_OBJECT_LIMIT_PROCESS_MEMORY |
                                   win32job.JOB_OBJECT_LIMIT_JOB_TIME)
            basic["ActiveProcessLimit"] = 64
            basic["PerJobUserTimeLimit"] = int(timeout * 10_000_000)
            limits["BasicLimitInformation"] = basic
            limits["ProcessMemoryLimit"] = 2 * 1024**3
            win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)

            stdout_handle = win32file.CreateFile(str(stdout_path), win32con.GENERIC_WRITE,
                win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE, None, win32con.CREATE_ALWAYS,
                win32con.FILE_ATTRIBUTE_NORMAL, None)
            stderr_handle = win32file.CreateFile(str(stderr_path), win32con.GENERIC_WRITE,
                win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE, None, win32con.CREATE_ALWAYS,
                win32con.FILE_ATTRIBUTE_NORMAL, None)
            stdin_handle = win32file.CreateFile("NUL", win32con.GENERIC_READ,
                win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE, None, win32con.OPEN_EXISTING,
                win32con.FILE_ATTRIBUTE_NORMAL, None)
            handles.extend([stdout_handle, stderr_handle, stdin_handle])
            for handle in handles:
                win32api.SetHandleInformation(handle, win32con.HANDLE_FLAG_INHERIT, win32con.HANDLE_FLAG_INHERIT)
            startup = win32process.STARTUPINFO()
            startup.dwFlags |= win32con.STARTF_USESTDHANDLES
            startup.hStdOutput, startup.hStdError = stdout_handle, stderr_handle
            startup.hStdInput = stdin_handle
            configured_paths = json.loads(os.getenv("TOMOS_WINDOWS_RUNTIME_PATHS", "{}"))
            if not isinstance(configured_paths, dict):
                raise WindowsSandboxUnavailable("TOMOS_WINDOWS_RUNTIME_PATHS must be a JSON object.")
            runtime_paths = configured_paths.get(runtime, []) if runtime else []
            if not isinstance(runtime_paths, list) or not all(isinstance(item, str) for item in runtime_paths):
                raise WindowsSandboxUnavailable("Configured Windows runtime paths are invalid.")
            checked_paths = []
            for item in runtime_paths:
                candidate = Path(item)
                if not candidate.is_absolute() or not candidate.is_dir() or candidate.is_symlink():
                    raise WindowsSandboxUnavailable("Windows runtime toolchain paths must be absolute trusted directories.")
                checked_paths.append(str(candidate))
            system_root = os.environ.get("SystemRoot", r"C:\\Windows")
            environment = {"SystemRoot": system_root, "WINDIR": system_root,
                           "PATH": os.path.join(system_root, "System32") + (os.pathsep + os.pathsep.join(checked_paths) if checked_paths else ""),
                           "TEMP": str(output), "TMP": str(output), "CI": "1"}
            flags = win32con.CREATE_SUSPENDED | win32con.CREATE_NO_WINDOW | win32con.CREATE_UNICODE_ENVIRONMENT
            process_info = win32process.CreateProcessAsUser(
                restricted_token, None, subprocess.list2cmdline(argv), None, None, True, flags,
                environment, str(snapshot), startup
            )
            process_handle, thread_handle, process_id, thread_id = process_info
            win32job.AssignProcessToJobObject(job, process_handle)
            win32process.ResumeThread(thread_handle)
            wait = win32event.WaitForSingleObject(process_handle, timeout * 1000)
            if wait == win32event.WAIT_TIMEOUT:
                win32job.TerminateJobObject(job, 124)
                win32event.WaitForSingleObject(process_handle, 5000)
                raise WindowsSandboxUnavailable("Windows sandbox command exceeded its time limit.")
            exit_code = win32process.GetExitCodeProcess(process_handle)
            for handle in handles:
                handle.Close()
            handles.clear()
            result = subprocess.CompletedProcess(list(argv), exit_code,
                stdout_path.read_text(encoding="utf-8", errors="replace"),
                stderr_path.read_text(encoding="utf-8", errors="replace"))
            audit_runner._audit({"timestamp": time.time(), "argv": list(argv), "workspace": str(source),
                                 "runtime": runtime, "platform": "windows", "status": "finished",
                                 "returncode": exit_code})
            audit_started = False
            return result
        except WindowsSandboxUnavailable as exc:
            if audit_runner is not None and audit_started:
                audit_runner._audit({"timestamp": time.time(), "argv": list(argv), "workspace": str(source),
                                     "runtime": runtime, "platform": "windows", "status": "failed",
                                     "error": str(exc)[:1000]})
            raise
        except Exception as exc:
            if audit_runner is not None and audit_started:
                audit_runner._audit({"timestamp": time.time(), "argv": list(argv), "workspace": str(source),
                                     "runtime": runtime, "platform": "windows", "status": "failed",
                                     "error": str(exc)[:1000]})
            raise WindowsSandboxUnavailable("Windows restricted-token execution failed closed: " + str(exc)) from exc
        finally:
            for handle in handles:
                try:
                    handle.Close()
                except Exception:
                    pass
            if job is not None:
                job.Close()
            for handle in token_handles:
                try:
                    handle.Close()
                except Exception:
                    pass
            if process_info is not None:
                for handle in process_info[:2]:
                    try:
                        handle.Close()
                    except Exception:
                        pass
            snapshot_context.cleanup()
            stdout_path.unlink(missing_ok=True)
            stderr_path.unlink(missing_ok=True)
