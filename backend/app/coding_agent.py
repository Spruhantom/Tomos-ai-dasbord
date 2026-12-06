"""Persistent, approval-gated multi-step coding-agent runs."""
from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from pathlib import Path


class CodingAgentRunStore:
    """Track a bounded task plan and one explicitly approved step at a time."""

    def __init__(self, data_dir: Path | None = None):
        base = data_dir or Path(os.getenv(
            "TOMOS_DATA_DIR", Path.home() / ".local/share/tomos-ai-command-centre"
        ))
        base.mkdir(parents=True, exist_ok=True)
        self.database = base / "coding-agent-runs.sqlite3"
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA secure_delete=ON")
            db.execute("""
                CREATE TABLE IF NOT EXISTS coding_agent_runs (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    task TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    paths TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    steps TEXT NOT NULL,
                    current_step INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'ready',
                    current_plan_id TEXT,
                    step_applied INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                )
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(coding_agent_runs)").fetchall()}
            if "step_applied" not in columns:
                db.execute("ALTER TABLE coding_agent_runs ADD COLUMN step_applied INTEGER NOT NULL DEFAULT 0")
            db.execute("CREATE INDEX IF NOT EXISTS idx_agent_runs_workspace ON coding_agent_runs(workspace_id, updated_at DESC)")
        try:
            self.database.chmod(0o600)
        except OSError:
            pass

    def _connect(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _public(row):
        item = dict(row)
        item["paths"] = json.loads(item["paths"])
        item["steps"] = json.loads(item["steps"])
        item["completed_steps"] = item["current_step"] if item["status"] != "completed" else len(item["steps"])
        item["total_steps"] = len(item["steps"])
        item["next_step"] = item["steps"][item["current_step"]] if item["status"] != "completed" else None
        return item

    def create(self, workspace_id: str, task: str, provider: str, model: str,
               paths: list[str], summary: str, steps: list[str]) -> dict:
        if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
            raise ValueError("An autonomous run requires between one and eight steps.")
        clean_steps = [" ".join(str(step).split())[:500] for step in steps]
        if any(not step for step in clean_steps):
            raise ValueError("Agent steps cannot be empty.")
        clean_paths = list(dict.fromkeys(paths))
        if not clean_paths or len(clean_paths) > 8:
            raise ValueError("Select between one and eight source files.")
        now, run_id = time.time(), str(uuid.uuid4())
        with self._connect() as db:
            db.execute(
                """INSERT INTO coding_agent_runs
                (id,workspace_id,task,provider,model,paths,summary,steps,current_step,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,0,'ready',?,?)""",
                (run_id, workspace_id, task[:12000], provider, model, json.dumps(clean_paths),
                 summary[:2000], json.dumps(clean_steps), now, now),
            )
        return self.get(run_id)

    def get(self, run_id: str) -> dict:
        with self._connect() as db:
            row = db.execute("SELECT * FROM coding_agent_runs WHERE id=?", (run_id,)).fetchone()
        if row is None:
            raise ValueError("Autonomous coding run not found.")
        return self._public(row)

    def list(self, workspace_id: str, limit: int = 20) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM coding_agent_runs WHERE workspace_id=? ORDER BY updated_at DESC LIMIT ?",
                (workspace_id, max(1, min(int(limit), 50))),
            ).fetchall()
        return [self._public(row) for row in rows]

    def set_plan(self, run_id: str, plan_id: str) -> dict:
        if not plan_id:
            raise ValueError("A generated step plan ID is required.")
        with self._connect() as db:
            row = db.execute("SELECT status FROM coding_agent_runs WHERE id=?", (run_id,)).fetchone()
            if row is None:
                raise ValueError("Autonomous coding run not found.")
            if row["status"] == "completed":
                raise ValueError("This autonomous run is already complete.")
            db.execute(
                "UPDATE coding_agent_runs SET status='awaiting_approval',current_plan_id=?,step_applied=0,updated_at=? WHERE id=?",
                (plan_id, time.time(), run_id),
            )
        return self.get(run_id)

    def mark_applied(self, plan_id: str) -> None:
        """Record that the matching step plan was fully applied through the guarded API."""
        with self._connect() as db:
            db.execute(
                """UPDATE coding_agent_runs SET step_applied=1,updated_at=?
                WHERE current_plan_id=? AND status='awaiting_approval'""",
                (time.time(), plan_id),
            )

    def complete_step(self, run_id: str, plan_id: str, approved: bool) -> dict:
        if not approved:
            raise ValueError("Explicit approval is required before completing an agent step.")
        with self._connect() as db:
            row = db.execute("SELECT * FROM coding_agent_runs WHERE id=?", (run_id,)).fetchone()
            if row is None:
                raise ValueError("Autonomous coding run not found.")
            if row["status"] != "awaiting_approval" or row["current_plan_id"] != plan_id or not row["step_applied"]:
                raise ValueError("The active step must be fully applied through the approval endpoint before it can be completed.")
            steps = json.loads(row["steps"])
            next_index = row["current_step"] + 1
            status = "completed" if next_index >= len(steps) else "ready"
            db.execute(
                """UPDATE coding_agent_runs SET current_step=?,status=?,current_plan_id=NULL,updated_at=?
                WHERE id=?""",
                (next_index, status, time.time(), run_id),
            )
        return self.get(run_id)
