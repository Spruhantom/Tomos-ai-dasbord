import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def _database_path() -> str:
    explicit = os.getenv("TOMOS_WORKFLOWS_DB")
    if explicit:
        return explicit
    data_dir = Path(os.getenv("TOMOS_DATA_DIR", Path.home() / ".local/share/tomos-ai-command-centre"))
    return str(data_dir / "workflows.sqlite3")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class WorkflowStore:
    """Persistent workflow definitions and bounded execution history."""

    def __init__(self, database_path: str | None = None):
        self.database_path = database_path or _database_path()
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS workflows (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    input TEXT NOT NULL DEFAULT '',
                    nodes_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS workflow_runs (
                    id TEXT PRIMARY KEY,
                    workflow_id TEXT NOT NULL,
                    workflow_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result TEXT NOT NULL,
                    nodes_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(workflow_id) REFERENCES workflows(id) ON DELETE CASCADE
                )
            """)
            connection.execute("CREATE INDEX IF NOT EXISTS idx_workflow_runs_created ON workflow_runs(created_at DESC)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_workflow_runs_workflow ON workflow_runs(workflow_id, created_at DESC)")

    def _connect(self):
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def save(self, workflow: dict) -> dict:
        now = _now()
        workflow_id = workflow.get("id") or str(uuid4())
        with self._connect() as connection:
            existing = connection.execute("SELECT created_at FROM workflows WHERE id = ?", (workflow_id,)).fetchone()
            created_at = existing["created_at"] if existing else now
            connection.execute("""
                INSERT INTO workflows (id, name, input, nodes_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name, input=excluded.input,
                    nodes_json=excluded.nodes_json, updated_at=excluded.updated_at
            """, (workflow_id, workflow["name"], workflow.get("input", ""),
                  json.dumps(workflow["nodes"]), created_at, now))
        return self.get(workflow_id)

    def get(self, workflow_id: str) -> dict | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM workflows WHERE id = ?", (workflow_id,)).fetchone()
        return self._workflow(row) if row else None

    def list_all(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM workflows ORDER BY updated_at DESC").fetchall()
        return [self._workflow(row) for row in rows]

    @staticmethod
    def _workflow(row) -> dict:
        return {
            "id": row["id"], "name": row["name"], "input": row["input"],
            "nodes": json.loads(row["nodes_json"]), "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def delete(self, workflow_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM workflows WHERE id = ?", (workflow_id,))
        return cursor.rowcount > 0

    def add_run(self, workflow_id: str, workflow_name: str, status: str, result: str, nodes: list[dict]) -> dict:
        run = {
            "id": str(uuid4()), "workflow_id": workflow_id, "name": workflow_name,
            "status": status, "result": result, "nodes": nodes, "at": _now(),
        }
        with self._connect() as connection:
            connection.execute("""
                INSERT INTO workflow_runs (id, workflow_id, workflow_name, status, result, nodes_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (run["id"], workflow_id, workflow_name, status, result, json.dumps(nodes), run["at"]))
            connection.execute("""
                DELETE FROM workflow_runs WHERE id IN (
                    SELECT id FROM workflow_runs ORDER BY created_at DESC LIMIT -1 OFFSET 100
                )
            """)
        return run

    def list_runs(self, workflow_id: str | None = None, limit: int = 20) -> list[dict]:
        limit = max(1, min(limit, 100))
        with self._connect() as connection:
            if workflow_id:
                rows = connection.execute(
                    "SELECT * FROM workflow_runs WHERE workflow_id = ? ORDER BY created_at DESC LIMIT ?",
                    (workflow_id, limit),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM workflow_runs ORDER BY created_at DESC LIMIT ?", (limit,)
                ).fetchall()
        return [{
            "id": row["id"], "workflow_id": row["workflow_id"], "name": row["workflow_name"],
            "status": row["status"], "result": row["result"], "nodes": json.loads(row["nodes_json"]),
            "at": row["created_at"],
        } for row in rows]
