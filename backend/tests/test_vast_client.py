import asyncio
import pytest
from app.vast_client import VastAIClient


def test_vast_client_requires_backend_api_key(monkeypatch):
    monkeypatch.delenv("VAST_API_KEY", raising=False)
    client = VastAIClient()
    assert client.configured is False
    with pytest.raises(RuntimeError, match="VAST_API_KEY"):
        client._headers()


def test_vast_client_uses_bearer_auth():
    client = VastAIClient("secret-token")
    assert client._headers()["Authorization"] == "Bearer secret-token"


def test_offer_query_applies_price_vram_and_verified_filters(monkeypatch):
    client = VastAIClient("secret")
    captured = {}

    async def fake_request(method, path, **kwargs):
        captured.update(method=method, path=path, **kwargs)
        return {"offers": [{"id": 10, "gpu_name": "RTX 4090", "dph_total": 0.5}]}

    monkeypatch.setattr(client, "_request", fake_request)
    offers = asyncio.run(client.search_offers("RTX 4090", 24, 1.5, 5))
    query = captured["json"]
    assert query["verified"] == {"eq": True}
    assert query["rentable"] == {"eq": True}
    assert query["gpu_ram"] == {"gte": 24576}
    assert query["dph_total"] == {"lte": 1.5}
    assert offers[0]["id"] == 10
    assert "private_field" not in offers[0]


def test_instance_state_is_allowlisted():
    client = VastAIClient("secret")
    with pytest.raises(ValueError):
        asyncio.run(client.set_instance_state(123, "destroy"))
