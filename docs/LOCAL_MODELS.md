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
