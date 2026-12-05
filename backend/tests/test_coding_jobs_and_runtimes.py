import json
import subprocess
from pathlib import Path
from types import SimpleNamespace


def _attach_test_provenance(image, manifest, builder_id="https://github.com/Spruhantom/Tomos-ai-dasbord/.github/workflows/runtime-images.yml@refs/heads/main"):
    import hashlib
    import json

    statement = {
        "_type": "https://in-toto.io/Statement/v1",
        "subject": [{"name": manifest["name"] + "/rootfs",
                     "digest": {"sha256": manifest["rootfs_sha256"]}}],
        "predicateType": "https://slsa.dev/provenance/v1",
        "predicate": {"buildDefinition": {"buildType": "https://tomos.dev/runtime-image/v1",
                      "externalParameters": {"baseImage": "example@sha256:" + "a" * 64},
                      "resolvedDependencies": [{"uri": "oci://example@sha256:" + "a" * 64, "digest": {"sha256": "a" * 64}}]},
                      "runDetails": {"builder": {"id": builder_id}}},
    }
    raw = json.dumps(statement, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    (image / "provenance.json").write_bytes(raw)
    manifest["provenance"] = "provenance.json"
    manifest["provenance_sha256"] = hashlib.sha256(raw).hexdigest()
    manifest["builder_id"] = builder_id

import pytest

from app.coding_jobs import CodingJobManager


class FakeSandbox:
    _runtime_root = None

    def run(self, command, root, timeout, runtime=None, cancel_event=None, progress_callback=None, read_only_source=False, output_dir=None):
        if progress_callback:
            progress_callback(1.2)
        if cancel_event and cancel_event.is_set():
            raise RuntimeError("cancelled")
        return subprocess.CompletedProcess(command, 0, "ok", "")


def fake_workspace(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    meta = tmp_path / "coding-workspaces.json"
    meta.touch()
    return SimpleNamespace(
        meta=meta,
        sandbox=FakeSandbox(),
        _get=lambda workspace_id: ({"id": workspace_id}, root),
    )


def test_job_history_persists_completed_checks(tmp_path):
    manager = CodingJobManager(fake_workspace(tmp_path))
    job = manager.start("workspace-1", "pytest", True)
    for _ in range(100):
        job = manager.get(job["id"])
        if job["status"] in {"succeeded", "failed"}:
            break
        import time
        time.sleep(0.01)
    assert job["status"] == "succeeded"
    assert job["stdout"] == "ok"
    assert manager.history("workspace-1")[0]["id"] == job["id"]


def test_job_requires_explicit_approval(tmp_path):
    manager = CodingJobManager(fake_workspace(tmp_path))
    with pytest.raises(ValueError, match="approval"):
        manager.start("workspace-1", "pytest", False)


def test_job_history_marks_running_jobs_interrupted_after_restart(tmp_path):
    workspace = fake_workspace(tmp_path)
    manager = CodingJobManager(workspace)
    with manager._connect() as db:
        db.execute(
            "INSERT INTO coding_jobs(id,workspace_id,check_name,command,status,progress,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
            ("stale", "workspace-1", "pytest", "pytest -q", "running", "running", 1.0, 1.0),
        )
    restarted = CodingJobManager(workspace)
    job = restarted.get("stale")
    assert job["status"] == "interrupted"
    assert "restarted" in job["progress"]


def test_curated_runtime_manifest_is_validated(tmp_path, monkeypatch):
    from app.sandbox_runner import SandboxRunner, SandboxUnavailable

    root = tmp_path / "runtimes"
    image = root / "python"
    (image / "bin").mkdir(parents=True)
    executable = image / "bin" / "python"
    executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    executable.chmod(0o755)
    (image / "runtime.json").write_text(json.dumps({
        "name": "python", "version": "3.12", "executables": {"python": "bin/python"}
    }), encoding="utf-8")
    monkeypatch.setenv("TOMOS_RUNTIME_ROOT", str(root))
    runner = SandboxRunner(tmp_path / "data")
    runner._bwrap = "/usr/bin/bwrap"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    command = runner._command(["python", "-V"], workspace, runtime="python")
    assert "/opt/tomos-runtime" in command
    assert "/opt/tomos-runtime/bin/python" in command
    assert runner.runtime_catalog()["runtimes"][0]["name"] == "python"

    (image / "runtime.json").write_text(json.dumps({
        "name": "python", "executables": {"python": "../escape"}
    }), encoding="utf-8")
    with pytest.raises(SandboxUnavailable, match="Invalid executable mapping"):
        runner._runtime_profile("python")


def test_required_seccomp_fails_closed_without_library(tmp_path, monkeypatch):
    from app.sandbox_runner import SandboxRunner, SandboxUnavailable

    monkeypatch.setenv("TOMOS_SECCOMP_ENABLED", "1")
    monkeypatch.setenv("TOMOS_SECCOMP_REQUIRED", "1")
    runner = SandboxRunner(tmp_path)
    monkeypatch.setattr("app.sandbox_runner.ctypes.CDLL", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("missing")))
    with pytest.raises(SandboxUnavailable, match="libseccomp"):
        runner._seccomp_filter()


def test_curated_runtime_can_use_a_full_read_only_rootfs(tmp_path, monkeypatch):
    from app.sandbox_runner import SandboxRunner

    root = tmp_path / "runtimes"
    image = root / "python"
    rootfs = image / "rootfs"
    for directory in ("proc", "dev", "tmp", "usr/bin"):
        (rootfs / directory).mkdir(parents=True, exist_ok=True)
    executable = rootfs / "usr/bin/python3"
    executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    executable.chmod(0o755)
    from app.sandbox_runner import SandboxRunner
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
    )
    import base64
    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_ED25519_KEYS", base64.b64encode(public_key).decode())
    manifest = {
        "name": "python", "version": "3.12", "rootfs": "rootfs",
        "rootfs_sha256": SandboxRunner._rootfs_sha256(rootfs),
        "executables": {"python": "usr/bin/python3"}
    }
    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_BUILDERS", "https://github.com/Spruhantom/Tomos-ai-dasbord/.github/workflows/runtime-images.yml@refs/heads/main")
    _attach_test_provenance(image, manifest)
    payload = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    manifest["signature"] = base64.b64encode(private_key.sign(payload)).decode()
    (image / "runtime.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setenv("TOMOS_RUNTIME_ROOT", str(root))
    runner = SandboxRunner(tmp_path / "data")
    runner._bwrap = "/usr/bin/bwrap"
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    command = runner._command(["python", "-V"], workspace, runtime="python")
    assert ["--ro-bind", str(rootfs), "/"] == command[command.index("--ro-bind"):command.index("--ro-bind") + 3]
    assert "/usr/bin/python3" in command
    assert "/usr" not in command


def test_job_cancellation_stops_running_worker(tmp_path):
    import time
    import threading

    class SlowSandbox(FakeSandbox):
        def run(self, command, root, timeout, runtime=None, cancel_event=None, progress_callback=None, read_only_source=False, output_dir=None):
            while not cancel_event.wait(0.01):
                if progress_callback:
                    progress_callback(1.1)
            raise RuntimeError("cancelled")

    workspace = fake_workspace(tmp_path)
    workspace.sandbox = SlowSandbox()
    manager = CodingJobManager(workspace)
    job = manager.start("workspace-1", "pytest", True)
    for _ in range(100):
        if manager.get(job["id"])["status"] == "running":
            break
        time.sleep(0.01)
    manager.cancel(job["id"])
    for _ in range(100):
        job = manager.get(job["id"])
        if job["status"] == "cancelled":
            break
        time.sleep(0.01)
    assert job["status"] == "cancelled"


def test_failed_job_can_be_retried_only_with_approval(tmp_path):
    import time

    manager = CodingJobManager(fake_workspace(tmp_path))
    with manager._connect() as db:
        db.execute(
            "INSERT INTO coding_jobs(id,workspace_id,check_name,command,status,progress,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
            ("failed-job", "workspace-1", "pytest", "pytest -q", "failed", "failed", 1.0, 1.0),
        )
    with pytest.raises(ValueError, match="approval"):
        manager.retry("failed-job", False)
    retried = manager.retry("failed-job", True)
    for _ in range(100):
        retried = manager.get(retried["id"])
        if retried["status"] in {"succeeded", "failed"}:
            break
        time.sleep(0.01)
    assert retried["status"] == "succeeded"


def test_job_manager_limits_concurrency_and_one_job_per_workspace(tmp_path):
    import threading
    import time

    release = threading.Event()

    class BlockingSandbox(FakeSandbox):
        def run(self, command, root, timeout, runtime=None, cancel_event=None, progress_callback=None, read_only_source=False, output_dir=None):
            release.wait(2)
            return subprocess.CompletedProcess(command, 0, "done", "")

    workspace = fake_workspace(tmp_path)
    workspace.sandbox = BlockingSandbox()
    manager = CodingJobManager(workspace)
    first = manager.start("workspace-1", "pytest", True)
    with pytest.raises(ValueError, match="already active"):
        manager.start("workspace-1", "pytest", True)
    second = manager.start("workspace-2", "pytest", True)
    with pytest.raises(ValueError, match="at most 2"):
        manager.start("workspace-3", "pytest", True)
    release.set()
    for job_id in (first["id"], second["id"]):
        for _ in range(200):
            job = manager.get(job_id)
            if job["status"] in {"succeeded", "failed", "cancelled"}:
                break
            time.sleep(0.01)
        assert job["status"] == "succeeded"


def test_full_rootfs_digest_rejects_tampering(tmp_path, monkeypatch):
    import base64
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from app.sandbox_runner import SandboxRunner, SandboxUnavailable

    root = tmp_path / "runtimes"
    image = root / "python"
    rootfs = image / "rootfs"
    for directory in ("proc", "dev", "tmp", "usr/bin"):
        (rootfs / directory).mkdir(parents=True, exist_ok=True)
    executable = rootfs / "usr/bin/python3"
    executable.write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
    executable.chmod(0o755)
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
    )
    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_ED25519_KEYS", base64.b64encode(public_key).decode())
    manifest = {
        "name": "python", "version": "3.12", "rootfs": "rootfs",
        "rootfs_sha256": SandboxRunner._rootfs_sha256(rootfs),
        "executables": {"python": "usr/bin/python3"}
    }
    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_BUILDERS", "https://github.com/Spruhantom/Tomos-ai-dasbord/.github/workflows/runtime-images.yml@refs/heads/main")
    _attach_test_provenance(image, manifest)
    payload = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    manifest["signature"] = base64.b64encode(private_key.sign(payload)).decode()
    (image / "runtime.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setenv("TOMOS_RUNTIME_ROOT", str(root))
    runner = SandboxRunner(tmp_path / "data")
    executable.write_text("#!/bin/sh\\necho tampered\\n", encoding="utf-8")
    with pytest.raises(SandboxUnavailable, match="SHA-256"):
        runner._runtime_profile("python")


def test_full_rootfs_requires_digest_and_rejects_symlinks(tmp_path, monkeypatch):
    import base64
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from app.sandbox_runner import SandboxRunner, SandboxUnavailable

    root = tmp_path / "runtimes"
    image = root / "python"
    rootfs = image / "rootfs"
    for directory in ("proc", "dev", "tmp", "usr/bin"):
        (rootfs / directory).mkdir(parents=True, exist_ok=True)
    executable = rootfs / "usr/bin/python3"
    executable.write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
    executable.chmod(0o755)
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
    )
    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_ED25519_KEYS", base64.b64encode(public_key).decode())
    monkeypatch.setenv("TOMOS_RUNTIME_ROOT", str(root))
    runner = SandboxRunner(tmp_path / "data")

    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_BUILDERS", "https://github.com/Spruhantom/Tomos-ai-dasbord/.github/workflows/runtime-images.yml@refs/heads/main")

    def write_signed(manifest):
        if "rootfs_sha256" in manifest:
            _attach_test_provenance(image, manifest)
        payload = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        signed = dict(manifest)
        signed["signature"] = base64.b64encode(private_key.sign(payload)).decode()
        (image / "runtime.json").write_text(json.dumps(signed), encoding="utf-8")

    missing_digest = {
        "name": "python", "rootfs": "rootfs",
        "executables": {"python": "usr/bin/python3"}
    }
    write_signed(missing_digest)
    with pytest.raises(SandboxUnavailable, match="rootfs_sha256"):
        runner._runtime_profile("python")

    outside = tmp_path / "outside"
    outside.write_text("outside", encoding="utf-8")
    import os
    (rootfs / "usr/bin/linked-python").symlink_to(os.path.relpath(outside, rootfs / "usr/bin"))
    linked_manifest = {
        "name": "python", "rootfs": "rootfs", "rootfs_sha256": "0" * 64,
        "executables": {"python": "usr/bin/python3"}
    }
    write_signed(linked_manifest)
    with pytest.raises(SandboxUnavailable, match="symlink"):
        runner._runtime_profile("python")


