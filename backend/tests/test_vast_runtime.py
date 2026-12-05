import pytest
from app.vast_runtime import RuntimeStore, VastRuntimeManager, build_onstart_script, _safe_filename, _safe_model_id


def test_runtime_store_keeps_secret_server_side_and_public_status_redacts_it(tmp_path):
    store = RuntimeStore(tmp_path / "runtime.sqlite3")
    store.save(instance_id=123, model_id="owner/model", filename="model.Q4_K_M.gguf",
               api_key="private-runtime-token", status="provisioning")
    record = store.get()
    assert record["api_key"] == "private-runtime-token"
    manager = VastRuntimeManager()
    manager.store = store
    status = manager.public_status()
    assert status["instance_id"] == 123
    assert "api_key" not in status
    assert "private-runtime-token" not in str(status)


def test_remote_startup_uses_environment_for_model_and_token():
    script = build_onstart_script()
    assert '"$TOMOS_MODEL_URL"' in script
    assert '"$TOMOS_API_KEY"' in script
    assert "--host 127.0.0.1" in script
    assert "--api-key" in script
    assert "http://" not in script


def test_hugging_face_model_and_filename_validation():
    assert _safe_model_id("owner/model") == "owner/model"
    assert _safe_filename("model-Q4_K_M.gguf") == "model-Q4_K_M.gguf"
    with pytest.raises(ValueError):
        _safe_model_id("../private")
    with pytest.raises(ValueError):
        _safe_filename("../../escape.gguf")


def test_ssh_address_accepts_vast_port_mapping_and_rejects_missing_port():
    assert VastRuntimeManager._ssh_address({
        "public_ipaddr": "203.0.113.8",
        "ports": {"22/tcp": [{"HostPort": "31245"}]},
    }) == ("203.0.113.8", 31245)
    assert VastRuntimeManager._ssh_address({"public_ipaddr": "203.0.113.8"}) is None
