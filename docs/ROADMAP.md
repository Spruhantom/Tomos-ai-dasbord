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
- [x] Streaming chat API and browser-persisted conversation history

## Milestone 3 — Voice-first assistant
- [ ] Streaming speech-to-text
- [x] Optional browser speech synthesis for AI replies with interrupt/cancel
- [x] Click-to-talk browser dictation with interruption of spoken replies
- [ ] Voice command intent routing with confirmation for consequential actions

## Milestone 4 — Workflow and agents
- [x] Linear visual workflow canvas with prompt, agent and output nodes
- [x] Sequential workflow execution API using each agent's assigned model
- [x] Agent profile creation, listing and deletion APIs
- [x] Direct agent task execution
- [x] Browser-local workflow definitions and run history
- [x] Drag-and-drop reordering on the linear workflow canvas
- [ ] Branching and conditional nodes
- [ ] Persistent shared agent/workflow storage
- [ ] Agent permission scopes, tool access and multi-agent handoffs

## Milestone 5 — Desktop and release
- [ ] Tauri Linux application
- [ ] Packaging and installer
- [ ] CI builds, tests and release artifacts
