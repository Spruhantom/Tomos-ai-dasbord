import pytest

from app.coding_agent import CodingAgentRunStore


def test_agent_run_advances_one_approved_step_at_a_time_and_survives_restart(tmp_path):
    store = CodingAgentRunStore(tmp_path)
    run = store.create(
        "workspace-1", "Improve installer reliability", "ollama", "qwen-coder",
        ["scripts/install.sh"], "Harden installation and validate upgrades",
        ["Inspect installer paths", "Implement safe upgrade", "Add regression tests"],
    )
    assert run["status"] == "ready"
    assert run["current_step"] == 0
    assert run["next_step"] == "Inspect installer paths"

    store.set_plan(run["id"], "plan-step-1")
    with pytest.raises(ValueError, match="approval"):
        store.complete_step(run["id"], "plan-step-1", False)
    with pytest.raises(ValueError, match="fully applied"):
        store.complete_step(run["id"], "plan-step-1", True)
    with pytest.raises(ValueError, match="fully applied"):
        store.complete_step(run["id"], "another-plan", True)
    store.mark_applied("plan-step-1")

    restarted = CodingAgentRunStore(tmp_path)
    restored = restarted.get(run["id"])
    assert restored["status"] == "awaiting_approval"
    assert restored["current_plan_id"] == "plan-step-1"

    next_step = restarted.complete_step(run["id"], "plan-step-1", True)
    assert next_step["current_step"] == 1
    assert next_step["status"] == "ready"
    assert next_step["next_step"] == "Implement safe upgrade"

    restarted.set_plan(run["id"], "plan-step-2")
    restarted.mark_applied("plan-step-2")
    restarted.complete_step(run["id"], "plan-step-2", True)
    restarted.set_plan(run["id"], "plan-step-3")
    restarted.mark_applied("plan-step-3")
    finished = restarted.complete_step(run["id"], "plan-step-3", True)
    assert finished["status"] == "completed"
    assert finished["completed_steps"] == 3
    assert finished["next_step"] is None


def test_agent_run_rejects_empty_steps_and_unselected_paths(tmp_path):
    store = CodingAgentRunStore(tmp_path)
    with pytest.raises(ValueError, match="one to eight steps"):
        store.create("w", "task", "ollama", "model", ["a.py"], "summary", [])
    with pytest.raises(ValueError, match="source files"):
        store.create("w", "task", "ollama", "model", [], "summary", ["Inspect"])
