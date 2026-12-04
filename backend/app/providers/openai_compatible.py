"""OpenAI-compatible cloud provider adapter (OpenAI by default)."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlparse

import httpx

from app.providers.base import ProviderError


class OpenAIProvider:
    name = "openai"

    def __init__(self, base_url: str | None = None, api_key: str | None = None) -> None:
        self.base_url = (base_url or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.api_key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY", "")
        parsed = urlparse(self.base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("OpenAI-compatible base URL must be a valid HTTP(S) URL")

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise ProviderError("OPENAI_API_KEY is not configured on the backend.")
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    async def list_models(self) -> list[dict[str, Any]]:
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                response = await client.get(f"{self.base_url}/models", headers=self._headers())
                response.raise_for_status()
                payload = response.json()
        except ProviderError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"Could not retrieve OpenAI models: {exc}") from exc
        return payload.get("data", [])
    async def stream_chat(
        self, *, model: str, messages: list[dict[str, str]], temperature: float = 0.7
    ):
        """Yield incremental assistant text from an OpenAI-compatible cloud stream."""
        import json
        try:
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream(
                    "POST", f"{self.base_url}/chat/completions", headers=self._headers(),
                    json={"model": model, "messages": messages, "temperature": temperature, "stream": True},
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        if not data:
                            continue
                        event = json.loads(data)
                        choices = event.get("choices", [])
                        if choices:
                            token = choices[0].get("delta", {}).get("content")
                            if isinstance(token, str) and token:
                                yield token
        except ProviderError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"OpenAI streaming request failed: {exc}") from exc


    async def chat_completion(
        self, *, model: str, messages: list[dict[str, str]], temperature: float = 0.7
    ) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=180.0) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions", headers=self._headers(),
                    json={"model": model, "messages": messages, "temperature": temperature},
                )
                response.raise_for_status()
                return response.json()
        except ProviderError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"OpenAI chat request failed: {exc}") from exc
