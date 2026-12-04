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
