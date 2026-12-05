from fastapi.testclient import TestClient

from app import piper_tts
from app.main import app


client = TestClient(app)


def test_piper_voice_catalog_endpoint(monkeypatch):
    monkeypatch.setattr(piper_tts, "catalogue", lambda: [{
        "id": "en/en_GB/alan/medium/en_GB-alan-medium",
        "name": "Alan",
        "installed": False,
    }])
    monkeypatch.setattr(piper_tts, "install_status", lambda: {})
    response = client.get("/api/voice/piper/catalog")
    assert response.status_code == 200
    assert response.json()["voices"][0]["name"] == "Alan"
    assert response.json()["downloads"] == {}


def test_piper_install_rejects_voice_not_in_catalogue(monkeypatch):
    monkeypatch.setattr(piper_tts, "catalogue", lambda: [])
    response = client.post("/api/voice/piper/catalog/install/unknown")
    assert response.status_code == 404


def test_piper_uninstall_endpoint(monkeypatch):
    removed = []
    monkeypatch.setattr(piper_tts, "uninstall_voice", lambda voice_id: removed.append(voice_id))
    voice_id = "en/en_GB/alan/medium/en_GB-alan-medium"
    response = client.delete("/api/voice/piper/catalog/installed/" + voice_id)
    assert response.status_code == 200
    assert response.json()["status"] == "not_installed"
    assert removed == [voice_id]
