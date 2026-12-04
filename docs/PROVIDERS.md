# AI model providers

The Command Centre is designed to support cloud and local models through provider adapters in the backend. Provider credentials and local server addresses must remain server-side; do not put secrets in frontend environment variables or commit them.

## LM Studio

LM Studio is supported through its OpenAI-compatible Local Server API.

1. Install and open LM Studio.
2. Download/load a model.
3. Open **Developer → Local Server** and start the server.
4. The default API base URL is `http://127.0.0.1:1234/v1`.
5. Configure the backend environment if needed:

```bash
LM_STUDIO_BASE_URL=http://127.0.0.1:1234/v1
# Optional; only set this if API authentication is enabled in LM Studio.
LM_STUDIO_API_KEY=
```

The backend adapter supports listing available models and non-streaming chat completions. Streaming transport and dashboard model selection will be wired in the next provider/API milestone.

For Docker deployments, remember that `127.0.0.1` inside the backend container refers to that container, not the host. Configure a reachable host address or a private container network endpoint. Only expose the LM Studio server to trusted networks.

## Ollama

Ollama remains a separate local provider integration. Its native API differs from LM Studio's OpenAI-compatible endpoint, so it will have its own adapter while sharing the same provider interface.
