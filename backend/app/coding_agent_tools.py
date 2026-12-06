"""Persistent approval workflow for coding-agent sandbox tool requests."""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from pathlib import Path

from app.coding_jobs import COMMANDS


class CodingAgentToolStore:
    """Persist a single pending/active sandbox-tool request per agent run."""

    def __init__(self, database: Path):
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS coding_agent_tool_requests (
                id TEXT PRIMARY KEY, run_id TEXT NOT NULL, workspace_id TEXT NOT NULL,
                check_name TEXT NOT NULL, rationale TEXT NOT NULL, status TEXT NOT NULL,
                job_id TEXT, inspection TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_agent_tools_run ON coding_agent_tool_requests(run_id, created_at DESC)")

    def _connect(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _public(row):
        item = dict(row)
        item["inspection"] = json.loads(item["inspection"]) if item.get("inspection") else None
        return item

    def create(self, run: dict, check_name: str, rationale: str) -> dict:
        if check_name not in COMMANDS:
            raise ValueError("Choose a supported sandbox check.")
        clean = " ".join(rationale.split())
        if not clean or len(clean) > 1000:
            raise ValueError("Provide a concise reason for this sandbox check (1–1000 characters).")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            active = db.execute(
                "SELECT id FROM coding_agent_tool_requests WHERE run_id=? AND status IN ('pending','starting','approved')",
                (run["id"],),
            ).fetchone()
            if active:
                raise ValueError("This agent run already has a pending or active tool request.")
            now, request_id = time.time(), str(uuid.uuid4())
            db.execute(
                """INSERT INTO coding_agent_tool_requests
                (id,run_id,workspace_id,check_name,rationale,status,created_at,updated_at)
                VALUES(?,?,?,?,?,'pending',?,?)""",
                (request_id, run["id"], run["workspace_id"], check_name, clean, now, now),
            )
        return self.get(request_id)

    def get(self, request_id: str) -> dict:
        with self._connect() as db:
            row = db.execute("SELECT * FROM coding_agent_tool_requests WHERE id=?", (request_id,)).fetchone()
        if row is None:
            raise ValueError("Agent tool request not found.")
        return self._public(row)

    def latest(self, run_id: str):
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM coding_agent_tool_requests WHERE run_id=? ORDER BY created_at DESC LIMIT 1",
                (run_id,),
            ).fetchone()
        return self._public(row) if row else None

    def claim(self, request_id: str) -> dict:
        with self._connect() as db:
            changed = db.execute(
                "UPDATE coding_agent_tool_requests SET status='starting',updated_at=? WHERE id=? AND status='pending'",
                (time.time(), request_id),
            ).rowcount
        if not changed:
            raise ValueError("This tool request is no longer awaiting approval.")
        return self.get(request_id)

    def reject(self, request_id: str) -> dict:
        with self._connect() as db:
            changed = db.execute(
                "UPDATE coding_agent_tool_requests SET status='rejected',updated_at=? WHERE id=? AND status='pending'",
                (time.time(), request_id),
            ).rowcount
        if not changed:
            raise ValueError("This tool request is no longer awaiting approval.")
        return self.get(request_id)

    def attach_job(self, request_id: str, job_id: str) -> dict:
        with self._connect() as db:
            db.execute(
                "UPDATE coding_agent_tool_requests SET status='approved',job_id=?,updated_at=? WHERE id=? AND status='starting'",
                (job_id, time.time(), request_id),
            )
        return self.get(request_id)

    def mark_start_failed(self, request_id: str) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE coding_agent_tool_requests SET status='start_failed',updated_at=? WHERE id=? AND status='starting'",
                (time.time(), request_id),
            )

    def record_inspection(self, request_id: str, job_id: str, inspection: dict) -> dict:
        with self._connect() as db:
            changed = db.execute(
                """UPDATE coding_agent_tool_requests SET status='inspected',inspection=?,updated_at=?
                WHERE id=? AND job_id=? AND status='approved'""",
                (json.dumps(inspection, ensure_ascii=False), time.time(), request_id, job_id),
            ).rowcount
        if not changed:
            raise ValueError("The approved tool request could not be matched to this job.")
        return self.get(request_id)

    def latest_inspection(self, run_id: str):
        with self._connect() as db:
            row = db.execute(
                "SELECT inspection FROM coding_agent_tool_requests WHERE run_id=? AND inspection IS NOT NULL ORDER BY created_at DESC LIMIT 1",
                (run_id,),
            ).fetchone()
        return json.loads(row["inspection"]) if row else None
