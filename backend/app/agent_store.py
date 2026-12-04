"""SQLite persistence for agent profiles."""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any


class AgentStore:
    def __init__(self, database_path: str | None = None) -> None:
        data_dir = Path(os.getenv("TOMOS_DATA_DIR", Path.home() / ".local" / "share" / "tomos-ai-command-centre"))
        self.database_path = str(database_path or os.getenv("TOMOS_AGENTS_DB", data_dir / "agents.sqlite3"))
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialise()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _initialise(self) -> None:
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS agents (
                    id TEXT PRIMARY KEY,
                    profile_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def list_all(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT profile_json FROM agents ORDER BY created_at, id").fetchall()
        return [json.loads(row["profile_json"]) for row in rows]

    def save(self, profile: dict[str, Any]) -> None:
        agent_id = profile.get("id")
        if not isinstance(agent_id, str) or not agent_id:
            raise ValueError("Agent profile must have an ID.")
        payload = json.dumps(profile, ensure_ascii=False, separators=(",", ":"))
        with self._connect() as db:
            db.execute(
                """INSERT INTO agents (id, profile_json) VALUES (?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                     profile_json=excluded.profile_json,
                     updated_at=CURRENT_TIMESTAMP""",
                (agent_id, payload),
            )

    def delete(self, agent_id: str) -> bool:
        with self._connect() as db:
            cursor = db.execute("DELETE FROM agents WHERE id=?", (agent_id,))
        return cursor.rowcount > 0
