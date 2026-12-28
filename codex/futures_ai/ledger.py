"""Manual-declared trade ledger. Deterministic, audited, idempotent.

Distinguishes manual_declared fills from suggestion simulation (`paper` book)
and reserves `real` for future exchange-confirmed fills. Never places orders.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import timedelta
from typing import Any, Dict, List, Optional

from . import audit as AUDIT
from . import common as U
from . import config as C
from . import db as D
from . import risk as RISK
from . import signal_manager as SM

DEDUPE_WINDOW_MINUTES = 15
_LEDGER_LOCK = threading.RLock()


def _fee_for(root: str, price: float, lots: int, rules: Dict[str, Any], fees_cfg: Optional[Dict[str, Any]] = None) -> float:
    fees_cfg = fees_cfg or C.load_fees()
    bps = float((fees_cfg.get("overrides_bps") or {}).get(root.upper(), fees_cfg.get("commission_rate_bps_per_side", 1.0)))
    spec = C.get_spec(root, rules)
    notional = price * lots * float(spec["multiplier"])
    fee = notional * bps / 10000.0
    min_lot = float(fees_cfg.get("min_commission_per_lot", 0.0) or 0.0)
    if min_lot > 0:
        fee = max(fee, min_lot * lots)
    return round(fee, 2)


def _resolve_contract(conn, root: str, contract: Optional[str]) -> str:
    if contract:
        return contract.upper()
    row = conn.execute("SELECT main_contract FROM contracts WHERE root = ? LIMIT 1", (root.upper(),)).fetchone()
    if row and row["main_contract"]:
        return str(row["main_contract"]).upper()
    return U.main_symbol(root)


def _open_positions(conn) -> List[Dict[str, Any]]:
    rows = conn.execute("SELECT * FROM positions WHERE status = 'OPEN' ORDER BY id ASC").fetchall()
    return [dict(r) for r in rows]


def _find_open_position(conn, pos_id: Optional[int], root: Optional[str], direction: Optional[str]) -> Optional[Dict[str, Any]]:
    if pos_id is not None:
        row = conn.execute("SELECT * FROM positions WHERE id = ? AND status = 'OPEN'", (pos_id,)).fetchone()
        if row:
            return dict(row)
        return None
    rows = _open_positions(conn)
    matches = []
    for p in rows:
        proot = (p.get("root") or U.root_from_symbol(p.get("symbol", ""))).upper()
        if root and proot != root.upper():
            continue
        if direction and str(p.get("direction", "")).upper() != direction.upper():
            continue
        matches.append(p)
    if not matches:
        return None
    return sorted(matches, key=lambda p: p["id"])[-1]


def _signal_for(conn, root: str) -> Optional[str]:
    row = conn.execute(
        "SELECT signal_id FROM signals WHERE root = ? AND verdict = 'APPROVED' ORDER BY trade_date DESC LIMIT 1",
        (root.upper(),),
    ).fetchone()
    return row["signal_id"] if row else None


def _position_dict(conn, position: Dict[str, Any], rules: Dict[str, Any]) -> Dict[str, Any]:
    return RISK.position_market_view(conn, position, rules)


def _canonical(parsed: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "action": parsed.get("action"),
        "root": (parsed.get("root") or "").upper(),
        "contract": (parsed.get("contract") or "").upper(),
        "direction": parsed.get("direction"),
        "lots": parsed.get("lots"),
        "price": parsed.get("price"),
        "stop_loss": parsed.get("stop_loss"),
    }


def _find_duplicate(conn, client_msg_id: Optional[str], dedupe_key: str) -> Optional[Dict[str, Any]]:
    if client_msg_id:
        row = conn.execute("SELECT * FROM trade_events WHERE client_msg_id = ? LIMIT 1", (client_msg_id,)).fetchone()
        if row:
            return dict(row)
    cutoff = (C.now() - timedelta(minutes=DEDUPE_WINDOW_MINUTES)).strftime("%Y-%m-%dT%H:%M:%S+08:00")
    row = conn.execute(
        "SELECT * FROM trade_events WHERE dedupe_key = ? AND created_at >= ? ORDER BY id DESC LIMIT 1",
        (dedupe_key, cutoff),
    ).fetchone()
    return dict(row) if row else None


def _duplicate_result(conn, existing: Dict[str, Any], rules: Dict[str, Any]) -> Dict[str, Any]:
    pos = None
    if existing.get("event_type") == "OPEN" or existing.get("event_type") == "ADD":
        row = conn.execute(
            "SELECT * FROM positions WHERE status='OPEN' AND root = ? AND direction = ? ORDER BY id DESC LIMIT 1",
            (existing.get("root"), existing.get("direction")),
        ).fetchone()
        pos = _position_dict(conn, dict(row), rules) if row else None
    return {
        "ok": True, "duplicate": True,
        "event_id": existing["event_id"], "event_type": existing["event_type"],
        "source": existing["source"], "symbol": existing["symbol"],
        "contract": existing.get("contract"), "root": existing.get("root"),
        "direction": existing.get("direction"), "lots": existing.get("lots"),
        "price": existing.get("price"), "trade_time": existing.get("trade_time"),
        "signal_id": existing.get("signal_id"), "position": pos,
        "message": "检测到重复成交消息（%s），未重复记账，已返回原记录。" % existing["event_id"],
    }


def record_manual_trade(
    parsed: Dict[str, Any],
    client_msg_id: Optional[str] = None,
    actor: str = "hermes",
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    with _LEDGER_LOCK:
        try:
            return _record_manual_trade_locked(parsed, client_msg_id=client_msg_id, actor=actor, db_path=db_path)
        except sqlite3.IntegrityError:
            rules = C.load_rules()
            canonical = _canonical(parsed) if parsed.get("ok") else {}
            dedupe_key = U.sha256_text(json.dumps(canonical, ensure_ascii=False, sort_keys=True))
            with D.connect(db_path) as conn:
                existing = _find_duplicate(conn, client_msg_id, dedupe_key)
                if existing:
                    return _duplicate_result(conn, existing, rules)
            raise


def _record_manual_trade_locked(
    parsed: Dict[str, Any],
    client_msg_id: Optional[str] = None,
    actor: str = "hermes",
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    if not parsed.get("ok"):
        return {
            "ok": False, "need_clarification": True,
            "question": parsed.get("question") or "请补充交易信息。",
            "missing": parsed.get("missing", []), "recorded": False,
        }
    action = parsed.get("action")
    if action not in ("OPEN", "ADD", "CLOSE", "ADJUST_STOP"):
        return {"ok": False, "error": "不支持的记账动作: %s" % action, "recorded": False}

    rules = C.load_rules()
    canonical = _canonical(parsed)
    dedupe_key = U.sha256_text(json.dumps(canonical, ensure_ascii=False, sort_keys=True))

    with D.connect(db_path) as conn:
        existing = _find_duplicate(conn, client_msg_id, dedupe_key)
        if existing:
            return _duplicate_result(conn, existing, rules)

        root = (parsed.get("root") or "").upper()
        if root not in C.product_map():
            return {"ok": False, "error": "未知品种: %s" % root, "recorded": False}
        pmap = C.product_map()[root]
        spec = C.get_spec(root, rules)
        event_id = "EVT-" + uuid.uuid4().hex[:12].upper()
        now_iso = C.now_iso()
        trade_time = parsed.get("trade_time") or now_iso
        trade_date = parsed.get("trade_date") or trade_time[:10]
        source = "manual_declared"
        book = "manual"
        contract = _resolve_contract(conn, root, parsed.get("contract"))
        symbol = contract
        signal_id = parsed.get("signal_id") or _signal_for(conn, root)
        direction = (parsed.get("direction") or "").upper()

        payload = {"parsed": canonical, "raw_text": parsed.get("raw_text")}

        if action in ("OPEN", "ADD"):
            lots = int(parsed["lots"])
            price = float(parsed["price"])
            fee = _fee_for(root, price, lots, rules)
            existing_pos = None
            rows = _open_positions(conn)
            for p in rows:
                if (p.get("root") or U.root_from_symbol(p.get("symbol", ""))).upper() == root and str(p.get("direction", "")).upper() == direction:
                    existing_pos = p
                    break
            margin_used = round(price * lots * float(spec["multiplier"]) * float(spec["margin_rate"]), 2)
            if existing_pos:
                old_lots = int(existing_pos["lots"])
                old_entry = float(existing_pos["entry_price"])
                new_lots = old_lots + lots
                new_entry = (old_lots * old_entry + lots * price) / float(new_lots)
                stop_loss = parsed.get("stop_loss") if parsed.get("stop_loss") is not None else existing_pos.get("stop_loss")
                take_profit = parsed.get("take_profit") if parsed.get("take_profit") is not None else existing_pos.get("take_profit")
                conn.execute(
                    "UPDATE positions SET lots=?, entry_price=?, stop_loss=?, take_profit=?, margin_used=?, "
                    "contract=COALESCE(contract, ?), signal_id=COALESCE(signal_id, ?), updated_at=? WHERE id=?",
                    (new_lots, round(new_entry, 6), stop_loss, take_profit, margin_used, contract,
                     signal_id, now_iso, existing_pos["id"]),
                )
                pos_id = existing_pos["id"]
            else:
                cur = conn.execute(
                    """INSERT INTO positions (symbol, contract, root, sector, direction, lots, entry_price,
                                              stop_loss, take_profit, margin_used, opened_at, source, book, signal_id, status, note, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?, ?)""",
                    (symbol, contract, root, pmap["sector"], direction, lots, price,
                     parsed.get("stop_loss"), parsed.get("take_profit"), margin_used, trade_time,
                     source, book, signal_id, parsed.get("raw_text") or "", now_iso),
                )
                pos_id = cur.lastrowid
            conn.execute(
                """INSERT INTO trade_events (event_id, client_msg_id, dedupe_key, event_type, source, book, symbol, contract,
                                              root, sector, direction, lots, price, stop_loss, take_profit, trade_time, trade_date,
                                              signal_id, fee, realized_pnl, note, payload_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (event_id, client_msg_id, dedupe_key, action, source, book, symbol, contract, root, pmap["sector"],
                 direction, lots, price, parsed.get("stop_loss"), parsed.get("take_profit"), trade_time, trade_date,
                 signal_id, fee, None, parsed.get("raw_text") or "", json.dumps(U.to_jsonable(payload), ensure_ascii=False), now_iso),
            )
            conn.execute(
                "INSERT INTO equity_events (date, book, source, ref, pnl, fee, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (trade_date, book, "manual", event_id, 0.0, fee, "%s %s %d手 @%s" % (action, root, lots, price), now_iso),
            )
            if signal_id:
                SM.update_status(conn, signal_id, SM.STATUS_TRIGGERED, updated_at=now_iso)
            realized_pnl = None
            closed_lots = None
            remaining_lots = None
        elif action == "ADJUST_STOP":
            pos = _find_open_position(conn, parsed.get("target_position_id"), root, parsed.get("direction"))
            if not pos:
                return {"ok": False, "error": "未找到可修改止损的未平仓持仓", "recorded": False}
            new_stop = float(parsed["stop_loss"])
            conn.execute("UPDATE positions SET stop_loss=?, updated_at=? WHERE id=?", (new_stop, now_iso, pos["id"]))
            pos_id = pos["id"]
            direction = str(pos.get("direction", "")).upper()
            conn.execute(
                """INSERT INTO trade_events (event_id, client_msg_id, dedupe_key, event_type, source, book, symbol, contract,
                                              root, sector, direction, lots, price, stop_loss, take_profit, trade_time, trade_date,
                                              signal_id, fee, realized_pnl, note, payload_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (event_id, client_msg_id, dedupe_key, action, source, book, pos["symbol"], pos.get("contract"),
                 pos.get("root") or root, pos.get("sector") or pmap["sector"], direction, None, None, new_stop, None,
                 trade_time, trade_date, signal_id, 0.0, None, parsed.get("raw_text") or "",
                 json.dumps(U.to_jsonable(payload), ensure_ascii=False), now_iso),
            )
            fee = 0.0
            realized_pnl = None
            closed_lots = None
            remaining_lots = int(pos["lots"])
        else:  # CLOSE (full or partial)
            pos = _find_open_position(conn, parsed.get("target_position_id"), root, parsed.get("direction"))
            if not pos:
                return {"ok": False, "error": "未找到匹配的未平仓持仓", "recorded": False}
            pos_id = pos["id"]
            proot = (pos.get("root") or U.root_from_symbol(pos.get("symbol", ""))).upper()
            spec = C.get_spec(proot, rules)
            direction = str(pos.get("direction", "")).upper()
            lots_open = int(pos["lots"])
            close_lots = int(parsed["lots"]) if parsed.get("lots") else lots_open
            if close_lots <= 0 or close_lots > lots_open:
                return {"ok": False, "error": "平仓手数无效: %s（持仓 %s 手）" % (close_lots, lots_open), "recorded": False}
            exit_price = float(parsed["price"])
            entry = float(pos["entry_price"])
            sign = 1.0 if direction == "LONG" else -1.0
            mult = float(spec["multiplier"])
            gross = (exit_price - entry) * close_lots * mult * sign
            fee = _fee_for(proot, exit_price, close_lots, rules)
            realized_pnl = round(gross, 2)
            r_mult = None
            if pos.get("stop_loss") is not None:
                stop_dist = abs(entry - float(pos["stop_loss"]))
                if stop_dist > 0:
                    r_mult = round((exit_price - entry) * sign / stop_dist, 4)
            remaining = lots_open - close_lots
            if remaining == 0:
                conn.execute(
                    "UPDATE positions SET status='CLOSED', lots=0, closed_at=?, exit_price=?, pnl=?, updated_at=?, "
                    "note = COALESCE(NULLIF(note,''), '') || ? WHERE id=?",
                    (trade_time, exit_price, round(gross - fee, 2), now_iso,
                     " | closed " + event_id, pos_id),
                )
            else:
                conn.execute(
                    "UPDATE positions SET lots=?, margin_used=?, updated_at=? WHERE id=?",
                    (remaining, round(exit_price * remaining * mult * float(spec["margin_rate"]), 2), now_iso, pos_id),
                )
            conn.execute(
                """INSERT INTO trade_events (event_id, client_msg_id, dedupe_key, event_type, source, book, symbol, contract,
                                              root, sector, direction, lots, price, stop_loss, take_profit, trade_time, trade_date,
                                              signal_id, fee, realized_pnl, note, payload_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (event_id, client_msg_id, dedupe_key, action, source, book, pos["symbol"], pos.get("contract"),
                 proot, pos.get("sector") or pmap["sector"], direction, close_lots, exit_price, None, None,
                 trade_time, trade_date, signal_id or pos.get("signal_id"), fee, realized_pnl,
                 parsed.get("raw_text") or "", json.dumps(U.to_jsonable(payload), ensure_ascii=False), now_iso),
            )
            conn.execute(
                "INSERT INTO equity_events (date, book, source, ref, pnl, fee, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (trade_date, book, "manual", event_id, realized_pnl, fee,
                 "%s %s %s %d手 @%s" % (action, proot, direction, close_lots, exit_price), now_iso),
            )
            closed_lots = close_lots
            remaining_lots = remaining

        AUDIT.append_audit(conn, actor, "record_manual_trade", event_id, {
            "action": action, "root": root, "direction": direction,
            "lots": parsed.get("lots"), "price": parsed.get("price"),
            "stop_loss": parsed.get("stop_loss"), "duplicate": False,
        })

        pos_row = conn.execute("SELECT * FROM positions WHERE id = ?", (pos_id,)).fetchone()
        position_view = _position_dict(conn, dict(pos_row), rules) if pos_row else None
        acct = RISK.account_state(conn, rules, trade_date)
        event_row = conn.execute("SELECT * FROM trade_events WHERE event_id = ?", (event_id,)).fetchone()
        return {
            "ok": True, "duplicate": False, "recorded": True,
            "event_id": event_id, "event_type": action, "source": source, "book": book,
            "symbol": symbol, "contract": contract, "root": root, "name": pmap["name"],
            "direction": direction, "lots": parsed.get("lots"), "price": parsed.get("price"),
            "stop_loss": parsed.get("stop_loss"), "trade_time": trade_time, "trade_date": trade_date,
            "signal_id": signal_id, "fee": fee, "realized_pnl": realized_pnl,
            "closed_lots": closed_lots, "remaining_lots": remaining_lots,
            "position": position_view,
            "account": {
                "equity": acct["equity"], "realized_pnl_net": acct["realized_pnl_net"],
                "unrealized_pnl": acct["unrealized_pnl"], "used_margin": acct["used_margin"],
                "open_positions": acct["open_positions"],
                "books": acct["books"],
            },
            "trade_event": dict(event_row) if event_row else None,
            "message": "交易记账成功（人工申报成交，非交易所回报）。",
        }


