import platform
from pathlib import Path

import pytest

from app.windows_sandbox import WindowsSandboxRunner, WindowsSandboxUnavailable


def test_windows_runner_reports_platform_boundary(tmp_path, monkeypatch):
    runner = WindowsSandboxRunner(tmp_path)
    if platform.system() != "Windows":
        status = runner.status()
        assert status["ready"] is False
        assert "Windows only" in status["reason"]
    else:
        monkeypatch.setenv("TOMOS_WINDOWS_SANDBOX_ENABLED", "0")
        status = runner.status()
        assert status["platform"] == "windows"
        assert status["ready"] is False


def test_windows_runner_is_opt_in(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_WINDOWS_SANDBOX_ENABLED", "0")
    runner = WindowsSandboxRunner(tmp_path)
    assert runner.status()["ready"] is False


def test_windows_runner_requires_separate_read_only_source_and_output(tmp_path, monkeypatch):
    runner = WindowsSandboxRunner(tmp_path)
    monkeypatch.setattr(runner, "status", lambda: {"ready": True, "reason": None})
    source = tmp_path / "source"
    source.mkdir()
    with pytest.raises(WindowsSandboxUnavailable, match="requires a read-only source"):
        runner.run(["python", "-V"], source, read_only_source=False, output_dir=tmp_path / "out")


def test_windows_runner_rejects_invalid_timeout_before_process_creation(tmp_path, monkeypatch):
    runner = WindowsSandboxRunner(tmp_path)
    monkeypatch.setattr(runner, "status", lambda: {"ready": True, "reason": None})
    source = tmp_path / "source"
    source.mkdir()
    with pytest.raises(WindowsSandboxUnavailable, match="Invalid Windows sandbox command"):
        runner.run(["python", "-V"], source, timeout=301, read_only_source=True, output_dir=tmp_path / "out")


def test_windows_acl_helper_uses_argument_list_and_fails_closed(tmp_path, monkeypatch):
    import subprocess

    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 1, "", "ACL error")

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(WindowsSandboxUnavailable, match="restrictive ACLs"):
        WindowsSandboxRunner._protect_tree(tmp_path, writable=False)
    command, kwargs = calls[0]
    assert command[0] == "icacls.exe"
    assert kwargs["shell"] is False
    assert "*S-1-5-32-545:(OI)(CI)(RX)" in command
