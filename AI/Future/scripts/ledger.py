#!/usr/bin/env python3
"""Manual paper/real ledger in data/trading.db.

Records manual orders/fills (the human places real orders in Hualian software).
No live order placement. All commands print JSON.
"""
import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402


def _position_view(conn, row: Dict[str, Any], rules: Dict[str, Any]) -> Dict[str, Any]:
    d = dict(row)
    root = d.get("root") or C.root_from_symbol(d["symbol"])
    spec = C.get_spec(root, rules)
    bar = C.latest_bar(conn, d["symbol"], "daily") or C.latest_bar(conn, C.main_symbol(root), "daily")
    last_price = C.safe_float(bar["close"]) if bar else None
    price = last_price if last_price is not None else C.safe_float(d.get("entry_price"))
    lots = int(d.get("lots") or 0)
    direction = str(d.get("direction", "LONG")).upper()
    sign = 1.0 if direction in ("LONG", "多", "BUY") else -1.0
    entry = float(d.get("entry_price") or 0)
    unrealized = (price - entry) * lots * float(spec["multiplier"]) * sign if price is not None else None
    margin_used = price * lots * float(spec["multiplier"]) * float(spec["margin_rate"]) if price is not None else None
    d["direction"] = "LONG" if sign > 0 else "SHORT"
    d["root"] = root
    d["last_price"] = last_price
    d["unrealized_pnl"] = round(unrealized, 2) if unrealized is not None else None
    d["margin_used"] = round(margin_used, 2) if margin_used is not None else None
    d["multiplier"] = float(spec["multiplier"])
    return d


def cmd_equity(conn, args, rules) -> Dict[str, Any]:
    today = args.date or C.today_str()
    events = [dict(r) for r in conn.execute("SELECT * FROM equity_events ORDER BY date ASC, id ASC").fetchall()]
    realized = sum(float(e["pnl"]) for e in events)
    equity = C.initial_equity(rules) + realized
    day_start = C.equity_before(conn, today, rules)
    dd_pct = (day_start - equity) / day_start * 100.0 if day_start > 0 else 0.0
    open_pos = [dict(r) for r in conn.execute("SELECT * FROM positions WHERE status='OPEN'").fetchall()]
    views = [_position_view(conn, p, rules) for p in open_pos]
    unrealized = sum(float(v["unrealized_pnl"] or 0) for v in views)
    used_margin = sum(float(v["margin_used"] or 0) for v in views)
    out = {
        "script": "ledger.py",
        "command": "equity",
        "ok": True,
        "generated_at": C.now_iso(),
        "date": today,
        "initial_equity": C.initial_equity(rules),
        "realized_pnl": round(realized, 2),
        "unrealized_pnl": round(unrealized, 2),
        "equity": round(equity, 2),
        "equity_including_unrealized": round(equity + unrealized, 2),
        "day_start_equity": round(day_start, 2),
        "day_drawdown_pct": round(dd_pct, 3),
        "open_positions": len(views),
        "used_margin": round(used_margin, 2),
        "margin_usage_pct": round(used_margin / equity * 100.0, 3) if equity > 0 else None,
        "events": events,
    }
    return out


def cmd_positions(conn, args, rules) -> Dict[str, Any]:
    rows = [dict(r) for r in conn.execute("SELECT * FROM positions WHERE status='OPEN' ORDER BY id ASC").fetchall()]
    views = [_position_view(conn, r, rules) for r in rows]
    return {
        "script": "ledger.py",
        "command": "positions",
        "ok": True,
        "generated_at": C.now_iso(),
        "count": len(views),
        "positions": views,
        "total_unrealized_pnl": round(sum(float(v["unrealized_pnl"] or 0) for v in views), 2),
        "total_margin_used": round(sum(float(v["margin_used"] or 0) for v in views), 2),
    }


def cmd_orders(conn, args, rules) -> Dict[str, Any]:
    rows = [dict(r) for r in conn.execute("SELECT * FROM positions ORDER BY id DESC").fetchall()]
    views = [_position_view(conn, r, rules) for r in rows]
    return {
        "script": "ledger.py",
        "command": "orders",
        "ok": True,
        "generated_at": C.now_iso(),
        "count": len(views),
        "orders": views,
    }


