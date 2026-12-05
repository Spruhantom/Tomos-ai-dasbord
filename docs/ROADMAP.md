# TomOS AI Dashboard — Development Roadmap

This roadmap sets the development order for TomOS AI Dashboard. The primary product goal is a capable **local-first AI assistant**: core chat, models and voice should work on the user's own machine wherever practical. Cloud providers and rented GPUs are optional extensions, not requirements.

## Priority 1 — Complete the local AI runtime

- [ ] Review and merge the managed llama.cpp runtime work after final review and validation
- [ ] Detect whether a compatible `llama-server` executable is installed
- [ ] Provide clear setup guidance for supported operating systems and architectures
- [ ] Load downloaded GGUF models from the TomOS model library into the managed runtime
- [ ] Expose the running local model through the normal chat and streaming APIs
- [ ] Support model start, stop, switching and active-model protection
- [ ] Report missing binaries, incompatible models, startup failures and resource problems clearly
- [ ] Add runtime lifecycle, API and UI integration tests
- [ ] Perform a real local inference smoke test on supported hardware

## Priority 2 — Complete offline voice

### Speech recognition (STT)
- [x] Add a catalogue of optional offline speech engines/models (Moonshine Voice, Whisper.cpp Tiny and VOSK Small)
- [ ] Integrate a selectable local speech-to-text runtime into the Voice Centre
- [ ] Support model installation, selection, status and removal
- [ ] Add microphone streaming, partial/final transcripts and cancellation
- [ ] Show clear hardware, model, microphone and runtime errors
- [ ] Verify that offline recognition works without an internet connection

### Speech synthesis (TTS)
- [x] Add optional Piper British English voice-model download references
- [ ] Integrate Piper as a managed offline TTS runtime
- [ ] Support voice installation, voice switching, playback and interruption
- [ ] Make the British Executive/JARVIS-style voice profile configurable for local Piper voices
- [ ] Add offline playback tests and a real-device smoke test

### Existing voice experience
- [x] Browser speech synthesis with interrupt/cancel
- [x] Configurable JARVIS-style British voice profile with voice selection, rate/pitch controls and preview
- [x] Click-to-talk browser dictation where supported
- [x] Voice Centre cockpit, microphone visualiser and session telemetry

## Priority 3 — Finish the Vast.ai Cloud GPU Centre

- [x] Search on-demand GPU offers by GPU, VRAM and hourly price ceiling
- [x] Add confirmed instance rental, listing, start, stop and destroy controls
- [x] Deploy a selected public Hugging Face GGUF using a managed llama.cpp CUDA server
- [x] Route inference through a backend-managed SSH tunnel instead of exposing a public model port
- [x] Keep API keys and SSH private-key material on the backend and redact secrets from API responses
- [ ] Improve first-time SSH host-key verification and onboarding in the dashboard
- [ ] Improve deployment progress, timeout handling, recovery and actionable error messages
- [ ] Make compute, storage and bandwidth cost implications clear before and during use
- [ ] Test a real deployment with a user-configured Vast.ai API key and a verified host key
- [ ] Test reconnect, stop, destroy and cleanup behaviour against a real instance

Cloud GPU use must remain optional and require explicit confirmation before charges or destructive actions. Never imply a GPU has been rented unless a real deployment has been completed.

## Priority 4 — Secure and improve agents and skills

- [x] Create and run agent profiles and sequential workflows
- [x] Persist agent profiles, shared workflows, run history and reusable instruction-only skills
- [x] Draft skills for missing capabilities and require approval before activation
- [ ] Validate generated skills against a strict schema
- [ ] Add required tests, policy/security checks and sandboxed dry runs
- [ ] Run skills in an isolated, least-privilege sandbox with resource and time limits
- [ ] Show proposed permissions, data access, intended effects and test results before approval
- [ ] Add explicit agent permission scopes and controlled tool access
- [ ] Add multi-agent handoffs with bounded delegation and clear execution traces
- [ ] Add skill versioning, provenance, audit history, rollback and disable controls
- [ ] Prevent skills or agents from silently granting themselves permissions or changing approved skills

## Priority 5 — Add safe voice-command routing

- [ ] Route spoken requests to supported dashboard actions and workflows
- [ ] Add configurable command phrases and intent recognition
- [ ] Support navigation, playback controls and other low-risk actions
- [ ] Require explicit confirmation for consequential actions (including rentals, deletion and external actions)
- [ ] Show what the assistant understood and what action it intends to take
- [ ] Add tests for ambiguous commands, cancellations, denied actions and confirmation flows
- [ ] Evaluate optional wake-word support without requiring cloud services

## Priority 6 — Desktop application and releases

- [ ] Build a Tauri Linux desktop application
- [ ] Integrate backend/runtime lifecycle with desktop startup and shutdown
- [ ] Create Linux packaging and an installer
- [ ] Add signed/versioned release artifacts and update guidance
- [ ] Add CI builds and smoke tests for desktop packages
- [ ] Evaluate Windows desktop support after the Linux release path is stable

## Existing foundations — completed

### Dashboard and providers
- [x] Responsive dashboard shell and navigation
- [x] FastAPI backend and health endpoint
- [x] LM Studio, Ollama and OpenAI-compatible provider adapters
- [x] Unified provider selection, model discovery and chat API
- [x] Streaming chat and browser-persisted conversation history

### Model discovery and library
- [x] Hardware-aware local LLM recommendations using available PC specifications
- [x] Hugging Face GGUF repository/file discovery
- [x] Local GGUF downloads with progress and cancellation
- [x] Installed model inventory and deletion controls
- [x] SHA-256 verification when upstream metadata provides a trusted hash

### Workflows and dashboard experience
- [x] Visual workflow canvas with prompt, agent and output nodes
- [x] Sequential workflow execution and conditional branches
- [x] Live execution events, map and per-step trace
- [x] Persistent shared workflow definitions and run history
- [x] Full-screen AI Assistant and Voice Centre cockpit views
- [x] Automated backend and frontend checks in CI

## Delivery principles

1. **Local-first:** local chat and voice must not depend on a cloud account.
2. **Optional cloud:** cloud APIs and rented GPUs are opt-in and clearly identify costs and data leaving the device.
3. **Security before autonomy:** agents and generated skills receive no permissions by default; consequential actions require approval.
4. **Test before marking complete:** a feature is not complete merely because its code builds. Integration and practical smoke tests are required where applicable.
5. **No unverified claims:** rented resources, offline operation, hardware compatibility and release availability must be confirmed by real tests.
