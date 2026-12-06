import platform
import pytest
from app.windows_sandbox import WindowsSandboxRunner, WindowsSandboxUnavailable

def test_windows_sandbox_reports_platform_boundary():
    status = WindowsSandboxRunner().status()
    if platform.system() != "Windows":
        assert status["ready"] is False
        assert "only on Windows" in status["reason"]

def test_windows_sandbox_rejects_execution_when_disabled(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_WINDOWS_SANDBOX_ENABLED", "0")
    with pytest.raises(WindowsSandboxUnavailable, match="disabled"):
        WindowsSandboxRunner().run(["cmd.exe", "/c", "echo no"], tmp_path, tmp_path, timeout=5)

def test_windows_sandbox_rejects_invalid_arguments(tmp_path, monkeypatch):
    runner = WindowsSandboxRunner()
    monkeypatch.setattr(runner, "status", lambda: {"ready": True})
    with pytest.raises(WindowsSandboxUnavailable, match="Invalid"):
        runner.run(["cmd.exe\x00"], tmp_path, tmp_path, timeout=5)
