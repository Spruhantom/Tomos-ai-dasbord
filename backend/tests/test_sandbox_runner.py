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


def test_source_snapshot_is_read_only_and_output_is_separate(tmp_path):
    import stat
    from app.source_snapshot import create_source_snapshot, remove_source_snapshot

    source = tmp_path / "repo"
    (source / ".git").mkdir(parents=True)
    (source / "src").mkdir()
    (source / "src" / "main.py").write_text("print('safe')", encoding="utf-8")
    (source / ".git" / "config").write_text("private", encoding="utf-8")
    snapshot, output = create_source_snapshot(source, tmp_path / "artifacts" / "source",
                                               tmp_path / "artifacts" / "output")
    assert (snapshot / "src" / "main.py").read_text() == "print('safe')"
    assert not (snapshot / ".git").exists()
    assert stat.S_IMODE((snapshot / "src" / "main.py").stat().st_mode) & 0o222 == 0
    assert output.is_dir() and stat.S_IMODE(output.stat().st_mode) == 0o700
    remove_source_snapshot(snapshot)
    assert not snapshot.exists()
    assert output.exists()


def test_source_snapshot_rejects_symbolic_links(tmp_path):
    from app.source_snapshot import create_source_snapshot

    source = tmp_path / "repo"
    source.mkdir()
    target = tmp_path / "outside"
    target.write_text("outside", encoding="utf-8")
    (source / "link").symlink_to(target)
    with pytest.raises(ValueError, match="symbolic links"):
        create_source_snapshot(source, tmp_path / "snapshot", tmp_path / "output")


def test_sandbox_command_mounts_source_read_only_and_output_separately(tmp_path, monkeypatch):
    runner = SandboxRunner(tmp_path)
    runner._bwrap = "/usr/bin/bwrap"
    source = tmp_path / "snapshot"
    output = tmp_path / "output"
    source.mkdir()
    output.mkdir()
    command = runner._command(["pytest", "-q"], source, source_read_only=True, output_dir=output)
    assert ["--ro-bind", str(source), "/workspace/src"] == command[
        command.index("--ro-bind", command.index("--dir")):
        command.index("--ro-bind", command.index("--dir")) + 3
    ]
    assert ["--bind", str(output), "/workspace/out"] == command[
        command.index("--bind"):command.index("--bind") + 3
    ]
    assert command[command.index("--chdir") + 1] == "/workspace/src"


def test_hmac_audit_rotation_preserves_chain_across_segments(tmp_path, monkeypatch):
    import base64, json

    monkeypatch.setenv("TOMOS_AUDIT_HMAC_KEY", base64.b64encode(b"r" * 32).decode())
    monkeypatch.setenv("TOMOS_AUDIT_ROTATE_BYTES", "1024")
    runner = SandboxRunner(tmp_path)
    runner._audit({"event": "large", "payload": "x" * 1400})
    segments = sorted((tmp_path / "audit-segments").glob("segment-*.jsonl"))
    assert len(segments) == 1
    first = json.loads(segments[0].read_text().splitlines()[0])
    runner._audit({"event": "after-rotation"})
    second = json.loads(runner.audit_path.read_text().splitlines()[0])
    assert second["integrity"]["prev"] == first["integrity"]["mac"]


def test_required_external_audit_anchor_fails_closed_on_rotation(tmp_path, monkeypatch):
    import base64

    monkeypatch.setenv("TOMOS_AUDIT_HMAC_KEY", base64.b64encode(b"a" * 32).decode())
    monkeypatch.setenv("TOMOS_AUDIT_ROTATE_BYTES", "1024")
    monkeypatch.setenv("TOMOS_AUDIT_ANCHOR_REQUIRED", "1")
    monkeypatch.delenv("TOMOS_AUDIT_ANCHOR_URL", raising=False)
    runner = SandboxRunner(tmp_path)
    with pytest.raises(SandboxUnavailable, match="anchoring is required"):
        runner._audit({"event": "large", "payload": "x" * 1400})
    assert not list((tmp_path / "audit-segments").glob("segment-*.jsonl"))
    assert runner.audit_path.stat().st_size > 0


