import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from gamefactory.core.config import SERVER_DB

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    prompt TEXT NOT NULL,
    options TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'queued',
    mode TEXT NOT NULL DEFAULT 'local',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    type TEXT NOT NULL,
    payload TEXT NOT NULL,
    key TEXT,
    ts REAL NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS events_key ON events(project_id, key) WHERE key IS NOT NULL;
CREATE INDEX IF NOT EXISTS events_project ON events(project_id, seq);
"""


class Store:
    """SQLite-backed projects and append-only event log, safe for use from several processes."""

    def __init__(self, path: Path = SERVER_DB):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=30)
        conn.row_factory = sqlite3.Row
        return conn

    def create_project(self, project_id: str, prompt: str, options: Dict[str, Any], mode: str = "local") -> Dict[str, Any]:
        now = time.time()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO projects (id, title, prompt, options, status, mode, created_at, updated_at) VALUES (?, ?, ?, ?, 'queued', ?, ?, ?)",
                (project_id, prompt[:60], prompt, json.dumps(options), mode, now, now),
            )
        return self.get_project(project_id)

    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return self._project(row) if row else None

    def list_projects(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [self._project(row) for row in rows]

    def update_project(self, project_id: str, **fields: Any) -> None:
        allowed = {"title", "status", "mode"}
        assignments = {k: v for k, v in fields.items() if k in allowed}
        if not assignments:
            return
        columns = ", ".join(f"{k} = ?" for k in assignments)
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE projects SET {columns}, updated_at = ? WHERE id = ?", (*assignments.values(), time.time(), project_id))

    def append_event(self, project_id: str, type: str, payload: Dict[str, Any], key: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Append an event; returns None when `key` was already recorded (idempotent retries)."""
        ts = time.time()
        with self._lock, self._connect() as conn:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO events (project_id, type, payload, key, ts) VALUES (?, ?, ?, ?, ?)",
                (project_id, type, json.dumps(payload, default=str), key, ts),
            )
            if cursor.rowcount == 0:
                return None
            seq = cursor.lastrowid
        return {"seq": seq, "project_id": project_id, "type": type, "payload": payload, "ts": ts}

    def events_since(self, project_id: str, after_seq: int = 0, limit: int = 500) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT seq, type, payload, ts FROM events WHERE project_id = ? AND seq > ? ORDER BY seq LIMIT ?",
                (project_id, after_seq, limit),
            ).fetchall()
        return [{"seq": r["seq"], "project_id": project_id, "type": r["type"], "payload": json.loads(r["payload"]), "ts": r["ts"]} for r in rows]

    @staticmethod
    def _project(row: sqlite3.Row) -> Dict[str, Any]:
        project = dict(row)
        project["options"] = json.loads(project["options"])
        return project
