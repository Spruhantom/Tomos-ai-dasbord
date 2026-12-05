from app import llama_runtime, model_manager
import pytest

def test_runtime_resolves_installed_model_inside_library(tmp_path, monkeypatch):
    monkeypatch.setattr(model_manager, "MODEL_ROOT", tmp_path)
    folder = tmp_path / "publisher" / "model"
    folder.mkdir(parents=True)
    weights = folder / "weights.gguf"
    weights.write_bytes(b"GGUF")
    assert llama_runtime._resolve_model_file("publisher/model", "weights.gguf") == weights

def test_runtime_rejects_missing_and_traversal_model(tmp_path, monkeypatch):
    monkeypatch.setattr(model_manager, "MODEL_ROOT", tmp_path)
    with pytest.raises(ValueError, match="Download"):
        llama_runtime._resolve_model_file("publisher/model", "weights.gguf")
    with pytest.raises(ValueError):
        llama_runtime._resolve_model_file("publisher/model", "../outside.gguf")

def test_runtime_port_is_validated(monkeypatch):
    monkeypatch.setenv("TOMOS_LLAMA_SERVER_PORT", "80")
    with pytest.raises(RuntimeError, match="between 1024 and 65535"):
        llama_runtime._port()
    monkeypatch.setenv("TOMOS_LLAMA_SERVER_PORT", "bad")
    with pytest.raises(RuntimeError, match="valid port"):
        llama_runtime._port()

def test_configured_server_must_be_executable(tmp_path, monkeypatch):
    binary = tmp_path / "llama-server"
    binary.write_text("#!/bin/sh\nexit 0\n")
    monkeypatch.setenv("TOMOS_LLAMA_SERVER", str(binary))
    assert llama_runtime._server_executable() is None
    binary.chmod(0o755)
    assert llama_runtime._server_executable() == str(binary.resolve())
