"""Ollama adapter using its native local HTTP API."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlparse

import httpx

from app.providers.base import ProviderError


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")).rstrip("/")
        parsed = urlparse(self.base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Ollama base URL must be a valid HTTP(S) URL")

    async def list_models(self) -> list[dict[str, Any]]:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"Could not retrieve models from Ollama: {exc}") from exc
        return [{"id": item["name"], "owned_by": "ollama"} for item in payload.get("models", []) if item.get("name")]
    async def stream_chat(
        self, *, model: str, messages: list[dict[str, str]], temperature: float = 0.7
    ):
        """Yield incremental assistant text from Ollama's newline-delimited stream."""
        import json
        try:
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream(
                    "POST", f"{self.base_url}/api/chat",
                    json={"model": model, "messages": messages, "stream": True,
                          "options": {"temperature": temperature}},
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        event = json.loads(line)
                        token = event.get("message", {}).get("content")
                        if isinstance(token, str) and token:
                            yield token
                        if event.get("done"):
                            break
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"Ollama streaming request failed: {exc}") from exc


    async def chat_completion(
        self, *, model: str, messages: list[dict[str, str]], temperature: float = 0.7
    ) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=180.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/chat",
                    json={"model": model, "messages": messages, "stream": False,
                          "options": {"temperature": temperature}},
                )
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"Ollama chat request failed: {exc}") from exc
        message = payload.get("message", {})
        return {
            "id": payload.get("created_at", "ollama-completion"),
            "object": "chat.completion",
            "model": model,
            "choices": [{"index": 0, "message": {"role": message.get("role", "assistant"),
                         "content": message.get("content", "")}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": payload.get("prompt_eval_count", 0),
                      "completion_tokens": payload.get("eval_count", 0)},
        }
