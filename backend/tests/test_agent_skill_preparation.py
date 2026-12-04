import json

from fastapi.testclient import TestClient

from app import main
from app.skill_registry import SkillRegistry


class FakeProvider:
    def __init__(self, responses):
        self.responses = list(responses)

    async def chat_completion(self, **kwargs):
        return {"choices": [{"message": {"content": self.responses.pop(0)}}]}


def test_agent_prepare_returns_ready_when_no_skill_is_needed(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_skill_registry", SkillRegistry(str(tmp_path / "skills.sqlite3")))
    main._agents.clear()
    agent = {
        "id": "agent-ready",
        "name": "General assistant",
        "role": "General support",
        "instructions": "Help with ordinary questions.",
        "provider": "lm-studio",
        "model": "test-model",
        "skill_ids": [],
    }
    main._agents[agent["id"]] = agent
    provider = FakeProvider([
        json.dumps({"status": "ready", "skill_id": None, "reason": "The task fits the agent's existing role."})
    ])
    monkeypatch.setattr(main, "get_provider", lambda _name: provider)

    response = TestClient(main.app).post(
        "/api/agents/agent-ready/prepare",
        json={"task": "Explain how to organise a simple weekly shopping list."},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ready"


def test_agent_prepare_creates_pending_draft_for_missing_skill(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_skill_registry", SkillRegistry(str(tmp_path / "skills.sqlite3")))
    main._agents.clear()
    agent = {
        "id": "agent-specialist",
        "name": "Data assistant",
        "role": "Data analysis",
        "instructions": "Analyse user-provided datasets.",
        "provider": "lm-studio",
        "model": "test-model",
        "skill_ids": [],
    }
    main._agents[agent["id"]] = agent
    provider = FakeProvider([
        json.dumps({"status": "missing_skill", "skill_id": None, "reason": "The task needs spreadsheet formula auditing."}),
        json.dumps({
            "name": "Spreadsheet formula auditor",
            "description": "Reviews spreadsheet formulas for errors and consistency.",
            "instructions": "Inspect formulas, trace references and explain potential errors.",
        }),
    ])
    monkeypatch.setattr(main, "get_provider", lambda _name: provider)

    response = TestClient(main.app).post(
        "/api/agents/agent-specialist/prepare",
        json={"task": "Audit a complex workbook and identify broken spreadsheet formulas."},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "skill_draft_pending_approval"
    assert payload["draft"]["status"] == "pending"
    assert main._skill_registry.get_active(payload["draft"]["id"]) is None


def test_agent_prepare_reuses_an_existing_approved_skill(tmp_path, monkeypatch):
    registry = SkillRegistry(str(tmp_path / "skills.sqlite3"))
    draft = registry.create_draft(
        name="Formula auditor",
        description="Checks spreadsheet formulas.",
        instructions="Trace formula references and report inconsistent calculations.",
        source_task="Audit spreadsheet formulas for consistency.",
    )
    registry.approve(draft["id"])
    monkeypatch.setattr(main, "_skill_registry", registry)
    main._agents.clear()
    agent = {
        "id": "agent-reuse",
        "name": "Data assistant",
        "role": "Data analysis",
        "instructions": "Analyse user-provided datasets.",
        "provider": "lm-studio",
        "model": "test-model",
        "skill_ids": [],
    }
    main._agents[agent["id"]] = agent
    provider = FakeProvider([
        json.dumps({"status": "use_skill", "skill_id": draft["id"], "reason": "An approved formula audit skill matches this task."})
    ])
    monkeypatch.setattr(main, "get_provider", lambda _name: provider)

    response = TestClient(main.app).post(
        "/api/agents/agent-reuse/prepare",
        json={"task": "Audit spreadsheet formulas and trace broken references."},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    assert agent["skill_ids"] == [draft["id"]]


def test_skill_approval_assigns_skill_to_agent(tmp_path, monkeypatch):
    registry = SkillRegistry(str(tmp_path / "skills.sqlite3"))
    draft = registry.create_draft(
        name="Meeting summariser",
        description="Creates concise meeting summaries.",
        instructions="Summarise decisions, owners and follow-up actions.",
        source_task="Summarise meeting notes and action items.",
    )
    monkeypatch.setattr(main, "_skill_registry", registry)
    main._agents.clear()
    main._agents["agent-approval"] = {
        "id": "agent-approval",
        "name": "Meeting assistant",
        "role": "Meeting support",
        "instructions": "Help with meeting notes.",
        "provider": "lm-studio",
        "model": "test-model",
        "skill_ids": [],
    }

    response = TestClient(main.app).post(
        f"/api/skills/{draft['id']}/approve",
        json={"agent_id": "agent-approval"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "active"
    assert main._agents["agent-approval"]["skill_ids"] == [draft["id"]]
