"""Durable, bounded recovery cycles for supervised coding-agent failures."""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from pathlib import Path


MAX_RECOVERY_ATTEMPTS = 3
ACTIVE_STATES = {"proposed", "awaiting_test_approval", "test_pending", "running", "failed_review"}


class CodingRecoveryStore:
    """Persist proposed patches, approvals and bounded verification attempts."""

    def __init__(self, database: Path):
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS coding_recoveries (
                id TEXT PRIMARY KEY, run_id TEXT NOT NULL, workspace_id TEXT NOT NULL,
                source_request_id TEXT NOT NULL, source_job_id TEXT NOT NULL,
                check_name TEXT NOT NULL, status TEXT NOT NULL,
                attempt_count INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 3,
                plan_id TEXT, plan_json TEXT, backup_id TEXT, test_request_id TEXT,
                last_job_id TEXT, last_inspection TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_coding_recovery_run ON coding_recoveries(run_id, created_at DESC)")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_coding_recovery_test_request ON coding_recoveries(test_request_id) WHERE test_request_id IS NOT NULL")

    def _connect(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _public(row):
        item = dict(row)
        item["plan"] = json.loads(item.pop("plan_json")) if item.get("plan_json") else None
        item["last_inspection"] = json.loads(item["last_inspection"]) if item.get("last_inspection") else None
        return item

    def get(self, recovery_id: str) -> dict:
        with self._connect() as db:
            row = db.execute("SELECT * FROM coding_recoveries WHERE id=?", (recovery_id,)).fetchone()
        if row is None:
            raise ValueError("Recovery cycle not found.")
        return self._public(row)

    def latest(self, run_id: str):
        with self._connect() as db:
            row = db.execute("SELECT * FROM coding_recoveries WHERE run_id=? ORDER BY created_at DESC LIMIT 1", (run_id,)).fetchone()
        return self._public(row) if row else None

    def create(self, run: dict, source_request: dict, job: dict) -> dict:
        if job.get("status") not in {"failed", "interrupted"}:
            raise ValueError("Recovery is available only for a failed or interrupted sandbox check.")
        if source_request.get("status") != "inspected":
            raise ValueError("Inspect the failed sandbox output before proposing a recovery.")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            active = db.execute(
                "SELECT id FROM coding_recoveries WHERE run_id=? AND status IN ('proposed','awaiting_test_approval','test_pending','running','failed_review')",
                (run["id"],),
            ).fetchone()
            if active:
                raise ValueError("This agent run already has an active recovery cycle.")
            now, recovery_id = time.time(), str(uuid.uuid4())
            db.execute("""INSERT INTO coding_recoveries
                (id,run_id,workspace_id,source_request_id,source_job_id,check_name,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?,'proposed',?,?)""",
                (recovery_id, run["id"], run["workspace_id"], source_request["id"], job["id"], job["check_name"], now, now))
        return self.get(recovery_id)

    def save_plan(self, recovery_id: str, plan: dict) -> dict:
        safe_plan = dict(plan)
        with self._connect() as db:
            row = db.execute("SELECT status,attempt_count,max_attempts FROM coding_recoveries WHERE id=?", (recovery_id,)).fetchone()
            if row is None:
                raise ValueError("Recovery cycle not found.")
            if row["status"] not in {"proposed", "failed_review"} or row["attempt_count"] >= row["max_attempts"]:
                raise ValueError("This recovery cycle is not eligible for another fix proposal.")
            db.execute("UPDATE coding_recoveries SET status='proposed',plan_id=?,plan_json=?,updated_at=? WHERE id=?",
                       (plan["id"], json.dumps(safe_plan, ensure_ascii=False), time.time(), recovery_id))
        return self.get(recovery_id)

    def plan_for_apply(self, recovery_id: str) -> dict:
        item = self.get(recovery_id)
        if item["status"] not in {"proposed", "failed_review"} or not item["plan"]:
            raise ValueError("Generate and review a recovery patch before applying it.")
        return item["plan"]

    def mark_applied(self, recovery_id: str, backup_id: str, plan_completed: bool) -> dict:
        if not plan_completed:
            raise ValueError("Approve all files in the recovery patch before requesting a verification run.")
        with self._connect() as db:
            changed = db.execute(
                "UPDATE coding_recoveries SET status='awaiting_test_approval',backup_id=?,updated_at=? WHERE id=? AND status IN ('proposed','failed_review')",
                (backup_id, time.time(), recovery_id),
            ).rowcount
        if not changed:
            raise ValueError("Recovery patch is no longer awaiting approval.")
        return self.get(recovery_id)

    def attach_test_request(self, recovery_id: str, request_id: str) -> dict:
        with self._connect() as db:
            changed = db.execute(
                "UPDATE coding_recoveries SET status='test_pending',test_request_id=?,updated_at=? WHERE id=? AND status='awaiting_test_approval' AND attempt_count<max_attempts",
                (request_id, time.time(), recovery_id),
            ).rowcount
        if not changed:
            raise ValueError("Recovery is not ready for another approved verification attempt.")
        return self.get(recovery_id)

    def reject_test(self, request_id: str) -> None:
        with self._connect() as db:
            db.execute("UPDATE coding_recoveries SET status='awaiting_test_approval',test_request_id=NULL,updated_at=? WHERE test_request_id=? AND status='test_pending'",
                       (time.time(), request_id))

    def start_attempt(self, request_id: str, job_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM coding_recoveries WHERE test_request_id=? AND status='test_pending'", (request_id,)).fetchone()
            if row is None:
                return None
            if row["attempt_count"] >= row["max_attempts"]:
                raise ValueError("Recovery verification retry limit reached.")
            db.execute("UPDATE coding_recoveries SET status='running',attempt_count=attempt_count+1,last_job_id=?,updated_at=? WHERE id=?",
                       (job_id, time.time(), row["id"]))
        return self.get(row["id"])

    def finish_attempt(self, request_id: str, job: dict, inspection: dict) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM coding_recoveries WHERE test_request_id=?", (request_id,)).fetchone()
            if row is None:
                return None
            if job.get("status") == "succeeded":
                status = "completed"
            elif job.get("status") == "cancelled":
                status = "cancelled"
            elif row["attempt_count"] >= row["max_attempts"]:
                status = "stopped"
            else:
                status = "failed_review"
            db.execute("UPDATE coding_recoveries SET status=?,last_inspection=?,test_request_id=NULL,updated_at=? WHERE id=?",
                       (status, json.dumps(inspection, ensure_ascii=False), time.time(), row["id"]))
        return self.get(row["id"])

    def latest_for_request(self, request_id: str):
        with self._connect() as db:
            row = db.execute("SELECT * FROM coding_recoveries WHERE test_request_id=?", (request_id,)).fetchone()
        return self._public(row) if row else None
