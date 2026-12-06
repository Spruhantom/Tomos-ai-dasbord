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


def test_windows_runner_maps_linux_workspace_output_paths(tmp_path):
    source = tmp_path / "source"
    output = tmp_path / "output"
    mapped = WindowsSandboxRunner._map_workspace_paths(
        ["npm", "run", "build", "--", "--outDir", "/workspace/out/dist",
         "--config", "/workspace/src/vite.config.js"],
        source, output,
    )
    assert mapped[-4:] == ["--outDir", str(output) + "/dist", "--config", str(source) + "/vite.config.js"]


def test_windows_runner_rejects_nested_source_and_output(tmp_path, monkeypatch):
    runner = WindowsSandboxRunner()
    monkeypatch.setattr(runner, "status", lambda: {"ready": True})
    source = tmp_path / "source"
    output = source / "output"
    source.mkdir()
    output.mkdir()
    with pytest.raises(WindowsSandboxUnavailable, match="non-nested"):
        runner.run(["python", "-V"], source, output, timeout=5)
