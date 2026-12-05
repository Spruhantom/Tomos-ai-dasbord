import hashlib
import json
from pathlib import Path

import pytest

from app import piper_tts


def make_voice(root: Path, name: str = "en_GB-alan-medium"):
    root.mkdir(parents=True, exist_ok=True)
    model = root / f"{name}.onnx"
    model.write_bytes(b"fake onnx")
    Path(str(model) + ".json").write_text(json.dumps({
        "audio": {"sample_rate": 22050},
        "language": {"name": "English (Great Britain)"},
        "quality": "medium",
    }), encoding="utf-8")
    return model


def test_list_voices_only_returns_valid_model_config(monkeypatch, tmp_path):
    make_voice(tmp_path)
    (tmp_path / "broken.onnx").write_bytes(b"fake")
    (tmp_path / "broken.onnx.json").write_text("{invalid", encoding="utf-8")
    monkeypatch.setattr(piper_tts, "voice_root", lambda: tmp_path)
    voices = piper_tts.list_voices()
    assert len(voices) == 1
    assert voices[0]["id"] == "en_GB-alan-medium"
    assert voices[0]["sample_rate"] == 22050
    assert voices[0]["language"] == "English (Great Britain)"


def test_synthesis_invokes_piper_without_shell_and_returns_wav(monkeypatch, tmp_path):
    model = make_voice(tmp_path)
    monkeypatch.setattr(piper_tts, "voice_root", lambda: tmp_path)
    monkeypatch.setattr(piper_tts, "piper_executable", lambda: "/usr/bin/piper")
    calls = {}
    def fake_run(command, **kwargs):
        calls["command"] = command
        calls["kwargs"] = kwargs
        Path(command[command.index("--output_file") + 1]).write_bytes(b"RIFF" + b"x" * 50)
        class Result:
            returncode = 0
            stdout = ""
            stderr = ""
        return Result()
    monkeypatch.setattr(piper_tts.subprocess, "run", fake_run)
    output = piper_tts.synthesise("Hello from TomOS.", "en_GB-alan-medium", length_scale=0.9)
    try:
        assert output.read_bytes().startswith(b"RIFF")
        assert calls["command"][0] == "/usr/bin/piper"
        assert str(model) in calls["command"]
        assert calls["kwargs"]["input"] == "Hello from TomOS."
        assert calls["kwargs"]["text"] is True
    finally:
        output.unlink(missing_ok=True)


@pytest.mark.parametrize("text", ["", "   ", "x" * 5001, None])
def test_synthesis_rejects_invalid_text(monkeypatch, tmp_path, text):
    monkeypatch.setattr(piper_tts, "voice_root", lambda: tmp_path)
    with pytest.raises(ValueError):
        piper_tts.synthesise(text, "valid")


def test_synthesis_rejects_unknown_and_path_like_voice(monkeypatch, tmp_path):
    monkeypatch.setattr(piper_tts, "voice_root", lambda: tmp_path)
    with pytest.raises(ValueError):
        piper_tts.synthesise("Hello", "../secret")
    with pytest.raises(ValueError):
        piper_tts.synthesise("Hello", "missing")


def test_synthesis_requires_runtime(monkeypatch, tmp_path):
    make_voice(tmp_path)
    monkeypatch.setattr(piper_tts, "voice_root", lambda: tmp_path)
    monkeypatch.setattr(piper_tts, "piper_executable", lambda: None)
    with pytest.raises(piper_tts.PiperError):
        piper_tts.synthesise("Hello", "en_GB-alan-medium")


def test_synthesis_timeout_cleans_temporary_audio(monkeypatch, tmp_path):
    make_voice(tmp_path)
    monkeypatch.setattr(piper_tts, "voice_root", lambda: tmp_path)
    monkeypatch.setattr(piper_tts, "piper_executable", lambda: "/usr/bin/piper")
    output = tmp_path / "timeout.wav"
    class TemporaryFile:
        name = str(output)
        def close(self):
            output.write_bytes(b"partial")
    monkeypatch.setattr(piper_tts.tempfile, "NamedTemporaryFile", lambda **kwargs: TemporaryFile())
    monkeypatch.setattr(piper_tts.subprocess, "run", lambda *args, **kwargs: (_ for _ in ()).throw(piper_tts.subprocess.TimeoutExpired("piper", 120)))
    with pytest.raises(piper_tts.PiperError):
        piper_tts.synthesise("Hello", "en_GB-alan-medium")
    assert not output.exists()


