"""Small, server-side Vast.ai REST client. Credentials are read only from the backend environment."""
from __future__ import annotations
import os
from typing import Any
import httpx

BASE_URL = "https://console.vast.ai/api/v0"

class VastAIError(RuntimeError):
    pass

class VastAIClient:
    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = (api_key if api_key is not None else os.getenv("VAST_API_KEY", "")).strip()

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _headers(self) -> dict[str, str]:
        if not self.configured:
            raise VastAIError("Vast.ai is not configured. Set VAST_API_KEY in the backend environment and restart TomOS.")
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=25, follow_redirects=False) as client:
                response = await client.request(method, BASE_URL + path, headers=self._headers(), **kwargs)
        except httpx.HTTPError as exc:
            raise VastAIError(f"Could not reach Vast.ai: {exc}") from exc
        if response.status_code in (401, 403):
            raise VastAIError("Vast.ai rejected the API key. Check its validity and permissions.")
        if response.status_code == 429:
            raise VastAIError("Vast.ai rate limit reached. Wait a moment and retry.")
        if response.is_error:
            raise VastAIError(f"Vast.ai returned HTTP {response.status_code}: {response.text[:500]}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise VastAIError("Vast.ai returned an unexpected response.") from exc
        if isinstance(payload, dict) and payload.get("success") is False:
            raise VastAIError(str(payload.get("msg") or payload.get("error") or "Vast.ai request failed."))
        return payload if isinstance(payload, dict) else {"data": payload}

    async def search_offers(self, gpu_name: str = "", min_vram_gb: float = 0, max_hourly_usd: float = 2, limit: int = 20) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"verified": {"eq": True}, "rentable": {"eq": True}, "type": "ondemand", "order": [["dph_total", "asc"]], "limit": limit}
        if gpu_name.strip():
            query["gpu_name"] = {"eq": gpu_name.strip()[:80]}
        if min_vram_gb > 0:
            query["gpu_ram"] = {"gte": int(min_vram_gb * 1024)}
        if max_hourly_usd > 0:
            query["dph_total"] = {"lte": max_hourly_usd}
        payload = await self._request("POST", "/bundles/", json=query)
        offers = payload.get("offers", [])
        result = []
        for offer in offers if isinstance(offers, list) else []:
            if not isinstance(offer, dict):
                continue
            result.append({key: offer.get(key) for key in ("id", "gpu_name", "num_gpus", "gpu_ram", "cpu_cores", "cpu_ram", "disk_space", "dph_total", "dlperf", "reliability", "inet_down", "inet_up", "verified", "rentable", "geolocation")})
        return result

    async def list_instances(self) -> list[dict[str, Any]]:
        payload = await self._request("GET", "/instances/")
        instances = payload.get("instances", [])
        # Allowlist fields used by the UI and SSH tunnel. Never forward env, keys or tokens.
        safe_fields = ("id", "machine_id", "actual_status", "gpu_name", "num_gpus",
                       "gpu_ram", "cpu_cores", "cpu_ram", "dph_total", "disk_space",
                       "ssh_host", "ssh_port", "public_ipaddr", "ports", "label",
                       "reliability", "geolocation")
        return [{key: item.get(key) for key in safe_fields if key in item}
                for item in instances if isinstance(item, dict)] if isinstance(instances, list) else []

    async def launch_instance(self, offer_id: int, disk_gb: int = 40) -> dict[str, Any]:
        return await self._request("PUT", f"/asks/{offer_id}/", json={"image": "pytorch/pytorch:2.4.0-cuda12.4-cudnn9-runtime", "disk": disk_gb, "onstart": "nvidia-smi"})

    async def set_instance_state(self, instance_id: int, state: str) -> dict[str, Any]:
        if state not in ("running", "stopped"):
            raise ValueError("Instance state must be running or stopped.")
        return await self._request("PUT", f"/instances/{instance_id}/", json={"state": state})

    async def destroy_instance(self, instance_id: int) -> dict[str, Any]:
        return await self._request("DELETE", f"/instances/{instance_id}/")

    async def list_model_files(self, model_id: str) -> list[dict[str, Any]]:
        from app.model_manager import list_gguf_files
        result = await list_gguf_files(model_id)
        return result["files"]

    async def launch_inference_instance(self, offer_id: int, disk_gb: int, *, model_url: str, api_key: str, onstart: str) -> dict[str, Any]:
        if len(onstart) > 4000:
            raise VastAIError("Remote startup script exceeds the Vast.ai 4,048-character limit.")
        return await self._request("PUT", f"/asks/{offer_id}/", json={
            "image": "ghcr.io/ggml-org/llama.cpp:server-cuda",
            "disk": disk_gb,
            "runtype": "ssh_direct",
            "env": {"TOMOS_MODEL_URL": model_url, "TOMOS_API_KEY": api_key},
            "onstart": onstart,
            "label": "TomOS AI remote inference",
        })

    async def attach_ssh_key(self, instance_id: int, public_key: str) -> dict[str, Any]:
        return await self._request("POST", f"/instances/{instance_id}/ssh", json={"ssh_key": public_key})
