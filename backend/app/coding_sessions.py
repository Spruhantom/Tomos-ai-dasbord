"""Durable coding-agent sessions and checkpoints."""
from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from pathlib import Path


class CodingSessionStore:
    """Persist bounded agent context so work can resume after a restart."""

    def __init__(self, data_dir: Path | None = None):
        base = data_dir or Path(os.getenv(
            "TOMOS_DATA_DIR", Path.home() / ".local/share/tomos-ai-command-centre"
        ))
        base.mkdir(parents=True, exist_ok=True)
        self.database = base / "coding-sessions.sqlite3"
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA secure_delete=ON")
            db.execute("""
                CREATE TABLE IF NOT EXISTS coding_sessions (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    checkpoint TEXT NOT NULL DEFAULT '{}',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS coding_session_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL REFERENCES coding_sessions(id) ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_coding_sessions_workspace ON coding_sessions(workspace_id, updated_at DESC)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_coding_events_session ON coding_session_events(session_id, id)")
        try:
            self.database.chmod(0o600)
        except OSError:
            pass

    def _connect(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def create(self, workspace_id: str, title: str) -> dict:
        title = " ".join(str(title).split())[:160] or "Coding session"
        now = time.time()
        session_id = str(uuid.uuid4())
        with self._connect() as db:
            db.execute(
                "INSERT INTO coding_sessions(id,workspace_id,title,status,created_at,updated_at) VALUES(?,?,?,'active',?,?)",
                (session_id, workspace_id, title, now, now),
            )
        return self.get(session_id)

    def list(self, workspace_id: str, limit: int = 20) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM coding_sessions WHERE workspace_id=? ORDER BY updated_at DESC LIMIT ?",
                (workspace_id, max(1, min(int(limit), 50))),
            ).fetchall()
        return [self._public(row) for row in rows]

    @staticmethod
    def _public(row):
        item = dict(row)
        item["checkpoint"] = json.loads(item.pop("checkpoint") or "{}")
        return item

    def get(self, session_id: str) -> dict:
        with self._connect() as db:
            row = db.execute("SELECT * FROM coding_sessions WHERE id=?", (session_id,)).fetchone()
            if row is None:
                raise ValueError("Coding session not found.")
            events = db.execute(
                "SELECT role,content,created_at FROM coding_session_events WHERE session_id=? ORDER BY id",
                (session_id,),
            ).fetchall()
        item = self._public(row)
        item["events"] = [dict(event) for event in events]
        return item

    def add_event(self, session_id: str, role: str, content: str) -> dict:
        if role not in {"system", "user", "assistant", "tool"}:
            raise ValueError("Unsupported coding-session event role.")
        if not isinstance(content, str) or not content.strip() or len(content) > 20000:
            raise ValueError("Session event content must be between 1 and 20,000 characters.")
        now = time.time()
        with self._connect() as db:
            if not db.execute("SELECT 1 FROM coding_sessions WHERE id=?", (session_id,)).fetchone():
                raise ValueError("Coding session not found.")
            count = db.execute(
                "SELECT COUNT(*) FROM coding_session_events WHERE session_id=?", (session_id,)
            ).fetchone()[0]
            if count >= 500:
                raise ValueError("Coding session reached the 500-event retention limit.")
            db.execute(
                "INSERT INTO coding_session_events(session_id,role,content,created_at) VALUES(?,?,?,?)",
                (session_id, role, content.strip(), now),
            )
            db.execute("UPDATE coding_sessions SET updated_at=? WHERE id=?", (now, session_id))
        return self.get(session_id)

    def checkpoint(self, session_id: str, data: dict) -> dict:
        if not isinstance(data, dict):
            raise ValueError("Session checkpoint must be an object.")
        encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        if len(encoded) > 100000:
            raise ValueError("Session checkpoint exceeds 100 KB.")
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE coding_sessions SET checkpoint=?,updated_at=? WHERE id=?",
                (encoded, time.time(), session_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Coding session not found.")
        return self.get(session_id)

    def close(self, session_id: str) -> dict:
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE coding_sessions SET status='closed',updated_at=? WHERE id=?",
                (time.time(), session_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Coding session not found.")
        return self.get(session_id)
