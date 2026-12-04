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
