"""Persistent, cancellable coding-check jobs."""
from __future__ import annotations

import os
import shutil
import sqlite3
import threading
import time
import uuid
from app.source_snapshot import create_source_snapshot, remove_source_snapshot
from pathlib import Path


MAX_ACTIVE_JOBS = 2

COMMANDS = {
    "pytest": (["pytest", "-q", "-p", "no:cacheprovider"], "python"),
    "python -m pytest": (["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"], "python"),
    "npm run build": (["npm", "run", "build", "--", "--outDir", "/workspace/out/dist"], "node"),
    "npm test": (["npm", "test", "--", "--run"], "node"),
    "cargo test": (["cargo", "test"], "rust"),
    "go test ./...": (["go", "test", "./..."], "go"),
}


class CodingJobManager:
    """Run approved sandbox checks in background threads and persist their history."""

    def __init__(self, workspace):
        self.workspace = workspace
        self.database = workspace.meta.parent / "coding-jobs.sqlite3"
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._cancel: dict[str, threading.Event] = {}
        self._threads: dict[str, threading.Thread] = {}
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=DELETE")
            db.execute("PRAGMA secure_delete=ON")
            db.execute("""
                CREATE TABLE IF NOT EXISTS coding_jobs (
                    id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, check_name TEXT NOT NULL,
                    command TEXT NOT NULL, status TEXT NOT NULL, progress TEXT NOT NULL,
                    created_at REAL NOT NULL, started_at REAL, updated_at REAL NOT NULL,
                    finished_at REAL, stdout TEXT NOT NULL DEFAULT '', stderr TEXT NOT NULL DEFAULT '',
                    error TEXT, output_dir TEXT, attempt INTEGER NOT NULL DEFAULT 1, retry_of TEXT,
                    failure_code TEXT, retryable INTEGER NOT NULL DEFAULT 0, heartbeat_at REAL
                )
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(coding_jobs)").fetchall()}
            migrations = {
                "output_dir": "TEXT",
                "attempt": "INTEGER NOT NULL DEFAULT 1",
                "retry_of": "TEXT",
                "failure_code": "TEXT",
                "retryable": "INTEGER NOT NULL DEFAULT 0",
                "heartbeat_at": "REAL",
            }
            for name, definition in migrations.items():
                if name not in columns:
                    db.execute(f"ALTER TABLE coding_jobs ADD COLUMN {name} {definition}")
            now = time.time()
            db.execute("""
                UPDATE coding_jobs SET status='interrupted',
                progress='Backend restarted before this task completed.',
                failure_code='backend_restart', retryable=1,
                updated_at=?, finished_at=? WHERE status IN ('queued','running','cancelling')
            """, (now, now))
        try:
            self.database.chmod(0o600)
        except OSError:
            pass

    def _connect(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _update(self, job_id: str, **fields):
        if not fields:
            return
        fields["updated_at"] = time.time()
        assignments = ", ".join(f"{key}=?" for key in fields)
        with self._connect() as db:
            db.execute(f"UPDATE coding_jobs SET {assignments} WHERE id=?", (*fields.values(), job_id))

    def start(self, workspace_id: str, check_name: str, approved: bool, attempt: int = 1, retry_of: str | None = None):
        if not approved:
            raise ValueError("Explicit approval is required before running project commands.")
        if check_name not in COMMANDS:
            raise ValueError("Choose a supported build or test command.")
        _, root = self.workspace._get(workspace_id)
        command, runtime_name = COMMANDS[check_name]
        runtime = runtime_name if self.workspace.sandbox._runtime_root is not None else None
        job_id = str(uuid.uuid4())
        artifacts = self.database.parent / "coding-job-artifacts" / job_id
        snapshot, output_dir = create_source_snapshot(root, artifacts / "source", artifacts / "output")
        now = time.time()
        try:
            with self._connect() as db:
                # Serialize admission across backend workers/processes. This prevents
                # a burst of approved jobs from exhausting CPU, memory or cgroup slots.
                db.execute("BEGIN IMMEDIATE")
                active = db.execute(
                    "SELECT workspace_id, COUNT(*) AS count FROM coding_jobs "
                    "WHERE status IN ('queued','running','cancelling') GROUP BY workspace_id"
                ).fetchall()
                active_total = sum(row["count"] for row in active)
                if any(row["workspace_id"] == workspace_id for row in active):
                    raise ValueError("A coding check is already active for this workspace.")
                if active_total >= MAX_ACTIVE_JOBS:
                    raise ValueError(f"TomOS allows at most {MAX_ACTIVE_JOBS} active coding checks at once.")
                db.execute(
                    "INSERT INTO coding_jobs(id,workspace_id,check_name,command,status,progress,created_at,updated_at,output_dir,attempt,retry_of,heartbeat_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (job_id, workspace_id, check_name, " ".join(command), "queued", "Waiting for sandbox worker.", now, now, str(output_dir), max(1, attempt), retry_of, now),
                )
        except Exception:
            remove_source_snapshot(snapshot)
            shutil.rmtree(output_dir, ignore_errors=True)
            raise
        cancel_event = threading.Event()
        thread = threading.Thread(
            target=self._execute, args=(job_id, command, snapshot, output_dir, runtime, cancel_event),
            name=f"tomos-coding-{job_id[:8]}", daemon=True,
        )
        with self._lock:
            self._cancel[job_id] = cancel_event
            self._threads[job_id] = thread
        thread.start()
        return self.get(job_id)

    def _execute(self, job_id, command, snapshot: Path, output_dir: Path, runtime, cancel_event):
        if cancel_event.is_set():
            self._update(job_id, status="cancelled", progress="Cancelled before sandbox launch.", finished_at=time.time())
            remove_source_snapshot(snapshot)
            with self._lock:
                self._cancel.pop(job_id, None)
                self._threads.pop(job_id, None)
            return
        self._update(job_id, status="running", progress="Starting isolated sandbox execution.", started_at=time.time(),
                     heartbeat_at=time.time())
        try:
            result = self.workspace.sandbox.run(
                command, snapshot, timeout=300, runtime=runtime, cancel_event=cancel_event,
                source_read_only=True, output_dir=output_dir,
                progress_callback=lambda elapsed: self._update(
                    job_id, progress=f"Running inside sandbox · {int(elapsed)} seconds elapsed.",
                    heartbeat_at=time.time()
                ),
            )
            return_code = int(getattr(result, "returncode", 0) or 0)
            if return_code == 0:
                self._update(job_id, status="succeeded", progress="Check completed successfully.",
                             stdout=result.stdout[-10000:], stderr=result.stderr[-3000:], finished_at=time.time(),
                             heartbeat_at=time.time(), failure_code=None, retryable=0)
            else:
                self._update(job_id, status="failed",
                             progress=f"Check exited with status {return_code}.",
                             stdout=result.stdout[-10000:], stderr=result.stderr[-3000:],
                             error=f"Command exited with status {return_code}.",
                             finished_at=time.time(), heartbeat_at=time.time(),
                             failure_code="test_failed", retryable=1)
        except Exception as exc:
            cancelled = cancel_event.is_set()
            message = str(exc)[:3000]
            code = self._failure_code(message, cancelled)
            self._update(job_id, status="cancelled" if cancelled else "failed",
                         progress="Execution cancelled." if cancelled else "Sandbox check failed.",
                         error=message, finished_at=time.time(), heartbeat_at=time.time(),
                         failure_code=code, retryable=0 if cancelled else 1)
        finally:
            remove_source_snapshot(snapshot)
            with self._lock:
                self._cancel.pop(job_id, None)
                self._threads.pop(job_id, None)

    @staticmethod
    def _failure_code(message: str, cancelled: bool = False) -> str:
        if cancelled:
            return "cancelled"
        lowered = message.lower()
        if "timed out" in lowered or "timeout" in lowered:
            return "timeout"
        if "bubblewrap" in lowered or "sandbox runtime" in lowered or "namespace" in lowered:
            return "sandbox_unavailable"
        if "runtime" in lowered or "executable" in lowered:
            return "runtime_unavailable"
        return "command_failed"

    def get(self, job_id: str):
        with self._connect() as db:
            row = db.execute("SELECT * FROM coding_jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise ValueError("Coding job not found.")
        return dict(row)

    def history(self, workspace_id: str, limit: int = 20):
        self.workspace._get(workspace_id)
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM coding_jobs WHERE workspace_id=? ORDER BY created_at DESC LIMIT ?",
                (workspace_id, max(1, min(limit, 50))),
            ).fetchall()
        return [dict(row) for row in rows]

    def cancel(self, job_id: str):
        with self._lock:
            event = self._cancel.get(job_id)
        job = self.get(job_id)
        if job["status"] not in {"queued", "running", "cancelling"}:
            raise ValueError("Only queued or running coding jobs can be cancelled.")
        if event is None:
            raise ValueError("This job is no longer attached to an active worker.")
        event.set()
        self._update(job_id, progress="Cancellation requested; stopping sandbox processes.")
        return self.get(job_id)

    def retry(self, job_id: str, approved: bool):
        if not approved:
            raise ValueError("Explicit approval is required before retrying a project command.")
        previous = self.get(job_id)
        if previous["status"] not in {"failed", "cancelled", "interrupted"}:
            raise ValueError("Only failed, cancelled or interrupted jobs can be retried.")
        return self.start(previous["workspace_id"], previous["check_name"], approved=True,
                          attempt=int(previous.get("attempt") or 1) + 1, retry_of=job_id)
