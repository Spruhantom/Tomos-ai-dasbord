from app.heretic_integration import HereticIntegration


def test_heretic_is_disabled_by_default_and_toggle_persists(tmp_path, monkeypatch):
    monkeypatch.setattr("app.heretic_integration.shutil.which", lambda _: None)
    manager = HereticIntegration(str(tmp_path / "heretic.json"))
    initial = manager.status()
    assert initial["enabled"] is False
    assert initial["installed"] is False
    assert manager.set_enabled(True)["enabled"] is True
    assert manager.status()["enabled"] is True
    assert manager.set_enabled(False)["enabled"] is False


def test_heretic_detects_configured_executable(tmp_path, monkeypatch):
    executable = tmp_path / "heretic"
    executable.write_text("#!/bin/sh\n")
    monkeypatch.setenv("TOMOS_HERETIC_BIN", str(executable))
    manager = HereticIntegration(str(tmp_path / "heretic.json"))
    assert manager.status()["installed"] is True
    assert manager.status()["executable"] == "heretic"
