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
