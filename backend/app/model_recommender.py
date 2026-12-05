"""Hardware-aware discovery of downloadable GGUF language models from Hugging Face."""
from __future__ import annotations

import re

import httpx

HF_MODELS_API = "https://huggingface.co/api/models"
SEARCH_TERMS = ("GGUF", "Qwen GGUF", "Llama GGUF", "Gemma GGUF", "Mistral GGUF")


def _parameter_billions(model_id: str, tags: list[str]) -> float | None:
    text = " ".join([model_id, *tags])
    patterns = [
        r"(?<![\d.])(\d+(?:\.\d+)?)\s*[bB](?![a-z])",
        r"[-_/](\d+(?:\.\d+)?)[bB](?:[-_/]|$)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return float(match.group(1))
    return None


def _quant_bits(model_id: str, tags: list[str]) -> float:
    text = " ".join([model_id, *tags]).upper()
    match = re.search(r"Q([234568])(?:_K(?:_[MS])?|_[0-9A-Z]+)?", text)
    if match:
        return float(match.group(1))
    if "IQ" in text:
        return 3.5
    if "F16" in text or "FP16" in text:
        return 16.0
    return 4.5  # conservative default for community GGUF repositories


def estimate_model_memory_gb(parameters_b: float, quant_bits: float) -> float:
    # Weights plus a 25% allowance for runtime/context/KV-cache overhead.
    return round((parameters_b * quant_bits / 8) * 1.25 + 0.7, 1)


def _score_model(model: dict, ram_gb: float, vram_gb: float | None, cpu_cores: int) -> dict | None:
    model_id = model.get("id") or ""
    tags = model.get("tags") or []
    if not model_id or not (model_id.lower().endswith("gguf") or "gguf" in " ".join(tags).lower()
                            or "gguf" in model_id.lower()):
        return None
    parameters = _parameter_billions(model_id, tags)
    if parameters is None:
        return None
    bits = _quant_bits(model_id, tags)
    memory = estimate_model_memory_gb(parameters, bits)
    # Leave memory for the OS and other applications rather than consuming all installed RAM.
    usable_ram = max(1.0, ram_gb * 0.72)
    gpu_fit = vram_gb is not None and vram_gb > 0 and memory <= vram_gb * 0.88
    system_fit = memory <= usable_ram
    if gpu_fit:
        fit = "Good GPU fit"
        score = 100 + min(15, (vram_gb - memory) * 2)
    elif system_fit:
        fit = "Fits system RAM"
        score = 70 + min(15, (usable_ram - memory) * 1.5)
    elif memory <= ram_gb * 0.92:
        fit = "Tight memory fit"
        score = 35
    else:
        fit = "Too large for detected RAM"
        score = 0
    if cpu_cores < 4 and not gpu_fit:
        score -= 8
    quant = f"Q{bits:g}" if bits.is_integer() else f"~{bits:g}-bit"
    return {
        "id": model_id,
        "url": f"https://huggingface.co/{model_id}",
        "downloads": model.get("downloads", 0),
        "likes": model.get("likes", 0),
        "parameters_b": parameters,
        "quantisation": quant,
        "estimated_memory_gb": memory,
        "fit": fit,
        "score": round(score, 1),
        "gated": bool(model.get("gated", False)),
    }


async def recommend_huggingface_models(profile: dict) -> list[dict]:
    params_base = {
        "pipeline_tag": "text-generation",
        "sort": "downloads",
        "direction": "-1",
        "limit": 40,
        "gated": "false",
    }
    headers = {"User-Agent": "TomOS-AI-Command-Centre/0.1"}
    async with httpx.AsyncClient(timeout=18.0, follow_redirects=True, headers=headers) as client:
        gathered: dict[str, dict] = {}
        for term in SEARCH_TERMS:
            response = await client.get(HF_MODELS_API, params={**params_base, "search": term})
            response.raise_for_status()
            for model in response.json():
                model_id = model.get("id", "")
                if model_id:
                    gathered[model_id] = model
    ranked = [
        item for model in gathered.values()
        if (item := _score_model(model, profile["ram_gb"], profile.get("vram_gb"), profile["cpu_cores"]))
    ]
    ranked.sort(key=lambda item: (item["score"], item["downloads"]), reverse=True)
    return ranked[:15]
