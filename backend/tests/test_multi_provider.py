from app.main import ChatRequest, get_provider
from app.providers.lm_studio import LMStudioProvider
from app.providers.ollama import OllamaProvider
from app.providers.openai_compatible import OpenAIProvider


def test_provider_registry_resolves_supported_adapters():
    assert isinstance(get_provider("lm-studio"), LMStudioProvider)
    assert isinstance(get_provider("ollama"), OllamaProvider)
    assert isinstance(get_provider("openai"), OpenAIProvider)


def test_chat_request_validates_provider_and_messages():
    request = ChatRequest(
        provider="ollama",
        model="llama3.2",
        messages=[{"role": "user", "content": "Hello"}],
    )
    assert request.provider == "ollama"
    assert request.model == "llama3.2"
    assert request.temperature == 0.7


def test_cloud_provider_requires_backend_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    provider = OpenAIProvider()
    try:
        provider._headers()
    except Exception as exc:
        assert "OPENAI_API_KEY" in str(exc)
    else:
        raise AssertionError("Expected missing cloud API key to be rejected")


def test_provider_base_urls_are_validated():
    for provider_type in (OllamaProvider, OpenAIProvider):
        try:
            provider_type(base_url="file:///tmp/not-an-api")
        except ValueError:
            continue
        raise AssertionError(f"{provider_type.__name__} accepted an invalid URL")


def test_streaming_chat_route_is_registered():
    from app.main import app

    assert any(route.path == "/api/chat/stream" for route in app.routes)


def test_local_adapters_expose_streaming():
    from app.providers.ollama import OllamaProvider

    assert callable(getattr(LMStudioProvider, "stream_chat", None))
    assert callable(getattr(OllamaProvider, "stream_chat", None))
    assert callable(getattr(OpenAIProvider, "stream_chat", None))


def test_agent_lifecycle_and_sequential_workflow():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    created = client.post("/api/agents", json={
        "name": "Test researcher",
        "role": "Research assistant",
        "instructions": "Be concise and evidence-led.",
        "provider": "lm-studio",
        "model": "test-model",
    })
    assert created.status_code == 201
    agent = created.json()
    assert agent["name"] == "Test researcher"
    assert client.get("/api/agents").json()["agents"]

    workflow = client.post("/api/workflows/run", json={
        "name": "Prompt-only test",
        "provider": "lm-studio",
        "model": "test-model",
        "input": "Summarise this",
        "nodes": [
            {"id": "prompt-1", "type": "prompt", "title": "Add guidance",
             "prompt": "Keep the result short."},
            {"id": "output-1", "type": "output", "title": "Return result"},
        ],
    })
    assert workflow.status_code == 200
    assert workflow.json()["status"] == "completed"
    assert "Keep the result short." in workflow.json()["result"]

    duplicate = client.post("/api/workflows/run", json={
        "name": "Invalid workflow", "provider": "lm-studio", "model": "test-model",
        "nodes": [
            {"id": "same", "type": "output", "title": "One"},
            {"id": "same", "type": "output", "title": "Two"},
        ],
    })
    assert duplicate.status_code == 422
    assert client.delete(f"/api/agents/{agent['id']}").status_code == 200
    assert client.delete(f"/api/agents/{agent['id']}").status_code == 404


def test_workspace_routes_are_registered():
    from app.main import app

    paths = {route.path for route in app.routes}
    assert "/api/agents" in paths
    assert "/api/agents/{agent_id}/run" in paths
    assert "/api/workflows/run" in paths
