"""Persistent task queue worker for unattended runs (SQLite-backed)."""
from __future__ import annotations

import sqlite3
from typing import Any, Dict, Optional

from ..audit import append_audit
from ..pipeline.orchestrator import run_daily_cycle
from ..review.service import generate_review
from ..util import canonical_json, now_iso, parse_json, today_str


def enqueue_job(conn: sqlite3.Connection, kind: str, payload: Optional[Dict[str, Any]] = None) -> str:
    import uuid
    tid = "JOB-" + uuid.uuid4().hex[:8].upper()
    conn.execute(
        "INSERT INTO tasks (id, kind, status, payload_json) VALUES (?,?,?,?)",
        (tid, f"job:{kind}", "queued", canonical_json(payload or {})),
    )
    conn.commit()
    append_audit(conn, "program", "任务入队", tid, {"kind": kind})
    return tid


def recover_stale(conn: sqlite3.Connection) -> int:
    """Recover jobs left 'running' after a crash by re-queueing them."""
    cur = conn.execute("UPDATE tasks SET status='queued' WHERE kind LIKE 'job:%' AND status='running'")
    conn.commit()
    return cur.rowcount


def work_once(conn: sqlite3.Connection, mode: str | None = None) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT * FROM tasks WHERE kind LIKE 'job:%' AND status IN ('queued','retrying') ORDER BY created_at ASC LIMIT 1"
    ).fetchone()
    if not row:
        return None
    tid = row["id"]
    conn.execute("UPDATE tasks SET status='running', started_at=? WHERE id=?", (now_iso(), tid))
    conn.commit()
    payload = parse_json(row["payload_json"], {}) or {}
    kind = row["kind"].split(":", 1)[1]
    try:
        if kind == "cycle":
            result = run_daily_cycle(conn, payload.get("date") or today_str(), mode=mode)
        elif kind == "review":
            result = generate_review(conn, payload.get("kind", "weekly"), payload.get("date"), mode=mode)
        else:
            raise ValueError(f"unknown job kind {kind}")
        conn.execute("UPDATE tasks SET status='succeeded', ended_at=?, result_json=? WHERE id=?",
                     (now_iso(), canonical_json(result), tid))
        conn.commit()
        return {"task_id": tid, "kind": kind, "status": "succeeded", "result": result}
    except Exception as exc:
        conn.execute("UPDATE tasks SET status='failed', ended_at=?, result_json=? WHERE id=?",
                     (now_iso(), canonical_json({"error": str(exc)}), tid))
        conn.commit()
        append_audit(conn, "program", "任务失败", tid, {"kind": kind, "error": str(exc)})
        return {"task_id": tid, "kind": kind, "status": "failed", "error": str(exc)}
