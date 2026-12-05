# TomOS AI Command Centre

A voice-first, all-in-one AI workspace for web and Linux desktop.

## Product direction
- Responsive web application and Linux desktop shell (Tauri planned).
- Voice-first assistant with text fallback, push-to-talk, speech recognition and spoken responses.
- Cloud and local model providers behind a shared adapter interface.
- Visual workflow builder, specialised agents and a planned self-extending skill system that can draft missing skills for validation and user approval.
- Secure configuration: provider secrets stay server-side and are never committed.

## Architecture
- Frontend: React, TypeScript, Vite and CSS.
- Backend: Python FastAPI.
- Persistence: PostgreSQL (planned).
- Local inference: LM Studio adapter and API integration implemented; Ollama planned.
- Desktop: Tauri wrapper around the web frontend (planned).

## Offline speech-to-text models

The Models & Providers screen includes optional download links for the small Sherpa-ONNX streaming Zipformer English model and the Vosk small English model. They are free model packages intended for local inference; the catalogue links to upstream downloads and documentation. Downloading a package does not yet activate it in JARVIS — local runtime installation, model management and live microphone integration remain in progress. See [offline speech model notes](docs/SPEECH_MODELS.md).

## LM Studio API

Configure and start LM Studio's Local Server, then run the backend. The API provides status, model discovery and non-streaming chat endpoints. See [AI provider setup](docs/PROVIDERS.md) for details and example requests.

## Development status

The dashboard shell, animated JARVIS-inspired AI core, dedicated AI Assistant and Voice Centre cockpit views, browser voice dictation, spoken replies and a live microphone-level visualiser powered by the Web Audio analyser, streaming chat, LM Studio/Ollama/OpenAI-compatible providers, model selection, sequential workflows and specialist agents are implemented. Chat history and workflow definitions are currently browser-local; agent profiles remain process-local. A persistent SQLite skill registry supports AI-generated instruction-only skill drafts, explicit approval and reuse by agents/workflows. Before an agent runs a task, the backend can assess whether its current role and approved skills are sufficient; if a capability is missing, it creates a pending skill draft and waits for approval. Executable skill support, sandboxing and skill version history are not implemented yet.

## Run locally

### Frontend
```bash
cd frontend
npm install
npm run dev
```

### Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e .
uvicorn app.main:app --reload --port 8000
```

Set `VITE_API_BASE_URL=http://localhost:8000` in `frontend/.env.local` if the backend is not on its default URL.

## Security

Never put API keys in frontend environment variables or commit secrets. Use backend environment variables or a future encrypted settings store. Voice capture is user-initiated; the browser will request microphone permission.


## Workflows and agents

The dashboard includes a visual sequential workflow builder and specialist AI agent workspace. The backend also exposes `/api/skills`, `/api/skills/draft`, `/api/skills/{skill_id}/approve` and `/api/agents/{agent_id}/prepare` for capability assessment before execution. Generated skills are stored as pending instruction-only drafts; after explicit approval they can be assigned to agents through `skill_ids` and are included in agent/workflow model context. No generated code is executed and no tool permissions are granted. See [provider and workspace API documentation](docs/PROVIDERS.md) for current API and storage limitations.
