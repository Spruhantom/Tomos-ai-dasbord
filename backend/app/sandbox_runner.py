"""Fail-closed Linux command sandbox backed by bubblewrap.

This runner deliberately exposes only the selected workspace as writable data.
It does not mount the user's home directory, credentials, Git configuration or
host environment, and it disables networking for every sandboxed process.
"""
from __future__ import annotations

import json
import os
import ctypes
import errno
import hashlib
import hmac
import base64
import binascii
import shutil
import urllib.request
import urllib.error
import stat
import tempfile
import platform
import shutil
import subprocess
import sys
import time
import uuid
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
        configured_root = os.getenv("TOMOS_CGROUP_ROOT", "").strip()
        self._cgroup_root = Path(configured_root).absolute() if configured_root else None
        runtime_root = os.getenv("TOMOS_RUNTIME_ROOT", "").strip()
        self._runtime_root = Path(runtime_root).absolute() if runtime_root else None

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

    def _cgroup_info(self) -> dict:
        required = os.getenv("TOMOS_CGROUP_REQUIRED", "0").strip().lower() in {"1", "true", "yes"}
        if self._cgroup_root is None:
            return {"configured": False, "available": False, "required": required,
                    "reason": "TOMOS_CGROUP_ROOT is not configured."}
        root = self._cgroup_root
        current = Path(root.anchor)
        for part in root.parts[1:]:
            current = current / part
            if current.is_symlink():
                return {"configured": True, "available": False, "required": required,
                        "reason": "Cgroup root must not contain symbolic links."}
        controllers_file = root / "cgroup.controllers"
        try:
            if not root.is_dir() or not controllers_file.is_file():
                raise OSError("Configured path is not a delegated cgroup v2 directory.")
            controllers = set(controllers_file.read_text(encoding="ascii").split())
            missing = {"cpu", "memory", "pids"} - controllers
            if missing:
                raise OSError("Missing delegated controllers: " + ", ".join(sorted(missing)))
            return {"configured": True, "available": True, "required": required,
                    "root": str(root), "controllers": sorted(controllers), "reason": None}
        except OSError as exc:
            return {"configured": True, "available": False, "required": required,
                    "reason": str(exc)}

    def _create_job_cgroup(self) -> Path | None:
        info = self._cgroup_info()
        if not info["configured"]:
            if info["required"]:
                raise SandboxUnavailable("Cgroup v2 limits are required but TOMOS_CGROUP_ROOT is not configured.")
            return None
        if not info["available"]:
            raise SandboxUnavailable("Cgroup v2 is configured but unavailable: " + info["reason"])
        job = self._cgroup_root / ("tomos-" + uuid.uuid4().hex)
        try:
            job.mkdir(mode=0o700)
            required_files = ("cgroup.procs", "cgroup.kill", "memory.max", "pids.max", "cpu.max")
            if any(not (job / name).exists() for name in required_files):
                raise OSError("Delegated cgroup does not expose required v2 control files.")
            (job / "memory.max").write_text(str(2 * 1024**3), encoding="ascii")
            (job / "pids.max").write_text("64", encoding="ascii")
            (job / "cpu.max").write_text("200000 100000", encoding="ascii")
            swap = job / "memory.swap.max"
            if swap.exists():
                swap.write_text("0", encoding="ascii")
            oom_group = job / "memory.oom.group"
            if oom_group.exists():
                oom_group.write_text("1", encoding="ascii")
            return job
        except OSError as exc:
            try:
                job.rmdir()
            except OSError:
                pass
            raise SandboxUnavailable(f"Could not configure per-execution cgroup limits: {exc}") from exc

    @staticmethod
    def _attach_cgroup(job: Path) -> None:
        (job / "cgroup.procs").write_text(str(os.getpid()), encoding="ascii")

    @staticmethod
    def _kill_cgroup(job: Path) -> None:
        try:
            (job / "cgroup.kill").write_text("1", encoding="ascii")
        except OSError as exc:
            raise SandboxUnavailable(f"Could not terminate remaining sandbox processes: {exc}") from exc

    @staticmethod
    def _remove_cgroup(job: Path) -> None:
        try:
            job.rmdir()
        except OSError as exc:
            raise SandboxUnavailable(f"Could not remove the per-run cgroup: {exc}") from exc

    @staticmethod
    def _seccomp_library_available() -> bool:
        for name in ("libseccomp.so.2", "libseccomp.so"):
            try:
                ctypes.CDLL(name, use_errno=True)
                return True
            except OSError:
                continue
        return False

    def status(self) -> dict:
        if platform.system() == "Windows":
            from app.windows_sandbox import WindowsSandboxRunner
            return WindowsSandboxRunner(self.audit_path.parent).status()
        enabled = os.getenv("TOMOS_SANDBOX_ENABLED", "0").strip().lower() in {"1", "true", "yes"}
        linux = platform.system() == "Linux"
        available = bool(linux and self._probe_runtime())
        cgroup = self._cgroup_info()
        cgroup_ok = cgroup["available"] or (not cgroup["required"] and not cgroup["configured"])
        seccomp_enabled = os.getenv("TOMOS_SECCOMP_ENABLED", "1").strip().lower() in {"1", "true", "yes"}
        seccomp_required = os.getenv("TOMOS_SECCOMP_REQUIRED", "0").strip().lower() in {"1", "true", "yes"}
        seccomp_library = self._seccomp_library_available()
        seccomp_ok = not seccomp_required or (seccomp_enabled and seccomp_library)
        ready = enabled and available and cgroup_ok and seccomp_ok
        reason = None if ready else (
            "Seccomp is required but disabled or libseccomp is unavailable."
            if linux and not seccomp_ok else
            "Enable with TOMOS_SANDBOX_ENABLED=1 after bubblewrap namespace support passes its runtime probe."
            if linux and not enabled and available and cgroup_ok else
            "Cgroup v2 is required but unavailable: " + cgroup["reason"]
            if linux and not cgroup_ok else
            (self._probe_reason or "Bubblewrap namespace support is unavailable.")
            if linux else "The initial sandbox runner supports Linux only; execution is disabled."
        )
        runtime_catalog = self.runtime_catalog()
        return {
            "enabled": enabled,
            "available": available,
            "ready": ready,
            "cgroup": cgroup,
            "seccomp": {"enabled": seccomp_enabled, "required": seccomp_required,
                        "library_detected": bool(seccomp_library)},
            "runtimes": runtime_catalog,
            "platform": platform.system().lower(),
            "runtime": "bubblewrap" if available else None,
            "network": "disabled",
            "workspace_access": "read-write only",
            "home_and_credentials": "not mounted",
            "resource_limits": {"cpu_seconds": 300, "memory_bytes": 2147483648,
                                "file_bytes": 268435456, "open_files": 128, "processes": 64,
                                "cgroup_cpu_quota": "2 CPUs" if cgroup["available"] else None,
                                "cgroup_memory_bytes": 2147483648 if cgroup["available"] else None,
                                "cgroup_processes": 64 if cgroup["available"] else None},
            "reason": reason,
            "runtime_probe": "passed" if available else "failed",
        }

    def _seccomp_filter(self):
        """Build a conservative libseccomp deny-list for the project process."""
        enabled = os.getenv("TOMOS_SECCOMP_ENABLED", "1").strip().lower() in {"1", "true", "yes"}
        required = os.getenv("TOMOS_SECCOMP_REQUIRED", "0").strip().lower() in {"1", "true", "yes"}
        if not enabled:
            if required:
                raise SandboxUnavailable("Seccomp is required but disabled.")
            return None
        library = None
        for name in ("libseccomp.so.2", "libseccomp.so"):
            try:
                library = ctypes.CDLL(name, use_errno=True)
                break
            except OSError:
                continue
        if library is None:
            if required:
                raise SandboxUnavailable("Seccomp is required but libseccomp is unavailable.")
            return None
        library.seccomp_init.argtypes = [ctypes.c_uint32]
        library.seccomp_init.restype = ctypes.c_void_p
        library.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
        library.seccomp_syscall_resolve_name.restype = ctypes.c_int
        library.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
        library.seccomp_rule_add.restype = ctypes.c_int
        class SeccompArgCmp(ctypes.Structure):
            _fields_ = [("arg", ctypes.c_uint), ("op", ctypes.c_int),
                        ("datum_a", ctypes.c_uint64), ("datum_b", ctypes.c_uint64)]
        library.seccomp_rule_add_array.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
                                                    ctypes.c_uint, ctypes.POINTER(SeccompArgCmp)]
        library.seccomp_rule_add_array.restype = ctypes.c_int
        library.seccomp_export_bpf.argtypes = [ctypes.c_void_p, ctypes.c_int]
        library.seccomp_export_bpf.restype = ctypes.c_int
        library.seccomp_release.argtypes = [ctypes.c_void_p]
        library.seccomp_release.restype = None
        context = library.seccomp_init(0x7FFF0000)
        if not context:
            raise SandboxUnavailable("Could not initialise seccomp.")
        output = tempfile.TemporaryFile()
        try:
            blocked = (
                "mount", "umount2", "pivot_root", "ptrace", "process_vm_readv",
                "process_vm_writev", "bpf", "keyctl", "add_key", "request_key",
                "perf_event_open", "kexec_load", "kexec_file_load", "init_module",
                "finit_module", "delete_module", "reboot", "swapon", "swapoff",
                "setns", "unshare", "open_by_handle_at", "name_to_handle_at",
                "userfaultfd", "io_uring_setup", "io_uring_enter", "io_uring_register",
                "iopl", "ioperm", "acct", "quotactl",
            )
            for syscall in blocked:
                number = library.seccomp_syscall_resolve_name(syscall.encode("ascii"))
                if number >= 0 and library.seccomp_rule_add(context, 0x00050000 | errno.EPERM, number, 0) != 0:
                    raise OSError("Could not add seccomp rule: " + syscall)
            clone3_number = library.seccomp_syscall_resolve_name(b"clone3")
            if clone3_number >= 0 and library.seccomp_rule_add(
                context, 0x00050000 | errno.ENOSYS, clone3_number, 0
            ) != 0:
                raise OSError("Could not disable clone3 for libc compatibility")
            clone_number = library.seccomp_syscall_resolve_name(b"clone")
            if clone_number >= 0:
                clone_newuser = SeccompArgCmp(0, 7, 0x10000000, 0)
                if library.seccomp_rule_add_array(
                    context, 0x00050000 | errno.EPERM, clone_number, 1,
                    ctypes.byref(clone_newuser)
                ) != 0:
                    raise OSError("Could not block creation of nested user namespaces")
            if library.seccomp_export_bpf(context, output.fileno()) != 0:
                raise OSError("Could not export seccomp BPF.")
            output.seek(0)
            output._tomos_library = library
            output._tomos_context = context
            return output
        except OSError as exc:
            output.close()
            library.seccomp_release(context)
            if required:
                raise SandboxUnavailable("Could not prepare seccomp: " + str(exc)) from exc
            return None

    @staticmethod
    def _rootfs_sha256(root: Path) -> str:
        """Hash a rootfs tree deterministically, allowing only safe internal relative symlinks."""
        digest = hashlib.sha256()
        root = root.resolve(strict=True)
        for current, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
            current_path = Path(current)
            dirnames.sort()
            filenames.sort()
            for dirname in list(dirnames):
                entry = current_path / dirname
                info = entry.lstat()
                relative = entry.relative_to(root).as_posix().encode("utf-8")
                if stat.S_ISLNK(info.st_mode):
                    target = os.readlink(entry)
                    if Path(target).is_absolute():
                        raise ValueError("Runtime rootfs contains an absolute symlink.")
                    resolved = entry.resolve(strict=True)
                    if resolved != root and root not in resolved.parents:
                        raise ValueError("Runtime rootfs symlink escapes the image.")
                    digest.update(b"L" + bytes([0]) + relative + bytes([0]) + str(stat.S_IMODE(info.st_mode)).encode() + bytes([0]) + target.encode("utf-8") + bytes([0]))
                    dirnames.remove(dirname)
                elif stat.S_ISDIR(info.st_mode):
                    digest.update(b"D" + bytes([0]) + relative + bytes([0]) + str(stat.S_IMODE(info.st_mode)).encode() + bytes([0]))
                else:
                    raise ValueError("Runtime rootfs contains a non-directory entry.")
            for filename in filenames:
                entry = current_path / filename
                info = entry.lstat()
                relative = entry.relative_to(root).as_posix().encode("utf-8")
                if stat.S_ISLNK(info.st_mode):
                    target = os.readlink(entry)
                    if Path(target).is_absolute():
                        raise ValueError("Runtime rootfs contains an absolute symlink.")
                    resolved = entry.resolve(strict=True)
                    if resolved != root and root not in resolved.parents:
                        raise ValueError("Runtime rootfs symlink escapes the image.")
                    digest.update(b"L" + bytes([0]) + relative + bytes([0]) + str(stat.S_IMODE(info.st_mode)).encode() + bytes([0]) + target.encode("utf-8") + bytes([0]))
                    continue
                if not stat.S_ISREG(info.st_mode):
                    raise ValueError("Runtime rootfs contains a special file.")
                digest.update(b"F" + bytes([0]) + relative + bytes([0]) + str(stat.S_IMODE(info.st_mode)).encode() + bytes([0]))
                with entry.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                digest.update(bytes([0]))
        return digest.hexdigest()

    @staticmethod
    def _verify_runtime_signature(manifest: dict) -> None:
        """Verify Ed25519 signature against explicitly trusted public keys."""
        encoded_keys = os.getenv("TOMOS_RUNTIME_TRUSTED_ED25519_KEYS", "").strip()
        signature_text = manifest.get("signature")
        if not encoded_keys or not isinstance(signature_text, str):
            raise ValueError("Signed runtime manifest and TOMOS_RUNTIME_TRUSTED_ED25519_KEYS are required.")
        try:
            from cryptography.exceptions import InvalidSignature
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            signature = base64.b64decode(signature_text, validate=True)
            if len(signature) != 64:
                raise ValueError("Runtime signature must be a 64-byte Ed25519 signature.")
            signed = dict(manifest)
            signed.pop("signature", None)
            payload = json.dumps(signed, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            for encoded in encoded_keys.split(","):
                try:
                    raw_key = base64.b64decode(encoded.strip(), validate=True)
                    if len(raw_key) != 32:
                        continue
                    Ed25519PublicKey.from_public_bytes(raw_key).verify(signature, payload)
                    return
                except (ValueError, binascii.Error, InvalidSignature):
                    continue
            raise ValueError("Runtime manifest signature is not trusted.")
        except ImportError as exc:
            raise ValueError("Ed25519 verification dependency is unavailable.") from exc
        except binascii.Error as exc:
            raise ValueError("Runtime signature or trusted public key is not valid base64.") from exc

    def _runtime_profile(self, name: str | None):
        if not name:
            return None
        if not name.replace("-", "").replace("_", "").isalnum() or self._runtime_root is None:
            raise SandboxUnavailable("Curated runtime is invalid or TOMOS_RUNTIME_ROOT is not configured.")
        root = self._runtime_root / name
        current = Path(root.anchor)
        for part in root.parts[1:]:
            current = current / part
            if current.is_symlink():
                raise SandboxUnavailable("Curated runtime paths cannot contain symbolic links.")
        if (root / "runtime.json").is_symlink():
            raise SandboxUnavailable("Curated runtime manifest cannot be a symbolic link.")
        try:
            if not root.is_dir():
                raise ValueError("Runtime directory does not exist.")
            manifest = json.loads((root / "runtime.json").read_text(encoding="utf-8"))
            if not isinstance(manifest, dict) or manifest.get("name") != name:
                raise ValueError("Runtime manifest does not match its directory.")
            # Full rootfs images are security-sensitive executable payloads:
            # never trust a checksum unless the manifest itself is authenticated.
            if manifest.get("rootfs") is not None:
                self._verify_runtime_signature(manifest)
            rootfs_value = manifest.get("rootfs")
            image_root = None
            if rootfs_value is not None:
                rootfs_rel = Path(rootfs_value)
                if not isinstance(rootfs_value, str) or rootfs_rel.is_absolute() or ".." in rootfs_rel.parts:
                    raise ValueError("Runtime rootfs path is invalid.")
                image_root = root / rootfs_rel
                if image_root.is_symlink() or not image_root.is_dir():
                    raise ValueError("Runtime rootfs directory is unavailable or symlinked.")
                expected_digest = manifest.get("rootfs_sha256")
                if not isinstance(expected_digest, str) or len(expected_digest) != 64 or any(
                    character not in "0123456789abcdef" for character in expected_digest
                ):
                    raise ValueError("Full rootfs runtime must declare a lowercase rootfs_sha256 digest.")
                actual_digest = self._rootfs_sha256(image_root)
                if actual_digest != expected_digest:
                    raise ValueError("Runtime rootfs SHA-256 does not match its manifest.")
                provenance_name = manifest.get("provenance", "provenance.json")
                if provenance_name != "provenance.json":
                    raise ValueError("Runtime provenance path must be provenance.json.")
                provenance_path = root / provenance_name
                if provenance_path.is_symlink() or not provenance_path.is_file():
                    raise ValueError("Runtime provenance statement is missing or symlinked.")
                provenance_bytes = provenance_path.read_bytes()
                provenance_digest = manifest.get("provenance_sha256")
                if not isinstance(provenance_digest, str) or hashlib.sha256(provenance_bytes).hexdigest() != provenance_digest:
                    raise ValueError("Runtime provenance SHA-256 does not match its manifest.")
                statement = json.loads(provenance_bytes)
                if not isinstance(statement, dict) or statement.get("_type") != "https://in-toto.io/Statement/v1" or statement.get("predicateType") != "https://slsa.dev/provenance/v1":
                    raise ValueError("Runtime provenance is not a SLSA v1 statement.")
                subjects = statement.get("subject")
                if not isinstance(subjects, list) or not any(
                    isinstance(subject, dict) and isinstance(subject.get("digest"), dict)
                    and subject["digest"].get("sha256") == expected_digest for subject in subjects
                ):
                    raise ValueError("SLSA provenance does not identify this rootfs digest.")
                predicate = statement.get("predicate")
                run_details = predicate.get("runDetails") if isinstance(predicate, dict) else None
                builder = run_details.get("builder") if isinstance(run_details, dict) else None
                builder_id = builder.get("id") if isinstance(builder, dict) else None
                trusted_builders = {item.strip() for item in os.getenv("TOMOS_RUNTIME_TRUSTED_BUILDERS", "").split(",") if item.strip()}
                if not isinstance(builder_id, str) or not trusted_builders or builder_id not in trusted_builders:
                    raise ValueError("Runtime provenance builder is not trusted.")
                if manifest.get("builder_id") != builder_id:
                    raise ValueError("Runtime manifest builder does not match its provenance.")
                build_definition = predicate.get("buildDefinition") if isinstance(predicate, dict) else None
                dependencies = build_definition.get("resolvedDependencies") if isinstance(build_definition, dict) else None
                if not isinstance(dependencies, list) or not any(
                    isinstance(item, dict) and isinstance(item.get("digest"), dict)
                    and isinstance(item["digest"].get("sha256"), str)
                    and len(item["digest"]["sha256"]) == 64 for item in dependencies
                ):
                    raise ValueError("SLSA provenance must identify a digest-pinned build dependency.")
                for mountpoint in ("proc", "dev", "tmp"):
                    if not (image_root / mountpoint).is_dir():
                        raise ValueError("Runtime rootfs is missing /" + mountpoint)
            executables = manifest.get("executables")
            if not isinstance(executables, dict) or not executables:
                raise ValueError("Runtime manifest has no executable mappings.")
            for command, relative in executables.items():
                path = Path(relative)
                if not isinstance(command, str) or not isinstance(relative, str) or path.is_absolute() or ".." in path.parts:
                    raise ValueError("Invalid executable mapping.")
                base = image_root or root
                target = base / path
                if image_root:
                    resolved = target.resolve(strict=True)
                    if resolved != image_root and image_root not in resolved.parents:
                        raise ValueError("Runtime executable resolves outside its rootfs.")
                else:
                    current = root
                    for part in path.parts:
                        current = current / part
                        if current.is_symlink():
                            raise ValueError("Runtime executable symlink is not allowed.")
                if not target.is_file() or not os.access(target, os.X_OK):
                    raise ValueError("Runtime executable is missing or not executable: " + relative)
            return root, manifest
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            raise SandboxUnavailable("Curated runtime '" + name + "' is invalid: " + str(exc)) from exc

    def runtime_catalog(self):
        if self._runtime_root is None:
            return {"configured": False, "runtimes": [], "reason": "TOMOS_RUNTIME_ROOT is not configured."}
        try:
            if self._runtime_root.is_symlink() or not self._runtime_root.is_dir():
                raise OSError("Runtime root is not a trusted directory.")
            runtimes = []
            for item in sorted(self._runtime_root.iterdir()):
                if item.is_dir() and not item.is_symlink():
                    try:
                        _, manifest = self._runtime_profile(item.name)
                        runtimes.append({"name": item.name, "version": str(manifest.get("version", "unknown")),
                                         "executables": sorted(manifest["executables"])})
                    except SandboxUnavailable:
                        continue
            return {"configured": True, "runtimes": runtimes, "reason": None}
        except OSError as exc:
            return {"configured": True, "runtimes": [], "reason": str(exc)}

    def _command(self, argv: Sequence[str], workspace: Path, runtime: str | None = None,
                 read_only_source: bool = False, output_dir: Path | None = None) -> list[str]:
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
        output = None
        if read_only_source:
            if output_dir is None:
                raise SandboxUnavailable("Read-only source mode requires a separate output directory.")
            output = self._validate_no_symlink_components(output_dir)
            if output == workspace or workspace in output.parents or output in workspace.parents:
                raise SandboxUnavailable("Sandbox output directory must be separate from the source workspace.")
            output.mkdir(parents=True, exist_ok=True)
        profile = self._runtime_profile(runtime)
        rootfs_path = None
        if profile and profile[1].get("rootfs"):
            runtime_path, manifest = profile
            rootfs_path = runtime_path / manifest["rootfs"]
            command = [self._bwrap, "--die-with-parent", "--unshare-all",
                       "--clearenv", "--ro-bind", str(rootfs_path), "/"]
        else:
            command = [self._bwrap, "--die-with-parent", "--unshare-all",
                       "--clearenv", "--ro-bind", "/usr", "/usr"]
            if profile:
                runtime_path, manifest = profile
                command.extend(["--ro-bind", str(runtime_path), "/opt/tomos-runtime"])
            for source in ("/bin", "/sbin", "/lib", "/lib64"):
                if Path(source).exists():
                    command.extend(["--ro-bind", source, source])
            certs = Path("/etc/ssl/certs")
            if certs.exists():
                command.extend(["--ro-bind", str(certs), "/etc/ssl/certs"])
        command.extend(["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
                        "--dir", "/workspace",
                        "--ro-bind" if read_only_source else "--bind", str(workspace), "/workspace"])
        if read_only_source:
            command.extend(["--dir", "/output", "--bind", str(output), "/output"])
        command.extend(["--chdir", "/workspace", "--setenv", "HOME", "/tmp",
                        "--setenv", "TMPDIR", "/tmp", "--setenv", "CI", "1",
                        "--setenv", "PATH", ("/opt/tomos-runtime/bin:/usr/local/bin:/usr/bin:/bin"
                                                   if profile else "/usr/local/bin:/usr/bin:/bin"),
                        "--setenv", "LANG", "C.UTF-8", "--"])
        actual_argv = list(argv)
        if profile:
            relative = manifest["executables"].get(argv[0])
            if not relative:
                raise SandboxUnavailable("Curated runtime does not provide executable: " + argv[0])
            actual_argv[0] = ("/" + relative if rootfs_path else "/opt/tomos-runtime/" + relative)
        command.extend(actual_argv)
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

    @staticmethod
    def _audit_key() -> bytes | None:
        encoded = os.getenv("TOMOS_AUDIT_HMAC_KEY", "").strip()
        if not encoded:
            if os.getenv("TOMOS_AUDIT_SIGNING_REQUIRED", "0") == "1":
                raise SandboxUnavailable("Signed sandbox audit logging is required but no HMAC key is configured.")
            return None
        try:
            key = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise SandboxUnavailable("Sandbox audit HMAC key must be valid base64.") from exc
        if len(key) < 32:
            raise SandboxUnavailable("Sandbox audit HMAC key must contain at least 32 bytes.")
        return key

    @staticmethod
    def _audit_payload(record: dict) -> bytes:
        return json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    @staticmethod
    def _validate_no_symlink_components(path: Path) -> Path:
        candidate = path.absolute()
        current = Path(candidate.anchor)
        for part in candidate.parts[1:]:
            current = current / part
            if current.is_symlink():
                raise SandboxUnavailable("Sandbox paths containing symbolic links are not supported.")
        return candidate

    @staticmethod
    def _prepare_source_snapshot(source: Path, snapshot: Path, max_bytes: int = 1024 * 1024 * 1024) -> None:
        total = 0
        for current, dirnames, filenames in os.walk(source, topdown=True, followlinks=False):
            current_path = Path(current)
            for name in list(dirnames) + filenames:
                item = current_path / name
                info = item.lstat()
                if stat.S_ISLNK(info.st_mode) or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                    raise SandboxUnavailable("Source snapshot rejects symbolic links and special files.")
                if stat.S_ISREG(info.st_mode):
                    if info.st_nlink > 1:
                        raise SandboxUnavailable("Source snapshot rejects hard-linked files.")
                    total += info.st_size
                    if total > max_bytes:
                        raise SandboxUnavailable("Source snapshot exceeds the 1 GiB safety limit.")
        shutil.copytree(source, snapshot, symlinks=False, copy_function=shutil.copy2)

    def _acquire_audit_lock(self):
        lock_path = self.audit_path.with_name(self.audit_path.name + ".lock")
        lock_stream = lock_path.open("a+b")
        try:
            if os.name == "nt":
                import msvcrt
                lock_stream.seek(0)
                msvcrt.locking(lock_stream.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(lock_stream.fileno(), fcntl.LOCK_EX)
            return lock_stream
        except Exception:
            lock_stream.close()
            raise

    @staticmethod
    def _release_audit_lock(lock_stream) -> None:
        try:
            if os.name == "nt":
                import msvcrt
                lock_stream.seek(0)
                msvcrt.locking(lock_stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock_stream.fileno(), fcntl.LOCK_UN)
        finally:
            lock_stream.close()

    def _audit(self, record: dict) -> None:
        try:
            max_bytes = int(os.getenv("TOMOS_AUDIT_MAX_BYTES", str(50 * 1024 * 1024)))
            if max_bytes < 1024:
                raise SandboxUnavailable("TOMOS_AUDIT_MAX_BYTES must be at least 1024.")
            if self.audit_path.exists() and self.audit_path.stat().st_size >= max_bytes:
                self.rotate_audit_log(force=False)
            key = self._audit_key()
            lock_stream = self._acquire_audit_lock()
            try:
                with self.audit_path.open("a+", encoding="utf-8") as stream:
                    stream.seek(0)
                    previous_mac = ""
                    for line_number, line in enumerate(stream, start=1):
                        try:
                            existing = json.loads(line)
                            integrity = existing.pop("integrity", None)
                            if key is None:
                                if integrity is not None:
                                    raise ValueError("Signed audit log requires its HMAC key.")
                                continue
                            if not isinstance(integrity, dict) or integrity.get("alg") != "HMAC-SHA256":
                                raise ValueError("Unsigned or malformed record in signed audit log.")
                            if integrity.get("prev") != previous_mac:
                                raise ValueError("Sandbox audit hash chain is broken.")
                            supplied_mac = integrity.get("mac")
                            expected_mac = hmac.new(
                                key, previous_mac.encode("ascii") + bytes([10]) + self._audit_payload(existing),
                                hashlib.sha256
                            ).hexdigest()
                            if not isinstance(supplied_mac, str) or not hmac.compare_digest(supplied_mac, expected_mac):
                                raise ValueError("Sandbox audit record authentication failed.")
                            previous_mac = supplied_mac
                        except (ValueError, TypeError, json.JSONDecodeError) as exc:
                            raise SandboxUnavailable(
                                "Sandbox audit integrity verification failed at line " + str(line_number) + "."
                            ) from exc
                    if key is not None:
                        signed_record = dict(record)
                        mac = hmac.new(
                            key, previous_mac.encode("ascii") + bytes([10]) + self._audit_payload(signed_record),
                            hashlib.sha256
                        ).hexdigest()
                        signed_record["integrity"] = {"alg": "HMAC-SHA256", "prev": previous_mac, "mac": mac}
                        output = signed_record
                    else:
                        output = record
                    stream.seek(0, os.SEEK_END)
                    stream.write(json.dumps(output, sort_keys=True) + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                    self.audit_path.chmod(0o600)
            finally:
                self._release_audit_lock(lock_stream)
        except SandboxUnavailable:
            raise
        except (OSError, ImportError, ValueError) as exc:
            raise SandboxUnavailable("Could not write or verify the sandbox audit log.") from exc

    def rotate_audit_log(self, force: bool = True) -> dict:
        """Verify and rotate the current signed segment, anchoring it remotely when configured."""
        key = self._audit_key()
        if key is None:
            raise SandboxUnavailable("Audit rotation requires TOMOS_AUDIT_HMAC_KEY.")
        lock_stream = None
        try:
            lock_stream = self._acquire_audit_lock()
            raw = self.audit_path.read_bytes() if self.audit_path.exists() else b""
            previous_mac = ""
            for line_number, line in enumerate(raw.decode("utf-8").splitlines(), start=1):
                record = json.loads(line)
                integrity = record.pop("integrity", None)
                if not isinstance(integrity, dict) or integrity.get("alg") != "HMAC-SHA256" or integrity.get("prev") != previous_mac:
                    raise SandboxUnavailable("Audit rotation refused: chain is invalid at line " + str(line_number))
                expected = hmac.new(key, previous_mac.encode("ascii") + bytes([10]) + self._audit_payload(record), hashlib.sha256).hexdigest()
                if not isinstance(integrity.get("mac"), str) or not hmac.compare_digest(integrity["mac"], expected):
                    raise SandboxUnavailable("Audit rotation refused: authentication failed at line " + str(line_number))
                previous_mac = integrity["mac"]
            if not raw:
                raise SandboxUnavailable("Audit rotation refused: current segment is empty.")
            max_bytes = int(os.getenv("TOMOS_AUDIT_MAX_BYTES", str(50 * 1024 * 1024)))
            if not force and len(raw) < max_bytes:
                return {"rotated": False, "reason": "segment is below the configured size threshold"}
            segment_digest = hashlib.sha256(raw).hexdigest()
            anchor_url = os.getenv("TOMOS_AUDIT_ANCHOR_URL", "").strip()
            anchor_required = os.getenv("TOMOS_AUDIT_ANCHOR_REQUIRED", "0") == "1"
            if anchor_url:
                from urllib.parse import urlparse
                if urlparse(anchor_url).scheme != "https":
                    raise SandboxUnavailable("Audit anchor endpoint must use HTTPS.")
                payload = json.dumps({"algorithm": "SHA-256", "segment_sha256": segment_digest,
                                      "final_hmac": previous_mac, "bytes": len(raw),
                                      "timestamp": time.time()}, sort_keys=True).encode()
                headers = {"Content-Type": "application/json"}
                token = os.getenv("TOMOS_AUDIT_ANCHOR_TOKEN", "").strip()
                if token:
                    headers["Authorization"] = "Bearer " + token
                request = urllib.request.Request(anchor_url, data=payload, headers=headers, method="POST")
                try:
                    with urllib.request.urlopen(request, timeout=10) as response:
                        if not 200 <= response.status < 300:
                            raise SandboxUnavailable("External audit anchor rejected the segment.")
                except (OSError, urllib.error.URLError) as exc:
                    raise SandboxUnavailable("External audit anchoring failed; log was not rotated.") from exc
            elif anchor_required:
                raise SandboxUnavailable("External audit anchoring is required but TOMOS_AUDIT_ANCHOR_URL is missing.")
            archived = self.audit_path.with_name(
                self.audit_path.stem + "." + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "." + uuid.uuid4().hex[:8] + self.audit_path.suffix
            )
            checkpoint = {"event": "segment_checkpoint", "previous_segment": archived.name,
                          "previous_segment_sha256": segment_digest, "previous_final_hmac": previous_mac,
                          "timestamp": time.time()}
            mac = hmac.new(key, bytes([10]) + self._audit_payload(checkpoint), hashlib.sha256).hexdigest()
            checkpoint["integrity"] = {"alg": "HMAC-SHA256", "prev": "", "mac": mac}
            temporary = self.audit_path.with_name(self.audit_path.name + ".new-" + uuid.uuid4().hex)
            with temporary.open("x", encoding="utf-8") as checkpoint_stream:
                checkpoint_stream.write(json.dumps(checkpoint, sort_keys=True) + "\n")
                checkpoint_stream.flush()
                os.fsync(checkpoint_stream.fileno())
            temporary.chmod(0o600)
            os.replace(self.audit_path, archived)
            os.replace(temporary, self.audit_path)
            return {"rotated": True, "archive": str(archived), "segment_sha256": segment_digest,
                    "anchored": bool(anchor_url)}
        except SandboxUnavailable:
            raise
        except (OSError, ValueError, TypeError, json.JSONDecodeError, ImportError) as exc:
            raise SandboxUnavailable("Could not safely rotate the sandbox audit log: " + str(exc)) from exc
        finally:
            if lock_stream is not None:
                self._release_audit_lock(lock_stream)

    def run(self, argv: Sequence[str], workspace: Path, timeout: int = 300,
            runtime: str | None = None, cancel_event=None, progress_callback=None,
            read_only_source: bool = False, output_dir: Path | None = None) -> subprocess.CompletedProcess:
        if platform.system() == "Windows":
            from app.windows_sandbox import WindowsSandboxRunner
            return WindowsSandboxRunner(self.audit_path.parent).run(
                argv, workspace, timeout=timeout, runtime=runtime, read_only_source=read_only_source, output_dir=output_dir
            )
        state = self.status()
        if not state["ready"]:
            raise SandboxUnavailable("Sandbox unavailable: " + (state["reason"] or "runtime is unavailable."))
        if not 1 <= timeout <= 300:
            raise SandboxUnavailable("Sandbox timeout must be between 1 and 300 seconds.")
        snapshot_context = None
        execution_workspace = workspace
        if read_only_source:
            if output_dir is None:
                raise SandboxUnavailable("Read-only source mode requires a separate output directory.")
            original = self._validate_no_symlink_components(workspace)
            output = self._validate_no_symlink_components(output_dir)
            if output == original or original in output.parents or output in original.parents:
                raise SandboxUnavailable("Sandbox output directory must be separate from the source workspace.")
            if output.is_symlink():
                raise SandboxUnavailable("Sandbox output directory cannot be a symbolic link.")
            output.mkdir(parents=True, exist_ok=True)
            snapshot_context = tempfile.TemporaryDirectory(prefix="tomos-source-snapshot-")
            execution_workspace = Path(snapshot_context.name) / "source"
            try:
                self._prepare_source_snapshot(original, execution_workspace)
            except Exception:
                snapshot_context.cleanup()
                raise
        try:
            command = self._command(argv, execution_workspace, runtime=runtime,
                                    read_only_source=read_only_source, output_dir=output_dir)
        except Exception:
            if snapshot_context is not None:
                snapshot_context.cleanup()
            raise
        try:
            seccomp = self._seccomp_filter()
        except Exception:
            if snapshot_context is not None:
                snapshot_context.cleanup()
            raise
        if seccomp is not None:
            marker = command.index("--")
            command[marker:marker] = ["--seccomp", str(seccomp.fileno())]
        started = time.monotonic()
        # Prove the audit destination is writable before launching untrusted code.
        # A post-execution audit failure is too late to preserve the fail-closed policy.
        try:
            job_cgroup = self._create_job_cgroup()
        except Exception:
            if seccomp is not None:
                library, context = seccomp._tomos_library, seccomp._tomos_context
                seccomp.close()
                library.seccomp_release(context)
            raise
        try:
            self._audit({"timestamp": time.time(), "argv": list(argv),
                         "workspace": str(workspace.absolute()), "status": "started",
                         "network": "disabled", "cgroup": str(job_cgroup) if job_cgroup else None})
        except SandboxUnavailable:
            if job_cgroup is not None:
                try:
                    self._kill_cgroup(job_cgroup)
                finally:
                    self._remove_cgroup(job_cgroup)
            if seccomp is not None:
                library, context = seccomp._tomos_library, seccomp._tomos_context
                seccomp.close()
                library.seccomp_release(context)
            raise
        launcher = Path(__file__).with_name("sandbox_exec.py")
        launch_command = [sys.executable, str(launcher), str(job_cgroup or ""), json.dumps(command)]
        process = None
        try:
            if cancel_event is not None and cancel_event.is_set():
                self._audit({"timestamp": time.time(), "argv": list(argv),
                             "workspace": str(workspace.absolute()), "status": "cancelled",
                             "duration_seconds": round(time.monotonic()-started, 3)})
                raise SandboxUnavailable("Sandbox command was cancelled before launch.")
            process = subprocess.Popen(
                launch_command, cwd="/", env={"PATH": "/usr/local/bin:/usr/bin:/bin", "CI": "1"},
                text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False,
                pass_fds=(seccomp.fileno(),) if seccomp is not None else (),
            )
            last_progress = 0.0
            while True:
                try:
                    stdout, stderr = process.communicate(timeout=0.2)
                    result = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
                    break
                except subprocess.TimeoutExpired:
                    elapsed = time.monotonic() - started
                    if progress_callback is not None and elapsed - last_progress >= 1.0:
                        progress_callback(elapsed)
                        last_progress = elapsed
                    cancelled = cancel_event is not None and cancel_event.is_set()
                    expired = elapsed >= timeout
                    if cancelled or expired:
                        if job_cgroup is not None:
                            self._kill_cgroup(job_cgroup)
                        else:
                            import signal
                            try:
                                os.killpg(process.pid, signal.SIGKILL)
                            except ProcessLookupError:
                                process.kill()
                        process.communicate()
                        status = "cancelled" if cancelled else "timeout"
                        self._audit({"timestamp": time.time(), "argv": list(argv),
                                     "workspace": str(workspace.absolute()), "status": status,
                                     "duration_seconds": round(time.monotonic()-started, 3),
                                     "cgroup": str(job_cgroup) if job_cgroup else None})
                        raise SandboxUnavailable("Sandbox command was cancelled." if cancelled
                                                 else "Sandbox command timed out and was terminated.")
            self._audit({"timestamp": time.time(), "argv": list(argv), "workspace": str(workspace.absolute()),
                         "returncode": result.returncode, "duration_seconds": round(time.monotonic()-started, 3),
                         "network": "disabled", "cgroup": str(job_cgroup) if job_cgroup else None})
            if result.returncode:
                raise SandboxUnavailable((result.stderr or result.stdout or "Sandbox command failed")[-3000:])
            return result
        except (OSError, subprocess.SubprocessError) as exc:
            if process is not None and process.poll() is None:
                if job_cgroup is not None:
                    self._kill_cgroup(job_cgroup)
                else:
                    import signal
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        process.kill()
                process.communicate()
            self._audit({"timestamp": time.time(), "argv": list(argv), "workspace": str(workspace.absolute()),
                         "status": "launch_error", "error": str(exc)[:1000],
                         "cgroup": str(job_cgroup) if job_cgroup else None})
            raise SandboxUnavailable(f"Could not start the sandbox runtime: {exc}") from exc
        except Exception:
            if process is not None and process.poll() is None:
                if job_cgroup is not None:
                    self._kill_cgroup(job_cgroup)
                else:
                    import signal
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        process.kill()
                process.communicate()
            raise
        finally:
            if snapshot_context is not None:
                snapshot_context.cleanup()
            if job_cgroup is not None:
                try:
                    self._kill_cgroup(job_cgroup)
                finally:
                    self._remove_cgroup(job_cgroup)
            if seccomp is not None:
                library, context = seccomp._tomos_library, seccomp._tomos_context
                seccomp.close()
                library.seccomp_release(context)
