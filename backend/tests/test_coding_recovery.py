import pytest

from app.coding_recovery import CodingRecoveryStore


def _source():
    run = {"id": "run-1", "workspace_id": "workspace-1"}
    request = {"id": "request-0", "status": "inspected"}
    job = {"id": "job-0", "status": "failed", "check_name": "pytest"}
    return run, request, job


def _plan(plan_id):
    return {
        "id": plan_id, "workspace_id": "workspace-1", "task": "Fix failed test",
        "provider": "ollama", "model": "test-model", "summary": "Fix assertion",
        "steps": ["Correct the regression"], "edits": [{"path": "app.py", "content": "fixed", "is_new": False}],
    }


def test_recovery_requires_inspected_failure_and_persists_bounded_attempts(tmp_path):
    store = CodingRecoveryStore(tmp_path / "agent.sqlite3")
    run, request, job = _source()
    with pytest.raises(ValueError, match="Inspect"):
        store.create(run, {"id": "request-0", "status": "approved"}, job)
    recovery = store.create(run, request, job)
    recovery_id = recovery["id"]

    for attempt in range(1, 4):
        plan = _plan(f"plan-{attempt}")
        store.save_plan(recovery_id, plan)
        assert store.plan_for_apply(recovery_id)["id"] == plan["id"]
        recovery = store.mark_applied(recovery_id, f"backup-{attempt}", True)
        assert recovery["status"] == "awaiting_test_approval"
        request_id = f"request-{attempt}"
        store.attach_test_request(recovery_id, request_id)
        store.start_attempt(request_id, f"job-{attempt}")
        recovery = store.finish_attempt(request_id, {
            "id": f"job-{attempt}", "status": "failed",
        }, {"summary": "Still failing"})
        assert recovery["attempt_count"] == attempt
        if attempt < 3:
            assert recovery["status"] == "failed_review"
        else:
            assert recovery["status"] == "stopped"

    restored = CodingRecoveryStore(tmp_path / "agent.sqlite3").get(recovery_id)
    assert restored["status"] == "stopped"
    assert restored["attempt_count"] == 3
    with pytest.raises(ValueError, match="eligible"):
        store.save_plan(recovery_id, _plan("plan-over-limit"))


def test_recovery_completes_only_after_successful_inspected_check(tmp_path):
    store = CodingRecoveryStore(tmp_path / "agent.sqlite3")
    run, request, job = _source()
    recovery = store.create(run, request, job)
    store.save_plan(recovery["id"], _plan("plan-1"))
    store.mark_applied(recovery["id"], "backup-1", True)
    store.attach_test_request(recovery["id"], "request-1")
    store.start_attempt("request-1", "job-1")
    done = store.finish_attempt("request-1", {"status": "succeeded"}, {"summary": "All checks passed"})
    assert done["status"] == "completed"
    assert done["last_inspection"]["summary"] == "All checks passed"
