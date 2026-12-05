"""Local Piper TTS runtime, voice catalogue and verified voice installer."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlparse

import httpx


VOICE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9][A-Za-z0-9_.-]*)*$")
MAX_TEXT_CHARS = 5000
CHUNK_SIZE = 1024 * 1024
MAX_CONFIG_BYTES = 128 * 1024

# Pinned to a reviewed upstream repository revision. Model SHA-256 and config
# MD5 are published by the upstream voice metadata for this exact revision.
VOICE_CATALOG = [
    {
        "id": "en/en_GB/alan/medium/en_GB-alan-medium",
        "name": "Alan",
        "language": "English (Great Britain)",
        "language_code": "en_GB",
        "quality": "medium",
        "license": "MIT",
        "source": "https://huggingface.co/rhasspy/piper-voices",
        "revision": "f5b7f7cfcab751578ac223f7decb9781b72d676a",
        "size_bytes": 63201294 + 6864,
        "files": [
            {
                "path": "en/en_GB/alan/medium/en_GB-alan-medium.onnx",
                "url": "https://huggingface.co/rhasspy/piper-voices/resolve/f5b7f7cfcab751578ac223f7decb9781b72d676a/en/en_GB/alan/medium/en_GB-alan-medium.onnx",
                "algorithm": "sha256",
                "checksum": "0a309668932205e762801f1efc2736cd4b0120329622adf62be09e56339d3330",
                "size_bytes": 63201294,
            },
            {
                "path": "en/en_GB/alan/medium/en_GB-alan-medium.onnx.json",
                "url": "https://huggingface.co/rhasspy/piper-voices/resolve/f5b7f7cfcab751578ac223f7decb9781b72d676a/en/en_GB/alan/medium/en_GB-alan-medium.onnx.json",
                "algorithm": "md5",
                "checksum": "1b2417e1691fc4e2d6703d800615aaf7",
                "size_bytes": 6864,
                "max_bytes": MAX_CONFIG_BYTES,
            },
        ],
    },
]

_CATALOG_BY_ID = {item["id"]: item for item in VOICE_CATALOG}
_status_lock = threading.Lock()
_install_status: dict[str, dict] = {}
_install_locks: dict[str, threading.Lock] = {}


class PiperError(RuntimeError):
    """Piper is unavailable or could not synthesise speech."""


class VoiceInstallError(RuntimeError):
    """A voice download failed verification or could not be installed."""


def voice_root() -> Path:
    configured = os.getenv("TOMOS_PIPER_VOICE_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    data_dir = Path(os.getenv("TOMOS_DATA_DIR", Path.home() / ".local/share/tomos-ai-command-centre"))
    return (data_dir / "voices" / "piper").resolve()


def piper_executable() -> str | None:
    configured = os.getenv("TOMOS_PIPER_BIN")
    if configured:
        candidate = Path(configured).expanduser()
        return str(candidate.resolve()) if candidate.is_file() and os.access(candidate, os.X_OK) else None
    return shutil.which("piper")


def list_voices() -> list[dict]:
    root = voice_root()
    if not root.is_dir():
        return []
    voices = []
    for model in sorted(root.rglob("*.onnx")):
        try:
            model.resolve().relative_to(root)
        except ValueError:
            continue
        config_path = Path(str(model) + ".json")
        if not config_path.is_file():
            continue
        try:
            metadata = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(metadata, dict) or not isinstance(metadata.get("audio"), dict):
            continue
        relative_id = model.relative_to(root).as_posix()
        language = metadata.get("language", {})
        voices.append({
            "id": relative_id[:-5],
            "model": relative_id,
            "name": metadata.get("name") or model.stem.replace("_", " "),
            "language": language.get("name", "Unknown") if isinstance(language, dict) else "Unknown",
            "sample_rate": metadata["audio"].get("sample_rate"),
            "quality": metadata.get("quality", "Unknown"),
            "installed": True,
        })
    return voices


def _find_voice(voice_id: str) -> Path:
    if not isinstance(voice_id, str) or not VOICE_ID.fullmatch(voice_id) or any(part in {".", ".."} for part in voice_id.split("/")):
        raise ValueError("Invalid Piper voice ID.")
    root = voice_root()
    matches = [item for item in list_voices() if item["id"] == voice_id]
    if not matches:
        raise ValueError("Piper voice is not installed or its model config is missing.")
    model = (root / matches[0]["model"]).resolve()
    try:
        model.relative_to(root)
    except ValueError as exc:
        raise ValueError("Piper voice path is outside the configured voice directory.") from exc
    return model


def _digest_file(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def catalogue() -> list[dict]:
    installed = {voice["id"] for voice in list_voices()}
    return [
        {key: value for key, value in voice.items() if key != "files"}
        | {"installed": voice["id"] in installed}
        for voice in VOICE_CATALOG
    ]


def install_status() -> dict[str, dict]:
    with _status_lock:
        return {key: value.copy() for key, value in _install_status.items()}


def _set_status(voice_id: str, **values) -> None:
    with _status_lock:
        current = _install_status.setdefault(voice_id, {})
        current.update(values)


def _download_artifact(artifact: dict, destination: Path, voice_id: str, index: int, total: int, base_downloaded: int = 0) -> int:
    parsed = urlparse(artifact["url"])
    if parsed.scheme != "https" or parsed.hostname != "huggingface.co":
        raise VoiceInstallError("Voice catalogue contains an untrusted download URL.")
    digest = hashlib.new(artifact["algorithm"])
    received = 0
    try:
        with httpx.stream("GET", artifact["url"], follow_redirects=True, timeout=httpx.Timeout(30.0, read=120.0)) as response:
            response.raise_for_status()
            final_host = urlparse(str(response.url)).hostname or ""
            if not (final_host == "huggingface.co" or final_host.endswith(".huggingface.co") or final_host.endswith(".hf.co")):
                raise VoiceInstallError("Voice download redirected to an untrusted host.")
            content_length = response.headers.get("content-length")
            if content_length and int(content_length) > artifact.get("max_bytes", artifact.get("size_bytes", 0)) * 1.02:
                raise VoiceInstallError("Voice download is larger than its published size.")
            with destination.open("wb") as output:
                for chunk in response.iter_bytes(chunk_size=CHUNK_SIZE):
                    if not chunk:
                        continue
                    received += len(chunk)
                    maximum = artifact.get("max_bytes", artifact.get("size_bytes"))
                    if maximum and received > maximum:
                        raise VoiceInstallError("Voice download exceeded its expected size.")
                    digest.update(chunk)
                    output.write(chunk)
                    _set_status(
                        voice_id,
                        status="downloading",
                        downloaded_bytes=base_downloaded + received,
                        current_file=index,
                        total_files=total,
                        current_file_bytes=received,
                        current_file_total=artifact.get("size_bytes"),
                        progress=min(99, int((index - 1 + (received / max(artifact.get("size_bytes", received), 1))) / total * 100)),
                    )
        if artifact.get("size_bytes") and received != artifact["size_bytes"]:
            raise VoiceInstallError("Downloaded voice file size did not match the published size.")
        if digest.hexdigest().lower() != artifact["checksum"].lower():
            raise VoiceInstallError(f"Checksum verification failed for {Path(artifact.get('path', destination.name)).name}.")
        return received
    except (httpx.HTTPError, OSError, ValueError) as exc:
        destination.unlink(missing_ok=True)
        if isinstance(exc, VoiceInstallError):
            raise
        raise VoiceInstallError(f"Could not download {Path(artifact['path']).name}: {exc}") from exc
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def install_voice(voice_id: str) -> dict:
    voice = _CATALOG_BY_ID.get(voice_id)
    if not voice:
        raise ValueError("Voice is not in the approved Piper catalogue.")
    lock = _install_locks.setdefault(voice_id, threading.Lock())
    if not lock.acquire(blocking=False):
        return install_status().get(voice_id, {"status": "downloading"})
    root = voice_root()
    root.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".piper-install-", dir=root))
    installed_paths: list[Path] = []
    try:
        _set_status(voice_id, status="downloading", progress=0, downloaded_bytes=0, total_bytes=voice["size_bytes"], error=None)
        verified: list[tuple[dict, Path]] = []
        downloaded = 0
        for index, artifact in enumerate(voice["files"], start=1):
            staged = staging / Path(artifact["path"]).name
            downloaded += _download_artifact(artifact, staged, voice_id, index, len(voice["files"]), downloaded)
            _set_status(voice_id, downloaded_bytes=downloaded, progress=min(99, int(downloaded / voice["size_bytes"] * 100)))
            verified.append((artifact, staged))
        config_path = next(path for artifact, path in verified if artifact["path"].endswith(".onnx.json"))
        config = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(config, dict) or not isinstance(config.get("audio"), dict) or not isinstance(config.get("language"), dict):
            raise VoiceInstallError("Downloaded Piper voice configuration is not valid.")
        destinations = []
        for artifact, staged in verified:
            destination = root / artifact["path"]
            destination.parent.mkdir(parents=True, exist_ok=True)
            destinations.append((staged, destination))
        for staged, destination in destinations:
            os.replace(staged, destination)
            installed_paths.append(destination)
        _set_status(voice_id, status="complete", progress=100, downloaded_bytes=voice["size_bytes"], error=None)
        return install_status()[voice_id]
    except Exception as exc:
        for path in installed_paths:
            path.unlink(missing_ok=True)
        message = str(exc)[:500]
        _set_status(voice_id, status="failed", error=message)
        raise VoiceInstallError(message) from exc
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        lock.release()


def uninstall_voice(voice_id: str) -> None:
    voice = _CATALOG_BY_ID.get(voice_id)
    if not voice:
        raise ValueError("Only voices from the approved Piper catalogue can be removed here.")
    lock = _install_locks.setdefault(voice_id, threading.Lock())
    if not lock.acquire(blocking=False):
        raise VoiceInstallError("This voice is currently being installed.")
    try:
        root = voice_root()
        for artifact in voice["files"]:
            path = (root / artifact["path"]).resolve()
            try:
                path.relative_to(root)
            except ValueError as exc:
                raise ValueError("Voice file path is outside the configured voice directory.") from exc
            path.unlink(missing_ok=True)
        _set_status(voice_id, status="not_installed", progress=0, downloaded_bytes=0, error=None)
    finally:
        lock.release()


def synthesise(text: str, voice_id: str, *, length_scale: float = 1.0) -> Path:
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_CHARS:
        raise ValueError(f"Speech text must contain 1-{MAX_TEXT_CHARS} characters.")
    if not 0.5 <= length_scale <= 2.0:
        raise ValueError("Speech speed must be between 0.5 and 2.0.")
    model = _find_voice(voice_id)
    executable = piper_executable()
    if not executable:
        raise PiperError("Piper is not installed. Install the Piper runtime and set TOMOS_PIPER_BIN if it is not on PATH.")
    handle = tempfile.NamedTemporaryFile(prefix="tomos-piper-", suffix=".wav", delete=False)
    output = Path(handle.name)
    handle.close()
    try:
        result = subprocess.run(
            [executable, "--model", str(model), "--output_file", str(output), "--length_scale", str(length_scale)],
            input=text.strip(), text=True, capture_output=True, timeout=120, check=False,
        )
        if result.returncode != 0 or not output.is_file() or output.stat().st_size < 44:
            detail = (result.stderr or result.stdout or "Piper returned no audio.").strip()[-1000:]
            raise PiperError(f"Piper synthesis failed: {detail}")
        return output
    except (OSError, subprocess.TimeoutExpired) as exc:
        output.unlink(missing_ok=True)
        raise PiperError(f"Could not run Piper: {exc}") from exc
    except Exception:
        output.unlink(missing_ok=True)
        raise