def cmd_open(conn, args, rules) -> Dict[str, Any]:
    pmap = C.product_map()
    root = C.root_from_symbol(args.symbol)
    if root not in pmap:
        raise ValueError(f"未知品种代码: {args.symbol}")
    symbol = C.main_symbol(root) if args.symbol.upper() in (root, root + "0") else args.symbol.upper()
    direction = "LONG" if args.direction.lower() in ("long", "l", "多", "buy") else "SHORT"
    lots = int(args.lots)
    if lots <= 0:
        raise ValueError("lots 必须 > 0")
    price = float(args.price)
    if price <= 0:
        raise ValueError("price 必须 > 0")
    spec = C.get_spec(root, rules)
    opened_at = args.date or C.today_str()
    margin_used = price * lots * float(spec["multiplier"]) * float(spec["margin_rate"])
    cur = conn.execute(
        """INSERT INTO positions (symbol, root, sector, direction, lots, entry_price, stop_loss,
                                  take_profit, margin_used, opened_at, status, note)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?)""",
        (
            symbol, root, pmap[root]["sector"], direction, lots, price,
            args.stop_loss, args.take_profit, margin_used, opened_at, args.note or "",
        ),
    )
    pos_id = cur.lastrowid
    conn.commit()
    row = dict(conn.execute("SELECT * FROM positions WHERE id = ?", (pos_id,)).fetchone())
    return {
        "script": "ledger.py",
        "command": "open",
        "ok": True,
        "generated_at": C.now_iso(),
        "position": _position_view(conn, row, rules),
    }


def cmd_close(conn, args, rules) -> Dict[str, Any]:
    if args.id:
        row = conn.execute("SELECT * FROM positions WHERE id = ?", (args.id,)).fetchone()
        if not row:
            raise ValueError(f"未找到持仓 id={args.id}")
        row = dict(row)
        if row["status"] != "OPEN":
            raise ValueError(f"持仓 id={args.id} 已平仓")
    elif args.symbol:
        root = C.root_from_symbol(args.symbol)
        sym = C.main_symbol(root)
        row = conn.execute(
            "SELECT * FROM positions WHERE symbol IN (?, ?) AND status='OPEN' ORDER BY id ASC LIMIT 1",
            (sym, args.symbol.upper()),
        ).fetchone()
        if not row:
            raise ValueError(f"未找到 {args.symbol} 的未平仓持仓")
        row = dict(row)
    else:
        raise ValueError("请提供 --id 或 --symbol")

    lots_open = int(row["lots"])
    close_lots = int(args.lots) if args.lots else lots_open
    if close_lots <= 0 or close_lots > lots_open:
        raise ValueError(f"平仓手数无效: {close_lots}（持仓 {lots_open} 手）")
    exit_price = float(args.price)
    closed_at = args.date or C.today_str()
    root = row.get("root") or C.root_from_symbol(row["symbol"])
    spec = C.get_spec(root, rules)
    sign = 1.0 if str(row["direction"]).upper() == "LONG" else -1.0
    pnl = (exit_price - float(row["entry_price"])) * close_lots * float(spec["multiplier"]) * sign
    r_multiple = None
    if row.get("stop_loss") is not None:
        stop_dist = abs(float(row["entry_price"]) - float(row["stop_loss"]))
        if stop_dist > 0:
            r_multiple = (exit_price - float(row["entry_price"])) * sign / stop_dist

    remaining = lots_open - close_lots
    if remaining == 0:
        conn.execute(
            """UPDATE positions SET status='CLOSED', closed_at=?, exit_price=?, pnl=?, lots=0,
                      note = COALESCE(NULLIF(note,'') || ' | ', '') || ? WHERE id=?""",
            (closed_at, exit_price, pnl, args.note or "manual close", row["id"]),
        )
        closed_id = row["id"]
    else:
        conn.execute("UPDATE positions SET lots=? WHERE id=?", (remaining, row["id"]))
        cur = conn.execute(
            """INSERT INTO positions (symbol, root, sector, direction, lots, entry_price, stop_loss,
                                      take_profit, margin_used, opened_at, status, closed_at, exit_price, pnl, note)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'CLOSED', ?, ?, ?, ?)""",
            (
                row["symbol"], root, row.get("sector"), row["direction"], close_lots,
                row["entry_price"], row.get("stop_loss"), row.get("take_profit"),
                float(spec["multiplier"]) * exit_price * close_lots * float(spec["margin_rate"]),
                row.get("opened_at"), closed_at, exit_price, pnl,
                f"partial close of #{row['id']} | {args.note or ''}".strip(),
            ),
        )
        closed_id = cur.lastrowid

    C.upsert_equity_event(conn, closed_at, "ledger", f"position:{closed_id}:{closed_at}:{close_lots}", pnl, f"{row['symbol']} {row['direction']} {close_lots}手 平仓")
    conn.commit()
    closed_row = dict(conn.execute("SELECT * FROM positions WHERE id = ?", (closed_id,)).fetchone())
    return {
        "script": "ledger.py",
        "command": "close",
        "ok": True,
        "generated_at": C.now_iso(),
        "closed_position": _position_view(conn, closed_row, rules),
        "closed_lots": close_lots,
        "remaining_lots": remaining,
        "realized_pnl": round(pnl, 2),
        "r_multiple": round(r_multiple, 4) if r_multiple is not None else None,
        "equity_after": round(C.equity_through(conn, closed_at, rules), 2),
    }


