from app.workflow_store import WorkflowStore


def sample_workflow(workflow_id="workflow-one"):
    return {
        "id": workflow_id,
        "name": "Release checklist",
        "input": "Prepare release",
        "nodes": [
            {"id": "prompt-1", "type": "prompt", "title": "Plan", "prompt": "List release checks", "agent_id": None},
            {"id": "output-1", "type": "output", "title": "Result", "prompt": "", "agent_id": None},
        ],
    }


def test_workflow_definitions_persist_and_update(tmp_path):
    database = str(tmp_path / "workflows.sqlite3")
    first = WorkflowStore(database)
    saved = first.save(sample_workflow())
    second = WorkflowStore(database)

    assert second.get("workflow-one") == saved
    updated = second.save({**sample_workflow(), "name": "Updated checklist"})
    assert updated["name"] == "Updated checklist"
    assert updated["created_at"] == saved["created_at"]
    assert updated["updated_at"] >= saved["updated_at"]


def test_workflow_delete_also_removes_run_history(tmp_path):
    store = WorkflowStore(str(tmp_path / "workflows.sqlite3"))
    store.save(sample_workflow())
    store.add_run("workflow-one", "Release checklist", "completed", "Done", [])

    assert store.delete("workflow-one") is True
    assert store.delete("workflow-one") is False
    assert store.list_all() == []
    assert store.list_runs() == []


def test_run_history_is_persistent_and_newest_first(tmp_path):
    database = str(tmp_path / "workflows.sqlite3")
    first = WorkflowStore(database)
    first.save(sample_workflow())
    first.add_run("workflow-one", "Release checklist", "completed", "First", [])
    first.add_run("workflow-one", "Release checklist", "completed", "Second", [])

    runs = WorkflowStore(database).list_runs(workflow_id="workflow-one")
    assert [run["result"] for run in runs] == ["Second", "First"]
    assert all(run["workflow_id"] == "workflow-one" for run in runs)


def test_workflow_api_persists_definitions_and_executions(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app import main

    monkeypatch.setattr(main, "_workflow_store", WorkflowStore(str(tmp_path / "api-workflows.sqlite3")))
    client = TestClient(main.app)
    payload = {
        "name": "API workflow",
        "input": "Hello",
        "nodes": [
            {"id": "prompt-1", "type": "prompt", "title": "Add context", "prompt": "Keep it concise", "agent_id": None},
            {"id": "output-1", "type": "output", "title": "Finish", "prompt": "", "agent_id": None},
        ],
    }

    saved = client.post("/api/workspace/workflows", json=payload)
    assert saved.status_code == 200
    workflow_id = saved.json()["workflow"]["id"]
    assert client.get("/api/workspace/workflows").json()["workflows"][0]["id"] == workflow_id

    executed = client.post(f"/api/workspace/workflows/{workflow_id}/run", json=payload)
    assert executed.status_code == 200
    assert executed.json()["status"] == "completed"
    history = client.get("/api/workspace/workflows/runs", params={"workflow_id": workflow_id})
    assert history.status_code == 200
    assert history.json()["runs"][0]["result"] == "Hello\n\nKeep it concise"

    assert client.delete(f"/api/workspace/workflows/{workflow_id}").status_code == 200
    assert client.get("/api/workspace/workflows").json()["workflows"] == []
    assert client.get("/api/workspace/workflows/runs").json()["runs"] == []
