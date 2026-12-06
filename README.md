# TomOS AI Command Centre

A local-first, voice-first AI workspace for Linux desktop and the web. TomOS brings AI chat, local model management, voice tools, visual workflows, specialist agents, a private-by-default memory vault and an approval-based coding workspace into one dashboard.

> **Project status:** Version 1 is the active development focus, with Linux installation, reliability, security and product improvements taking priority. Existing Windows files are retained, but new Windows platform development is deferred until Version 2. See [the development roadmap](docs/ROADMAP.md).

## Features

- **AI chat and model providers:** one chat interface for LM Studio, Ollama, OpenAI-compatible services and the TomOS-managed local llama.cpp runtime, including streaming responses.
- **Local model library:** discover Hugging Face GGUF models, download selected files with integrity checks, resume interrupted partial downloads, inspect provider/storage health, manage the local library and start/stop a local llama.cpp server.
- **Voice Centre:** browser dictation, spoken replies, a configurable British JARVIS-style voice profile, offline Moonshine Tiny Streaming speech recognition in the browser, and optional local Piper text-to-speech. Piper voice downloads use a pinned catalogue and checksum verification.
- **Workflows and agents:** visual sequential workflows, deterministic conditional branches, live execution traces, persistent agent profiles, specialist-agent handoffs and approved instruction-only skills.
- **Memory Vault:** local SQLite notes with search, categories, tags, editing and export. AI-generated suggestions require approval; memory retrieval is optional and off by default.
- **Coding Workspace:** connect GitHub repositories, inspect source, generate plans and proposed edits, approve patches per file, restore saved agent-session context, roll back, run allowlisted checks as cancellable background jobs with retry lineage, view persistent task history, review diffs, create branches and commits, and open pull requests.
- **Sandbox hardening:** opt-in Linux bubblewrap isolation, required libseccomp when enabled through the installer, optional cgroup v2 resource quotas, and admin-provisioned curated executable profiles. Real-host integration tests run in CI when the runner permits user namespaces.
- **Supervised recovery:** inspect failed checks, propose reviewed recovery patches, approve verification runs separately, and stop after three failed verification attempts. Recovery state is persistent and covered by disposable-workspace tests.
- **REA integration:** REA execution is currently disabled until its CLI/MCP workflow can be integrated and tested inside the same sandbox.

## Architecture

- Frontend: React, TypeScript, Vite and CSS.
- Backend: Python 3.11+ with FastAPI.
- Local persistence: SQLite and files under `~/.local/share/tomos-ai-command-centre` by default.
- Model providers: LM Studio, Ollama, OpenAI-compatible APIs and the managed llama.cpp adapter.
- Desktop: a native Tauri Linux application remains planned.

## Install on Linux

On Ubuntu/Debian-family desktops (including Zorin OS), Fedora/RHEL and Arch-based desktop Linux:

```bash
curl -fsSL https://raw.githubusercontent.com/Spruhantom/Tomos-ai-dasbord/main/scripts/install.sh | bash
```

The installer checks prerequisites (and supports a non-mutating `--check` preflight), optionally installs and enables the Linux bubblewrap/seccomp sandbox with `--enable-sandbox`, clones or safely fast-forwards the repository in `~/.local/opt/tomos-ai-command-centre`, creates an isolated Python environment, installs the backend and Piper runtime, builds the frontend and configures per-user systemd services. It then starts the dashboard locally and requests the checksum-verified British English Piper voice download.

Open [http://127.0.0.1:4173](http://127.0.0.1:4173) after installation.

Options:

- Install without Piper: append `--no-piper` after `bash -s --`.
- Install without automatically launching the dashboard: append `--no-launch` after `bash -s --`.
- Check prerequisites without changing the system: append `--check` after `bash -s --`.
- Update an existing clean checkout and exit: append `--upgrade-only` after `bash -s --`.
- Install bubblewrap and libseccomp and explicitly enable the sandbox in the backend service: append `--enable-sandbox` after `bash -s --`. Normal installs leave sandbox execution disabled.

Python 3.11+, Node.js 18+, npm, Git and a systemd user session are required for automatic service management. The application binds to localhost and is not exposed to the network by default. The installer uses `sudo` only when system prerequisites need installing.

See the [complete Linux installation guide](docs/INSTALL_LINUX.md) for service management, optional sandbox setup, paths and troubleshooting.

## Install on Windows

On Windows 10/11, open PowerShell and run:

```powershell
$script = Join-Path $env:TEMP 'install-tomos-ai.ps1'
Invoke-WebRequest -Uri 'https://raw.githubusercontent.com/Spruhantom/Tomos-ai-dasbord/main/scripts/install-windows.ps1' -OutFile $script
powershell -NoProfile -ExecutionPolicy Bypass -File $script
```

The installer checks for Git, Python 3.11+ and Node.js 18+ (including npm), and uses Windows Package Manager when available to install missing prerequisites. It creates an isolated Python environment, installs backend dependencies, builds the frontend, and creates a desktop shortcut plus Start/Stop PowerShell scripts. The dashboard runs locally at [http://127.0.0.1:4173](http://127.0.0.1:4173), with the API on `127.0.0.1:8000`.

Use `-NoPiper` to skip the optional Piper speech runtime and voice download, `-NoLaunch` to install without starting the dashboard, or `-SkipPrerequisiteInstall` to report missing tools rather than using winget. See [Windows installation](docs/INSTALL_WINDOWS.md) for details.

## Run from source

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

## Local llama.cpp runtime

The Models & Providers page can start one local `llama-server` process for an installed GGUF model. Install a trusted llama.cpp build separately and make `llama-server` available on `PATH`, or set `TOMOS_LLAMA_SERVER` to its absolute path. TomOS binds the inference server to `127.0.0.1` and exposes it through the normal provider/chat interface. See [local model setup](docs/LOCAL_MODELS.md).

## Configuration and security

- Keep provider API keys and GitHub tokens in the backend environment. Never put secrets in frontend settings, browser storage or committed files.
- Coding Workspace project checks are allowlisted, require explicit approval and run only through an opt-in Linux bubblewrap sandbox. Optional seccomp and delegated cgroup v2 controls add defence in depth; execution fails closed when configured mandatory controls or audit logging are unavailable. Curated executable profiles are not yet hermetic runtime images; see [Sandbox Security](docs/SECURITY_SANDBOX.md).
- AI-generated code is proposed for review and is not applied until approved. Backups are created before edits. Branch creation, commits, pushes and pull-request creation each require their own approval.
- REA execution is temporarily disabled until it can be integrated and tested inside the sandbox.
- The Memory Vault is local but is **not encrypted at rest** in this release. Memory context is not sent to a model unless retrieval is enabled for that chat.
- Voice capture is user-initiated and requires browser microphone permission. Browser speech features vary by browser and operating system.
- Local model recommendations are estimates, not compatibility or performance guarantees. Review model provenance and licences before downloading.

## Documentation

- [Linux installation, service management and troubleshooting](docs/INSTALL_LINUX.md)
- [AI providers, workflows and agents](docs/PROVIDERS.md)
- [Local models and managed llama.cpp runtime](docs/LOCAL_MODELS.md)
- [Offline Moonshine speech recognition](docs/OFFLINE_VOICE.md)
- [Piper offline text-to-speech and voice management](docs/PIPER_TTS.md)
- [Coding Workspace and sandbox security](docs/CODING_WORKSPACE.md)
- [Sandbox security boundary and limitations](docs/SECURITY_SANDBOX.md)
- [Development roadmap and deferred features](docs/ROADMAP.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)
