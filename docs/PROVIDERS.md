# AI model providers

All provider credentials and connections are managed by the backend. Do not put API keys in frontend variables or commit them to Git.

## Provider configuration

| Provider | Backend environment | Default endpoint |
|---|---|---|
| LM Studio | `LM_STUDIO_BASE_URL`, optional `LM_STUDIO_API_KEY` | `http://127.0.0.1:1234/v1` |
| Ollama | `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` |
| OpenAI | `OPENAI_API_KEY`, optional `OPENAI_BASE_URL` | `https://api.openai.com/v1` |

Example backend environment:

```bash
LM_STUDIO_BASE_URL=http://127.0.0.1:1234/v1
OLLAMA_BASE_URL=http://127.0.0.1:11434
OPENAI_API_KEY=
# Optional for an OpenAI-compatible service:
# OPENAI_BASE_URL=https://api.openai.com/v1
```

OpenAI appears unavailable until an API key is configured on the backend. The key is never sent to the browser. Chat history is currently stored in the browser's local storage on that device; it is not yet synchronised between devices. The adapter can target a compatible hosted service by changing `OPENAI_BASE_URL`.

## API

- `GET /api/providers` — connection state and model list for each provider.
- `POST /api/chat/stream` — unified server-sent-event token stream for all three providers.\n- `POST /api/chat` — unified non-streaming chat endpoint. Body includes `provider` (`lm-studio`, `ollama`, or `openai`), `model`, `messages`, and optional `temperature`.
- Existing `/api/providers/lm-studio/*` endpoints remain available.

Example:

```bash
curl -X POST http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"provider":"ollama","model":"llama3.2","messages":[{"role":"user","content":"Hello"}]}'
```

### LM Studio

Start LM Studio, load a model, then open **Developer → Local Server** and start the server.

### Ollama

Install Ollama, pull a model (for example `ollama pull llama3.2`), and ensure its service is running.

### Security and networking

For Docker, loopback addresses inside the backend container refer to the container, not the host. Configure a private address reachable from the backend. Do not expose local inference endpoints to untrusted networks. Configure cloud keys through your deployment's secret/environment manager, not source control.


## Voice and conversation storage

The web assistant streams model output to the chat and stores the most recent 100 messages in that browser's local storage. This history is local to the browser/device and has no server-side synchronisation yet. Optional spoken replies use the browser's speech synthesis engine with an English (UK) voice preference; starting microphone dictation or turning spoken replies off interrupts playback.


## Workflows and AI agents

The first workflow builder supports a safe, sequential chain of **prompt**, **agent**, and **output** steps. Reorder steps, edit prompt text, select a specialist agent, provide a starting task, and run the workflow. Agent steps use the provider and model saved on that agent profile. The API rejects duplicate node IDs, unknown agents and empty prompt steps.

Agent profiles have a name, specialist role, instructions, and an assigned provider/model. Agents can be run directly with a task. Current agent execution is model-only: agents do not have arbitrary shell, filesystem, browser, or external tool permissions.

### Workspace API

- `GET /api/agents` — list agent profiles.
- `POST /api/agents` — create an agent profile.
- `DELETE /api/agents/{agent_id}` — delete an agent profile.
- `POST /api/agents/{agent_id}/run` — run a task using the agent's assigned model.
- `POST /api/workflows/run` — execute a sequential workflow.

**Early-access storage limitation:** agent profiles currently live in backend process memory and are lost when the API process restarts. Workflow definitions and recent run history are saved in the browser's local storage on that device. They are not yet synchronised across users or devices. Persistent storage, drag-and-drop graph editing, branches, permission scopes and agent handoffs remain planned work.
