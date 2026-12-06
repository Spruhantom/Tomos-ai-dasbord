from app.coding_sessions import CodingSessionStore


def test_coding_session_events_and_checkpoint_survive_restart(tmp_path):
    store = CodingSessionStore(tmp_path)
    session = store.create("workspace-1", "Fix Linux installer")
    store.add_event(session["id"], "user", "Investigate the installer failure")
    store.add_event(session["id"], "assistant", "I will inspect the prerequisites")
    store.checkpoint(session["id"], {
        "task": "Fix Linux installer",
        "selected_paths": ["scripts/install.sh"],
        "plan": {"steps": ["Inspect", "Test"]},
    })

    restarted = CodingSessionStore(tmp_path)
    restored = restarted.get(session["id"])
    assert restored["workspace_id"] == "workspace-1"
    assert restored["checkpoint"]["selected_paths"] == ["scripts/install.sh"]
    assert [event["role"] for event in restored["events"]] == ["user", "assistant"]


def test_session_rejects_oversized_checkpoint_and_invalid_event(tmp_path):
    store = CodingSessionStore(tmp_path)
    session = store.create("workspace-1", "Session")
    import pytest
    with pytest.raises(ValueError, match="100 KB"):
        store.checkpoint(session["id"], {"large": "x" * 101000})
    with pytest.raises(ValueError, match="role"):
        store.add_event(session["id"], "root", "not allowed")
