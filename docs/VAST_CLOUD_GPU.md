# Vast.ai Cloud GPU Centre

TomOS includes an optional Vast.ai marketplace integration. It is disabled until the backend has a Vast API key.

## Configure

Create a Vast.ai API key in the [Vast.ai console](https://cloud.vast.ai/), then set it only in the backend process environment:

```bash
export VAST_API_KEY="your-vast-api-key"
```

Restart the FastAPI backend. Do not put the key in frontend environment variables, browser storage, source control, logs, or chat messages. The dashboard only receives a configured/not-configured status; the key is never returned by the API.

## Current features

- Search verified, rentable, on-demand offers by GPU name, minimum GPU memory and maximum hourly USD price.
- View offer GPU/CPU/memory, reliability and hourly price information.
- Launch a selected offer only after a browser confirmation and a backend confirmation flag. The backend re-checks that the offer remains available under the confirmed price ceiling before renting.
- List instances and explicitly start, stop or destroy them.
- Destroy is a separate confirmed action. Stopping an instance can halt compute billing while disk/storage charges continue. Destroy an instance when finished to end ongoing instance billing; check Vast.ai's current billing terms before use.

The dashboard can also deploy a public Hugging Face GGUF file to a new GPU instance using the `ghcr.io/ggml-org/llama.cpp:server-cuda` image. It downloads the selected model, starts llama.cpp with an instance-specific API key, and listens only on the instance loopback interface. TomOS creates an SSH port-forward and connects the runtime to the normal chat provider list; no model-serving port is exposed publicly. The selected file must fit the configured instance disk with at least 10 GB of headroom. Generic GPU rentals remain available separately.

## API

- `GET /api/cloud/vast/status`
- `POST /api/cloud/vast/offers`
- `GET /api/cloud/vast/instances`
- `POST /api/cloud/vast/launch` (generic GPU instance)\n- `POST /api/cloud/vast/deploy` (launch GPU + deploy GGUF inference)\n- `GET /api/cloud/vast/runtime` (deployment status)
- `POST /api/cloud/vast/instance/start`
- `POST /api/cloud/vast/instance/stop`
- `DELETE /api/cloud/vast/instance`

All Vast API traffic is made server-side over HTTPS with bearer-token authentication. TomOS does not accept arbitrary Vast API URLs, Docker images or startup commands from the browser. Remote inference traffic uses an SSH tunnel, not an unauthenticated public model port. The SSH private key and runtime API token are kept in the backend data directory with restrictive file permissions; neither is returned to the browser. The SSH server host key must be trusted in the backend user's `~/.ssh/known_hosts` (or the path set by `TOMOS_VAST_KNOWN_HOSTS`) before the tunnel can connect. The dashboard shows the mapped SSH host and port. From the same machine running the backend, connect once with `ssh -p PORT root@HOST`, compare the displayed host-key fingerprint against the instance/provider information available through Vast.ai, and only then accept it. Do not blindly trust an unknown host key. The backend SSH private key is attached to the instance automatically; this first manual connection is only to establish host-key trust.

## Runtime requirements\n\n- The backend installs the `asyncssh` Python dependency.\n- The Vast.ai instance must provide SSH direct connectivity.\n- The backend host must be able to reach the mapped SSH host/port.\n- Trust the SSH host key manually on the backend host before TomOS opens the tunnel; this is a deliberate first-connection security check.\n- Add and verify the instance SSH host key in the backend user's known-hosts file before use.\n- Model downloads can be large and incur bandwidth charges; GPU compute and disk charges start when the instance is provisioned.\n- Stopping the instance disconnects the tunnel. Destroying it removes the managed runtime record.\n\n## References

- [Vast.ai REST API](https://vast.ai/developers/api)
- [Vast.ai API Hello World](https://docs.vast.ai/api-reference/hello-world)
