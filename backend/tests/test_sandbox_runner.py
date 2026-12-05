from pathlib import Path

import pytest

from app.sandbox_runner import SandboxRunner, SandboxUnavailable


def test_sandbox_is_disabled_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("TOMOS_SANDBOX_ENABLED", raising=False)
    runner = SandboxRunner(tmp_path)
    assert runner.status()["enabled"] is False
    assert runner.status()["ready"] is False


def test_sandbox_fails_closed_when_not_enabled(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_SANDBOX_ENABLED", "0")
    runner = SandboxRunner(tmp_path)
    with pytest.raises(SandboxUnavailable):
        runner.run(["pytest", "-q"], tmp_path, timeout=10)


def test_sandbox_is_linux_only_and_reports_boundaries(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_SANDBOX_ENABLED", "1")
    runner = SandboxRunner(tmp_path)
    status = runner.status()
    assert status["network"] == "disabled"
    assert status["workspace_access"] == "read-write only"
    assert status["home_and_credentials"] == "not mounted"
    assert status["resource_limits"]["cpu_seconds"] == 300


def test_sandbox_rejects_invalid_commands(tmp_path):
    runner = SandboxRunner(tmp_path)
    with pytest.raises(SandboxUnavailable):
        runner._command([], tmp_path)
    with pytest.raises(SandboxUnavailable):
        runner._command(["pytest\x00"], tmp_path)


def test_sandbox_command_disables_network_and_limits_mounts(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_SANDBOX_ENABLED", "1")
    runner = SandboxRunner(tmp_path)
    runner._bwrap = "/usr/bin/bwrap"
    workspace = tmp_path / "repo"
    workspace.mkdir()
    command = runner._command(["pytest", "-q"], workspace)
    assert "--unshare-all" in command
    assert "--bind" in command and str(workspace) in command
    assert "--clearenv" in command
    assert "/home" not in command
    assert command[-2:] == ["pytest", "-q"]
    assert command[-3] == "--"


def test_runtime_probe_rejects_unavailable_user_namespaces(tmp_path, monkeypatch):
    import subprocess

    monkeypatch.setenv("TOMOS_SANDBOX_ENABLED", "1")
    runner = SandboxRunner(tmp_path)
    runner._bwrap = "/usr/bin/bwrap"
    runner._probe_cache = None

    def failed_probe(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], 1, "", "user namespaces are disabled")

    monkeypatch.setattr("app.sandbox_runner.subprocess.run", failed_probe)
    status = runner.status()
    assert status["available"] is False
    assert status["ready"] is False
    assert status["runtime_probe"] == "failed"
    assert "user namespaces are disabled" in status["reason"]


def test_runtime_probe_is_cached(tmp_path, monkeypatch):
    import subprocess

    runner = SandboxRunner(tmp_path)
    runner._bwrap = "/usr/bin/bwrap"
    calls = []

    def successful_probe(*args, **kwargs):
        calls.append(args[0])
        return subprocess.CompletedProcess(args[0], 0, "", "")

    monkeypatch.setattr("app.sandbox_runner.subprocess.run", successful_probe)
    assert runner._probe_runtime() is True
    assert runner._probe_runtime() is True
    assert len(calls) == 1


def test_workspace_symlink_is_rejected_before_resolving(tmp_path):
    runner = SandboxRunner(tmp_path)
    target = tmp_path / "real-workspace"
    target.mkdir()
    link = tmp_path / "workspace-link"
    link.symlink_to(target, target_is_directory=True)
    with pytest.raises(SandboxUnavailable, match="symbolic links"):
        runner._command(["pytest", "-q"], link)


def test_nested_workspace_symlink_is_rejected(tmp_path):
    runner = SandboxRunner(tmp_path)
    target = tmp_path / "real-workspace"
    target.mkdir()
    parent = tmp_path / "linked-parent"
    parent.symlink_to(target, target_is_directory=True)
    with pytest.raises(SandboxUnavailable, match="symbolic links"):
        runner._command(["pytest", "-q"], parent / "child")


def test_audit_log_is_checked_before_untrusted_process_starts(tmp_path, monkeypatch):
    import subprocess

    monkeypatch.setenv("TOMOS_SANDBOX_ENABLED", "1")
    runner = SandboxRunner(tmp_path)
    runner._bwrap = "/usr/bin/bwrap"
    monkeypatch.setattr(runner, "_probe_runtime", lambda: True)
    workspace = tmp_path / "repo"
    workspace.mkdir()

    def audit_failure(record):
        raise SandboxUnavailable("Could not write the sandbox audit log.")

    def process_must_not_start(*args, **kwargs):
        raise AssertionError("sandbox process started before audit preflight")

    monkeypatch.setattr(runner, "_audit", audit_failure)
    monkeypatch.setattr("app.sandbox_runner.subprocess.Popen", process_must_not_start)
    with pytest.raises(SandboxUnavailable, match="audit log"):
        runner.run(["pytest", "-q"], workspace, timeout=10)


def test_cgroup_v2_sets_per_execution_limits(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_CGROUP_ROOT", str(tmp_path))
    monkeypatch.setenv("TOMOS_CGROUP_REQUIRED", "1")
    runner = SandboxRunner(tmp_path / "data")
    (tmp_path / "cgroup.controllers").write_text("cpu memory pids", encoding="ascii")
    original_mkdir = Path.mkdir

    def fake_cgroup_mkdir(path, *args, **kwargs):
        original_mkdir(path, *args, **kwargs)
        if path.parent == tmp_path and path.name.startswith("tomos-"):
            for name in ("cgroup.procs", "cgroup.kill", "memory.max", "pids.max", "cpu.max",
                         "memory.swap.max", "memory.oom.group"):
                (path / name).write_text("", encoding="ascii")

    monkeypatch.setattr(Path, "mkdir", fake_cgroup_mkdir)
    runner._cgroup_root = tmp_path
    created = runner._create_job_cgroup()
    assert created is not None
    assert (created / "memory.max").read_text() == str(2 * 1024**3)
    assert (created / "pids.max").read_text() == "64"
    assert (created / "cpu.max").read_text() == "200000 100000"
    assert (created / "memory.swap.max").read_text() == "0"
    assert (created / "memory.oom.group").read_text() == "1"


def test_required_cgroup_blocks_readiness_when_not_configured(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_CGROUP_REQUIRED", "1")
    monkeypatch.delenv("TOMOS_CGROUP_ROOT", raising=False)
    runner = SandboxRunner(tmp_path)
    runner._bwrap = "/usr/bin/bwrap"
    monkeypatch.setattr(runner, "_probe_runtime", lambda: True)
    status = runner.status()
    assert status["ready"] is False
    assert status["cgroup"]["required"] is True
    assert "not configured" in status["reason"]


def test_cgroup_rejects_missing_controllers(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_CGROUP_ROOT", str(tmp_path))
    runner = SandboxRunner(tmp_path / "data")
    (tmp_path / "cgroup.controllers").write_text("cpu memory", encoding="ascii")
    runner._cgroup_root = tmp_path
    info = runner._cgroup_info()
    assert info["available"] is False
    assert "pids" in info["reason"]


def test_cgroup_kill_failure_is_not_silently_ignored(tmp_path, monkeypatch):
    job = tmp_path / "job"
    job.mkdir()
    original_write = Path.write_text

    def failed_control_write(path, data, *args, **kwargs):
        if path.name == "cgroup.kill":
            raise OSError("simulated cgroup control failure")
        return original_write(path, data, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", failed_control_write)
    with pytest.raises(SandboxUnavailable, match="terminate remaining"):
        SandboxRunner._kill_cgroup(job)


def test_cgroup_cleanup_failure_is_reported(tmp_path):
    job = tmp_path / "job"
    job.mkdir()
    (job / "still-running").write_text("process", encoding="ascii")
    with pytest.raises(SandboxUnavailable, match="remove the per-run cgroup"):
        SandboxRunner._remove_cgroup(job)


def test_required_seccomp_blocks_readiness_when_library_is_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_SANDBOX_ENABLED", "1")
    monkeypatch.setenv("TOMOS_SECCOMP_ENABLED", "1")
    monkeypatch.setenv("TOMOS_SECCOMP_REQUIRED", "1")
    runner = SandboxRunner(tmp_path)
    runner._bwrap = "/usr/bin/bwrap"
    monkeypatch.setattr(runner, "_probe_runtime", lambda: True)
    monkeypatch.setattr("app.sandbox_runner.ctypes.CDLL", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("missing")))
    status = runner.status()
    assert status["ready"] is False
    assert status["seccomp"]["required"] is True
    assert "Seccomp is required" in status["reason"]


def test_hmac_audit_records_form_a_verified_chain(tmp_path, monkeypatch):
    import base64
    import json

    monkeypatch.setenv("TOMOS_AUDIT_HMAC_KEY", base64.b64encode(b"k" * 32).decode())
    runner = SandboxRunner(tmp_path)
    runner._audit({"event": "start", "job": "one"})
    runner._audit({"event": "finish", "job": "one"})
    records = [json.loads(line) for line in runner.audit_path.read_text().splitlines()]
    assert len(records) == 2
    assert records[0]["integrity"]["alg"] == "HMAC-SHA256"
    assert records[1]["integrity"]["prev"] == records[0]["integrity"]["mac"]


def test_hmac_audit_refuses_tampered_history(tmp_path, monkeypatch):
    import base64
    import json

    monkeypatch.setenv("TOMOS_AUDIT_HMAC_KEY", base64.b64encode(b"k" * 32).decode())
    runner = SandboxRunner(tmp_path)
    runner._audit({"event": "start", "job": "one"})
    record = json.loads(runner.audit_path.read_text())
    record["job"] = "attacker-modified"
    runner.audit_path.write_text(json.dumps(record) + "\n")
    with pytest.raises(SandboxUnavailable, match="integrity verification"):
        runner._audit({"event": "finish", "job": "one"})


def test_required_hmac_audit_fails_closed_without_key(tmp_path, monkeypatch):
    monkeypatch.delenv("TOMOS_AUDIT_HMAC_KEY", raising=False)
    monkeypatch.setenv("TOMOS_AUDIT_SIGNING_REQUIRED", "1")
    runner = SandboxRunner(tmp_path)
    with pytest.raises(SandboxUnavailable, match="HMAC key"):
        runner._audit({"event": "start"})


def test_hmac_audit_rejects_legacy_unsigned_records(tmp_path, monkeypatch):
    import base64
    import json

    runner = SandboxRunner(tmp_path)
    runner.audit_path.write_text(json.dumps({"event": "legacy"}) + "\\n")
    monkeypatch.setenv("TOMOS_AUDIT_HMAC_KEY", base64.b64encode(b"k" * 32).decode())
    with pytest.raises(SandboxUnavailable, match="integrity verification"):
        runner._audit({"event": "new"})


def test_rootfs_digest_allows_internal_relative_symlinks_and_rejects_escape(tmp_path):
    root = tmp_path / "rootfs"
    (root / "usr/bin").mkdir(parents=True)
    target = root / "usr/bin/python3.12"
    target.write_text("runtime", encoding="utf-8")
    (root / "usr/bin/python3").symlink_to("python3.12")
    digest = SandboxRunner._rootfs_sha256(root)
    assert len(digest) == 64
    outside = tmp_path / "outside"
    outside.write_text("outside", encoding="utf-8")
    import os
    (root / "usr/bin/escape").symlink_to(os.path.relpath(outside, root / "usr/bin"))
    with pytest.raises(ValueError, match="escapes"):
        SandboxRunner._rootfs_sha256(root)


def test_source_snapshot_is_independent_and_rejects_symlinks(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "app.py").write_text("print('original')", encoding="utf-8")
    snapshot = tmp_path / "snapshot"
    SandboxRunner._prepare_source_snapshot(source, snapshot)
    (source / "app.py").write_text("print('changed')", encoding="utf-8")
    assert (snapshot / "app.py").read_text(encoding="utf-8") == "print('original')"
    (source / "linked").symlink_to(snapshot / "app.py")
    with pytest.raises(SandboxUnavailable, match="symbolic links"):
        SandboxRunner._prepare_source_snapshot(source, tmp_path / "bad-snapshot")


def test_source_snapshot_rejects_output_nested_in_source(tmp_path, monkeypatch):
    runner = SandboxRunner(tmp_path)
    monkeypatch.setattr(runner, "status", lambda: {"ready": True, "reason": None})
    workspace = tmp_path / "repo"
    workspace.mkdir()
    output = workspace / "output"
    with pytest.raises(SandboxUnavailable, match="separate"):
        runner.run(["pytest"], workspace, read_only_source=True, output_dir=output)


def test_signed_audit_rotation_creates_linked_checkpoint(tmp_path, monkeypatch):
    import base64
    import json

    monkeypatch.setenv("TOMOS_AUDIT_HMAC_KEY", base64.b64encode(b"r" * 32).decode())
    monkeypatch.delenv("TOMOS_AUDIT_ANCHOR_URL", raising=False)
    monkeypatch.delenv("TOMOS_AUDIT_ANCHOR_REQUIRED", raising=False)
    runner = SandboxRunner(tmp_path)
    runner._audit({"event": "run", "status": "finished"})
    result = runner.rotate_audit_log()
    assert result["rotated"] is True
    assert result["anchored"] is False
    checkpoint = json.loads(runner.audit_path.read_text(encoding="utf-8"))
    assert checkpoint["event"] == "segment_checkpoint"
    assert checkpoint["previous_segment_sha256"] == result["segment_sha256"]
    assert list(tmp_path.glob("sandbox-audit.*.jsonl"))


def test_required_external_anchor_failure_does_not_rotate(tmp_path, monkeypatch):
    import base64

    monkeypatch.setenv("TOMOS_AUDIT_HMAC_KEY", base64.b64encode(b"r" * 32).decode())
    monkeypatch.setenv("TOMOS_AUDIT_ANCHOR_URL", "https://anchor.example.invalid/segments")
    monkeypatch.setenv("TOMOS_AUDIT_ANCHOR_REQUIRED", "1")
    runner = SandboxRunner(tmp_path)
    runner._audit({"event": "run"})
    before = runner.audit_path.read_bytes()

    def fail_anchor(*args, **kwargs):
        raise OSError("offline")

    monkeypatch.setattr("urllib.request.urlopen", fail_anchor)
    with pytest.raises(SandboxUnavailable, match="anchoring failed"):
        runner.rotate_audit_log()
    assert runner.audit_path.read_bytes() == before


def test_audit_log_rotates_automatically_at_configured_size(tmp_path, monkeypatch):
    import base64

    monkeypatch.setenv("TOMOS_AUDIT_HMAC_KEY", base64.b64encode(b"z" * 32).decode())
    monkeypatch.setenv("TOMOS_AUDIT_MAX_BYTES", "1024")
    runner = SandboxRunner(tmp_path)
    runner._audit({"event": "large", "payload": "x" * 1200})
    runner._audit({"event": "after-rotation"})
    assert list(tmp_path.glob("sandbox-audit.*.jsonl"))
    assert "segment_checkpoint" in runner.audit_path.read_text(encoding="utf-8")


def test_command_mounts_source_read_only_and_output_separately(tmp_path, monkeypatch):
    runner = SandboxRunner(tmp_path)
    runner._bwrap = "/usr/bin/bwrap"
    workspace = tmp_path / "snapshot"
    workspace.mkdir()
    output = tmp_path / "output"
    command = runner._command(["pytest", "-q"], workspace, read_only_source=True, output_dir=output)
    source_path_index = command.index(str(workspace))
    assert command[source_path_index - 1:source_path_index + 2] == ["--ro-bind", str(workspace), "/workspace"]
    output_path_index = command.index(str(output))
    assert command[output_path_index - 1:output_path_index + 2] == ["--bind", str(output), "/output"]
