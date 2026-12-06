import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.coding_agent import CodingAgentRunStore
from app.coding_agent_tools import CodingAgentToolStore
from app.coding_jobs import CodingJobManager


def _wait_for_job(manager, job_id):
    for _ in range(200):
        job = manager.get(job_id)
        if job["status"] in {"succeeded", "failed", "cancelled", "interrupted"}:
            return job
        time.sleep(0.01)
    raise AssertionError("Sandbox job did not finish in time")


def test_agent_tool_request_requires_allowlisted_check_and_persists_approval(tmp_path):
    runs = CodingAgentRunStore(tmp_path)
    run = runs.create("w1", "Run the project tests safely", "ollama", "test-model",
                      ["tests/test_app.py"], "Run tests", ["Run focused tests"])
    tools = CodingAgentToolStore(runs.database)

    with pytest.raises(ValueError, match="supported sandbox check"):
        tools.create(run, "rm -rf /", "Clean up")
    with pytest.raises(ValueError, match="reason"):
        tools.create(run, "pytest", " ")

    request = tools.create(run, "pytest", "Verify the current implementation")
    assert request["status"] == "pending"
    with pytest.raises(ValueError, match="already has"):
        tools.create(run, "npm test", "Try another test")

    claimed = tools.claim(request["id"])
    assert claimed["status"] == "starting"
    with pytest.raises(ValueError, match="no longer awaiting"):
        tools.claim(request["id"])

    tools.attach_job(request["id"], "job-123")
    tools.record_inspection(request["id"], "job-123", {
        "summary": "One assertion failed",
        "findings": ["Expected 200 but received 500"],
        "suggested_changes": ["Check the route error handling"],
        "next_action": "Generate a focused fix plan",
    })
    restarted = CodingAgentToolStore(runs.database)
    restored = restarted.get(request["id"])
    assert restored["status"] == "inspected"
    assert restored["job_id"] == "job-123"
    assert restarted.latest_inspection(run["id"])["summary"] == "One assertion failed"


def test_nonzero_sandbox_exit_is_recorded_as_failed(tmp_path):
    class FailingSandbox:
        _runtime_root = None

        def run(self, command, root, timeout, runtime=None, cancel_event=None,
                progress_callback=None, source_read_only=False, output_dir=None):
            return subprocess.CompletedProcess(command, 2, "2 tests failed", "assertion error")

    root = tmp_path / "repo"
    root.mkdir()
    meta = tmp_path / "coding-workspaces.json"
    meta.touch()
    workspace = SimpleNamespace(
        meta=meta, sandbox=FailingSandbox(),
        _get=lambda workspace_id: ({"id": workspace_id}, root),
    )
    manager = CodingJobManager(workspace)
    job = _wait_for_job(manager, manager.start("workspace-1", "pytest", True)["id"])
    assert job["status"] == "failed"
    assert job["failure_code"] == "test_failed"
    assert job["retryable"] == 1
    assert job["stdout"] == "2 tests failed"
    assert job["stderr"] == "assertion error"
    assert "status 2" in job["error"]
