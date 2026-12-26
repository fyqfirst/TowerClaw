"""Paper trading broker: order state machine, fills, positions, cash ledger.

Env is hard-coded to `paper`. There is no live account credential or gateway.
"""
from __future__ import annotations

import sqlite3
import uuid
from typing import Any, Dict, List, Optional

from ..audit import append_audit
from ..config import load_runtime
from ..util import now_iso, parse_json
from ..contracts import CONTRACT_TO_INSTRUMENT, INSTRUMENT_MAP


def ensure_account(conn: sqlite3.Connection) -> Dict[str, Any]:
    row = conn.execute("SELECT * FROM paper_accounts WHERE env='paper' LIMIT 1").fetchone()
    if row:
        return dict(row)
    runtime = load_runtime()
    capital = float(runtime["paper"]["initial_capital"])
    conn.execute(
        "INSERT INTO paper_accounts (id, env, initial_capital, equity, available, margin_used) VALUES (?,?,?,?,?,?)",
        ("PAPER-001", "paper", capital, capital, capital, 0.0),
    )
    conn.commit()
    append_audit(conn, "program", "创建模拟账户", "PAPER-001", {"initial_capital": capital, "env": "paper"})
    return dict(conn.execute("SELECT * FROM paper_accounts WHERE id='PAPER-001'").fetchone())


def _margin_rate(contract_row: sqlite3.Row) -> float:
    try:
        return float(contract_row["margin_rate"])
    except (TypeError, ValueError):
        return 0.1


def compute_account_state(conn: sqlite3.Connection) -> Dict[str, Any]:
    acc = conn.execute("SELECT * FROM paper_accounts WHERE env='paper' LIMIT 1").fetchone()
    if not acc:
        return {"equity": 0.0, "margin_used": 0.0, "available": 0.0, "realized": 0.0, "fees": 0.0, "unrealized": 0.0}
    initial = float(acc["initial_capital"])
    realized = conn.execute("SELECT COALESCE(SUM(realized_pnl),0) AS s FROM positions WHERE account_id=?", (acc["id"],)).fetchone()["s"]
    fees = conn.execute("SELECT COALESCE(SUM(fee),0) AS s FROM fills f JOIN orders o ON o.id=f.order_id WHERE o.account_id=?", (acc["id"],)).fetchone()["s"]
    positions = conn.execute(
        "SELECT p.*, c.multiplier, c.margin_rate FROM positions p JOIN contracts c ON c.id=p.contract_id WHERE p.account_id=? AND p.qty > 0",
        (acc["id"],),
    ).fetchall()
    unrealized = 0.0
    margin = 0.0
    for p in positions:
        bar = conn.execute("SELECT close FROM bars WHERE contract_id=? AND period='1d' ORDER BY ts DESC LIMIT 1", (p["contract_id"],)).fetchone()
        last = float(bar["close"]) if bar else float(p["avg_price"])
        mult = float(p["multiplier"])
        sign = 1 if p["direction"] == "long" else -1
        unrealized += (last - float(p["avg_price"])) * mult * float(p["qty"]) * sign
        margin += last * mult * float(p["qty"]) * _margin_rate(p)
    equity = initial + float(realized) - float(fees) + unrealized
    available = equity - margin
    return {
        "equity": round(equity, 2), "margin_used": round(margin, 2), "available": round(available, 2),
        "realized": round(float(realized), 2), "fees": round(float(fees), 2),
        "unrealized": round(unrealized, 2), "initial": initial,
    }


def update_account_row(conn: sqlite3.Connection) -> Dict[str, Any]:
    acc = ensure_account(conn)
    state = compute_account_state(conn)
    conn.execute("UPDATE paper_accounts SET equity=?, available=?, margin_used=?, updated_at=? WHERE id=?",
                 (state["equity"], state["available"], state["margin_used"], now_iso(), acc["id"]))
    conn.commit()
    return state


def _order_insert(conn: sqlite3.Connection, account_id: str, contract_id: str, side: str, offset: str,
                  qty: float, price: float, decision_id: Optional[str], idem: str) -> sqlite3.Row:
    oid = "P-" + uuid.uuid4().hex[:10].upper()
    ts = now_iso()
    conn.execute(
        "INSERT INTO orders (id, account_id, decision_id, contract_id, side, offset, order_type, price, qty, filled_qty, status, idempotency_key, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (oid, account_id, decision_id, contract_id, side, offset, "limit", price, qty, 0, "pending", idem, ts, ts),
    )
    conn.commit()
    return conn.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()


