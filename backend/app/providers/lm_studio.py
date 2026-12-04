"""LM Studio adapter using its OpenAI-compatible local server API."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlparse

import httpx


class LMStudioError(RuntimeError):
    """Raised when LM Studio cannot be reached or returns an invalid response."""


class LMStudioProvider:
    """Small async client for an LM Studio server.

    Start LM Studio's Local Server first (default: http://127.0.0.1:1234).
    The base URL and optional API token are read server-side from environment.
    """

    def __init__(self, base_url: str | None = None, api_key: str | None = None) -> None:
        self.base_url = (base_url or os.getenv("LM_STUDIO_BASE_URL", "http://127.0.0.1:1234/v1")).rstrip("/")
        self.api_key = api_key or os.getenv("LM_STUDIO_API_KEY")
        parsed = urlparse(self.base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("LM Studio base URL must be a valid HTTP(S) URL")

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def list_models(self) -> list[dict[str, Any]]:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(f"{self.base_url}/models", headers=self._headers())
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise LMStudioError(f"Could not retrieve models from LM Studio: {exc}") from exc
        return payload.get("data", [])
    async def stream_chat(
        self, *, model: str, messages: list[dict[str, str]], temperature: float = 0.7
    ):
        """Yield incremental assistant text from the OpenAI-compatible stream."""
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
        except (httpx.HTTPError, ValueError) as exc:
            raise LMStudioError(f"LM Studio streaming request failed: {exc}") from exc


    async def chat_completion(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        stream: bool = False,
    ) -> dict[str, Any]:
        body = {"model": model, "messages": messages, "temperature": temperature, "stream": stream}
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json=body,
                )
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise LMStudioError(f"LM Studio chat request failed: {exc}") from exc
