"""Safe, resumable-by-retry local GGUF file management from public Hugging Face repos."""
from __future__ import annotations

import asyncio
import hashlib
import os
import re
import tempfile
from pathlib import Path
from typing import Any

import httpx

HF_API = "https://huggingface.co/api/models"
HF_RESOLVE = "https://huggingface.co"
MAX_MODEL_BYTES = 100 * 1024**3
MODEL_ROOT = Path(os.environ.get("TOMOS_MODELS_DIR", Path.home() / ".local/share/tomos-ai-command-centre/models")).expanduser()

_downloads: dict[str, dict[str, Any]] = {}
_tasks: dict[str, asyncio.Task] = {}


def _safe_model_id(model_id: str) -> str:
    if len(model_id) > 200 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*", model_id):
        raise ValueError("Use a valid Hugging Face owner/model repository ID.")
    return model_id


def _safe_filename(filename: str) -> str:
    if len(filename) > 240 or Path(filename).name != filename or filename in {".", ".."} or not filename.lower().endswith(".gguf"):
        raise ValueError("Only individual .gguf files from the selected repository can be managed.")
    return filename


def _model_dir(model_id: str) -> Path:
    owner, name = _safe_model_id(model_id).split("/", 1)
    return MODEL_ROOT / owner / name


async def list_gguf_files(model_id: str) -> dict:
    model_id = _safe_model_id(model_id)
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        response = await client.get(f"{HF_API}/{model_id}", params={"expand[]": "siblings"})
        response.raise_for_status()
    data = response.json()
    files = []
    for sibling in data.get("siblings", []):
        name = sibling.get("rfilename", "")
        if not name.lower().endswith(".gguf") or Path(name).name != name:
            continue
        lfs = sibling.get("lfs") or {}
        size = sibling.get("size") or lfs.get("size")
        files.append({
            "filename": name,
            "size_bytes": size,
            "sha256": lfs.get("sha256"),
            "download_url": f"{HF_RESOLVE}/{model_id}/resolve/main/{name}?download=true",
        })
    return {"model_id": model_id, "files": files}


async def _download_file(download_id: str, model_id: str, filename: str, expected_sha256: str | None) -> None:
    destination_dir = _model_dir(model_id)
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / filename
    partial = destination.with_name(destination.name + ".part")
    try:
        existing = partial.stat().st_size if partial.exists() else 0
        headers = {"Range": f"bytes={existing}-"} if existing else {}
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=20.0), follow_redirects=True) as client:
            async with client.stream("GET", f"{HF_RESOLVE}/{model_id}/resolve/main/{filename}", headers=headers) as response:
                response.raise_for_status()
                if existing and response.status_code == 416:
                    partial.unlink(missing_ok=True)
                    raise ValueError("The saved resume offset was rejected; the partial file was reset. Retry the download.")
                append = bool(existing and response.status_code == 206)
                if existing and response.status_code == 200:
                    existing = 0
                elif existing and response.status_code != 206:
                    raise ValueError("The model host did not honour the resume request; retry the download.")
                if append:
                    content_range = response.headers.get("content-range", "")
                    match = re.fullmatch(r"bytes (\\d+)-(\\d+)/(\\d+|\\*)", content_range)
                    if not match or int(match.group(1)) != existing:
                        raise ValueError("The model host returned an invalid byte range; the partial file was not modified.")
                total_header = int(response.headers.get("content-length", "0") or 0)
                total = total_header + existing if append and total_header else total_header or None
                if total and total > MAX_MODEL_BYTES:
                    raise ValueError("Model file exceeds the 100 GiB safety limit.")
                digest = hashlib.sha256()
                if append:
                    with partial.open("rb") as previous:
                        for chunk in iter(lambda: previous.read(1024 * 1024), b""):
                            digest.update(chunk)
                downloaded = existing
                mode = "ab" if append else "wb"
                with partial.open(mode) as temp:
                    async for chunk in response.aiter_bytes(1024 * 1024):
                        if not chunk:
                            continue
                        downloaded += len(chunk)
                        if downloaded > MAX_MODEL_BYTES:
                            raise ValueError("Model file exceeded the 100 GiB safety limit.")
                        temp.write(chunk)
                        digest.update(chunk)
                        _downloads[download_id].update({
                            "downloaded_bytes": downloaded, "total_bytes": total,
                            "progress": round(downloaded / total * 100, 1) if total else None,
                            "resumable": True,
                        })
                    temp.flush()
                    os.fsync(temp.fileno())
        actual_hash = digest.hexdigest()
        if expected_sha256 and actual_hash.lower() != expected_sha256.lower():
            raise ValueError("SHA-256 verification failed; the partial model was discarded.")
        os.replace(partial, destination)
        _downloads[download_id].update({
            "status": "completed", "path": str(destination), "sha256": actual_hash,
            "downloaded_bytes": downloaded, "total_bytes": downloaded,
            "progress": 100.0, "resumable": False,
        })
    except asyncio.CancelledError:
        size = partial.stat().st_size if partial.exists() else 0
        _downloads[download_id].update({"status": "paused", "downloaded_bytes": size, "resumable": bool(size)})
        raise
    except Exception as exc:
        if "SHA-256 verification failed" in str(exc):
            partial.unlink(missing_ok=True)
        size = partial.stat().st_size if partial.exists() else 0
        _downloads[download_id].update({
            "status": "failed", "error": str(exc)[:1000],
            "downloaded_bytes": size, "resumable": bool(size),
        })
    finally:
        _tasks.pop(download_id, None)


