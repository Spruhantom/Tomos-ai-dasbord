"""Windows restricted-token and Job Object execution backend.

Defence in depth only: this is not equivalent to AppContainer or a VM.
The runner fails closed if token restriction or Job Object setup fails.
"""
from __future__ import annotations
import os, platform, subprocess, tempfile
from pathlib import Path
from typing import Sequence

class WindowsSandboxUnavailable(RuntimeError):
    pass

class WindowsSandboxRunner:
    def status(self):
        supported = platform.system() == "Windows"
        enabled = os.getenv("TOMOS_WINDOWS_SANDBOX_ENABLED", "0").lower() in {"1", "true", "yes"}
        return {"enabled": enabled, "available": supported, "ready": supported and enabled,
                "platform": "windows" if supported else platform.system().lower(),
                "runtime": "restricted-token+job-object" if supported else None,
                "network": "not isolated by this backend",
                "workspace_access": "read-only source snapshot; separate low-integrity output",
                "home_and_credentials": "host profile remains visible; access reduced by restricted token and low integrity",
                "resource_limits": {"cpu_seconds": 300, "memory_bytes": 2147483648, "processes": 64},
                "runtimes": {"configured": False, "runtimes": []},
                "reason": None if supported and enabled else
                    ("Windows sandbox is disabled." if supported else "Windows sandbox is available only on Windows.")}

    def run(self, argv: Sequence[str], workspace: Path, output_dir: Path, timeout: int = 300):
        if not self.status()["ready"]:
            raise WindowsSandboxUnavailable("Windows sandbox is disabled or unavailable.")
        if not argv or not all(isinstance(x, str) and x and "\x00" not in x for x in argv):
            raise WindowsSandboxUnavailable("Invalid Windows sandbox command.")
        workspace = workspace.resolve(strict=True)
        output_dir = output_dir.resolve(strict=True)
        if (not workspace.is_dir() or not output_dir.is_dir() or workspace == output_dir
                or workspace in output_dir.parents or output_dir in workspace.parents):
            raise WindowsSandboxUnavailable("Source and output directories must be separate, non-nested directories.")
        # Mandatory integrity labels make the source tree no-write-up for a low-integrity token
        # while explicitly granting the output tree a low-integrity write boundary.
        for path, level in ((workspace, "M"), (output_dir, "L")):
            try:
                result = subprocess.run(["icacls", str(path), "/setintegritylevel",
                                         "(OI)(CI)" + level, "/T", "/C"],
                                        capture_output=True, text=True, timeout=30, shell=False)
                if result.returncode != 0:
                    raise OSError((result.stderr or result.stdout)[-1000:])
            except (OSError, subprocess.SubprocessError) as exc:
                raise WindowsSandboxUnavailable("Could not establish Windows source/output integrity labels: " + str(exc)) from exc
        mapped_argv = self._map_workspace_paths(argv, workspace, output_dir)
        return self._run_restricted(mapped_argv, workspace, output_dir, max(1, min(timeout, 300)))

    @staticmethod
    def _map_workspace_paths(argv: Sequence[str], workspace: Path, output_dir: Path) -> list[str]:
        source = str(workspace)
        output = str(output_dir)
        return [item.replace("/workspace/src", source).replace("/workspace/out", output)
                for item in argv]

    def _run_restricted(self, argv, workspace, output_dir, timeout):
        if platform.system() != "Windows":
            raise WindowsSandboxUnavailable("Windows sandbox is available only on Windows.")
        import ctypes, msvcrt
        from ctypes import wintypes
        from ctypes import Structure, byref, sizeof, c_void_p, c_ulong, c_size_t, c_uint64
        advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.CreateJobObjectW.argtypes = [c_void_p, wintypes.LPCWSTR]
        kernel.LocalFree.restype = c_void_p
        advapi.GetLengthSid.restype = c_ulong

        class SID_AND_ATTRIBUTES(Structure):
            _fields_ = [("Sid", c_void_p), ("Attributes", c_ulong)]
        class STARTUPINFOW(Structure):
            _fields_ = [("cb", c_ulong), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
                ("lpTitle", wintypes.LPWSTR), ("dwX", c_ulong), ("dwY", c_ulong), ("dwXSize", c_ulong),
                ("dwYSize", c_ulong), ("dwXCountChars", c_ulong), ("dwYCountChars", c_ulong),
                ("dwFillAttribute", c_ulong), ("dwFlags", c_ulong), ("wShowWindow", wintypes.WORD),
                ("cbReserved2", wintypes.WORD), ("lpReserved2", c_void_p), ("hStdInput", wintypes.HANDLE),
                ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]
        class PROCESS_INFORMATION(Structure):
            _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
                        ("dwProcessId", c_ulong), ("dwThreadId", c_ulong)]
        class BASIC_LIMITS(Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", c_ulong), ("MinimumWorkingSetSize", c_size_t), ("MaximumWorkingSetSize", c_size_t),
                ("ActiveProcessLimit", c_ulong), ("Affinity", c_size_t), ("PriorityClass", c_ulong),
                ("SchedulingClass", c_ulong)]
        class IO_COUNTERS(Structure):
            _fields_ = [("ReadOperationCount", c_uint64), ("WriteOperationCount", c_uint64),
                ("OtherOperationCount", c_uint64), ("ReadTransferCount", c_uint64),
                ("WriteTransferCount", c_uint64), ("OtherTransferCount", c_uint64)]
        class EXTENDED_LIMITS(Structure):
            _fields_ = [("BasicLimitInformation", BASIC_LIMITS), ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", c_size_t), ("JobMemoryLimit", c_size_t),
                ("PeakProcessMemoryUsed", c_size_t), ("PeakJobMemoryUsed", c_size_t)]

        token, restricted, job = wintypes.HANDLE(), wintypes.HANDLE(), wintypes.HANDLE()
        process = PROCESS_INFORMATION()
        stdout_file, stderr_file = tempfile.TemporaryFile(), tempfile.TemporaryFile()
        try:
            if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 0x0008 | 0x0002 | 0x0001, byref(token)):
                raise WindowsSandboxUnavailable("Could not open current process token.")
            if not advapi.CreateRestrictedToken(token, 0x1 | 0x4, 0, None, 0, None, 0, None, byref(restricted)):
                raise WindowsSandboxUnavailable("Could not create restricted Windows token.")
            sid = c_void_p()
            if not advapi.ConvertStringSidToSidW("S-1-16-4096", byref(sid)):
                raise WindowsSandboxUnavailable("Could not create low-integrity SID.")
            class MANDATORY_LABEL(Structure):
                _fields_ = [("Label", SID_AND_ATTRIBUTES)]
            label = MANDATORY_LABEL(SID_AND_ATTRIBUTES(sid, 0x20))
            if not advapi.SetTokenInformation(restricted, 25, byref(label), sizeof(label) + advapi.GetLengthSid(sid)):
                kernel.LocalFree(sid)
                raise WindowsSandboxUnavailable("Could not set low-integrity token level.")
            kernel.LocalFree(sid)

            job = kernel.CreateJobObjectW(None, None)
            if not job:
                raise WindowsSandboxUnavailable("Could not create Windows Job Object.")
            limits = EXTENDED_LIMITS()
            limits.BasicLimitInformation.LimitFlags = 0x00002000 | 0x00000008 | 0x00000100 | 0x00000200 | 0x00000002 | 0x00000004
            limits.BasicLimitInformation.ActiveProcessLimit = 64
            limits.BasicLimitInformation.PerProcessUserTimeLimit = 300 * 10_000_000
            limits.BasicLimitInformation.PerJobUserTimeLimit = 300 * 10_000_000
            limits.ProcessMemoryLimit = 2 * 1024**3
            limits.JobMemoryLimit = 2 * 1024**3
            if not kernel.SetInformationJobObject(job, 9, byref(limits), sizeof(limits)):
                raise WindowsSandboxUnavailable("Could not apply Windows Job Object limits.")

            out_handle = wintypes.HANDLE(msvcrt.get_osfhandle(stdout_file.fileno()))
            err_handle = wintypes.HANDLE(msvcrt.get_osfhandle(stderr_file.fileno()))
            kernel.SetHandleInformation(out_handle, 1, 1)
            kernel.SetHandleInformation(err_handle, 1, 1)
            startup = STARTUPINFOW()
            startup.cb, startup.dwFlags = sizeof(startup), 0x00000100
            startup.hStdOutput, startup.hStdError = out_handle, err_handle
            startup.hStdInput = wintypes.HANDLE(0)
            command_line = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
            system_root = os.environ.get("SystemRoot", r"C:\Windows")
            configured_path = os.getenv("TOMOS_WINDOWS_SANDBOX_PATH", "").strip()
            if configured_path:
                path_entries = [str(Path(item).resolve()) for item in configured_path.split(os.pathsep) if item]
                if not path_entries or any(not Path(item).is_dir() for item in path_entries):
                    raise WindowsSandboxUnavailable("TOMOS_WINDOWS_SANDBOX_PATH must contain existing tool directories.")
                safe_path = os.pathsep.join(path_entries)
            else:
                safe_path = str(Path(system_root) / "System32")
            env_values = {
                "PATH": safe_path,
                "SystemRoot": system_root,
                "WINDIR": system_root,
                "TEMP": str(output_dir), "TMP": str(output_dir), "CI": "1",
            }
            env_block = "\0".join(key + "=" + value for key, value in sorted(env_values.items())) + "\0\0"
            env = ctypes.create_unicode_buffer(env_block)
            flags = 0x00000004 | 0x00000400
            if not advapi.CreateProcessAsUserW(restricted, None, command_line, None, None, True,
                                               flags, env, str(workspace), byref(startup), byref(process)):
                raise WindowsSandboxUnavailable("Could not create process with restricted token.")
            if not kernel.AssignProcessToJobObject(job, process.hProcess):
                raise WindowsSandboxUnavailable("Could not assign process to Job Object.")
            if kernel.ResumeThread(process.hThread) == 0xFFFFFFFF:
                raise WindowsSandboxUnavailable("Could not resume restricted process.")
            wait = kernel.WaitForSingleObject(process.hProcess, timeout * 1000)
            if wait == 0x00000102:
                kernel.TerminateJobObject(job, 1)
                raise WindowsSandboxUnavailable("Windows sandbox command timed out and was terminated.")
            if wait != 0:
                kernel.TerminateJobObject(job, 1)
                raise WindowsSandboxUnavailable("Windows sandbox process wait failed.")
            exit_code = wintypes.DWORD()
            if not kernel.GetExitCodeProcess(process.hProcess, byref(exit_code)):
                raise WindowsSandboxUnavailable("Could not read Windows sandbox exit code.")
            stdout_file.seek(0); stderr_file.seek(0)
            stdout = stdout_file.read().decode("utf-8", errors="replace")
            stderr = stderr_file.read().decode("utf-8", errors="replace")
            if exit_code.value:
                raise WindowsSandboxUnavailable((stderr or stdout or "Windows sandbox command failed")[-3000:])
            return subprocess.CompletedProcess(argv, exit_code.value, stdout, stderr)
        finally:
            if job:
                kernel.TerminateJobObject(job, 1); kernel.CloseHandle(job)
            if process.hThread: kernel.CloseHandle(process.hThread)
            if process.hProcess: kernel.CloseHandle(process.hProcess)
            if restricted: kernel.CloseHandle(restricted)
            if token: kernel.CloseHandle(token)
            stdout_file.close(); stderr_file.close()
