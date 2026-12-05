import asyncio

from fastapi.testclient import TestClient

from app import llama_runtime, model_manager
from app.main import app
from app.providers.llama_cpp import LlamaCppProvider


client = TestClient(app)


def test_runtime_status_endpoint(monkeypatch):
    async def fake_status():
        return {"running": True, "ready": True, "model_id": "owner/model", "filename": "tiny.gguf"}

    monkeypatch.setattr(llama_runtime, "runtime_status", fake_status)
    response = client.get("/api/models/runtime")
    assert response.status_code == 200
    assert response.json()["ready"] is True
    assert response.json()["filename"] == "tiny.gguf"


def test_runtime_start_endpoint(monkeypatch):
    async def fake_start(model_id, filename):
        return {"running": True, "ready": True, "model_id": model_id, "filename": filename}

    monkeypatch.setattr(llama_runtime, "start_runtime", fake_start)
    response = client.post(
        "/api/models/runtime/start",
        json={"model_id": "owner/model", "filename": "tiny.gguf"},
    )
    assert response.status_code == 200
    assert response.json()["model_id"] == "owner/model"


def test_runtime_start_reports_missing_server(monkeypatch):
    async def unavailable(model_id, filename):
        raise RuntimeError("llama-server was not found")

    monkeypatch.setattr(llama_runtime, "start_runtime", unavailable)
    response = client.post(
        "/api/models/runtime/start",
        json={"model_id": "owner/model", "filename": "tiny.gguf"},
    )
    assert response.status_code == 503
    assert "llama-server was not found" in response.json()["detail"]


def test_runtime_stop_endpoint(monkeypatch):
    async def fake_stop():
        return {"running": False, "ready": False}

    monkeypatch.setattr(llama_runtime, "stop_runtime", fake_stop)
    response = client.post("/api/models/runtime/stop")
    assert response.status_code == 200
    assert response.json()["running"] is False


def test_active_runtime_model_cannot_be_deleted(monkeypatch):
    monkeypatch.setattr(llama_runtime, "uses_model", lambda model_id, filename: True)
    deleted = []
    monkeypatch.setattr(model_manager, "delete_model_file", lambda model_id, filename: deleted.append(filename) or True)
    response = client.request(
        "DELETE",
        "/api/models/files",
        json={"model_id": "owner/model", "filename": "tiny.gguf"},
    )
    assert response.status_code == 409
    assert deleted == []


def test_llama_cpp_is_a_supported_chat_provider(monkeypatch):
    async def fake_chat(self, *, model, messages, temperature=0.7, stream=False):
        return {"choices": [{"message": {"role": "assistant", "content": "Local llama.cpp reply"}}]}

    monkeypatch.setattr(LlamaCppProvider, "chat_completion", fake_chat)
    response = client.post(
        "/api/chat",
        json={
            "provider": "llama.cpp",
            "model": "tiny.gguf",
            "messages": [{"role": "user", "content": "Hello"}],
        },
    )
    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "Local llama.cpp reply"


def test_llama_cpp_provider_is_listed(monkeypatch):
    async def fake_models(self):
        return [{"id": "tiny.gguf"}]

    monkeypatch.setattr(LlamaCppProvider, "list_models", fake_models)
    response = client.get("/api/providers")
    assert response.status_code == 200
    provider = next(item for item in response.json()["providers"] if item["id"] == "llama.cpp")
    assert provider["connected"] is True
    assert provider["models"][0]["id"] == "tiny.gguf"
