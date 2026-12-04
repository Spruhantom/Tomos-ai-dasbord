from fastapi.testclient import TestClient

from app.main import app
from app.providers.lm_studio import LMStudioError, LMStudioProvider

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_lm_studio_status_connected(monkeypatch):
    async def fake_models(self):
        return [{"id": "local-model"}]

    monkeypatch.setattr(LMStudioProvider, "list_models", fake_models)
    response = client.get("/api/providers/lm-studio/status")
    assert response.status_code == 200
    assert response.json()["connected"] is True
    assert response.json()["models_available"] == 1


def test_lm_studio_status_disconnected(monkeypatch):
    async def fake_models(self):
        raise LMStudioError("server unavailable")

    monkeypatch.setattr(LMStudioProvider, "list_models", fake_models)
    response = client.get("/api/providers/lm-studio/status")
    assert response.status_code == 200
    assert response.json()["connected"] is False


def test_lm_studio_models(monkeypatch):
    async def fake_models(self):
        return [{"id": "qwen-local"}]

    monkeypatch.setattr(LMStudioProvider, "list_models", fake_models)
    response = client.get("/api/providers/lm-studio/models")
    assert response.status_code == 200
    assert response.json()["models"][0]["id"] == "qwen-local"


def test_lm_studio_chat(monkeypatch):
    async def fake_chat(self, *, model, messages, temperature=0.7, stream=False):
        return {"choices": [{"message": {"role": "assistant", "content": "Hello from local AI"}}]}

    monkeypatch.setattr(LMStudioProvider, "chat_completion", fake_chat)
    response = client.post(
        "/api/providers/lm-studio/chat",
        json={"model": "qwen-local", "messages": [{"role": "user", "content": "Hello"}]},
    )
    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "Hello from local AI"


def test_lm_studio_chat_rejects_invalid_temperature():
    response = client.post(
        "/api/providers/lm-studio/chat",
        json={"model": "qwen-local", "temperature": 3, "messages": [{"role": "user", "content": "Hello"}]},
    )
    assert response.status_code == 422
