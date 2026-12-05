# TomOS AI Command Centre

A local-first, voice-first AI workspace for Linux desktop and the web. TomOS brings model chat, voice tools, workflows, specialist agents, a memory vault and an approval-based coding workspace into one dashboard.

## Core capabilities

- **AI chat:** shared provider interface for LM Studio, Ollama, OpenAI-compatible services and the TomOS-managed llama.cpp runtime, with streaming responses.
- **Local models:** discover compatible Hugging Face GGUF models, download files into a local library, and load an installed model with llama.cpp.
- **Voice centre:** browser dictation, spoken replies, a configurable British JARVIS-style voice profile and an offline speech-engine catalogue. Offline Moonshine Tiny Streaming speech recognition runs on-device in the browser after its first model download; optional Piper TTS generates spoken replies locally using installed voice models.
- **Workflows and agents:** sequential visual workflows, conditional branches, execution traces, persistent agent profiles and approved instruction-only skills.
- **Memory Vault:** local SQLite notes with search, categories, tags, editing, export and explicit approval for AI-generated suggestions. Memory retrieval is optional and off by default.
- **Coding Workspace:** connect GitHub repositories, browse source, request AI plans and proposed edits, approve changes, roll back, run allowlisted checks, review diffs and manage feature branches/commits/pull requests.
- **REA integration:** optional, explicitly approved Reverse Engineer Anything CLI analysis for supported JavaScript applications and binary/artifact targets.

## Architecture

- Frontend: React, TypeScript, Vite and CSS.
- Backend: Python 3.11+ with FastAPI.
- Local persistence: SQLite and files under `~/.local/share/tomos-ai-command-centre` by default.
- Model providers: LM Studio, Ollama, OpenAI and the managed llama.cpp adapter.
- Desktop: Tauri Linux application is planned.

## Local llama.cpp runtime

The Models & Providers page can start one local `llama-server` process for a downloaded GGUF model. Install a trusted llama.cpp build separately and make `llama-server` available on `PATH`, or set `TOMOS_LLAMA_SERVER` to its absolute path. TomOS binds the inference server to `127.0.0.1` and exposes it through the normal provider/chat interface. See [local model setup](docs/LOCAL_MODELS.md).

## One-command Linux install

On Ubuntu/Debian, Fedora/RHEL, and Arch-based desktop Linux, install the dashboard with one command:

```bash
curl -fsSL https://raw.githubusercontent.com/Spruhantom/Tomos-ai-dasbord/main/scripts/install.sh | bash
```

The installer checks prerequisites, clones or safely fast-forwards the repository in `~/.local/opt/tomos-ai-command-centre`, creates an isolated Python environment, installs the backend and Piper runtime, builds the frontend, and configures per-user systemd services. It then starts the dashboard locally and requests the checksum-verified British English Piper voice download. Open `http://127.0.0.1:4173` after installation. No root login is used for the application or Python packages; `sudo` is only used when system prerequisites need installing.

To install without Piper, use `curl -fsSL https://raw.githubusercontent.com/Spruhantom/Tomos-ai-dasbord/main/scripts/install.sh | bash -s -- --no-piper`. Add `--no-launch` to install without opening the dashboard. Python 3.11+, Node.js 18+, and a systemd user session are required for automatic service management. The app binds to localhost and is not exposed to the network by default.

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
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
```

Set `VITE_API_BASE_URL=http://localhost:8000` in `frontend/.env.local` if the backend is not on its default URL.

## Configuration and security

- Keep provider API keys and GitHub tokens in the backend environment. Never place secrets in frontend settings, browser storage or committed files.
- Coding Workspace repository commands are restricted to an allowlist and require explicit user approval. They still execute code from the connected repository; only work with repositories you trust.
- AI-generated code is proposed for review and is not applied until approved. Backups are created before edits.
- REA is an optional external CLI. It is not bundled and runs only after explicit approval.
- The Memory Vault is local but is **not encrypted at rest** in this release. Memory context is not sent to a model unless the user enables retrieval for that chat.
- Voice capture is user-initiated and requires browser microphone permission. Browser speech features vary by browser and operating system.

## Documentation

- [Linux one-command installation](docs/INSTALL_LINUX.md)
- [AI provider setup](docs/PROVIDERS.md)
- [Local models and llama.cpp runtime](docs/LOCAL_MODELS.md)
- [Offline Moonshine speech recognition](docs/OFFLINE_VOICE.md)
- [Piper offline text-to-speech](docs/PIPER_TTS.md)
- [Coding Workspace and REA](docs/CODING_WORKSPACE.md)
- [Development roadmap](docs/ROADMAP.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)
