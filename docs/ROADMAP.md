# Development roadmap

## Version strategy

- **Version 1 (active):** continue improving the existing product, prioritising Linux installation, reliability, security, AI workflows and the Linux desktop experience.
- **Windows during Version 1:** no new Windows platform features or Windows-specific sandbox expansion. Existing Windows code and documentation are retained; this does not remove already implemented functionality.
- **Version 2 (future):** begin a dedicated Windows development workstream alongside continued Linux support, including installer/packaging improvements, native integration, CI coverage and a stronger Windows sandbox boundary.
- Keep Version 1 changes separate from future Version 2 platform work. Do not describe the project as Linux-only permanently.

## Milestone 1 — Foundation
- [x] Initialise repository and project documentation
- [x] Create responsive dashboard shell
- [x] Add voice dictation using browser speech recognition where supported
- [x] Add FastAPI health endpoint
- [x] Add automated frontend build and backend API checks to CI
- [x] Add Linux installer smoke tests for syntax, help, prerequisite-only check, invalid options, clean fast-forward upgrades and dirty-checkout rejection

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
- [x] Preserve partial GGUF downloads across cancellation/restart and resume with HTTP byte-range validation
- [x] Add local provider/storage health reporting and resumable download controls
- [x] Start/stop a managed llama.cpp server for installed GGUF models and expose it as a streaming chat provider (host runtime installed separately)
- [x] Streaming chat API and browser-persisted conversation history

## Milestone 3 — Voice-first assistant
- [x] Add a downloadable catalogue of optional offline speech engines/models (Moonshine Voice, Whisper.cpp Tiny and VOSK Small)
- [x] Integrate selectable local Moonshine Tiny Streaming speech recognition in the Voice Centre using browser WebAssembly
- [x] Optional browser speech synthesis for AI replies with interrupt/cancel
- [x] Configurable JARVIS-style British voice profile with voice selection, rate/pitch controls and preview
- [x] Add optional Piper British English voice-model download links
- [x] Add managed Piper CLI discovery, installed voice catalogue and local WAV synthesis API
- [x] Add Voice Centre Piper output selection, installed voice switching and playback
- [x] Add pinned Piper voice catalogue with allow-listed HTTPS downloads
- [x] Verify model SHA-256 and upstream config checksum before atomic installation
- [x] Show download progress, installed state and remove action in Voice Centre
- [x] Click-to-talk browser dictation with interruption of spoken replies
- [x] Explain unsupported browsers, blocked microphone access, missing devices, no-speech and recognition-service errors in the cockpit
- [x] Animated holographic AI core with standby, online, listening and thinking states
- [x] Dedicated full-screen AI Assistant and Voice Centre cockpit views
- [x] Live microphone-level visualiser driven by a Web Audio analyser, session telemetry and conversation controls
- [ ] Voice command intent routing with confirmation for consequential actions

## Milestone 4 — Workflow and agents
- [x] Add durable autonomous coding runs with bounded 2–8 step outlines and restart-safe progress
- [x] Generate one focused implementation plan per step and require successful, explicitly approved patch application before advancing
- [x] Surface multi-step progress and next-step controls in the Coding Workspace UI
- [x] Add supervised tool requests for allowlisted sandbox checks, with per-request approval/rejection, persistent evidence and model inspection of results
- [x] Add bounded supervised failure recovery: analyse failed checks, persist proposed fixes, require complete patch approval and separate test approval, inspect reruns and stop after three failed verification attempts
- [x] Validate recovery approval/retry guards, duplicate-start protection, real Linux sandbox red/green checks and explicit patch rollback in CI
- [x] Add an explicit Linux installer option to provision bubblewrap/libseccomp and enable sandbox mode; keep normal installs sandbox-disabled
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
- [ ] Skill validation pipeline: schema checks, required tests, sandboxed dry runs and full policy/security review
- [x] Deterministic instruction-only security gate: reject obvious command execution, credential exfiltration, safety bypass and self-granted privileged access; expose validation findings and re-check before approval
- [ ] Design and implement isolated, least-privilege skill execution only after a separate sandbox threat model and resource/network boundary review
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

