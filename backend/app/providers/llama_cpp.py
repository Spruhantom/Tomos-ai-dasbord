"""OpenAI-compatible adapter for the TomOS-managed llama.cpp server."""
from __future__ import annotations
import os
from app.providers.openai_compatible import OpenAIProvider

class LlamaCppProvider(OpenAIProvider):
    name = "llama.cpp"

    def __init__(self) -> None:
        super().__init__(base_url=os.getenv("TOMOS_LLAMA_SERVER_URL", "http://127.0.0.1:8081/v1"), api_key="tomos-local")
