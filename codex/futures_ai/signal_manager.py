"""Signal lifecycle manager: unique Signal IDs, creation, expiry and evaluation status."""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Dict, List, Optional

from . import common as U
from . import config as C
from . import db as D

STATUS_ACTIVE = "ACTIVE"
STATUS_TRIGGERED = "TRIGGERED"
STATUS_EXPIRED = "EXPIRED"
STATUS_CANCELLED = "CANCELLED"
STATUS_WATCH = "WATCH"
STATUS_REJECTED = "REJECTED"

VERDICT_STATUS = {
    "APPROVED": STATUS_ACTIVE,
    "WATCH": STATUS_WATCH,
    "REJECTED": STATUS_REJECTED,
}


def make_signal_id(trade_date: str, root: str) -> str:
    day = trade_date.replace("-", "")
    return "SIG-%s-%s" % (day, root.upper())


def _row_to_dict(row: Dict[str, Any]) -> Dict[str, Any]:
    d = dict(row)
    for key in ("reasons_json", "invalidations_json"):
        raw = d.get(key)
        if raw:
            try:
                d[key.replace("_json", "")] = json.loads(raw)
            except Exception:
                d[key.replace("_json", "")] = []
        else:
            d[key.replace("_json", "")] = []
    return d


def upsert_signal(conn: sqlite3.Connection, sig: Dict[str, Any]) -> Dict[str, Any]:
    now = C.now_iso()
    clean = dict(sig)
    reasons = clean.pop("reasons", clean.get("risk_reasons", []))
    invalidations = clean.pop("invalidations", [])
    cols = [
        "signal_id", "trade_date", "for_date", "symbol", "contract", "root", "name", "exchange", "sector",
        "direction", "verdict", "status", "strategy", "entry", "entry_low", "entry_high", "hard_stop", "target",
        "lots", "confidence", "score", "atr14", "price", "price_time", "price_source", "risk_amount",
        "margin_required", "risk_pct", "rr_ratio", "reasons_json", "invalidations_json", "logic",
        "data_status", "outcome", "exit_price", "pnl", "r_multiple", "created_at", "updated_at",
        "reviewed_at", "expires_at",
    ]
    values = {
        "signal_id": clean["signal_id"], "trade_date": clean["trade_date"], "for_date": clean.get("for_date"),
        "symbol": clean["symbol"], "contract": clean.get("contract") or clean["symbol"],
        "root": clean.get("root"), "name": clean.get("name"), "exchange": clean.get("exchange"),
        "sector": clean.get("sector"), "direction": clean.get("direction"), "verdict": clean.get("verdict"),
        "status": clean.get("status") or VERDICT_STATUS.get(clean.get("verdict") or "", "WATCH"),
        "strategy": clean.get("strategy"), "entry": clean.get("entry"), "entry_low": clean.get("entry_low"),
        "entry_high": clean.get("entry_high"), "hard_stop": clean.get("hard_stop"), "target": clean.get("target"),
        "lots": clean.get("lots", 0), "confidence": clean.get("confidence"), "score": clean.get("score"),
        "atr14": clean.get("atr14"), "price": clean.get("price"), "price_time": clean.get("price_time"),
        "price_source": clean.get("price_source"), "risk_amount": clean.get("risk_amount", 0.0),
        "margin_required": clean.get("margin_required", 0.0), "risk_pct": clean.get("risk_pct", 0.0),
        "rr_ratio": clean.get("rr_ratio"),
        "reasons_json": json.dumps(U.to_jsonable(reasons), ensure_ascii=False),
        "invalidations_json": json.dumps(U.to_jsonable(invalidations), ensure_ascii=False),
        "logic": clean.get("logic"), "data_status": clean.get("data_status"),
        "outcome": clean.get("outcome"), "exit_price": clean.get("exit_price"),
        "pnl": clean.get("pnl"), "r_multiple": clean.get("r_multiple"),
        "created_at": clean.get("created_at") or now, "updated_at": now,
        "reviewed_at": clean.get("reviewed_at"), "expires_at": clean.get("expires_at"),
    }
    placeholders = ",".join(["?"] * len(cols))
    updates = ",".join(["%s=excluded.%s" % (c, c) for c in cols if c not in ("signal_id", "created_at")])
    conn.execute(
        "INSERT INTO signals (%s) VALUES (%s) ON CONFLICT(signal_id) DO UPDATE SET %s" % (",".join(cols), placeholders, updates),
        tuple(values[c] for c in cols),
    )
    return get_signal(conn, values["signal_id"]) or values


def get_signal(conn: sqlite3.Connection, signal_id: str) -> Optional[Dict[str, Any]]:
    row = conn.execute("SELECT * FROM signals WHERE signal_id = ?", (signal_id,)).fetchone()
    return _row_to_dict(row) if row else None


def list_signals(conn: sqlite3.Connection, trade_date: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
    if trade_date:
        rows = conn.execute(
            "SELECT * FROM signals WHERE trade_date = ? ORDER BY ABS(COALESCE(score,0)) DESC, signal_id ASC",
            (trade_date,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM signals ORDER BY trade_date DESC, ABS(COALESCE(score,0)) DESC, signal_id ASC LIMIT ?",
            (limit,),
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def update_status(conn: sqlite3.Connection, signal_id: str, status: str, **fields: Any) -> Optional[Dict[str, Any]]:
    now = C.now_iso()
    sets = ["status = ?", "updated_at = ?"]
    params: List[Any] = [status, now]
    for k, v in fields.items():
        if v is not None:
            sets.append("%s = ?" % k)
            params.append(v)
    params.append(signal_id)
    conn.execute("UPDATE signals SET %s WHERE signal_id = ?" % ", ".join(sets), tuple(params))
    return get_signal(conn, signal_id)


def expire_active_before(conn: sqlite3.Connection, trade_date: str) -> int:
    cur = conn.execute(
        "UPDATE signals SET status = ?, updated_at = ? WHERE status = ? AND trade_date < ?",
        (STATUS_EXPIRED, C.now_iso(), STATUS_ACTIVE, trade_date),
    )
    return cur.rowcount


def cancel_signal(conn: sqlite3.Connection, signal_id: str, reason: Optional[str] = None, actor: str = "hermes") -> Dict[str, Any]:
    from . import audit as AUDIT

    sig = get_signal(conn, signal_id)
    if not sig:
        return {"ok": False, "error": "未找到信号 %s" % signal_id}
    if sig.get("status") in (STATUS_CANCELLED, STATUS_EXPIRED):
        return {"ok": False, "error": "信号已处于 %s 状态" % sig.get("status"), "signal": sig}
    previous = sig.get("status")
    update_status(conn, signal_id, STATUS_CANCELLED, updated_at=C.now_iso())
    AUDIT.append_audit(conn, actor, "cancel_signal", signal_id, {"previous_status": previous, "reason": reason})
    return {"ok": True, "signal": get_signal(conn, signal_id)}
