from fastapi.testclient import TestClient

from app import main


def payload(starting_text: str):
    return {
        "name": "Approval route",
        "input": starting_text,
        "nodes": [
            {"id": "context", "type": "prompt", "title": "Add status", "prompt": "Approval: yes", "agent_id": None},
            {"id": "decision", "type": "branch", "title": "Approved?", "prompt": "", "agent_id": None,
             "condition": "yes", "true_next": "approved", "false_next": "rejected"},
            {"id": "approved", "type": "prompt", "title": "Approved path", "prompt": "Approved route selected", "agent_id": None},
            {"id": "approved-end", "type": "end", "title": "End approved path", "prompt": "", "agent_id": None},
            {"id": "rejected", "type": "prompt", "title": "Rejected path", "prompt": "Rejected route selected", "agent_id": None},
            {"id": "rejected-end", "type": "end", "title": "End rejected path", "prompt": "", "agent_id": None},
        ],
    }


def test_branch_routes_to_true_path_and_stops_at_end_node():
    client = TestClient(main.app)
    response = client.post("/api/workflows/run", json=payload(""))

    assert response.status_code == 200
    result = response.json()
    assert "Approved route selected" in result["result"]
    assert "Rejected route selected" not in result["result"]
    decision = next(node for node in result["nodes"] if node["node_id"] == "decision")
    assert decision["matched"] is True
    assert decision["selected_next"] == "approved"
    assert result["nodes"][-1]["node_id"] == "approved-end"
    assert all(isinstance(node["duration_ms"], (int, float)) and node["duration_ms"] >= 0 for node in result["nodes"])


def test_branch_routes_to_false_path():
    request = payload("")
    request["nodes"][0]["prompt"] = "Approval: no"
    response = TestClient(main.app).post("/api/workflows/run", json=request)

    assert response.status_code == 200
    result = response.json()
    assert "Rejected route selected" in result["result"]
    assert "Approved route selected" not in result["result"]
    decision = next(node for node in result["nodes"] if node["node_id"] == "decision")
    assert decision["matched"] is False
    assert decision["selected_next"] == "rejected"


def test_branch_rejects_missing_condition_and_unknown_targets():
    client = TestClient(main.app)
    missing_condition = payload("")
    missing_condition["nodes"][1]["condition"] = ""
    assert client.post("/api/workflows/run", json=missing_condition).status_code == 422

    unknown_target = payload("")
    unknown_target["nodes"][1]["true_next"] = "not-a-node"
    assert client.post("/api/workflows/run", json=unknown_target).status_code == 422


def test_branch_cycle_is_rejected():
    request = payload("")
    request["nodes"][1]["true_next"] = "decision"
    response = TestClient(main.app).post("/api/workflows/run", json=request)

    assert response.status_code == 422
    assert "cycle" in response.json()["detail"].lower()


def test_saved_workflow_streams_live_node_events_and_persists_run(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_workflow_store", main.WorkflowStore(str(tmp_path / "workflows.sqlite3")))
    client = TestClient(main.app)
    response = client.post(
        "/api/workspace/workflows/stream-test/run/stream",
        json=payload(""),
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [
        __import__("json").loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    assert events[0]["event"] == "node_started"
    assert any(event["event"] == "node_completed" for event in events)
    completed = events[-1]
    assert completed["event"] == "completed"
    assert completed["run"]["workflow_id"] == "stream-test"
    assert all("duration_ms" in node for node in completed["nodes"])


def test_saved_workflow_stream_reports_execution_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_workflow_store", main.WorkflowStore(str(tmp_path / "error-workflows.sqlite3")))
    request = payload("")
    request["nodes"][0]["prompt"] = ""
    response = TestClient(main.app).post(
        "/api/workspace/workflows/stream-error/run/stream",
        json=request,
    )
    assert response.status_code == 200
    events = [
        __import__("json").loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    assert any(event["event"] == "node_failed" for event in events)
    failed = next(event for event in events if event["event"] == "node_failed")
    assert failed["node_id"] == "context"
    assert "empty" in failed["message"].lower()
    assert events[-1]["event"] == "error"
    assert "empty" in events[-1]["message"].lower()