async def start_download(model_id: str, filename: str, expected_sha256: str | None = None) -> dict:
    model_id = _safe_model_id(model_id)
    filename = _safe_filename(filename)
    if expected_sha256 and not re.fullmatch(r"[a-fA-F0-9]{64}", expected_sha256):
        raise ValueError("Invalid SHA-256 value.")
    # Only permit files that Hugging Face currently lists in this public repository.
    catalogue = await list_gguf_files(model_id)
    selected = next((item for item in catalogue["files"] if item["filename"] == filename), None)
    if selected is None:
        raise ValueError("That GGUF file is not listed in the selected Hugging Face repository.")
    upstream_hash = selected.get("sha256")
    if expected_sha256 and upstream_hash and expected_sha256.lower() != upstream_hash.lower():
        raise ValueError("The supplied SHA-256 does not match Hugging Face metadata.")
    expected_sha256 = upstream_hash or expected_sha256
    if any(item["model_id"] == model_id and item["filename"] == filename and item["status"] in {"queued", "downloading"}
           for item in _downloads.values()):
        raise ValueError("This model file is already downloading.")
    download_id = hashlib.sha256(f"{model_id}/{filename}".encode()).hexdigest()[:16]
    if download_id in _tasks:
        raise ValueError("This model file is already downloading.")
    destination = _model_dir(model_id) / filename
    if destination.exists():
        return {"id": download_id, "model_id": model_id, "filename": filename, "status": "completed",
                "path": str(destination), "downloaded_bytes": destination.stat().st_size,
                "total_bytes": destination.stat().st_size, "progress": 100.0}
    partial = destination.with_name(destination.name + ".part")
    offset = partial.stat().st_size if partial.exists() else 0
    _downloads[download_id] = {"id": download_id, "model_id": model_id, "filename": filename,
                               "status": "downloading", "downloaded_bytes": offset, "total_bytes": None,
                               "progress": None, "error": None, "resumable": bool(offset)}
    _tasks[download_id] = asyncio.create_task(_download_file(download_id, model_id, filename, expected_sha256))
    return dict(_downloads[download_id])


def list_downloads() -> list[dict]:
    installed = []
    if MODEL_ROOT.exists():
        for path in MODEL_ROOT.glob("*/*/*.gguf"):
            installed.append({"model_id": f"{path.parent.parent.name}/{path.parent.name}",
                              "filename": path.name, "status": "installed", "path": str(path),
                              "size_bytes": path.stat().st_size})
    active = list(_downloads.values())
    known = {(item.get("model_id"), item.get("filename")) for item in active}
    partials = []
    if MODEL_ROOT.exists():
        for path in MODEL_ROOT.glob("*/*/*.gguf.part"):
            filename = path.name[:-5]
            model_id = f"{path.parent.parent.name}/{path.parent.name}"
            if (model_id, filename) not in known:
                partials.append({"id": hashlib.sha256(f"{model_id}/{filename}".encode()).hexdigest()[:16],
                                 "model_id": model_id, "filename": filename, "status": "paused",
                                 "downloaded_bytes": path.stat().st_size, "total_bytes": None,
                                 "progress": None, "resumable": True})
    return active + partials + [item for item in installed if (item["model_id"], item["filename"]) not in known]


async def cancel_download(download_id: str) -> bool:
    task = _tasks.get(download_id)
    if task is None:
        return False
    task.cancel()
    return True


def delete_model_file(model_id: str, filename: str) -> bool:
    path = _model_dir(model_id) / _safe_filename(filename)
    if not path.is_file():
        return False
    path.unlink()
    return True
