from pathlib import Path

import pytest

from app import model_manager


def test_model_repository_id_must_be_owner_and_repo():
    assert model_manager._safe_model_id("owner/model-name") == "owner/model-name"
    with pytest.raises(ValueError):
        model_manager._safe_model_id("../outside/model")
    with pytest.raises(ValueError):
        model_manager._safe_model_id("owner/model/extra")


def test_only_plain_gguf_filenames_are_allowed():
    assert model_manager._safe_filename("model-Q4_K_M.gguf") == "model-Q4_K_M.gguf"
    for filename in ("../outside.gguf", "nested/model.gguf", "model.bin", ".."):
        with pytest.raises(ValueError):
            model_manager._safe_filename(filename)


def test_delete_only_removes_selected_model_file(tmp_path, monkeypatch):
    monkeypatch.setattr(model_manager, "MODEL_ROOT", tmp_path)
    model_dir = tmp_path / "owner" / "model"
    model_dir.mkdir(parents=True)
    selected = model_dir / "weights.gguf"
    other = model_dir / "notes.txt"
    selected.write_bytes(b"weights")
    other.write_text("keep")
    assert model_manager.delete_model_file("owner/model", "weights.gguf") is True
    assert not selected.exists()
    assert other.read_text() == "keep"
    assert model_manager.delete_model_file("owner/model", "weights.gguf") is False


def test_model_storage_is_scoped_to_owner_and_repository(tmp_path, monkeypatch):
    monkeypatch.setattr(model_manager, "MODEL_ROOT", tmp_path)
    assert model_manager._model_dir("owner/model") == tmp_path / "owner" / "model"


def test_partial_model_download_is_discoverable_after_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(model_manager, "MODEL_ROOT", tmp_path)
    partial = tmp_path / "owner" / "model" / "weights.gguf.part"
    partial.parent.mkdir(parents=True)
    partial.write_bytes(b"partial model data")
    items = model_manager.list_downloads()
    match = next(item for item in items if item["filename"] == "weights.gguf")
    assert match["status"] == "paused"
    assert match["resumable"] is True
    assert match["downloaded_bytes"] == len(b"partial model data")