def test_full_rootfs_requires_trusted_ed25519_signature(tmp_path, monkeypatch):
    import base64
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from app.sandbox_runner import SandboxRunner, SandboxUnavailable

    root = tmp_path / "runtimes"
    image = root / "python"
    rootfs = image / "rootfs"
    for directory in ("proc", "dev", "tmp", "usr/bin"):
        (rootfs / directory).mkdir(parents=True, exist_ok=True)
    executable = rootfs / "usr/bin/python3"
    executable.write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
    executable.chmod(0o755)
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
    )
    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_ED25519_KEYS", base64.b64encode(public_key).decode())
    manifest = {
        "name": "python", "version": "3.12", "rootfs": "rootfs",
        "rootfs_sha256": SandboxRunner._rootfs_sha256(rootfs),
        "executables": {"python": "usr/bin/python3"}
    }
    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_BUILDERS", "https://github.com/Spruhantom/Tomos-ai-dasbord/.github/workflows/runtime-images.yml@refs/heads/main")
    _attach_test_provenance(image, manifest)
    payload = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    manifest["signature"] = base64.b64encode(private_key.sign(payload)).decode()
    (image / "runtime.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setenv("TOMOS_RUNTIME_ROOT", str(root))
    runner = SandboxRunner(tmp_path / "data")
    assert runner._runtime_profile("python")[1]["name"] == "python"

    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_ED25519_KEYS", base64.b64encode(b"x" * 32).decode())
    with pytest.raises(SandboxUnavailable, match="signature is not trusted"):
        runner._runtime_profile("python")


def test_full_rootfs_rejects_manifest_tampering_after_signing(tmp_path, monkeypatch):
    import base64
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from app.sandbox_runner import SandboxRunner, SandboxUnavailable

    root = tmp_path / "runtimes"
    image = root / "python"
    rootfs = image / "rootfs"
    for directory in ("proc", "dev", "tmp", "usr/bin"):
        (rootfs / directory).mkdir(parents=True, exist_ok=True)
    executable = rootfs / "usr/bin/python3"
    executable.write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
    executable.chmod(0o755)
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
    )
    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_ED25519_KEYS", base64.b64encode(public_key).decode())
    manifest = {
        "name": "python", "version": "3.12", "rootfs": "rootfs",
        "rootfs_sha256": SandboxRunner._rootfs_sha256(rootfs),
        "executables": {"python": "usr/bin/python3"}
    }
    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_BUILDERS", "https://github.com/Spruhantom/Tomos-ai-dasbord/.github/workflows/runtime-images.yml@refs/heads/main")
    _attach_test_provenance(image, manifest)
    payload = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    manifest["signature"] = base64.b64encode(private_key.sign(payload)).decode()
    manifest["version"] = "3.13"
    (image / "runtime.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setenv("TOMOS_RUNTIME_ROOT", str(root))
    runner = SandboxRunner(tmp_path / "data")
    with pytest.raises(SandboxUnavailable, match="signature is not trusted"):
        runner._runtime_profile("python")


def test_full_rootfs_rejects_modified_provenance_statement(tmp_path, monkeypatch):
    import base64
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from app.sandbox_runner import SandboxRunner, SandboxUnavailable

    root = tmp_path / "runtimes"
    image = root / "python"
    rootfs = image / "rootfs"
    for directory in ("proc", "dev", "tmp", "usr/bin"):
        (rootfs / directory).mkdir(parents=True, exist_ok=True)
    executable = rootfs / "usr/bin/python3"
    executable.write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
    executable.chmod(0o755)
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
    )
    builder_id = "https://github.com/Spruhantom/Tomos-ai-dasbord/.github/workflows/runtime-images.yml@refs/heads/main"
    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_ED25519_KEYS", base64.b64encode(public_key).decode())
    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_BUILDERS", builder_id)
    manifest = {"name": "python", "version": "3.12", "rootfs": "rootfs",
                "rootfs_sha256": SandboxRunner._rootfs_sha256(rootfs),
                "executables": {"python": "usr/bin/python3"}}
    _attach_test_provenance(image, manifest, builder_id)
    payload = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    manifest["signature"] = base64.b64encode(private_key.sign(payload)).decode()
    (image / "runtime.json").write_text(json.dumps(manifest), encoding="utf-8")
    (image / "provenance.json").write_text("tampered", encoding="utf-8")
    monkeypatch.setenv("TOMOS_RUNTIME_ROOT", str(root))
    with pytest.raises(SandboxUnavailable, match="provenance SHA-256"):
        SandboxRunner(tmp_path / "data")._runtime_profile("python")


