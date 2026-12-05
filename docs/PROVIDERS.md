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
- `POST /api/chat/stream` — unified server-sent-event token stream for all three providers.
- `POST /api/chat` — unified non-streaming chat endpoint. Body includes `provider` (`lm-studio`, `ollama`, or `openai`), `model`, `messages`, and optional `temperature`.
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

The workflow builder supports **prompt**, **agent**, **output**, **condition branch**, and **end branch** steps. A condition checks whether the latest workflow text contains a configured phrase (case-insensitive), then routes execution to the true or false target. Leave a target on “Next step” to continue in canvas order. Add an End branch node at the end of each alternative path so execution does not fall through into the other path. Cycles, duplicate node IDs, unknown branch targets, unknown agents and empty prompt steps are rejected. Branch checks are deterministic and do not call an AI model.

Agent profiles have a name, specialist role, instructions, and an assigned provider/model. Agents can be run directly with a task. Current agent execution is model-only: agents do not have arbitrary shell, filesystem, browser, or external tool permissions.

### Workspace API

- `GET /api/agents` — list agent profiles.
- `POST /api/agents` — create an agent profile.
- `DELETE /api/agents/{agent_id}` — delete an agent profile.
- `POST /api/agents/{agent_id}/run` — run a task using the agent's assigned model.
- `GET /api/workspace/workflows` — list saved workflow definitions.
- `POST /api/workspace/workflows` — create or update a workflow definition.
- `DELETE /api/workspace/workflows/{workflow_id}` — delete a saved workflow and its run history.
- `GET /api/workspace/workflows/runs` — list recent execution history (optionally filter by `workflow_id`).
- `POST /api/workspace/workflows/{workflow_id}/run` — execute and persist a workflow run.
- `POST /api/workspace/workflows/{workflow_id}/run/stream` — execute and persist a workflow while streaming `node_started`, `node_completed`, `completed` or `error` events as server-sent events.
- `POST /api/workflows/run` — legacy stateless execution endpoint.

**Storage status:** agent profiles are now persisted in SQLite and survive API restarts. Set `TOMOS_AGENTS_DB` to choose the database file, or use `TOMOS_DATA_DIR` to change the default data directory. Workflow definitions and execution history are now persisted in the backend SQLite workspace and are shared by clients connected to the same backend. The workflow builder automatically saves edits, lets you switch between saved workflows, and reloads recent runs from the API. Set `TOMOS_WORKFLOWS_DB` to choose the database file, or use `TOMOS_DATA_DIR` to change the default data directory. Permission scopes and agent handoffs remain planned work.


## Self-extending agent skills

The first self-extending skill workflow is implemented for **instruction-only** skills:

1. **Assess:** `POST /api/agents/{agent_id}/prepare` asks the agent's assigned model whether the task is ready, can use an approved skill, or needs a new capability.
2. **Reuse:** if the model selects an existing approved skill, the backend verifies that it is active and assigns it to the agent.
3. **Draft:** if a capability is missing, the assigned model drafts a structured skill with a name, description and instructions.
4. **Review:** drafts are stored in SQLite with `pending` status and displayed in the Skills workspace.
5. **Approve:** `POST /api/skills/{skill_id}/approve` activates the skill. When called with `{"agent_id":"..." }`, it also assigns that skill to the requesting agent.
6. **Use:** approved skill instructions are included in the agent and workflow model context.

Other skill endpoints:
- `GET /api/skills` — list pending and approved skills.
- `POST /api/skills/draft` — manually generate a draft from a task description.
- `DELETE /api/skills/{skill_id}` — remove a skill.

The registry is persisted in SQLite. Configure `TOMOS_SKILLS_DB` to choose its database file, or `TOMOS_DATA_DIR` to choose the default data directory.

**Current limitations:** capability assessment relies on the assigned model's judgement; it is not a deterministic guarantee that the agent has identified every gap. Generated skills are plain model instructions, not executable plugins. There is no sandbox, generated-code execution, automated skill test harness, permission grant system, version history or audit trail yet. Explicit approval is required before a draft becomes active. Agents do not gain shell, filesystem, browser, network or credential access through a skill.


## Workflow execution trace

Workflow run responses include an ordered `nodes` trace. Each completed step records its node ID, type, status, output and measured duration in milliseconds. Conditional branch entries additionally record the matched condition and selected next node. The workflow builder uses the streaming endpoint to show the active node and update the trace as each step completes. The non-streaming endpoint remains available for clients that prefer a single response.


## Workflow graph

The workflow builder renders an execution map from the configured node order. Node states update from streamed `node_started`, `node_completed` and `node_failed` events. Branch nodes display their true and false destinations, with the selected destination highlighted once the branch decision arrives. This is a visual representation of the configured control flow, not a free-form drag-and-drop graph editor.


## Drag-and-drop workflow designer

The workflow execution map also acts as an editor: drag a node card to change its execution order, or choose explicit TRUE and FALSE destinations on a branch card to connect it to another node. The node editor and execution map share the same workflow state, so edits autosave with the workflow. Branch targets are validated by the backend when the workflow is run; cycles are rejected rather than executed.


## Generated-skill validation gate

Generated skills are currently **instruction-only text**. Before a draft is saved, TomOS validates its required text fields and runs deterministic policy checks for obvious destructive command content, credential/secret exfiltration, safety-control bypasses and attempts to self-grant privileged tool access. A blocked draft is rejected with a validation error. Safe drafts remain pending until a user explicitly approves them, and the same checks run again at approval time.

The skills API includes a `validation` report with the check names, findings, status and an explicit `executable_code_run: false` indicator. These checks are a conservative first-pass filter, not a complete security proof: they can miss obfuscated or indirect instructions and may need refinement as the skill format evolves.

**No generated skill code is executed.** The next security milestone is a documented sandbox threat model covering process isolation, filesystem scope, network egress, credentials, CPU/memory/time limits, cancellation and auditability. Do not enable executable skills until that design has been independently reviewed and tested.
