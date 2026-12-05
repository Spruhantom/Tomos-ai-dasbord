"""Lifecycle manager for a single local llama.cpp server process."""
from __future__ import annotations

import asyncio
import os
import shutil
from pathlib import Path
from typing import Any

import httpx

from app import model_manager

DEFAULT_PORT = 8081
STARTUP_TIMEOUT_SECONDS = 90
_process: asyncio.subprocess.Process | None = None
_model_id: str | None = None
_model_filename: str | None = None
_model_path: Path | None = None
_last_error: str | None = None
_lock = asyncio.Lock()


def _server_executable() -> str | None:
    configured = os.getenv("TOMOS_LLAMA_SERVER", "").strip()
    if configured:
        candidate = Path(configured).expanduser()
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate.resolve())
        return None
    return shutil.which("llama-server")


def _port() -> int:
    try:
        value = int(os.getenv("TOMOS_LLAMA_SERVER_PORT", str(DEFAULT_PORT)))
    except ValueError as exc:
        raise RuntimeError("TOMOS_LLAMA_SERVER_PORT must be a valid port number.") from exc
    if not 1024 <= value <= 65535:
        raise RuntimeError("TOMOS_LLAMA_SERVER_PORT must be between 1024 and 65535.")
    return value


def _resolve_model_file(model_id: str, filename: str) -> Path:
    model_dir = model_manager._model_dir(model_id).resolve()
    safe_name = model_manager._safe_filename(filename)
    candidate = (model_dir / safe_name).resolve()
    root = model_manager.MODEL_ROOT.resolve()
    if not candidate.is_relative_to(root) or not candidate.is_relative_to(model_dir):
        raise ValueError("Model path must remain inside the TomOS local model library.")
    if not candidate.is_file():
        raise ValueError("Download this GGUF model before starting the local runtime.")
    return candidate


def uses_model(model_id: str, filename: str) -> bool:
    return _model_id == model_id and _model_filename == filename and _process is not None and _process.returncode is None


def _base_url() -> str:
    return f"http://127.0.0.1:{_port()}/v1"


async def runtime_status() -> dict[str, Any]:
    global _process, _model_id, _model_filename, _model_path, _last_error
    executable = _server_executable()
    running = _process is not None and _process.returncode is None
    if _process is not None and _process.returncode is not None:
        _last_error = f"llama-server exited with code {_process.returncode}."
        _process = None
        _model_id = _model_filename = None
        _model_path = None
        running = False
    ready = False
    if running:
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                response = await client.get(f"http://127.0.0.1:{_port()}/health")
                ready = response.is_success
        except httpx.HTTPError:
            ready = False
    return {"executable_available": executable is not None, "executable": executable,
            "running": running, "ready": ready, "model_id": _model_id,
            "filename": _model_filename, "model_path": str(_model_path) if _model_path else None,
            "base_url": _base_url(), "pid": _process.pid if running and _process else None,
            "error": _last_error,
            "install_hint": "Install llama.cpp and make llama-server available on PATH, or set TOMOS_LLAMA_SERVER to its executable path."}


async def start_runtime(model_id: str, filename: str) -> dict[str, Any]:
    global _process, _model_id, _model_filename, _model_path, _last_error
    model_path = _resolve_model_file(model_id, filename)
    async with _lock:
        if _process is not None and _process.returncode is None:
            if _model_id == model_id and _model_filename == filename:
                return await runtime_status()
            raise RuntimeError("Another GGUF model is already loaded. Stop the current runtime before switching models.")
        executable = _server_executable()
        if not executable:
            raise RuntimeError("llama-server was not found. Install llama.cpp or set TOMOS_LLAMA_SERVER to its executable path.")
        port = _port()
        command = [executable, "--model", str(model_path), "--alias", filename, "--host", "127.0.0.1", "--port", str(port),
                   "--ctx-size", os.getenv("TOMOS_LLAMA_CONTEXT_SIZE", "4096"), "--n-gpu-layers", "99"]
        _last_error = None
        try:
            _process = await asyncio.create_subprocess_exec(*command, stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        except OSError as exc:
            _process = None
            raise RuntimeError(f"Could not launch llama-server: {exc}") from exc
        _model_id, _model_filename, _model_path = model_id, filename, model_path
        deadline = asyncio.get_running_loop().time() + STARTUP_TIMEOUT_SECONDS
        while asyncio.get_running_loop().time() < deadline:
            if _process.returncode is not None:
                code = _process.returncode
                _process = None
                _model_id = _model_filename = None
                _model_path = None
                _last_error = f"llama-server exited during startup (code {code}). Check the llama.cpp build and model compatibility."
                raise RuntimeError(_last_error)
            try:
                async with httpx.AsyncClient(timeout=2.0) as client:
                    response = await client.get(f"http://127.0.0.1:{port}/health")
                    if response.is_success:
                        return await runtime_status()
            except httpx.HTTPError:
                pass
            await asyncio.sleep(1)
        process = _process
        if process is not None and process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), timeout=10)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
        _process = None
        _model_id = _model_filename = None
        _model_path = None
        _last_error = f"llama-server did not become ready within {STARTUP_TIMEOUT_SECONDS} seconds."
        raise RuntimeError(_last_error)


async def stop_runtime() -> dict[str, Any]:
    global _process, _model_id, _model_filename, _model_path
    async with _lock:
        process = _process
        if process is not None and process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), timeout=10)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
        _process = None
        _model_id = _model_filename = None
        _model_path = None
    return await runtime_status()
