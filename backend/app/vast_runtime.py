"""Managed Vast.ai llama.cpp deployment with an SSH-only private inference tunnel."""
from __future__ import annotations

import asyncio
import os
import re
import sqlite3
import stat
import time
from urllib.parse import quote
from pathlib import Path
from typing import Any

import asyncssh
import httpx

from app.providers.openai_compatible import OpenAIProvider

DATA_DIR = Path(os.getenv("TOMOS_DATA_DIR", Path.home() / ".local/share/tomos-ai-command-centre")).expanduser()
DB_PATH = Path(os.getenv("TOMOS_VAST_RUNTIME_DB", DATA_DIR / "vast-runtime.sqlite3"))
KEY_PATH = Path(os.getenv("TOMOS_VAST_SSH_KEY", DATA_DIR / "vast-runtime-ed25519"))
LOCAL_PORT = int(os.getenv("TOMOS_VAST_LOCAL_PORT", "18765"))
REMOTE_PORT = 8000
MODEL_ALIAS = "tomos-cloud-model"


class RuntimeErrorSafe(RuntimeError):
    pass


def _safe_model_id(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*", value or ""):
        raise ValueError("Use a valid public Hugging Face owner/model repository ID.")
    return value


def _safe_filename(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,230}\.gguf", value or "", re.IGNORECASE):
        raise ValueError("Choose a single GGUF filename from the selected public Hugging Face repository.")
    return value


def build_onstart_script() -> str:
    # The model URL is supplied as an environment variable, never interpolated into shell code.
    return """#!/bin/bash
set -euo pipefail
command -v curl >/dev/null 2>&1 || (apt-get update && apt-get install -y curl ca-certificates)
mkdir -p /workspace/tomos
curl --fail --location --retry 5 --retry-all-errors --output /workspace/tomos/model.gguf "$TOMOS_MODEL_URL"
nohup llama-server --model /workspace/tomos/model.gguf --host 127.0.0.1 --port 8000 --api-key "$TOMOS_API_KEY" --alias tomos-cloud-model --n-gpu-layers 99 --ctx-size 8192 > /workspace/tomos/llama-server.log 2>&1 &
"""


class RuntimeStore:
    def __init__(self, path: Path = DB_PATH) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connect().close()
        self._initialise()
        try:
            os.chmod(self.path, stat.S_IRUSR | stat.S_IWUSR)
        except OSError:
            pass

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _initialise(self) -> None:
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS deployment (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                instance_id INTEGER NOT NULL, model_id TEXT NOT NULL, filename TEXT NOT NULL,
                api_key TEXT NOT NULL, status TEXT NOT NULL, error TEXT,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")

    def save(self, *, instance_id: int, model_id: str, filename: str, api_key: str, status: str) -> None:
        self._initialise()
        with self._connect() as db:
            db.execute("""INSERT INTO deployment(singleton,instance_id,model_id,filename,api_key,status,error)
                VALUES(1,?,?,?,?,?,NULL) ON CONFLICT(singleton) DO UPDATE SET
                instance_id=excluded.instance_id,model_id=excluded.model_id,filename=excluded.filename,
                api_key=excluded.api_key,status=excluded.status,error=NULL,updated_at=CURRENT_TIMESTAMP""",
                (instance_id, model_id, filename, api_key, status))

    def get(self) -> dict[str, Any] | None:
        self._initialise()
        with self._connect() as db:
            row = db.execute("SELECT * FROM deployment WHERE singleton=1").fetchone()
        return dict(row) if row else None

    def update(self, status: str, error: str | None = None) -> None:
        with self._connect() as db:
            db.execute("UPDATE deployment SET status=?,error=?,updated_at=CURRENT_TIMESTAMP WHERE singleton=1",
                       (status, error))

    def clear(self) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM deployment WHERE singleton=1")


class VastRuntimeManager:
    def __init__(self) -> None:
        self.store = RuntimeStore()
        self._connection = None
        self._listener = None
        self._task: asyncio.Task | None = None
        self._lock = asyncio.Lock()

    def public_status(self) -> dict[str, Any]:
        record = self.store.get()
        if not record:
            return {"configured": False, "status": "not_deployed", "connected": False}
        return {"configured": True, "status": record["status"], "connected": bool(self._connection and not self._connection.is_closed()),
                "instance_id": record["instance_id"], "model_id": record["model_id"],
                "filename": record["filename"], "model": MODEL_ALIAS, "error": record["error"]}

    async def launch(self, client: Any, offer_id: int, model_id: str, filename: str, disk_gb: int) -> dict:
        async with self._lock:
            if self.store.get():
                raise RuntimeErrorSafe("A managed Vast.ai model deployment already exists. Stop or destroy it before creating another.")
            model_id = _safe_model_id(model_id)
            filename = _safe_filename(filename)
            catalogue = await client.list_model_files(model_id)
            selected = next((item for item in catalogue if item["filename"] == filename), None)
            if selected is None:
                raise ValueError("The selected GGUF file is not listed in that public Hugging Face repository.")
            size_bytes = selected.get("size_bytes")
            if size_bytes and int(size_bytes) > max(1, disk_gb - 10) * 1024**3:
                raise ValueError("The GGUF file is too large for the selected disk. Increase disk space before deploying.")
            key = await self._ensure_ssh_key()
            token = __import__("secrets").token_urlsafe(36)
            url = f"https://huggingface.co/{model_id}/resolve/main/{quote(filename, safe='')}"
            result = await client.launch_inference_instance(
                offer_id, disk_gb, model_url=url, api_key=token, onstart=build_onstart_script()
            )
            try:
                instance_id = int(result.get("new_contract"))
            except (TypeError, ValueError) as exc:
                raise RuntimeErrorSafe("Vast.ai did not return a valid instance ID.") from exc
            if instance_id <= 0:
                raise RuntimeErrorSafe("Vast.ai did not return a valid instance ID.")
            self.store.save(instance_id=instance_id, model_id=model_id, filename=filename, api_key=token, status="provisioning")
            try:
                await client.attach_ssh_key(instance_id, (key.export_public_key("openssh").decode() if isinstance(key.export_public_key("openssh"), bytes) else key.export_public_key("openssh")).strip())
            except Exception:
                try:
                    await client.destroy_instance(instance_id)
                finally:
                    self.store.clear()
                raise
            self._task = asyncio.create_task(self._connect_and_wait(client, instance_id))
            return {"instance_id": instance_id, "status": "provisioning", "model": MODEL_ALIAS,
                    "message": "GPU instance created. TomOS is installing the model and opening a private SSH tunnel."}

    async def _ensure_ssh_key(self):
        KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
        if KEY_PATH.exists():
            os.chmod(KEY_PATH, stat.S_IRUSR | stat.S_IWUSR)
            return asyncssh.read_private_key(str(KEY_PATH))
        key = asyncssh.generate_private_key("ssh-ed25519")
        key.write_private_key(str(KEY_PATH), passphrase=None)
        os.chmod(KEY_PATH, stat.S_IRUSR | stat.S_IWUSR)
        return key

    @staticmethod
    def _ssh_address(instance: dict[str, Any]) -> tuple[str, int] | None:
        host = instance.get("ssh_host") or instance.get("public_ipaddr")
        port = instance.get("ssh_port")
        if not port:
            ports = instance.get("ports")
            if isinstance(ports, dict):
                candidates = ports.get("22/tcp") or ports.get("22")
                if isinstance(candidates, list) and candidates and isinstance(candidates[0], dict):
                    port = candidates[0].get("HostPort") or candidates[0].get("host_port")
            elif isinstance(ports, list):
                for item in ports:
                    if isinstance(item, dict) and int(item.get("container_port") or item.get("ContainerPort") or 0) == 22:
                        port = item.get("host_port") or item.get("HostPort") or item.get("public_port")
                        break
        try:
            port = int(port)
        except (TypeError, ValueError):
            return None
        if not isinstance(host, str) or not host or not (1 <= port <= 65535):
            return None
        return host, port

    async def _connect_and_wait(self, client: Any, instance_id: int) -> None:
        try:
            key = await self._ensure_ssh_key()
            deadline = time.monotonic() + 900
            last_error = "Waiting for Vast.ai SSH access."
            while time.monotonic() < deadline:
                instances = await client.list_instances()
                instance = next((item for item in instances if int(item.get("id") or 0) == instance_id), None)
                if instance:
                    status = str(instance.get("actual_status") or "").lower()
                    if status in {"exited", "unknown", "offline"}:
                        raise RuntimeErrorSafe(f"Vast.ai instance entered terminal state: {status}. Destroy it to stop charges.")
                    address = self._ssh_address(instance)
                    if address and status in {"running", "loading", "starting"}:
                        try:
                            self._connection = await asyncssh.connect(
                                address[0], port=address[1], username="root", client_keys=[key],
                                known_hosts=os.getenv("TOMOS_VAST_KNOWN_HOSTS", str(Path.home() / ".ssh" / "known_hosts")),\n                                login_timeout=12,
                            )
                            self._listener = await self._connection.forward_local_port(
                                "127.0.0.1", LOCAL_PORT, "127.0.0.1", REMOTE_PORT
                            )
                            async with httpx.AsyncClient(timeout=5) as http:
                                for _ in range(180):
                                    try:
                                        response = await http.get(f"http://127.0.0.1:{LOCAL_PORT}/health")
                                        if response.status_code == 200:
                                            self.store.update("ready")
                                            return
                                    except httpx.HTTPError:
                                        pass
                                    await asyncio.sleep(5)
                            last_error = "SSH tunnel is open, but the model server has not become ready yet."
                            await self._close_tunnel()
                        except (asyncssh.Error, OSError, httpx.HTTPError) as exc:
                            last_error = str(exc)[:400]
                            await self._close_tunnel()
                await asyncio.sleep(10)
            raise RuntimeErrorSafe(f"Timed out waiting for the remote model server: {last_error}")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.store.update("failed", str(exc)[:500])

    async def _close_tunnel(self) -> None:
        if self._listener:
            self._listener.close()
            self._listener = None
        if self._connection:
            self._connection.close()
            try:
                await self._connection.wait_closed()
            except Exception:
                pass
            self._connection = None

    async def ensure_connected(self, client: Any) -> None:
        record = self.store.get()
        if not record:
            raise RuntimeErrorSafe("No managed Vast.ai model is deployed.")
        if self._connection and not self._connection.is_closed():
            return
        if self._task and not self._task.done():
            raise RuntimeErrorSafe("The remote model is still starting. Check the Cloud GPU Centre in a moment.")
        self.store.update("connecting")
        self._task = asyncio.create_task(self._connect_and_wait(client, int(record["instance_id"])))
        raise RuntimeErrorSafe("Reconnecting to the remote GPU over SSH. Try again shortly.")

    def provider(self) -> OpenAIProvider:
        record = self.store.get()
        if not record or record["status"] != "ready" or not self._connection or self._connection.is_closed():
            raise RuntimeErrorSafe("The Vast.ai model server is not ready or its private SSH tunnel is disconnected.")
        return OpenAIProvider(base_url=f"http://127.0.0.1:{LOCAL_PORT}/v1", api_key=record["api_key"])

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        await self._close_tunnel()
        if self.store.get():
            self.store.update("stopped")

    async def destroy(self, client: Any) -> None:
        record = self.store.get()
        if not record:
            return
        await self._close_tunnel()
        if self._task and not self._task.done():
            self._task.cancel()
        await client.destroy_instance(int(record["instance_id"]))
        self.store.clear()


runtime_manager = VastRuntimeManager()