def cmd_suggestions(conn, args, rules) -> Dict[str, Any]:
    q = "SELECT * FROM suggestions ORDER BY trade_date DESC, id ASC"
    rows = [dict(r) for r in conn.execute(q).fetchall()]
    if args.date:
        rows = [r for r in rows if r["trade_date"] == args.date]
    return {
        "script": "ledger.py",
        "command": "suggestions",
        "ok": True,
        "generated_at": C.now_iso(),
        "count": len(rows),
        "suggestions": [
            {k: v for k, v in r.items() if k not in ("payload_json", "reasons_json")} for r in rows
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="模拟/实盘手工台账（不自动下单）")
    sub = parser.add_subparsers(dest="command", required=True)

    p_eq = sub.add_parser("equity", help="查看模拟账户权益")
    p_eq.add_argument("--date", default="")

    p_pos = sub.add_parser("positions", help="查看当前未平仓持仓")
    p_pos.add_argument("--date", default="")

    p_ord = sub.add_parser("orders", help="查看全部订单/持仓记录")

    p_open = sub.add_parser("open", help="录入开仓订单")
    p_open.add_argument("--symbol", required=True, help="品种代码，如 RB 或 RB0")
    p_open.add_argument("--direction", required=True, help="long/short")
    p_open.add_argument("--lots", type=int, required=True)
    p_open.add_argument("--price", type=float, required=True)
    p_open.add_argument("--stop-loss", type=float, default=None)
    p_open.add_argument("--take-profit", type=float, default=None)
    p_open.add_argument("--date", default="", help="成交日期 YYYY-MM-DD，默认今天")
    p_open.add_argument("--note", default="")

    p_close = sub.add_parser("close", help="录入平仓订单")
    p_close.add_argument("--id", type=int, default=None)
    p_close.add_argument("--symbol", default="")
    p_close.add_argument("--lots", type=int, default=None, help="平仓手数，默认全部")
    p_close.add_argument("--price", type=float, required=True)
    p_close.add_argument("--date", default="", help="平仓日期 YYYY-MM-DD，默认今天")
    p_close.add_argument("--note", default="")

    p_sug = sub.add_parser("suggestions", help="查看系统建议记录")
    p_sug.add_argument("--date", default="")

    args = parser.parse_args()
    rules = C.load_rules()
    with C.db() as conn:
        if args.command == "equity":
            out = cmd_equity(conn, args, rules)
        elif args.command == "positions":
            out = cmd_positions(conn, args, rules)
        elif args.command == "orders":
            out = cmd_orders(conn, args, rules)
        elif args.command == "open":
            out = cmd_open(conn, args, rules)
        elif args.command == "close":
            out = cmd_close(conn, args, rules)
        elif args.command == "suggestions":
            out = cmd_suggestions(conn, args, rules)
        else:
            raise ValueError(f"unknown command {args.command}")
    C.print_json(out)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        C.emit_error("ledger.py", e)
        sys.exit(1)
