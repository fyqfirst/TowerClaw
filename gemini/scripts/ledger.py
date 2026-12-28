#!/usr/bin/env python3
"""模拟盘/人工成交账本：支持自然语言与固定模板录入，纯本地 SQLite。

用法:
  python scripts/ledger.py add "我在 3850 价格开了 2 手 RB2605 多单，帮我记账"
  python scripts/ledger.py add "OPEN|symbol=RB2605|direction=long|lots=2|price=3850|stop=3805|target=3935"
  python scripts/ledger.py add "以 3900 平仓 RB2605 2 手 多单"
  python scripts/ledger.py open --symbol rb2705 --direction long --lots 2 --price 3850 --stop 3805 --target 3935
  python scripts/ledger.py close --symbol rb2705 --price 3900
  python scripts/ledger.py status
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    get_conn,
    get_equity,
    get_open_positions,
    latest_market,
    load_settings,
    load_universe,
    log,
    now_cn,
    parse_symbol,
    read_snapshot,
)


def _resolve_symbol(raw: str | None, text: str, universe: dict, conn) -> dict:
    market_rows = latest_market(conn)
    by_product_quote = {r["product"].lower(): r for r in market_rows}
    raw = (raw or "").strip()
    if raw:
        raw_u = raw.upper()
        if re.match(r"^[A-Z]+\d{3,4}$", raw_u):
            info = parse_symbol(raw_u, universe)
            q = by_product_quote.get(info["product"].lower())
            if q:
                info["symbol"] = q["symbol"]
                info["multiplier"] = q.get("multiplier") or info.get("multiplier")
            return info
        prod = raw.lower()
        if prod in universe["by_product"]:
            q = by_product_quote.get(prod)
            if not q:
                raise ValueError(f"品种 {prod} 没有最新行情，无法确定主力合约代码")
            info = dict(universe["by_product"][prod])
            info["symbol"] = q["symbol"]
            info["multiplier"] = q.get("multiplier") or info.get("multiplier")
            return info
        raise ValueError(f"无法识别的合约/品种: {raw}")

    for p in universe["products"]:
        name = p["name"]
        if name in text:
            m = re.search(rf"{re.escape(name)}\s*(\d{{3,4}})", text)
            if m:
                return parse_symbol(f"{p['product']}{m.group(1)}", universe)
            q = by_product_quote.get(p["product"].lower())
            if q:
                info = dict(p)
                info["symbol"] = q["symbol"]
                info["multiplier"] = q.get("multiplier") or p.get("multiplier")
                return info
    for code in re.findall(r"[A-Za-z]{1,3}", text):
        prod = code.lower()
        if prod in universe["by_product"]:
            q = by_product_quote.get(prod)
            if q:
                info = dict(universe["by_product"][prod])
                info["symbol"] = q["symbol"]
                info["multiplier"] = q.get("multiplier") or info.get("multiplier")
                return info
    return None


def parse_template(text: str) -> dict:
    parts = [p.strip() for p in text.split("|") if p.strip()]
    data: dict = {}
    action = None
    if parts and parts[0].upper() in ("OPEN", "CLOSE"):
        action = parts[0].upper()
        parts = parts[1:]
    for p in parts:
        if "=" not in p:
            continue
        k, v = p.split("=", 1)
        k, v = k.strip().lower(), v.strip()
        if k in ("lots",):
            data[k] = int(float(v))
        elif k in ("price", "stop", "target"):
            data[k] = float(v)
        elif k in ("direction",):
            data[k] = "long" if v.lower() in ("long", "多", "buy", "做多") else "short"
        else:
            data[k] = v
    data["action"] = action
    return data


def parse_natural(text: str) -> dict:
    data: dict = {}
    if "平" in text:
        data["action"] = "CLOSE"
    elif any(k in text for k in ("开", "买", "卖")):
        data["action"] = "OPEN"
    m = re.search(r"([A-Za-z]{1,3}\d{3,4})", text)
    if m:
        data["symbol"] = m.group(1)
    m = re.search(r"(\d+)\s*手", text)
    if m:
        data["lots"] = int(m.group(1))
    if re.search(r"(做空|空单|卖出|卖|空头|short|sell)", text, re.I):
        data["direction"] = "short"
    elif re.search(r"(做多|多单|买入|买|多头|long|buy)", text, re.I):
        data["direction"] = "long"
    m = re.search(r"(?:止损|stop)\s*[:：]?\s*(\d+(?:\.\d+)?)", text, re.I)
    if m:
        data["stop"] = float(m.group(1))
    m = re.search(r"(?:止盈|目标|target)\s*[:：]?\s*(\d+(?:\.\d+)?)", text, re.I)
    if m:
        data["target"] = float(m.group(1))
    cleaned = text
    cleaned = re.sub(r"[A-Za-z]{1,3}\d{3,4}", " ", cleaned)
    cleaned = re.sub(r"\d+\s*手", " ", cleaned)
    cleaned = re.sub(r"(?:止损|stop)\s*[:：]?\s*\d+(?:\.\d+)?", " ", cleaned, flags=re.I)
    cleaned = re.sub(r"(?:止盈|目标|target)\s*[:：]?\s*\d+(?:\.\d+)?", " ", cleaned, flags=re.I)
    nums = re.findall(r"\d+(?:\.\d+)?", cleaned)
    if nums:
        data["price"] = float(nums[0])
    return data


def parse_input(text: str, universe: dict, conn) -> dict:
    if "|" in text and "=" in text:
        d = parse_template(text)
    else:
        d = parse_natural(text)
    if not d.get("action"):
        raise ValueError("无法判断是开仓还是平仓（请包含「开/平」或使用 OPEN|/CLOSE| 模板）")
    info = _resolve_symbol(d.get("symbol"), text, universe, conn)
    if info is None:
        raise ValueError("无法识别合约/品种（请给出如 RB2705 或 螺纹钢 等）")
    d["symbol"] = info["symbol"]
    d.update({k: info[k] for k in ("product", "exchange", "name", "sector", "multiplier")})
    d["multiplier"] = float(info.get("multiplier") or 1)
    if "direction" not in d:
        d["direction"] = None
    d.setdefault("lots", 1)
    return d


def _latest_price(conn, product: str) -> float | None:
    rows = latest_market(conn)
    for r in rows:
        if r["product"].lower() == product.lower():
            return float(r["last_price"])
    return None


def _mark_unrealized(conn) -> float:
    rows = {r["product"].lower(): r for r in latest_market(conn)}
    total = 0.0
    for pos in get_open_positions(conn):
        q = rows.get(pos["product"].lower())
        if not q:
            continue
        mult = float(pos.get("multiplier") or 1)
        sign = 1 if pos["direction"] == "long" else -1
        total += (float(q["last_price"]) - float(pos["entry_price"])) * float(pos["lots"]) * mult * sign
    return total


def record_account(conn, settings: dict, note: str) -> dict:
    equity, realized, _ = get_equity(conn, settings)
    unrealized = _mark_unrealized(conn)
    initial = float(settings["account"]["initial_equity"])
    ts = now_cn().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "INSERT INTO account(ts, balance, equity, realized_pnl, unrealized_pnl, note) VALUES (?,?,?,?,?,?)",
        (ts, initial + realized, equity + unrealized, realized, unrealized, note),
    )
    conn.commit()
    return {"ts": ts, "balance": round(initial + realized, 2), "equity": round(equity + unrealized, 2),
            "realized_pnl": round(realized, 2), "unrealized_pnl": round(unrealized, 2)}


def _find_latest_decision(conn, product: str) -> dict | None:
    risk = read_snapshot("risk")
    if not risk:
        return None
    for d in risk.get("decisions", []):
        if d.get("product", "").lower() == product.lower() and d.get("risk_status") == "approved":
            return d
    return None


def do_open(conn, settings: dict, data: dict, raw_text: str) -> dict:
    if not data.get("direction"):
        raise ValueError("开仓必须指定方向（多/空 或 direction=long/short）")
    if data.get("price") is None:
        price = _latest_price(conn, data["product"])
        if price is None:
            raise ValueError("缺少开仓价格")
        data["price"] = price
    warnings = []
    decision = _find_latest_decision(conn, data["product"])
    stop = data.get("stop") or (decision or {}).get("stop_price")
    target = data.get("target") or (decision or {}).get("target_price")
    if stop is None:
        warnings.append("未提供止损价且无可用建议卡片，请务后补止损")
    if target is None:
        warnings.append("未提供止盈价")
    margin_ratio = float(settings["strategy"].get("default_margin_ratio", 0.12))
    lots = int(data["lots"])
    mult = float(data["multiplier"])
    margin_estimate = float(data["price"]) * mult * lots * margin_ratio
    ts = now_cn().strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.execute(
        "INSERT INTO positions(symbol, product, exchange, name, direction, lots, entry_price, stop_price, "
        "target_price, opened_at, status, margin_estimate, multiplier, note) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (data["symbol"], data["product"], data.get("exchange"), data.get("name"), data["direction"], lots,
         float(data["price"]), stop, target, ts, "open", round(margin_estimate, 2), mult, data.get("note") or raw_text),
    )
    pos_id = cur.lastrowid
    result = {
        "action": "OPEN", "position_id": pos_id, "symbol": data["symbol"], "product": data["product"],
        "name": data.get("name"), "direction": data["direction"], "lots": lots,
        "price": float(data["price"]), "stop_price": stop, "target_price": target,
        "margin_estimate": round(margin_estimate, 2), "warnings": warnings,
    }
    conn.execute(
        "INSERT INTO trades_log(ts, raw_text, action, symbol, direction, lots, price, position_id, result_json) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (ts, raw_text, "OPEN", data["symbol"], data["direction"], lots, float(data["price"]), pos_id,
         json.dumps(result, ensure_ascii=False)),
    )
    conn.commit()
    account = record_account(conn, settings, f"open {data['symbol']}")
    result["account"] = account
    log(f"账本开仓 {data['symbol']} {data['direction']} {lots}手 @ {data['price']}")
    return result


def do_close(conn, settings: dict, data: dict, raw_text: str) -> dict:
    positions = get_open_positions(conn)
    matches = [
        p for p in positions
        if p["product"].lower() == data["product"].lower()
        and (data.get("direction") is None or p["direction"] == data["direction"])
        and (data["symbol"].upper() == p["symbol"].upper() or data["symbol"].upper() in ("",) or True)
    ]
    if not matches:
        raise ValueError(f"未找到匹配的未平仓持仓: {data['symbol']} {data.get('direction') or ''}")
    pos = matches[0]
    exit_price = data.get("price") or _latest_price(conn, data["product"])
    if exit_price is None:
        raise ValueError("缺少平仓价格")
    lots = int(data.get("lots") or pos["lots"])
    if lots <= 0 or lots > int(pos["lots"]):
        raise ValueError(f"平仓手数非法: {lots}（持仓 {pos['lots']} 手）")
    mult = float(pos.get("multiplier") or data["multiplier"])
    sign = 1 if pos["direction"] == "long" else -1
    fee_rate = float(settings["backtest"].get("fee_rate", 0.0001))
    gross = (float(exit_price) - float(pos["entry_price"])) * lots * mult * sign
    fee = (float(exit_price) + float(pos["entry_price"])) * lots * mult * fee_rate
    pnl = gross - fee
    ts = now_cn().strftime("%Y-%m-%d %H:%M:%S")
    if lots == int(pos["lots"]):
        conn.execute(
            "UPDATE positions SET status='closed', closed_at=?, exit_price=?, pnl=?, fee=? WHERE id=?",
            (ts, float(exit_price), round(pnl, 2), round(fee, 2), pos["id"]),
        )
        closed_id = pos["id"]
    else:
        conn.execute("UPDATE positions SET lots=? WHERE id=?", (int(pos["lots"]) - lots, pos["id"]))
        cur = conn.execute(
            "INSERT INTO positions(symbol, product, exchange, name, direction, lots, entry_price, stop_price, "
            "target_price, opened_at, status, closed_at, exit_price, pnl, fee, margin_estimate, multiplier, note) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pos["symbol"], pos["product"], pos["exchange"], pos["name"], pos["direction"], lots,
             pos["entry_price"], pos["stop_price"], pos["target_price"], pos["opened_at"], "closed", ts,
             float(exit_price), round(pnl, 2), round(fee, 2),
             round(float(pos["margin_estimate"] or 0) * lots / int(pos["lots"]), 2),
             mult, f"partial close of #{pos['id']}"),
        )
        closed_id = cur.lastrowid
    result = {
        "action": "CLOSE", "position_id": closed_id, "source_position_id": pos["id"],
        "symbol": pos["symbol"], "product": pos["product"], "name": pos["name"],
        "direction": pos["direction"], "lots": lots, "entry_price": pos["entry_price"],
        "exit_price": float(exit_price), "gross_pnl": round(gross, 2), "fee": round(fee, 2),
        "pnl": round(pnl, 2), "remaining_lots": int(pos["lots"]) - lots,
    }
    conn.execute(
        "INSERT INTO trades_log(ts, raw_text, action, symbol, direction, lots, price, position_id, result_json) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (ts, raw_text, "CLOSE", pos["symbol"], pos["direction"], lots, float(exit_price), closed_id,
         json.dumps(result, ensure_ascii=False)),
    )
    conn.commit()
    account = record_account(conn, settings, f"close {pos['symbol']}")
    result["account"] = account
    log(f"账本平仓 {pos['symbol']} {lots}手 @ {exit_price} pnl={pnl:.2f}")
    return result


def status(conn, settings: dict, as_json: bool = False) -> dict:
    equity, realized, used_margin = get_equity(conn, settings)
    positions = get_open_positions(conn)
    rows = {r["product"].lower(): r for r in latest_market(conn)}
    pos_rows = []
    unrealized = 0.0
    for p in positions:
        q = rows.get(p["product"].lower())
        last = float(q["last_price"]) if q else None
        mult = float(p.get("multiplier") or 1)
        sign = 1 if p["direction"] == "long" else -1
        upnl = (last - float(p["entry_price"])) * int(p["lots"]) * mult * sign if last is not None else None
        if upnl is not None:
            unrealized += upnl
        pos_rows.append({
            "id": p["id"], "symbol": p["symbol"], "product": p["product"], "name": p["name"],
            "direction": p["direction"], "lots": p["lots"], "entry_price": p["entry_price"],
            "stop_price": p["stop_price"], "target_price": p["target_price"],
            "last_price": last, "unrealized_pnl": round(upnl, 2) if upnl is not None else None,
            "margin_estimate": p["margin_estimate"], "opened_at": p["opened_at"],
        })
    initial = float(settings["account"]["initial_equity"])
    out = {
        "ts": now_cn().strftime("%Y-%m-%d %H:%M:%S"),
        "initial_equity": initial,
        "realized_pnl": round(realized, 2),
        "unrealized_pnl": round(unrealized, 2),
        "equity": round(equity + unrealized, 2),
        "used_margin": round(used_margin, 2),
        "margin_usage_pct": round(used_margin / equity * 100, 2) if equity else 0.0,
        "open_positions": pos_rows,
    }
    if as_json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"初始权益 {initial:.2f} | 已实现盈亏 {realized:+.2f} | 浮动盈亏 {unrealized:+.2f} | 动态权益 {equity + unrealized:.2f}")
        print(f"占用保证金 {used_margin:.2f} ({out['margin_usage_pct']:.2f}%) | 持仓 {len(pos_rows)} 笔")
        for r in pos_rows:
            print(f"  #{r['id']} {r['symbol']} {r['name']} {r['direction']} {r['lots']}手 @ {r['entry_price']} "
                  f"止损 {r['stop_price']} 目标 {r['target_price']} 现价 {r['last_price']} 浮动 {r['unrealized_pnl']}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="status 输出 JSON")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_add = sub.add_parser("add")
    p_add.add_argument("text")
    p_open = sub.add_parser("open")
    p_open.add_argument("--symbol", required=True)
    p_open.add_argument("--direction", required=True, choices=["long", "short", "多", "空"])
    p_open.add_argument("--lots", type=int, required=True)
    p_open.add_argument("--price", type=float, required=True)
    p_open.add_argument("--stop", type=float, default=None)
    p_open.add_argument("--target", type=float, default=None)
    p_open.add_argument("--note", default="")
    p_close = sub.add_parser("close")
    p_close.add_argument("--symbol", required=True)
    p_close.add_argument("--price", type=float, required=True)
    p_close.add_argument("--lots", type=int, default=None)
    p_close.add_argument("--direction", default=None, choices=["long", "short"])
    sub.add_parser("status")
    args = ap.parse_args()

    settings = load_settings()
    universe = load_universe()
    conn = get_conn()
    try:
        if args.cmd == "status":
            status(conn, settings, as_json=args.json)
            return 0
        if args.cmd == "add":
            data = parse_input(args.text, universe, conn)
            result = do_open(conn, settings, data, args.text) if data["action"] == "OPEN" else do_close(conn, settings, data, args.text)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "open":
            direction = "long" if args.direction in ("long", "多") else "short"
            data = parse_input(args.symbol, universe, conn)
            data.update({"action": "OPEN", "direction": direction, "lots": args.lots, "price": args.price,
                         "stop": args.stop, "target": args.target, "note": args.note})
            print(json.dumps(do_open(conn, settings, data, f"open {args.symbol}"), ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "close":
            data = parse_input(args.symbol, universe, conn)
            data.update({"action": "CLOSE", "lots": args.lots, "price": args.price, "direction": args.direction})
            print(json.dumps(do_close(conn, settings, data, f"close {args.symbol}"), ensure_ascii=False, indent=2))
            return 0
    except Exception as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