## Milestone 6 — Conversation memory vault
- [x] Add a local SQLite text vault for user-approved notes and conversation excerpts
- [x] Add searchable, editable, categorised memories with tags and source references
- [x] Add Markdown export and deletion controls
- [x] Add opt-in relevant-memory retrieval for chat context; off by default and visibly disclosed for cloud providers
- [x] Add AI-generated memory suggestions from the selected model, with explicit save/dismiss approval before anything enters the vault
- [ ] Add memory deduplication, confidence scoring and expiry/review controls
- [ ] Add stronger local vault encryption and backup/restore options

## Milestone 7 — Optional Heretic model tools
- [x] Add an off-by-default Heretic integration toggle and CLI detection
- [x] Provide model-ID command preparation and installation guidance without bundling Heretic
- [ ] Add managed interactive execution, progress/cancellation and result import after a cross-platform terminal/process design is validated
- [ ] Add hardware preflight, model compatibility checks, output isolation and before/after evaluation
- [ ] Review AGPL-3.0-or-later obligations before any distribution or tighter code integration

## Milestone 8 — Agentic coding workspace (core product feature)
- [x] Add a dedicated Coding Workspace to the main dashboard navigation
- [x] Connect and clone GitHub repositories into isolated local workspaces
- [x] Browse and inspect source files with workspace path and symlink protections
- [x] Generate structured coding plans and proposed file edits using the selected local or cloud model
- [x] Require explicit approval before applying model-generated edits; create rollback backups
- [x] Add patch-based complete-file previews with independent per-file approval and pending unapproved edits
- [x] Add allowlisted, user-approved build/test commands and AI diff review
- [x] Add Git status, feature branch creation and selected-file commits
- [x] Add GitHub push and pull-request creation using a backend-only GitHub token
- [ ] Re-enable optional REA (Reverse Engineer Anything) analysis only after its CLI/MCP execution is integrated and tested inside the sandbox
- [x] Add background coding-check jobs with live progress updates, cancellation and persistent SQLite history
- [x] Record job heartbeats, failure categories, retry attempt numbers and retry lineage for interrupted-job recovery
- [x] Persist resumable agent-session task context, selected files, event history and checkpoints for manual restoration after restart
- [x] Add specialist-agent handoffs for research, architecture and QA/security review
- [x] Add initial Linux bubblewrap sandbox for approved coding checks; fail closed when disabled or unavailable, with no network, workspace-only writes, resource limits and audit log
- [x] Probe namespace support before reporting the sandbox as available; reject symlinked workspace paths
- [x] Expose actionable Linux sandbox diagnostics for bubblewrap, namespaces, cgroup v2, seccomp and curated runtimes
- [x] Preflight audit-log writability before starting an untrusted process
- [x] Add optional delegated cgroup v2 per-execution memory, CPU and PID quotas; support mandatory cgroup mode
- [x] Add opt-in real bubblewrap/seccomp integration tests to Linux CI (skips when runner namespace policy prevents execution)
- [x] Add optional libseccomp deny-list filtering applied by bubblewrap after namespace setup
- [x] Add curated executable runtime profiles with manifest validation and read-only mounts
- [x] Require deterministic SHA-256 tree digests for full rootfs profiles; reject mismatches, symlinks and special files
- [x] Verify full rootfs manifests with trusted Ed25519 public keys before mounting
- [x] Add deterministic packaging from digest-pinned OCI images, CycloneDX SBOM generation and GitHub build-provenance attestations
- [x] Rotate HMAC-chained audit logs and support external HTTPS integrity anchoring
- [x] Run coding checks from immutable source snapshots with separate writable output directories
- [x] Add opt-in Windows restricted-token and Job Object execution with source/output integrity labels
- [ ] (Version 2) Add Windows network isolation and AppContainer profiles; validate under production service-account policies
- [ ] Add broader terminal support through a disposable sandbox with network, filesystem and resource controls
- [ ] Add patch-based diffs, per-hunk approval and conflict-aware rollback
- [ ] Add private-repository credential onboarding and fine-grained GitHub App permissions
- [ ] Expand REA MCP tool discovery and pass retained REA Evidence directly into coding-agent context

## Milestone 9 — Desktop and release
- [ ] Tauri Linux application
- [x] Maintain source installers for Linux and Windows, including clean fast-forward upgrade checks
- [ ] Native desktop packaging and signed release installers
- [ ] CI builds, tests and release artifacts

## Deferred features
- [ ] Cloud GPU hiring and remote inference (Vast.ai): intentionally deferred and not part of the enabled application. Keep PR #8 unmerged until this feature is explicitly reconsidered and its conflicts, security review and live deployment checks are completed.
