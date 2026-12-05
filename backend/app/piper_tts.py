"""Local Piper text-to-speech runtime and installed voice catalogue."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


VOICE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9][A-Za-z0-9_.-]*)*$")
MAX_TEXT_CHARS = 5000


class PiperError(RuntimeError):
    """Piper is unavailable or could not synthesise speech."""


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