def _set_status(conn: sqlite3.Connection, oid: str, status: str, **extra: Any) -> None:
    sets = ["status=?", "updated_at=?"]
    params: List[Any] = [status, now_iso()]
    for k, v in extra.items():
        sets.append(f"{k}=?")
        params.append(v)
    params.append(oid)
    conn.execute(f"UPDATE orders SET {', '.join(sets)} WHERE id=?", tuple(params))
    conn.commit()


def submit_order(conn: sqlite3.Connection, *, contract_id: str, side: str, offset: str, qty: float,
                 price: float, decision_id: Optional[str] = None, idempotency_key: str,
                 stop_loss: Optional[float] = None, take_profit: Optional[float] = None) -> Dict[str, Any]:
    """Submit a PAPER order. side: buy/sell; offset: open/close/close_today/close_yesterday."""
    acc = ensure_account(conn)
    existing = conn.execute("SELECT * FROM orders WHERE idempotency_key=?", (idempotency_key,)).fetchone()
    if existing:
        return {"order": dict(existing), "filled": False, "idempotent": True}
    if offset == "open" and stop_loss is None:
        raise ValueError("open order requires stop_loss")

    contract = conn.execute("SELECT * FROM contracts WHERE id=?", (contract_id,)).fetchone()
    if not contract:
        raise ValueError(f"unknown contract {contract_id}")
    runtime = load_runtime()
    slip_bps = float(runtime["paper"]["slippage_bps"])
    mult = float(contract["multiplier"])
    margin_rate = _margin_rate(contract)
    fee_rule = parse_json(contract["fee_rule"], {}) or {}
    fee_per_lot = float(fee_rule.get("open" if offset == "open" else "close", 0.0))

    order = _order_insert(conn, acc["id"], contract_id, side, offset, qty, price, decision_id, idempotency_key)
    _set_status(conn, order["id"], "submitted")
    append_audit(conn, "program", "模拟订单提交", order["id"], {"contract": contract_id, "side": side, "offset": offset, "qty": qty, "price": price})

    # Simulate deterministic immediate fill with slippage (paper only).
    if side == "buy":
        fill_price = price * (1.0 + slip_bps / 10000.0)
    else:
        fill_price = price * (1.0 - slip_bps / 10000.0)
    fee = fee_per_lot * qty
    fill_id = "F-" + uuid.uuid4().hex[:10].upper()
    ts = now_iso()
    conn.execute("INSERT INTO fills (id, order_id, price, qty, fee, slippage, filled_at) VALUES (?,?,?,?,?,?,?)",
                 (fill_id, order["id"], round(fill_price, 4), qty, round(fee, 2),
                  round(abs(fill_price - price), 4), ts))
    _set_status(conn, order["id"], "filled", filled_qty=qty)

    _apply_fill(conn, acc["id"], contract, side, offset, qty, fill_price, fee, stop_loss, take_profit, decision_id)
    state = update_account_row(conn)
    append_audit(conn, "program", "模拟成交回报", order["id"], {"fill_id": fill_id, "price": round(fill_price, 4), "qty": qty, "fee": round(fee, 2)})
    return {"order": dict(conn.execute("SELECT * FROM orders WHERE id=?", (order["id"],)).fetchone()),
            "fill_id": fill_id, "fill_price": round(fill_price, 4), "fee": round(fee, 2),
            "account": state, "filled": True, "idempotent": False}