def test_full_rootfs_rejects_untrusted_provenance_builder(tmp_path, monkeypatch):
    import base64
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from app.sandbox_runner import SandboxRunner, SandboxUnavailable

    root = tmp_path / "runtimes"
    image = root / "python"
    rootfs = image / "rootfs"
    for directory in ("proc", "dev", "tmp", "usr/bin"):
        (rootfs / directory).mkdir(parents=True, exist_ok=True)
    executable = rootfs / "usr/bin/python3"
    executable.write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
    executable.chmod(0o755)
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
    )
    builder_id = "https://github.com/untrusted/build.yml@refs/heads/main"
    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_ED25519_KEYS", base64.b64encode(public_key).decode())
    monkeypatch.setenv("TOMOS_RUNTIME_TRUSTED_BUILDERS", "https://github.com/Spruhantom/Tomos-ai-dasbord/.github/workflows/runtime-images.yml@refs/heads/main")
    manifest = {"name": "python", "version": "3.12", "rootfs": "rootfs",
                "rootfs_sha256": SandboxRunner._rootfs_sha256(rootfs),
                "executables": {"python": "usr/bin/python3"}}
    _attach_test_provenance(image, manifest, builder_id)
    payload = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    manifest["signature"] = base64.b64encode(private_key.sign(payload)).decode()
    (image / "runtime.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setenv("TOMOS_RUNTIME_ROOT", str(root))
    with pytest.raises(SandboxUnavailable, match="builder is not trusted"):
        SandboxRunner(tmp_path / "data")._runtime_profile("python")
