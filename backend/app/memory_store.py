"""Local SQLite text vault for durable, user-controlled conversation memories."""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def _database_path() -> Path:
    explicit = os.getenv("TOMOS_MEMORY_DB")
    if explicit:
        return Path(explicit).expanduser()
    data_dir = Path(os.getenv("TOMOS_DATA_DIR", Path.home() / ".local/share/tomos-ai-command-centre"))
    return data_dir / "memory-vault.sqlite3"


class MemoryStore:
    """Stores plain-text memories locally and provides simple keyword retrieval."""

    def __init__(self, database_path: str | None = None):
        self.database_path = Path(database_path).expanduser() if database_path else _database_path()
        if str(self.database_path) != ":memory:":
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialise()
        if str(self.database_path) != ":memory:":
            try:
                self.database_path.chmod(0o600)
            except OSError:
                pass

    def _connect(self):
        db = sqlite3.connect(str(self.database_path), timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _initialise(self):
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'General',
                    tags TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_memories_updated ON memories(updated_at DESC)")

    @staticmethod
    def _record(row):
        return {
            "id": row["id"], "title": row["title"], "content": row["content"],
            "category": row["category"], "tags": [tag for tag in row["tags"].split(",") if tag],
            "source": row["source"], "created_at": row["created_at"], "updated_at": row["updated_at"],
        }

    def list(self, query: str = "", category: str = "", limit: int = 200) -> list[dict]:
        clauses, values = [], []
        if query.strip():
            terms = [term for term in query.strip().split() if term]
            for term in terms:
                clauses.append("(title LIKE ? OR content LIKE ? OR tags LIKE ?)")
                pattern = f"%{term}%"
                values.extend([pattern, pattern, pattern])
        if category.strip() and category != "All":
            clauses.append("category = ?")
            values.append(category)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        values.append(max(1, min(limit, 500)))
        with self._connect() as db:
            rows = db.execute(f"SELECT * FROM memories{where} ORDER BY updated_at DESC LIMIT ?", values).fetchall()
        return [self._record(row) for row in rows]

    def get(self, memory_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
        return self._record(row) if row else None

    def save(self, data: dict) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        memory_id = data.get("id") or str(uuid4())
        with self._connect() as db:
            existing = db.execute("SELECT created_at FROM memories WHERE id = ?", (memory_id,)).fetchone()
            created_at = existing["created_at"] if existing else now
            db.execute("""
                INSERT INTO memories (id, title, content, category, tags, source, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET title=excluded.title, content=excluded.content,
                    category=excluded.category, tags=excluded.tags, source=excluded.source,
                    updated_at=excluded.updated_at
            """, (memory_id, data["title"].strip(), data["content"].strip(),
                  data.get("category", "General").strip(), ",".join(data.get("tags", [])),
                  data.get("source", "").strip(), created_at, now))
        return self.get(memory_id)

    def delete(self, memory_id: str) -> bool:
        with self._connect() as db:
            cursor = db.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        return cursor.rowcount > 0

    def search(self, query: str, limit: int = 5) -> list[dict]:
        if not query.strip():
            return []
        return self.list(query=query, limit=limit)