def _apply_fill(conn: sqlite3.Connection, account_id: str, contract: sqlite3.Row, side: str, offset: str,
                qty: float, fill_price: float, fee: float, stop_loss: Optional[float], take_profit: Optional[float],
                decision_id: Optional[str]) -> None:
    instrument_id = contract["instrument_id"]
    contract_id = contract["id"]
    mult = float(contract["multiplier"])
    ts = now_iso()

    pos = conn.execute(
        "SELECT * FROM positions WHERE account_id=? AND contract_id=? AND qty > 0 ORDER BY updated_at DESC LIMIT 1",
        (account_id, contract_id),
    ).fetchone()

    if offset == "open":
        direction = "long" if side == "buy" else "short"
        if pos and pos["direction"] == direction:
            new_qty = float(pos["qty"]) + qty
            new_avg = (float(pos["avg_price"]) * float(pos["qty"]) + fill_price * qty) / new_qty
            conn.execute("UPDATE positions SET qty=?, avg_price=?, stop_loss=?, take_profit=?, updated_at=? WHERE id=?",
                         (new_qty, round(new_avg, 4), stop_loss if stop_loss is not None else pos["stop_loss"],
                          take_profit if take_profit is not None else pos["take_profit"], ts, pos["id"]))
        else:
            pid = "POS-" + uuid.uuid4().hex[:10].upper()
            conn.execute(
                "INSERT INTO positions (id, account_id, contract_id, direction, qty, avg_price, stop_loss, take_profit, realized_pnl, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (pid, account_id, contract_id, direction, qty, round(fill_price, 4), stop_loss, take_profit, 0.0, ts),
            )
    else:
        if not pos:
            raise ValueError("no open position to close")
        close_qty = min(qty, float(pos["qty"]))
        direction = pos["direction"]
        sign = 1 if direction == "long" else -1
        pnl = (fill_price - float(pos["avg_price"])) * mult * close_qty * sign
        remaining = float(pos["qty"]) - close_qty
        conn.execute("UPDATE positions SET qty=?, realized_pnl=realized_pnl+?, updated_at=? WHERE id=?",
                     (remaining, round(pnl, 2), ts, pos["id"]))
        conn.execute("INSERT INTO cash_ledger (account_id, ts, kind, ref_id, amount, balance) VALUES (?,?,?,?,?,?)",
                     (account_id, ts, "pnl", pos["id"], round(pnl, 2), round(pnl, 2)))

    conn.execute("INSERT INTO cash_ledger (account_id, ts, kind, ref_id, amount, balance) VALUES (?,?,?,?,?,?)",
                 (account_id, ts, "fee", contract_id, round(-fee, 2), round(-fee, 2)))
    conn.commit()


def list_orders(conn: sqlite3.Connection, limit: int = 50) -> List[Dict[str, Any]]:
    rows = conn.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def list_positions(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT p.*, c.multiplier, c.margin_rate, i.name, i.sector FROM positions p "
        "JOIN contracts c ON c.id=p.contract_id JOIN instruments i ON i.id=c.instrument_id WHERE p.qty > 0"
    ).fetchall()
    out = []
    for r in rows:
        bar = conn.execute("SELECT close FROM bars WHERE contract_id=? AND period='1d' ORDER BY ts DESC LIMIT 1", (r["contract_id"],)).fetchone()
        last = float(bar["close"]) if bar else float(r["avg_price"])
        sign = 1 if r["direction"] == "long" else -1
        upnl = (last - float(r["avg_price"])) * float(r["multiplier"]) * float(r["qty"]) * sign
        pct = (last / float(r["avg_price"]) - 1.0) * sign if r["avg_price"] else 0.0
        d = dict(r)
        d["last"] = round(last, 4)
        d["unrealized_pnl"] = round(upnl, 2)
        d["pnl_pct"] = round(pct, 4)
        out.append(d)
    return out


def reconcile(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Check order/fill/position/cash invariants; persist result."""
    issues: List[str] = []

    for o in conn.execute("SELECT * FROM orders").fetchall():
        filled_sum = conn.execute("SELECT COALESCE(SUM(qty),0) AS s FROM fills WHERE order_id=?", (o["id"],)).fetchone()["s"]
        if o["status"] == "filled" and abs(filled_sum - float(o["filled_qty"])) > 1e-6:
            issues.append(f"order {o['id']} filled_qty mismatch")
        if o["status"] not in ("pending", "submitted", "partial", "filled", "cancelling", "cancelled", "failed"):
            issues.append(f"order {o['id']} invalid status {o['status']}")

    for p in conn.execute("SELECT * FROM positions WHERE qty > 0").fetchall():
        if float(p["qty"]) < 0:
            issues.append(f"position {p['id']} negative qty")

    # Cash ledger presence for fills.
    for f in conn.execute("SELECT * FROM fills").fetchall():
        row = conn.execute("SELECT 1 FROM cash_ledger WHERE ref_id IN (SELECT contract_id FROM orders WHERE id=?) OR ref_id=(SELECT contract_id FROM orders WHERE id=?) LIMIT 1",
                           (f["order_id"], f["order_id"])).fetchone()
        if not row:
            issues.append(f"fill {f['id']} missing cash ledger entry")

    state = compute_account_state(conn)
    if state["equity"] < 0:
        issues.append("negative equity")

    passed = len(issues) == 0
    conn.execute("INSERT INTO reconciliations (ts, passed, detail_json) VALUES (?,?,?)",
                 (now_iso(), 1 if passed else 0, __import__("json").dumps({"issues": issues, "state": state}, ensure_ascii=False)))
    conn.commit()
    return {"passed": passed, "issues": issues, "state": state}
