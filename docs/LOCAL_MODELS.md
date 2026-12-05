# Hardware-aware local LLM recommendations

The Models & Providers page includes **Find a model for this PC**.

## How it works

1. **Scan this PC** reads browser-visible details: logical CPU thread count, platform and (where browser privacy settings permit) the graphics renderer. Chromium's `navigator.deviceMemory` is only an approximate memory class, not a guaranteed reading of installed RAM.
2. Enter or correct installed system RAM and dedicated GPU VRAM. Browsers do not expose reliable GPU VRAM, and integrated/shared graphics memory should not be entered as dedicated VRAM.
3. **Find recommended local models** calls `POST /api/models/recommend`. The backend searches public Hugging Face Hub text-generation repositories, filters for GGUF model repositories, estimates parameter/quantisation memory needs and ranks candidates against the supplied memory budget.
4. Open the Hugging Face repository to inspect the model card, licence, exact quantisation files and runtime instructions before downloading.

## API

`POST /api/models/recommend`

Example request:

```json
{
  "ram_gb": 32,
  "vram_gb": 12,
  "cpu_cores": 12,
  "gpu_name": "Example GPU",
  "cpu_name": "Example CPU",
  "platform": "Linux x86_64"
}
```

The response includes model IDs, Hugging Face URLs, download popularity, parameter estimate, quantisation estimate, approximate memory requirement and a fit label.

## Limitations and safety

- Hardware data is browser-limited. System RAM may be unavailable or rounded; GPU VRAM is not exposed by standard browser APIs. Users should correct these values manually.
- Recommendations are estimates, not compatibility guarantees or performance benchmarks. Actual memory use varies with context length, KV cache, runtime, offload strategy, quantisation format and other running applications.
- Hugging Face is a large community catalogue. Search popularity does not guarantee model quality, safety, provenance or licence suitability. Review the publisher, model card, licence, files and any gated-access conditions before installing.
- The feature currently discovers and links to models; it does not download, install or execute model files. No Hugging Face token is required for public model search.
- The first iteration prioritises GGUF repositories that are commonly usable with llama.cpp-compatible runtimes. It does not yet validate every file-level quantisation or runtime compatibility.


## Local model downloads and library

After recommendations appear, select **Choose GGUF file** on a model card. TomOS queries the selected public Hugging Face repository for its root-level GGUF files and displays file sizes and upstream SHA-256 metadata where available. Choose one file to start downloading it.

The backend stores models under:

```text
~/.local/share/tomos-ai-command-centre/models/<owner>/<repository>/<filename>
```

Override the root with `TOMOS_MODELS_DIR`. The Local model downloads section displays active/completed downloads and installed files. Active downloads refresh progress automatically; they can be cancelled. Installed files can be deleted from this screen.

### Integrity and scope

- The backend only accepts an owner/repository ID and a plain root-level `.gguf` filename, and checks that the file is listed by the selected Hugging Face repository before starting a download.
- Downloads are limited to 100 GiB per file, written to a temporary file and atomically moved into the library after completion.
- When Hugging Face exposes an LFS SHA-256 digest, TomOS verifies it before making the file available. If no digest is provided, the downloaded file is not independently authenticated.
- Downloads are public-repository only in this iteration; private/gated repositories are not supported.
- The download manager is process-local for active task tracking. Completed files remain on disk across restarts and are rediscovered by the library view.
- Downloaded model files are data only. TomOS does not execute them, load them into a runtime, or automatically select them for chat. Runtime installation and model loading are follow-up work.
- Ensure the machine has enough disk space before downloading. The application does not yet implement disk-space preflight, pause/resume, or automatic cleanup of partial downloads after an abrupt process termination.


## Managed llama.cpp runtime

TomOS can launch a locally installed `llama-server` process for an installed GGUF model. Install llama.cpp separately using its official project instructions and make the `llama-server` executable available on `PATH`. Alternatively, set `TOMOS_LLAMA_SERVER` to the absolute path of that executable before starting the backend.

In Models & Providers, use **Load & start** beside an installed GGUF. TomOS starts one server at `127.0.0.1:8081` (override with `TOMOS_LLAMA_SERVER_PORT`) and exposes it as the **llama.cpp (TomOS managed)** provider. Select its model in the normal model selector and chat as usual, including streaming. Use **Stop local runtime** before switching models or deleting the active model.

Configuration:
- `TOMOS_LLAMA_SERVER`: optional absolute path to the llama-server executable; otherwise TomOS searches `PATH`.
- `TOMOS_LLAMA_SERVER_PORT`: optional loopback server port, default `8081`.
- `TOMOS_LLAMA_CONTEXT_SIZE`: context window passed to llama-server, default `4096`.
- `TOMOS_LLAMA_SERVER_URL`: optional OpenAI-compatible URL override for the chat adapter; normally leave the default loopback URL.

Security and operational notes:
- The server binds only to `127.0.0.1`; it is not exposed to the LAN.
- TomOS invokes the executable directly without a shell and does not accept arbitrary command-line arguments from the browser.
- Only a GGUF file already present inside the configured TomOS model library can be loaded.
- TomOS currently manages one local llama-server process at a time. GPU offload is requested with 99 layers; llama.cpp uses the installed build and available hardware.
- The runtime is not bundled or installed automatically. Install a trusted llama.cpp build for the host OS and architecture.
- Startup waits up to 90 seconds for the server health endpoint.
