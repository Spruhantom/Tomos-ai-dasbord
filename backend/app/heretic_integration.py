"""Optional Heretic CLI integration state; the CLI remains separately installed."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path


def _data_dir() -> Path:
    return Path(os.getenv("TOMOS_DATA_DIR", Path.home() / ".local/share/tomos-ai-command-centre")).expanduser()


class HereticIntegration:
    def __init__(self, state_path: str | None = None):
        self.state_path = Path(state_path).expanduser() if state_path else _data_dir() / "heretic-integration.json"
        self.state_path.parent.mkdir(parents=True, exist_ok=True)

    def _enabled(self) -> bool:
        try:
            return bool(json.loads(self.state_path.read_text(encoding="utf-8")).get("enabled", False))
        except (OSError, ValueError, AttributeError):
            return False

    def _write(self, enabled: bool) -> None:
        temporary = self.state_path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"enabled": enabled}), encoding="utf-8")
        try:
            temporary.chmod(0o600)
        except OSError:
            pass
        temporary.replace(self.state_path)
        try:
            self.state_path.chmod(0o600)
        except OSError:
            pass

    def status(self) -> dict:
        configured = os.getenv("TOMOS_HERETIC_BIN", "").strip()
        executable = configured if configured and Path(configured).is_file() else shutil.which("heretic")
        return {
            "enabled": self._enabled(),
            "installed": bool(executable),
            "executable": Path(executable).name if executable else None,
            "installation": "separate",
            "runs_in_dashboard": False,
            "note": "Heretic is an optional external CLI. TomOS does not install, execute or modify models with it yet.",
        }

    def set_enabled(self, enabled: bool) -> dict:
        self._write(enabled)
        return self.status()
