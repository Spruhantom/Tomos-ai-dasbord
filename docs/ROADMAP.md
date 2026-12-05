# Development roadmap

## Milestone 1 — Foundation
- [x] Initialise repository and project documentation
- [x] Create responsive dashboard shell
- [x] Add voice dictation using browser speech recognition where supported
- [x] Add FastAPI health endpoint
- [x] Add automated frontend build and backend API checks to CI

## Milestone 2 — Real AI conversations
- [x] LM Studio OpenAI-compatible adapter and endpoints
- [x] Ollama local provider adapter and unified model discovery
- [x] OpenAI cloud provider adapter with backend-only API key
- [x] Shared provider selection and unified chat API
- [x] LM Studio model discovery and selection UI
- [x] Multi-provider selection UI and model-aware chat UX
- [x] Hardware-aware local LLM discovery: scan browser-visible PC specs, adjust RAM/VRAM and rank Hugging Face GGUF models
- [x] Browse GGUF files in a selected Hugging Face repository
- [x] Download GGUF files into the local model library with SHA-256 verification when upstream metadata provides it
- [x] Show download progress, cancel active downloads, list installed model files and delete local files
- [ ] Load installed models into a managed llama.cpp-compatible runtime and expose them as chat providers
- [x] Streaming chat API and browser-persisted conversation history

## Milestone 2.5 — Cloud GPU integration
- [x] Add optional Vast.ai API connectivity with backend-only bearer-token configuration
- [x] Search verified, rentable on-demand GPU offers with VRAM and hourly price filters
- [x] Require explicit confirmation and re-check the price ceiling before provisioning
- [x] List, start, stop and destroy Vast.ai instances with explicit confirmation
- [x] Deploy a managed llama.cpp CUDA server from a selected public GGUF repository on a new Vast.ai GPU instance\n- [x] Keep the inference listener private and route backend chat traffic through an SSH port-forward\n- [x] Expose a ready Vast.ai runtime as a selectable provider in unified chat\n- [ ] Add user-facing SSH host-key trust onboarding and reconnect recovery after backend restarts

## Milestone 3 — Voice-first assistant
- [x] Add a downloadable catalogue of optional offline speech engines/models (Moonshine Voice, Whisper.cpp Tiny and VOSK Small)
- [ ] Integrate a selectable local streaming speech-to-text runtime into the Voice Centre
- [x] Optional browser speech synthesis for AI replies with interrupt/cancel
- [x] Configurable JARVIS-style British voice profile with voice selection, rate/pitch controls and preview
- [x] Add optional Piper British English voice-model download links
- [ ] Integrate Piper as a managed offline TTS runtime with model installation, voice switching and playback
- [x] Click-to-talk browser dictation with interruption of spoken replies
- [x] Explain unsupported browsers, blocked microphone access, missing devices, no-speech and recognition-service errors in the cockpit
- [x] Animated holographic AI core with standby, online, listening and thinking states
- [x] Dedicated full-screen AI Assistant and Voice Centre cockpit views
- [x] Live microphone-level visualiser driven by a Web Audio analyser, session telemetry and conversation controls
- [ ] Voice command intent routing with confirmation for consequential actions

## Milestone 4 — Workflow and agents
- [x] Linear visual workflow canvas with prompt, agent and output nodes
- [x] Sequential workflow execution API using each agent's assigned model
- [x] Agent profile creation, listing and deletion APIs
- [x] Direct agent task execution
- [x] Browser-local workflow definitions and run history
- [x] Drag-and-drop reordering on the linear workflow canvas
- [x] Conditional branch nodes with deterministic text matching, true/false routing and explicit end-of-branch steps
- [x] Workflow execution trace UI with per-step duration, output inspection and branch decision details
- [x] Server-sent events for live node-started, node-completed, workflow-completed and error events
- [x] Live workflow execution map with animated active node/connector states and highlighted branch destination
- [x] Drag-and-drop node ordering and direct TRUE/FALSE branch destination editing in the visual map
- [x] Surface failed nodes in the execution map and trace when a step raises an error
- [x] Persistent SQLite storage for agent profiles
- [x] Persistent shared workflow definitions and run history using the backend SQLite workspace
- [x] Persistent SQLite registry for reusable instruction-only agent skills
- [x] AI-generated skill draft endpoint for missing capabilities, pending explicit approval
- [ ] Skill validation pipeline: schema checks, tests, sandboxed dry runs and security review
- [x] Explicit user approval required before activating a generated skill (no tool permissions are granted)
- [x] Skills workspace UI to draft, review and approve generated skills
- [x] Assign approved skills to agents and include them in agent/workflow model context
- [ ] Agent permission scopes, tool access and multi-agent handoffs

## Milestone 5 — Self-extending agent skills
- [x] Assess assigned tasks for missing capabilities and offer an instruction-only skill draft for approval
- [x] Ask the selected AI model to draft a structured, instruction-only skill specification from task requirements
- [ ] Validate generated skills against a defined schema, required tests and policy/security checks
- [ ] Run generated skills in an isolated, least-privilege sandbox with resource limits
- [ ] Show the proposed skill, permissions, test results and intended effects for user review
- [ ] Require explicit approval before saving, activating or allowing a generated skill to access tools/data
- [ ] Add skill versioning, provenance, audit history, rollback and disable controls
- [ ] Reuse approved skills across agents; do not silently rewrite or self-grant permissions to existing skills

## Milestone 6 — Desktop and release
- [ ] Tauri Linux application
- [ ] Packaging and installer
- [ ] CI builds, tests and release artifacts
