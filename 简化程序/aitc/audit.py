"""Append-only audit log with hash chain."""
from __future__ import annotations

import sqlite3
from typing import Any, Optional

from .util import canonical_json, now_iso, sha256_hex


def append_audit(conn: sqlite3.Connection, actor: str, action: str, target: str = "", detail: Optional[Any] = None) -> dict:
    row = conn.execute("SELECT record_hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
    prev_hash = row["record_hash"] if row else ""
    ts = now_iso()
    detail_json = canonical_json(detail or {})
    record_hash = sha256_hex("|".join([prev_hash, actor, action, target or "", detail_json, ts]))
    cur = conn.execute(
        "INSERT INTO audit_log (ts, actor, action, target, detail_json, prev_hash, record_hash) VALUES (?,?,?,?,?,?,?)",
        (ts, actor, action, target or "", detail_json, prev_hash, record_hash),
    )
    conn.commit()
    return {"seq": cur.lastrowid, "record_hash": record_hash, "prev_hash": prev_hash}


def verify_audit_chain(conn: sqlite3.Connection) -> bool:
    rows = conn.execute("SELECT seq, ts, actor, action, target, detail_json, prev_hash, record_hash FROM audit_log ORDER BY seq ASC").fetchall()
    prev = ""
    for r in rows:
        expected = sha256_hex("|".join([prev, r["actor"], r["action"], r["target"] or "", r["detail_json"], r["ts"]]))
        if r["prev_hash"] != prev or r["record_hash"] != expected:
            return False
        prev = r["record_hash"]
    return True
