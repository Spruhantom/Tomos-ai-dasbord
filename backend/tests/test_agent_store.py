from app.agent_store import AgentStore


def test_agent_profiles_persist_across_store_instances(tmp_path):
    database = tmp_path / "agents.sqlite3"
    first = AgentStore(str(database))
    profile = {
        "id": "agent-persistent",
        "name": "Research assistant",
        "role": "Research",
        "instructions": "Be accurate and concise.",
        "provider": "ollama",
        "model": "llama3.2",
        "skill_ids": ["approved-skill-id"],
    }

    first.save(profile)
    second = AgentStore(str(database))

    assert second.list_all() == [profile]


def test_agent_store_updates_and_deletes_profiles(tmp_path):
    store = AgentStore(str(tmp_path / "agents.sqlite3"))
    profile = {"id": "agent-update", "name": "Initial name", "skill_ids": []}
    store.save(profile)
    store.save({**profile, "name": "Updated name"})

    assert store.list_all()[0]["name"] == "Updated name"
    assert store.delete("agent-update") is True
    assert store.delete("agent-update") is False
    assert store.list_all() == []


def test_agent_api_persists_created_profiles(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app import main

    store = AgentStore(str(tmp_path / "api-agents.sqlite3"))
    monkeypatch.setattr(main, "_agent_store", store)
    main._agents.clear()
    response = TestClient(main.app).post("/api/agents", json={
        "name": "Persistent assistant",
        "role": "Planning",
        "instructions": "Create clear plans.",
        "provider": "ollama",
        "model": "llama3.2",
    })

    assert response.status_code == 201
    saved = AgentStore(str(tmp_path / "api-agents.sqlite3")).list_all()
    assert saved == [response.json()]
    assert TestClient(main.app).delete(f"/api/agents/{response.json()['id']}").status_code == 200
