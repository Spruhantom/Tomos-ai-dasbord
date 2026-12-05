"""Fail-closed Linux command sandbox backed by bubblewrap.

This runner deliberately exposes only the selected workspace as writable data.
It does not mount the user's home directory, credentials, Git configuration or
host environment, and it disables networking for every sandboxed process.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import time
from pathlib import Path
from typing import Sequence


class SandboxUnavailable(RuntimeError):
    """The host cannot provide the configured isolation boundary."""


class SandboxRunner:
    def __init__(self, data_dir: Path | None = None) -> None:
        base = data_dir or Path(os.getenv(
            "TOMOS_DATA_DIR", Path.home() / ".local/share/tomos-ai-command-centre"
        ))
        self.audit_path = Path(base) / "sandbox-audit.jsonl"
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.audit_path.touch(mode=0o600, exist_ok=True)
            self.audit_path.chmod(0o600)
        except OSError:
            pass
        self._bwrap = shutil.which("bwrap")
        self._probe_cache: bool | None = None
        self._probe_reason: str | None = None

    def _probe_runtime(self) -> bool:
        """Verify that bwrap can actually create the required namespaces."""
        if self._probe_cache is not None:
            return self._probe_cache
        if platform.system() != "Linux" or not self._bwrap:
            self._probe_reason = "Bubblewrap is not installed on this Linux host."
            self._probe_cache = False
            return False
        probe = [self._bwrap, "--die-with-parent", "--new-session", "--unshare-all",
                 "--ro-bind", "/usr", "/usr", "--ro-bind", "/bin", "/bin",
                 "--proc", "/proc", "--dev", "/dev", "--", "/bin/true"]
        try:
            result = subprocess.run(probe, cwd="/", env={"PATH": "/usr/bin:/bin"},
                                    text=True, capture_output=True, timeout=5, shell=False)
            self._probe_cache = result.returncode == 0
            if not self._probe_cache:
                detail = (result.stderr or result.stdout or "namespace probe failed").strip()
                self._probe_reason = detail[-1000:]
        except (OSError, subprocess.TimeoutExpired) as exc:
            self._probe_cache = False
            self._probe_reason = f"Bubblewrap namespace probe failed: {exc}"
        return self._probe_cache

    def status(self) -> dict:
        enabled = os.getenv("TOMOS_SANDBOX_ENABLED", "0").strip().lower() in {"1", "true", "yes"}
        linux = platform.system() == "Linux"
        available = bool(linux and self._probe_runtime())
        reason = None if enabled and available else (
            "Enable with TOMOS_SANDBOX_ENABLED=1 after bubblewrap namespace support passes its runtime probe."
            if linux and not enabled and available else
            (self._probe_reason or "Bubblewrap namespace support is unavailable.")
            if linux else "The initial sandbox runner supports Linux only; execution is disabled."
        )
        return {
            "enabled": enabled,
            "available": available,
            "ready": enabled and available,
            "platform": platform.system().lower(),
            "runtime": "bubblewrap" if available else None,
            "network": "disabled",
            "workspace_access": "read-write only",
            "home_and_credentials": "not mounted",
            "resource_limits": {"cpu_seconds": 300, "memory_bytes": 2147483648,
                                "file_bytes": 268435456, "open_files": 128, "processes": 64},
            "reason": reason,
            "runtime_probe": "passed" if available else "failed",
        }

    def _command(self, argv: Sequence[str], workspace: Path) -> list[str]:
        if not argv or not all(isinstance(x, str) and x and "\x00" not in x for x in argv):
            raise SandboxUnavailable("Invalid sandbox command.")
        candidate = workspace.absolute()
        current = Path(candidate.anchor)
        for part in candidate.parts[1:]:
            current = current / part
            if current.is_symlink():
                raise SandboxUnavailable("Workspace paths containing symbolic links are not supported.")
        if not candidate.is_dir():
            raise SandboxUnavailable("Workspace directory is unavailable.")
        workspace = candidate
        command = [self._bwrap, "--die-with-parent", "--new-session", "--unshare-all",
                   "--clearenv", "--ro-bind", "/usr", "/usr"]
        for source in ("/bin", "/sbin", "/lib", "/lib64"):
            if Path(source).exists():
                command.extend(["--ro-bind", source, source])
        certs = Path("/etc/ssl/certs")
        if certs.exists():
            command.extend(["--ro-bind", str(certs), "/etc/ssl/certs"])
        command.extend(["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
                        "--dir", "/workspace", "--bind", str(workspace), "/workspace",
                        "--chdir", "/workspace", "--setenv", "HOME", "/tmp",
                        "--setenv", "TMPDIR", "/tmp", "--setenv", "CI", "1",
                        "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin",
                        "--setenv", "LANG", "C.UTF-8", "--"])
        command.extend(argv)
        return command

    @staticmethod
    def _limits() -> None:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (300, 300))
        resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3, 2 * 1024**3))
        resource.setrlimit(resource.RLIMIT_FSIZE, (256 * 1024**2, 256 * 1024**2))
        resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))
        if hasattr(resource, "RLIMIT_NPROC"):
            resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    def _audit(self, record: dict) -> None:
        try:
            with self.audit_path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, sort_keys=True) + "\n")
            self.audit_path.chmod(0o600)
        except OSError:
            # Audit failure is a security failure: do not claim an audited run.
            raise SandboxUnavailable("Could not write the sandbox audit log.")

    def run(self, argv: Sequence[str], workspace: Path, timeout: int = 300) -> subprocess.CompletedProcess:
        state = self.status()
        if not state["ready"]:
            raise SandboxUnavailable("Sandbox unavailable: " + (state["reason"] or "runtime is unavailable."))
        if not 1 <= timeout <= 300:
            raise SandboxUnavailable("Sandbox timeout must be between 1 and 300 seconds.")
        command = self._command(argv, workspace)
        started = time.monotonic()
        # Prove the audit destination is writable before launching untrusted code.
        # A post-execution audit failure is too late to preserve the fail-closed policy.
        self._audit({"timestamp": time.time(), "argv": list(argv),
                     "workspace": str(workspace.absolute()), "status": "started",
                     "network": "disabled"})
        try:
            result = subprocess.run(
                command, cwd="/", env={"PATH": "/usr/local/bin:/usr/bin:/bin", "CI": "1"},
                text=True, capture_output=True, timeout=timeout, shell=False,
                preexec_fn=self._limits,
            )
            self._audit({"timestamp": time.time(), "argv": list(argv), "workspace": str(workspace.absolute()),
                         "returncode": result.returncode, "duration_seconds": round(time.monotonic()-started, 3),
                         "network": "disabled"})
            if result.returncode:
                raise SandboxUnavailable((result.stderr or result.stdout or "Sandbox command failed")[-3000:])
            return result
        except subprocess.TimeoutExpired as exc:
            self._audit({"timestamp": time.time(), "argv": list(argv), "workspace": str(workspace.absolute()),
                         "status": "timeout", "duration_seconds": round(time.monotonic()-started, 3)})
            raise SandboxUnavailable("Sandbox command timed out and was terminated.") from exc
        except OSError as exc:
            self._audit({"timestamp": time.time(), "argv": list(argv), "workspace": str(workspace.absolute()),
                         "status": "launch_error", "error": str(exc)[:1000]})
            raise SandboxUnavailable(f"Could not start the sandbox runtime: {exc}") from exc
