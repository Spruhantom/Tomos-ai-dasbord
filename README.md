# TomOS AI Command Centre

A voice-first, all-in-one AI workspace for web and Linux desktop.

## Product direction
- Responsive web application and Linux desktop shell (Tauri planned).
- Voice-first assistant with text fallback, push-to-talk, speech recognition and spoken responses.
- Cloud and local model providers behind a shared adapter interface.
- Visual workflow builder and specialised agents.
- Secure configuration: provider secrets stay server-side and are never committed.

## Architecture
- Frontend: React, TypeScript, Vite and CSS.
- Backend: Python FastAPI.
- Persistence: PostgreSQL (introduced in a later milestone).
- Local inference: Ollama and LM Studio provider adapters (LM Studio foundation implemented).
- Desktop: Tauri wrapper around the web frontend.

See [AI provider setup](docs/PROVIDERS.md) for LM Studio configuration.\n\n## Development status
The repository is being bootstrapped. The first milestone establishes the dashboard shell, voice interaction controls, API health endpoint and contributor setup. Provider credentials and real speech/model integrations will be added through explicit configuration in later milestones.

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