def test_synthesis_rejects_invalid_speed(monkeypatch, tmp_path):
    make_voice(tmp_path)
    monkeypatch.setattr(piper_tts, "voice_root", lambda: tmp_path)
    monkeypatch.setattr(piper_tts, "piper_executable", lambda: "/usr/bin/piper")
    with pytest.raises(ValueError):
        piper_tts.synthesise("Hello", "en_GB-alan-medium", length_scale=4.0)


def test_voice_catalogue_is_pinned_and_exposes_no_arbitrary_urls():
    voices = piper_tts.catalogue()
    assert voices
    assert voices[0]["revision"] == "f5b7f7cfcab751578ac223f7decb9781b72d676a"
    assert voices[0]["license"] == "MIT"
    assert all(item["url"].startswith("https://huggingface.co/") for item in piper_tts.VOICE_CATALOG[0]["files"])


def test_download_artifact_verifies_checksum_and_reports_progress(monkeypatch, tmp_path):
    payload = b"verified test model"
    checksum = hashlib.sha256(payload).hexdigest()
    artifact = {"url": "https://huggingface.co/example", "algorithm": "sha256", "checksum": checksum, "size_bytes": len(payload)}
    class Response:
        url = "https://huggingface.co/example"
        headers = {"content-length": str(len(payload))}
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def raise_for_status(self): pass
        def iter_bytes(self, chunk_size):
            yield payload[:5]
            yield payload[5:]
    monkeypatch.setattr(piper_tts.httpx, "stream", lambda *args, **kwargs: Response())
    destination = tmp_path / "model.onnx"
    size = piper_tts._download_artifact(artifact, destination, "voice", 1, 1)
    assert size == len(payload)
    assert destination.read_bytes() == payload
    assert piper_tts.install_status()["voice"]["progress"] == 99


def test_download_artifact_rejects_checksum_mismatch(monkeypatch, tmp_path):
    payload = b"wrong bytes"
    artifact = {"url": "https://huggingface.co/example", "algorithm": "sha256", "checksum": "0" * 64, "size_bytes": len(payload)}
    class Response:
        url = "https://huggingface.co/example"
        headers = {"content-length": str(len(payload))}
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def raise_for_status(self): pass
        def iter_bytes(self, chunk_size): yield payload
    monkeypatch.setattr(piper_tts.httpx, "stream", lambda *args, **kwargs: Response())
    destination = tmp_path / "bad.onnx"
    with pytest.raises(piper_tts.VoiceInstallError, match="Checksum"):
        piper_tts._download_artifact(artifact, destination, "voice-bad", 1, 1)
    assert not destination.exists()


def test_install_voice_stages_and_atomically_installs_pair(monkeypatch, tmp_path):
    monkeypatch.setattr(piper_tts, "voice_root", lambda: tmp_path)
    voice = piper_tts.VOICE_CATALOG[0]
    def fake_download(artifact, destination, voice_id, index, total, base_downloaded=0):
        if artifact["path"].endswith(".json"):
            destination.write_text(json.dumps({"audio": {"sample_rate": 22050}, "language": {"name": "English"}}), encoding="utf-8")
        else:
            destination.write_bytes(b"onnx-model")
        return destination.stat().st_size
    monkeypatch.setattr(piper_tts, "_download_artifact", fake_download)
    result = piper_tts.install_voice(voice["id"])
    assert result["status"] == "complete"
    assert (tmp_path / voice["files"][0]["path"]).is_file()
    assert (tmp_path / voice["files"][1]["path"]).is_file()
    assert piper_tts.list_voices()[0]["id"] == voice["id"]


def test_install_voice_rejects_unknown_id():
    with pytest.raises(ValueError):
        piper_tts.install_voice("../outside")


def test_uninstall_only_removes_catalogued_voice(monkeypatch, tmp_path):
    monkeypatch.setattr(piper_tts, "voice_root", lambda: tmp_path)
    voice = piper_tts.VOICE_CATALOG[0]
    for artifact in voice["files"]:
        path = tmp_path / artifact["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"test")
    piper_tts.uninstall_voice(voice["id"])
    assert all(not (tmp_path / item["path"]).exists() for item in voice["files"])
    with pytest.raises(ValueError):
        piper_tts.uninstall_voice("../outside")
