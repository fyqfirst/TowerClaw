"""Forward prediction ledger: append-only, hash-chained, pre-registered."""
from __future__ import annotations

import sqlite3
from typing import Any, Dict, List, Optional

from ..util import canonical_json, now_iso, sha256_hex


def append_prediction(conn: sqlite3.Connection, payload: Dict[str, Any]) -> Dict[str, Any]:
    predicted_at = payload.get("predicted_at") or now_iso()
    day = predicted_at[:10].replace("-", "")
    pid = payload.get("id") or f"PRED-{payload['instrument_id']}-{day}"
    existing = conn.execute("SELECT * FROM predictions WHERE id=?", (pid,)).fetchone()
    if existing:
        return dict(existing)

    last = conn.execute("SELECT id, record_hash FROM predictions ORDER BY seq DESC LIMIT 1").fetchone()
    prev_hash = last["record_hash"] if last else ""
    prev_id = last["id"] if last else None

    fields = {
        "id": pid,
        "instrument_id": payload["instrument_id"],
        "contract_id": payload.get("contract_id"),
        "predicted_at": predicted_at,
        "direction": payload["direction"],
        "horizon_days": payload.get("horizon_days"),
        "entry_condition": payload.get("entry_condition", ""),
        "invalidate_condition": payload.get("invalidate_condition", ""),
        "stop_loss": payload.get("stop_loss", ""),
        "target": payload.get("target", ""),
        "position_hint": payload.get("position_hint", ""),
        "data_snapshot_version": payload.get("data_snapshot_version", "unknown"),
        "model_version": payload.get("model_version", "unknown"),
        "prompt_version": payload.get("prompt_version", "unknown"),
        "agent_version": payload.get("agent_version", "unknown"),
        "evidence_json": canonical_json(payload.get("evidence", [])),
    }
    record_hash = sha256_hex(prev_hash + canonical_json(fields))
    conn.execute(
        "INSERT INTO predictions (id, instrument_id, contract_id, predicted_at, direction, horizon_days, "
        "entry_condition, invalidate_condition, stop_loss, target, position_hint, data_snapshot_version, "
        "model_version, prompt_version, agent_version, evidence_json, record_hash, is_traded, is_vetoed, outcome, prev_id) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (fields["id"], fields["instrument_id"], fields["contract_id"], fields["predicted_at"],
         fields["direction"], fields["horizon_days"], fields["entry_condition"], fields["invalidate_condition"],
         fields["stop_loss"], fields["target"], fields["position_hint"], fields["data_snapshot_version"],
         fields["model_version"], fields["prompt_version"], fields["agent_version"], fields["evidence_json"],
         record_hash, 0, 0, "pending", prev_id),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM predictions WHERE id=?", (pid,)).fetchone()
    return dict(row)


def mark_prediction(conn: sqlite3.Connection, prediction_id: str, *, is_traded: Optional[bool] = None,
                    is_vetoed: Optional[bool] = None, outcome: Optional[str] = None) -> None:
    sets, params = [], []
    if is_traded is not None:
        sets.append("is_traded=?")
        params.append(1 if is_traded else 0)
    if is_vetoed is not None:
        sets.append("is_vetoed=?")
        params.append(1 if is_vetoed else 0)
    if outcome is not None:
        sets.append("outcome=?")
        sets.append("evaluated_at=?")
        params.append(outcome)
        params.append(now_iso())
    if not sets:
        return
    params.append(prediction_id)
    conn.execute(f"UPDATE predictions SET {', '.join(sets)} WHERE id=?", tuple(params))
    conn.commit()


def list_predictions(conn: sqlite3.Connection, limit: int = 100) -> List[Dict[str, Any]]:
    rows = conn.execute("SELECT * FROM predictions ORDER BY seq DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def evaluate_pending_predictions(conn: sqlite3.Connection) -> Dict[str, int]:
    """Evaluate pending directional predictions against subsequent bars."""
    from ..marketdata import load_bars
    from ..util import parse_json

    rows = conn.execute("SELECT * FROM predictions WHERE outcome='pending' AND direction IN ('long','short')").fetchall()
    evaluated = {"hit": 0, "miss": 0, "no_trigger": 0}
    for r in rows:
        bars = load_bars(conn, r["contract_id"] or "")
        later = [b for b in bars if b["ts"] > r["predicted_at"][:10]]
        if not later:
            continue
        horizon = int(r["horizon_days"] or 3)
        window = later[:horizon]
        entry = parse_json(r["evidence_json"], {})
        ref = window[0]["open"]
        stop = None
        target = None
        try:
            stop = float(str(r["stop_loss"]).replace(",", ""))
        except (TypeError, ValueError):
            stop = None
        try:
            target = float(str(r["target"]).split("/")[0].replace(",", ""))
        except (TypeError, ValueError):
            target = None
        sign = 1 if r["direction"] == "long" else -1
        hit = miss = False
        for b in window:
            if target is not None and sign * (b["high"] if sign > 0 else b["low"]) >= sign * target:
                hit = True
                break
            if stop is not None and sign * (b["low"] if sign > 0 else b["high"]) <= sign * stop:
                miss = True
                break
        if hit:
            mark_prediction(conn, r["id"], outcome="hit")
            evaluated["hit"] += 1
        elif miss:
            mark_prediction(conn, r["id"], outcome="miss")
            evaluated["miss"] += 1
        else:
            last_close = window[-1]["close"]
            ok = sign * (last_close - ref) > 0
            mark_prediction(conn, r["id"], outcome="hit" if ok else "miss")
            evaluated["hit" if ok else "miss"] += 1
    return evaluated
