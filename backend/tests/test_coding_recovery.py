import pytest

from app.coding_recovery import CodingRecoveryStore
from app.coding_workspace import CodingError, CodingWorkspace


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


def _approve_and_run(store, recovery_id, request_id, job_id):
    store.mark_applied(recovery_id, f"backup-{job_id}", True)
    store.attach_test_request(recovery_id, request_id)
    return store.start_attempt(request_id, job_id)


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


def test_rejected_test_does_not_consume_attempt_and_pending_patch_cannot_be_replaced(tmp_path):
    store = CodingRecoveryStore(tmp_path / "agent.sqlite3")
    run, request, job = _source()
    recovery = store.create(run, request, job)
    recovery_id = recovery["id"]
    store.save_plan(recovery_id, _plan("plan-1"))
    with pytest.raises(ValueError, match="Approve all files"):
        store.mark_applied(recovery_id, "backup-incomplete", False)
    assert store.get(recovery_id)["status"] == "proposed"

    store.mark_applied(recovery_id, "backup-1", True)
    with pytest.raises(ValueError, match="not eligible"):
        store.save_plan(recovery_id, _plan("replacement-plan"))
    store.attach_test_request(recovery_id, "request-rejected")
    store.reject_test("request-rejected")
    restored = store.get(recovery_id)
    assert restored["status"] == "awaiting_test_approval"
    assert restored["attempt_count"] == 0
    assert restored["test_request_id"] is None

    store.attach_test_request(recovery_id, "request-approved")
    started = store.start_attempt("request-approved", "job-approved")
    assert started["attempt_count"] == 1
    assert started["status"] == "running"
    assert store.start_attempt("request-approved", "job-duplicate") is None
    assert store.get(recovery_id)["attempt_count"] == 1


def test_cancelled_verification_is_recorded_without_becoming_a_failure_retry(tmp_path):
    store = CodingRecoveryStore(tmp_path / "agent.sqlite3")
    run, request, job = _source()
    recovery = store.create(run, request, job)
    store.save_plan(recovery["id"], _plan("plan-1"))
    _approve_and_run(store, recovery["id"], "request-1", "job-1")
    cancelled = store.finish_attempt("request-1", {"status": "cancelled"}, {"summary": "User cancelled"})
    assert cancelled["status"] == "cancelled"
    assert cancelled["attempt_count"] == 1


def test_workspace_patch_rollback_restores_original_file_and_requires_approval(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TOMOS_CODING_ROOT", str(tmp_path / "workspaces"))
    workspace = CodingWorkspace()
    workspace_id = "recovery-test"
    root = workspace.root / workspace_id
    root.mkdir()
    workspace.items[workspace_id] = {"id": workspace_id}
    workspace._save()
    target = root / "regression.txt"
    target.write_text("known-bad", encoding="utf-8")
    workspace.plans["recovery-plan"] = {
        "workspace_id": workspace_id,
        "edits": [{"path": "regression.txt", "content": "fixed", "is_new": False}],
    }

    with pytest.raises(CodingError, match="Explicit approval"):
        workspace.apply_plan("recovery-plan", False)
    applied = workspace.apply_plan("recovery-plan", True)
    assert target.read_text(encoding="utf-8") == "fixed"
    with pytest.raises(CodingError, match="Explicit approval"):
        workspace.rollback(workspace_id, applied["backup_id"], False)
    restored = workspace.rollback(workspace_id, applied["backup_id"], True)
    assert restored == {"rolled_back": True, "paths": ["regression.txt"]}
    assert target.read_text(encoding="utf-8") == "known-bad"
