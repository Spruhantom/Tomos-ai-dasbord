from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.providers.lm_studio import LMStudioError, LMStudioProvider

app = FastAPI(
    title="TomOS AI Command Centre API",
    version="0.2.0",
    description="Shared API for the web and desktop clients.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=100_000)


class LMStudioChatRequest(BaseModel):
    model: str = Field(min_length=1, max_length=256)
    messages: list[ChatMessage] = Field(min_length=1, max_length=100)
    temperature: float = Field(default=0.7, ge=0, le=2)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "tomos-ai-command-centre-api", "version": "0.2.0"}


@app.get("/api/providers/lm-studio/status")
async def lm_studio_status() -> dict:
    """Check whether the configured LM Studio server is reachable."""
    try:
        models = await LMStudioProvider().list_models()
    except LMStudioError as exc:
        return {"provider": "lm-studio", "connected": False, "models_available": 0, "error": str(exc)}
    return {"provider": "lm-studio", "connected": True, "models_available": len(models)}


@app.get("/api/providers/lm-studio/models")
async def lm_studio_models() -> dict:
    """Return models currently exposed by the LM Studio local server."""
    try:
        models = await LMStudioProvider().list_models()
    except LMStudioError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"provider": "lm-studio", "models": models}


@app.post("/api/providers/lm-studio/chat")
async def lm_studio_chat(request: LMStudioChatRequest) -> dict:
    """Send a non-streaming chat completion to a selected LM Studio model."""
    try:
        return await LMStudioProvider().chat_completion(
            model=request.model,
            messages=[message.model_dump() for message in request.messages],
            temperature=request.temperature,
        )
    except LMStudioError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