def test_manual_audit_rotation_preserves_chain_and_starts_fresh_segment(tmp_path, monkeypatch):
    import base64
    import json

    monkeypatch.setenv("TOMOS_AUDIT_HMAC_KEY", base64.b64encode(b"m" * 32).decode())
    runner = SandboxRunner(tmp_path)
    runner._audit({"event": "before-rotation"})
    rotated = runner.rotate_audit_log()
    assert rotated["rotated"] is True
    segments = sorted((tmp_path / "audit-segments").glob("segment-*.jsonl"))
    assert len(segments) == 1
    first = json.loads(segments[0].read_text().splitlines()[-1])
    assert runner.audit_path.read_text() == ""
    runner._audit({"event": "after-rotation"})
    next_record = json.loads(runner.audit_path.read_text().splitlines()[0])
    assert next_record["integrity"]["prev"] == first["integrity"]["mac"]


def test_old_audit_segments_are_not_reposted_on_every_append(tmp_path, monkeypatch):
    import base64

    monkeypatch.setenv("TOMOS_AUDIT_HMAC_KEY", base64.b64encode(b"z" * 32).decode())
    runner = SandboxRunner(tmp_path)
    calls = []
    monkeypatch.setattr(runner, "_anchor_audit_segment", lambda segment, key: calls.append(segment.name))
    runner._audit({"event": "one"})
    runner.rotate_audit_log()
    assert len(calls) == 1
    runner._audit({"event": "two"})
    runner._audit({"event": "three"})
    assert len(calls) == 1


def test_source_snapshot_enforces_actual_copy_size_limit(tmp_path, monkeypatch):
    from app.source_snapshot import create_source_snapshot

    source = tmp_path / "repo"
    source.mkdir()
    (source / "large.bin").write_bytes(b"12345")
    monkeypatch.setenv("TOMOS_SOURCE_SNAPSHOT_MAX_BYTES", "4")
    with pytest.raises(ValueError, match="size limit"):
        create_source_snapshot(source, tmp_path / "artifacts" / "source",
                               tmp_path / "artifacts" / "output")
    assert not (tmp_path / "artifacts" / "source").exists()
    assert not (tmp_path / "artifacts" / "output").exists()


def test_source_snapshot_rejects_hard_links(tmp_path):
    import os
    from app.source_snapshot import create_source_snapshot

    source = tmp_path / "repo"
    source.mkdir()
    original = source / "file.txt"
    original.write_text("shared", encoding="utf-8")
    alias = source / "alias.txt"
    try:
        os.link(original, alias)
    except (OSError, NotImplementedError):
        pytest.skip("Hard links are unavailable on this test filesystem.")
    with pytest.raises(ValueError, match="hard links"):
        create_source_snapshot(source, tmp_path / "artifacts" / "source",
                               tmp_path / "artifacts" / "output")


def test_source_snapshot_requires_non_nested_destinations(tmp_path):
    from app.source_snapshot import create_source_snapshot

    source = tmp_path / "repo"
    source.mkdir()
    with pytest.raises(ValueError, match="non-nested"):
        create_source_snapshot(source, source / "snapshot", tmp_path / "output")


def test_sandbox_status_includes_actionable_linux_diagnostics(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_SANDBOX_ENABLED", "1")
    monkeypatch.setenv("TOMOS_SECCOMP_ENABLED", "1")
    monkeypatch.setenv("TOMOS_SECCOMP_REQUIRED", "0")
    runner = SandboxRunner(tmp_path)
    runner._bwrap = "/usr/bin/bwrap"
    monkeypatch.setattr(runner, "_probe_runtime", lambda: True)
    status = runner.status()
    checks = {item["id"]: item for item in status["diagnostics"]}
    assert {"bubblewrap", "namespaces", "sandbox_enabled", "cgroup_v2", "seccomp", "runtime_catalog"} <= checks.keys()
    assert checks["namespaces"]["status"] == "ok"
    assert all("detail" in item and "action" in item for item in checks.values())