def positions_summary(db_path: Optional[str] = None) -> Dict[str, Any]:
    rules = C.load_rules()
    with D.connect(db_path) as conn:
        rows = _open_positions(conn)
        views = [_position_dict(conn, r, rules) for r in rows]
        acct = RISK.account_state(conn, rules)
        return {
            "ok": True, "generated_at": C.now_iso(),
            "count": len(views), "positions": views,
            "total_unrealized_pnl": round(sum(float(v.get("unrealized_pnl") or 0.0) for v in views), 2),
            "total_margin_used": round(sum(float(v.get("margin_used") or 0.0) for v in views), 2),
            "account": acct,
        }


def ledger_report(db_path: Optional[str] = None, limit: int = 200) -> Dict[str, Any]:
    rules = C.load_rules()
    with D.connect(db_path) as conn:
        events = [dict(r) for r in conn.execute("SELECT * FROM trade_events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]
        positions_all = [dict(r) for r in conn.execute("SELECT * FROM positions ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]
        open_pos = [_position_dict(conn, r, rules) for r in _open_positions(conn)]
        acct = RISK.account_state(conn, rules)
        return {
            "ok": True, "generated_at": C.now_iso(),
            "events": events, "positions_all": positions_all, "open_positions": open_pos,
            "account": acct,
        }
