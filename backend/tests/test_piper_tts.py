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
        assert "--model" in calls["command"]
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
