from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import json

from app.providers.base import ProviderError
from app.providers.lm_studio import LMStudioError, LMStudioProvider
from app.providers.ollama import OllamaProvider
from app.providers.openai_compatible import OpenAIProvider

app = FastAPI(title="TomOS AI Command Centre API", version="0.3.0",
              description="Shared API for the web and desktop clients.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True, allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["*"],
)


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=100_000)


class ChatRequest(BaseModel):
    provider: Literal["lm-studio", "ollama", "openai"] = "lm-studio"
    model: str = Field(min_length=1, max_length=256)
    messages: list[ChatMessage] = Field(min_length=1, max_length=100)
    temperature: float = Field(default=0.7, ge=0, le=2)


def get_provider(name: str):
    providers = {"lm-studio": LMStudioProvider, "ollama": OllamaProvider, "openai": OpenAIProvider}
    provider = providers.get(name)
    if provider is None:
        raise HTTPException(status_code=404, detail="Unknown AI provider.")
    return provider()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "tomos-ai-command-centre-api", "version": "0.3.0"}


@app.get("/api/providers")
async def providers_status() -> dict:
    """Return connection state and available models for each configured provider."""
    names = {"lm-studio": "LM Studio", "ollama": "Ollama", "openai": "OpenAI"}
    results = []
    for provider_id in names:
        try:
            models = await get_provider(provider_id).list_models()
            results.append({"id": provider_id, "name": names[provider_id], "connected": True,
                            "models": models, "error": None})
        except (ProviderError, LMStudioError) as exc:
            results.append({"id": provider_id, "name": names[provider_id], "connected": False,
                            "models": [], "error": str(exc)})
    return {"providers": results}


@app.post("/api/chat/stream")
async def chat_stream(request: ChatRequest):
    """Stream assistant text as server-sent events."""
    provider = get_provider(request.provider)
    stream_method = getattr(provider, "stream_chat", None)
    if stream_method is None:
        raise HTTPException(status_code=501, detail="Streaming is not supported by this provider.")

    async def events():
        try:
            async for token in stream_method(
                model=request.model, messages=[message.model_dump() for message in request.messages],
                temperature=request.temperature,
            ):
                yield "data: " + json.dumps({"token": token}) + "\\n\\n"
            yield "data: [DONE]\\n\\n"
        except (ProviderError, LMStudioError) as exc:
            yield "data: " + json.dumps({"error": str(exc)}) + "\\n\\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/chat")
async def chat(request: ChatRequest) -> dict:
    try:
        return await get_provider(request.provider).chat_completion(
            model=request.model, messages=[message.model_dump() for message in request.messages],
            temperature=request.temperature,
        )
    except (ProviderError, LMStudioError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


# Backwards-compatible LM Studio endpoints for existing clients.
@app.get("/api/providers/lm-studio/status")
async def lm_studio_status() -> dict:
    try:
        models = await LMStudioProvider().list_models()
    except LMStudioError as exc:
        return {"provider": "lm-studio", "connected": False, "models_available": 0, "error": str(exc)}
    return {"provider": "lm-studio", "connected": True, "models_available": len(models)}


@app.get("/api/providers/lm-studio/models")
async def lm_studio_models() -> dict:
    try:
        models = await LMStudioProvider().list_models()
    except LMStudioError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"provider": "lm-studio", "models": models}


@app.post("/api/providers/lm-studio/chat")
async def lm_studio_chat(request: ChatRequest) -> dict:
    try:
        return await LMStudioProvider().chat_completion(
            model=request.model, messages=[message.model_dump() for message in request.messages],
            temperature=request.temperature,
        )
    except LMStudioError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
