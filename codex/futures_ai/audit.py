"""Append-only hash-chained audit log."""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Dict, List, Optional

from . import config as C
from .common import sha256_text, to_jsonable


def append_audit(conn: sqlite3.Connection, actor: str, action: str, target: str, detail: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    last = conn.execute("SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    prev_hash = last["hash"] if last and last["hash"] else "GENESIS"
    ts = C.now_iso()
    detail_json = json.dumps(to_jsonable(detail or {}), ensure_ascii=False, sort_keys=True)
    h = sha256_text("|".join([prev_hash, ts, actor, action, target, detail_json]))
    conn.execute(
        "INSERT INTO audit_log (ts, actor, action, target, detail_json, prev_hash, hash) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (ts, actor, action, target, detail_json, prev_hash, h),
    )
    return {"ts": ts, "actor": actor, "action": action, "target": target, "hash": h, "prev_hash": prev_hash}


def list_audit(conn: sqlite3.Connection, limit: int = 200) -> List[Dict[str, Any]]:
    rows = conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["detail"] = json.loads(d.get("detail_json") or "{}")
        except Exception:
            d["detail"] = {}
        out.append(d)
    return out


def verify_audit_chain(conn: sqlite3.Connection) -> Dict[str, Any]:
    rows = conn.execute("SELECT * FROM audit_log ORDER BY id ASC").fetchall()
    prev = "GENESIS"
    for r in rows:
        if r["prev_hash"] != prev:
            return {"ok": False, "broken_at": r["id"], "reason": "prev_hash mismatch"}
        calc = sha256_text("|".join([r["prev_hash"], r["ts"], r["actor"], r["action"], r["target"], r["detail_json"]]))
        if calc != r["hash"]:
            return {"ok": False, "broken_at": r["id"], "reason": "hash mismatch"}
        prev = r["hash"]
    return {"ok": True, "count": len(rows), "head": prev}
