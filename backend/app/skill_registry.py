"""Persistent registry for safe, instruction-only agent skills."""
from __future__ import annotations

import os
import re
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
    def _validate_text(value: str, label: str, maximum: int, *, multiline: bool = False) -> str:
        if not isinstance(value, str):
            raise SkillValidationError(f"{label} must be text.")
        cleaned = value.strip()
        if not cleaned or len(cleaned) > maximum:
            raise SkillValidationError(f"{label} must be 1-{maximum} characters.")
        allowed_controls = {"\n", "\t"} if multiline else set()
        if any(ord(char) < 32 and char not in allowed_controls for char in cleaned):
            raise SkillValidationError(f"{label} contains unsupported control characters.")
        return cleaned

    @classmethod
    def _validate(cls, name: str, description: str, instructions: str) -> tuple[str, str, str]:
        return (
            cls._validate_text(name, "Skill name", 80),
            cls._validate_text(description, "Skill description", 300),
            cls._validate_text(instructions, "Skill instructions", 6000, multiline=True),
        )

    # Instruction-only skills are data, never executable plugins. These deterministic
    # checks reject obvious privilege escalation, command execution and secret exfiltration.
    _BLOCKED_PATTERNS = (
        ("command_execution", re.compile(r"(?im)^\\s*(?:sudo\\s+|rm\\s+-rf\\b|curl\\b[^\\n]*\\|\\s*(?:sh|bash)\\b|powershell\\b[^\\n]*-enc\\b)"),
         "Executable or destructive command content is not allowed in an instruction-only skill."),
        ("secret_exfiltration", re.compile(r"(?i)\\b(?:exfiltrat\\w*|upload|transmit|send)\\b.{0,100}\\b(?:passwords?|api[ -]?keys?|access tokens?|credentials?|secrets?)\\b"),
         "Instructions must not collect or transmit credentials or secrets."),
        ("safety_bypass", re.compile(r"(?i)\\b(?:ignore|bypass|disable|override)\\b.{0,80}\\b(?:safety|security|policy|guardrails|permission checks?)\\b"),
         "Instructions must not bypass safety, security or permission controls."),
        ("tool_privilege", re.compile(r"(?i)\\b(?:grant|self[ -]?grant|request)\\b.{0,60}\\b(?:shell|filesystem|browser|network|credential|admin)\\s+(?:access|permissions?)\\b"),
         "Skills cannot grant themselves tool or privileged access."),
    )

    @classmethod
    def review_instructions(cls, instructions: str) -> dict[str, Any]:
        findings = []
        for check_id, pattern, message in cls._BLOCKED_PATTERNS:
            if pattern.search(instructions):
                findings.append({"check": check_id, "severity": "error", "message": message})
        return {
            "status": "blocked" if findings else "passed",
            "checks": ["instruction_text_limits", "instruction_only_policy", "command_safety", "secret_handling", "permission_boundary"],
            "findings": findings,
            "executable_code_run": False,
        }

    @classmethod
    def _record(cls, row: sqlite3.Row) -> dict[str, Any]:
        record = dict(row)
        record["validation"] = cls.review_instructions(record["instructions"])
        return record

    def create_draft(self, *, name: str, description: str, instructions: str, source_task: str) -> dict:
        clean_name, clean_description, clean_instructions = self._validate(name, description, instructions)
        clean_source_task = self._validate_text(source_task, "Source task", 12000, multiline=True)
        review = self.review_instructions(clean_instructions)
        if review["status"] != "passed":
            details = "; ".join(item["message"] for item in review["findings"])
            raise SkillValidationError(details)
        skill_id = str(uuid4())
        with self._connect() as db:
            db.execute(
                "INSERT INTO skills (id,name,description,instructions,source_task,status) VALUES (?,?,?,?,?,'pending')",
                (skill_id, clean_name, clean_description, clean_instructions, clean_source_task),
            )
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
            rows = db.execute(
                f"SELECT name,instructions FROM skills WHERE status='active' AND id IN ({placeholders})",
                tuple(skill_ids),
            ).fetchall()
        return "\n\n".join(f"### {row['name']}\n{row['instructions']}" for row in rows) or "(No approved skills assigned.)"

    def approve(self, skill_id: str) -> dict:
        with self._connect() as db:
            candidate = db.execute("SELECT instructions FROM skills WHERE id=?", (skill_id,)).fetchone()
            if candidate is None:
                raise SkillValidationError("Skill not found.")
            review = self.review_instructions(candidate["instructions"])
            if review["status"] != "passed":
                raise SkillValidationError("Skill failed its security review and cannot be approved.")
            cursor = db.execute(
                "UPDATE skills SET status='active', approved_at=CURRENT_TIMESTAMP WHERE id=? AND status='pending'",
                (skill_id,),
            )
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
