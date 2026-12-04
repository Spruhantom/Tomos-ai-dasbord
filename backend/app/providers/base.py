"""Common provider contract and shared chat types."""

from __future__ import annotations

from typing import Any, Protocol


class ProviderError(RuntimeError):
    """Raised when a model provider is unavailable or returns invalid data."""


class ChatProvider(Protocol):
    name: str

    async def list_models(self) -> list[dict[str, Any]]: ...
    async def chat_completion(
        self, *, model: str, messages: list[dict[str, str]], temperature: float = 0.7
    ) -> dict[str, Any]: ...
