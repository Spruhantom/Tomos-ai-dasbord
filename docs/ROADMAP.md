# Development roadmap

## Milestone 1 — Foundation
- [x] Initialise repository and project documentation
- [x] Create responsive dashboard shell
- [x] Add voice dictation using browser speech recognition where supported
- [x] Add FastAPI health endpoint
- [x] Add automated frontend build and backend API checks to CI

## Milestone 2 — Real AI conversations
- [x] LM Studio OpenAI-compatible adapter (model listing and chat completion client)
- [x] Wire LM Studio into FastAPI status, model discovery and chat endpoints
- [x] Add backend tests for LM Studio routes and request validation
- [ ] Shared provider interface and secure server-side configuration
- [ ] OpenAI-compatible cloud provider adapter
- [ ] Ollama local provider adapter
- [ ] Wire provider discovery and model selection into dashboard settings
- [ ] Streaming chat API and persistent conversation history
- [ ] Model selection and connection diagnostics in the UI

## Milestone 3 — Voice-first assistant
- [ ] Streaming speech-to-text
- [ ] Speech synthesis and interrupt playback
- [ ] Push-to-talk and configurable activation
- [ ] Voice command intent routing with confirmation for consequential actions

## Milestone 4 — Workflow and agents
- [ ] Visual node editor
- [ ] Workflow execution and run history
- [ ] Agent profiles, permissions and handoffs

## Milestone 5 — Desktop and release
- [ ] Tauri Linux application
- [ ] Packaging and installer
- [ ] CI builds, tests and release artifacts
