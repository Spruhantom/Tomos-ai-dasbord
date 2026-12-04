"""Persistent registry for safe, instruction-only agent skills."""
from __future__ import annotations
import os
import sqlite3
from pathlib import Path
from typing import Any
from uuid import uuid4

class SkillValidationError(ValueError):
    """Invalid skill draft or registry operation."""

class SkillRegistry:
    def __init__(self, database_path: str | None = None) -> None:
        default_dir = Path(os.getenv("TOMOS_DATA_DIR", Path.home() / ".local" / "share" / "tomos-ai-command-centre"))
        self.database_path = str(database_path or os.getenv("TOMOS_SKILLS_DB", default_dir / "skills.sqlite3"))
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialise()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialise(self) -> None:
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS skills (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL,
                instructions TEXT NOT NULL, source_task TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('pending', 'active')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, approved_at TEXT
            )""")

    @staticmethod
    def _validate(name: str, description: str, instructions: str) -> None:
        if not isinstance(name, str) or not name.strip() or len(name) > 80:
            raise SkillValidationError("Skill name must be 1-80 characters.")
        if not isinstance(description, str) or not description.strip() or len(description) > 300:
            raise SkillValidationError("Skill description must be 1-300 characters.")
        if not isinstance(instructions, str) or not instructions.strip() or len(instructions) > 6000:
            raise SkillValidationError("Skill instructions must be 1-6000 characters.")

    @staticmethod
    def _record(row: sqlite3.Row) -> dict[str, Any]:
        return dict(row)

    def create_draft(self, *, name: str, description: str, instructions: str, source_task: str) -> dict:
        self._validate(name, description, instructions)
        if not source_task.strip() or len(source_task) > 12000:
            raise SkillValidationError("Source task must be 1-12000 characters.")
        skill_id = str(uuid4())
        with self._connect() as db:
            db.execute("INSERT INTO skills (id,name,description,instructions,source_task,status) VALUES (?,?,?,?,?,'pending')",
                       (skill_id, name.strip(), description.strip(), instructions.strip(), source_task.strip()))
            row = db.execute("SELECT * FROM skills WHERE id=?", (skill_id,)).fetchone()
        return self._record(row)

    def list_all(self) -> list[dict]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM skills ORDER BY created_at DESC, name ASC").fetchall()
        return [self._record(row) for row in rows]

    def get_active(self, skill_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM skills WHERE id=? AND status='active'", (skill_id,)).fetchone()
        return self._record(row) if row else None

    def instructions_for(self, skill_ids: list[str]) -> str:
        if not skill_ids:
            return "(No additional skills assigned.)"
        with self._connect() as db:
            placeholders = ",".join("?" for _ in skill_ids)
            rows = db.execute(f"SELECT name,instructions FROM skills WHERE status='active' AND id IN ({placeholders})",
                              tuple(skill_ids)).fetchall()
        return "\n\n".join(f"### {row['name']}\n{row['instructions']}" for row in rows) or "(No approved skills assigned.)"

    def approve(self, skill_id: str) -> dict:
        with self._connect() as db:
            cursor = db.execute("UPDATE skills SET status='active', approved_at=CURRENT_TIMESTAMP WHERE id=? AND status='pending'",
                                (skill_id,))
            if cursor.rowcount == 0:
                row = db.execute("SELECT * FROM skills WHERE id=?", (skill_id,)).fetchone()
                if row is None:
                    raise SkillValidationError("Skill not found.")
                return self._record(row)
            row = db.execute("SELECT * FROM skills WHERE id=?", (skill_id,)).fetchone()
        return self._record(row)

    def delete(self, skill_id: str) -> None:
        with self._connect() as db:
            cursor = db.execute("DELETE FROM skills WHERE id=?", (skill_id,))
            if cursor.rowcount == 0:
                raise SkillValidationError("Skill not found.")
