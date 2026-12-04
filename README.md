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

## LM Studio API

Configure and start LM Studio's Local Server, then run the backend. The API provides status, model discovery and non-streaming chat endpoints. See [AI provider setup](docs/PROVIDERS.md) for details and example requests.

## Development status

The dashboard shell, voice dictation, LM Studio connection diagnostics, model discovery/selection UI and non-streaming assistant chat integration are in place. Streaming responses, persistent conversation history, Ollama and cloud providers remain planned.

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

The dashboard includes a visual sequential workflow builder and specialist AI agent workspace. Create agents with dedicated instructions and model assignments, run them directly, and connect prompt, agent and output steps into a workflow. See [provider and workspace API documentation](docs/PROVIDERS.md) for endpoints and current early-access storage limitations.
