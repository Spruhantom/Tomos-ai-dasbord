"""Opt-in real bubblewrap/seccomp integration checks.

These tests skip on hosts that prohibit unprivileged user namespaces; mocked
unit tests remain separate and do not claim to prove kernel isolation.
"""
import pytest

from app.sandbox_runner import SandboxRunner, SandboxUnavailable


@pytest.fixture
def live_sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_SANDBOX_ENABLED", "1")
    monkeypatch.setenv("TOMOS_SECCOMP_ENABLED", "1")
    monkeypatch.setenv("TOMOS_SECCOMP_REQUIRED", "1")
    monkeypatch.delenv("TOMOS_CGROUP_ROOT", raising=False)
    monkeypatch.setenv("TOMOS_CGROUP_REQUIRED", "0")
    runner = SandboxRunner(tmp_path / "data")
    if not runner._probe_runtime():
        pytest.skip("bubblewrap user namespaces are unavailable on this runner")
    try:
        seccomp = runner._seccomp_filter()
        if seccomp is None:
            pytest.skip("libseccomp is unavailable")
        library, context = seccomp._tomos_library, seccomp._tomos_context
        seccomp.close()
        library.seccomp_release(context)
    except SandboxUnavailable as exc:
        pytest.skip(str(exc))
    return runner


def test_real_bubblewrap_seccomp_can_run_and_write_only_to_workspace(live_sandbox, tmp_path):
    workspace = tmp_path / "repo"
    workspace.mkdir()
    result = live_sandbox.run(
        ["/bin/sh", "-c", "printf sandbox-ok > /workspace/result.txt"],
        workspace,
        timeout=10,
    )
    assert result.returncode == 0
    assert (workspace / "result.txt").read_text(encoding="utf-8") == "sandbox-ok"


def test_real_bubblewrap_has_no_outbound_network(live_sandbox, tmp_path):
    workspace = tmp_path / "repo"
    workspace.mkdir()
    with pytest.raises(SandboxUnavailable):
        live_sandbox.run(
            ["/usr/bin/python3", "-c",
             "import socket; s=socket.socket(); s.settimeout(1); s.connect(('1.1.1.1', 80))"],
            workspace,
            timeout=5,
        )


def test_real_sandbox_reproduces_failure_then_passes_after_reviewed_fix(live_sandbox, tmp_path):
    """Exercise a deterministic red/green regression check in a disposable workspace."""
    workspace = tmp_path / "throwaway-recovery-workspace"
    workspace.mkdir()
    regression = workspace / "regression.txt"
    regression.write_text("known-bad", encoding="utf-8")
    check = [
        "/bin/sh", "-c",
        'test "$(cat /workspace/regression.txt)" = fixed || { echo "intentional regression reproduced"; exit 1; }',
    ]

    with pytest.raises(SandboxUnavailable, match="intentional regression reproduced"):
        live_sandbox.run(check, workspace, timeout=10)

    # Simulate the user-reviewed recovery patch; the host repository is never touched.
    regression.write_text("fixed", encoding="utf-8")
    result = live_sandbox.run(check, workspace, timeout=10)
    assert result.returncode == 0
    assert regression.read_text(encoding="utf-8") == "fixed"
