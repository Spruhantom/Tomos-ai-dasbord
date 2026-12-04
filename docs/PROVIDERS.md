# AI model providers

Provider connections run through the backend. Keep API keys and local server credentials on the backend; never place them in frontend environment variables or commit them.

## LM Studio

The backend now exposes these endpoints for the configured LM Studio Local Server:

- `GET /api/providers/lm-studio/status` — reports connection state and the number of available models.
- `GET /api/providers/lm-studio/models` — lists models exposed by LM Studio.
- `POST /api/providers/lm-studio/chat` — sends a non-streaming chat completion to a selected model.

Start LM Studio, load a model, then open **Developer → Local Server** and start the server.

Default configuration:

```bash
LM_STUDIO_BASE_URL=http://127.0.0.1:1234/v1
# Optional; set only if API authentication is enabled.
LM_STUDIO_API_KEY=
```

Example chat request:

```bash
curl -X POST http://localhost:8000/api/providers/lm-studio/chat \
  -H 'Content-Type: application/json' \
  -d '{"model":"your-loaded-model","messages":[{"role":"user","content":"Hello"}]}'
```

The model identifier must match one returned by the models endpoint. The API currently uses non-streaming responses; token streaming and UI model selection are planned next.

For Docker, `127.0.0.1` inside the backend container refers to that container, not the host. Configure a reachable private host/container address. Do not expose the local inference server to untrusted networks.

## Planned providers

Ollama and cloud providers will use the same future provider interface while retaining provider-specific authentication and transport.
