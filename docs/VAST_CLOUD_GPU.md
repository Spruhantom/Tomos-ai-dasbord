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

The initial launch uses the documented PyTorch CUDA runtime image and a 40 GB disk by default. It provisions a GPU machine; it does **not yet** deploy a model-serving stack or connect the remote GPU to TomOS chat. Remote inference deployment and provider integration are a later milestone.

## API

- `GET /api/cloud/vast/status`
- `POST /api/cloud/vast/offers`
- `GET /api/cloud/vast/instances`
- `POST /api/cloud/vast/launch`
- `POST /api/cloud/vast/instance/start`
- `POST /api/cloud/vast/instance/stop`
- `DELETE /api/cloud/vast/instance`

All Vast API traffic is made server-side over HTTPS with bearer-token authentication. TomOS does not accept arbitrary Vast API URLs or arbitrary Docker images from the browser in this first version.

## References

- [Vast.ai REST API](https://vast.ai/developers/api)
- [Vast.ai API Hello World](https://docs.vast.ai/api-reference/hello-world)
