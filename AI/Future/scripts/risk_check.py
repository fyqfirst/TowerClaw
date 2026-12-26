#!/usr/bin/env python3
"""Hard risk gate: reads screening candidates + current positions/equity,
enforces risk_rules.yaml thresholds, computes suggested lots from ATR hard stop,
and blocks anything that fails. Outputs deterministic JSON.

HARD RULE: do NOT modify config/risk_rules.yaml thresholds inside this script.
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def _rules_integrity() -> Dict[str, Any]:
    path = C.rules_path()
    actual = _sha256(path)
    recorded_path = C.CONFIG_DIR / "risk_rules.sha256"
    if not recorded_path.exists():
        return {"status": "unrecorded", "actual_sha256": actual}
    recorded = recorded_path.read_text(encoding="utf-8").strip().split()[0]
    return {
        "status": "ok" if recorded == actual else "MISMATCH",
        "actual_sha256": actual,
        "recorded_sha256": recorded,
        "warning": None if recorded == actual else "risk_rules.yaml 与初始化校验和不一致，请确认是否为人工调整阈值。",
    }


def _load_open_positions(conn, positions_json: str) -> List[Dict[str, Any]]:
    pmap = C.product_map()
    if positions_json:
        data = C.load_json(Path(positions_json))
        raw = data.get("positions", data) if isinstance(data, dict) else data
        out = []
        for p in raw:
            item = dict(p)
            item.setdefault("status", "OPEN")
            item.setdefault("lots", 0)
            out.append(item)
        return [p for p in out if str(p.get("status", "OPEN")).upper() == "OPEN"]
    rows = conn.execute("SELECT * FROM positions WHERE status = 'OPEN' ORDER BY id ASC").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        root = d.get("root") or C.root_from_symbol(d["symbol"])
        d["root"] = root
        d["sector"] = d.get("sector") or (pmap.get(root, {}).get("sector") if root else None)
        out.append(d)
    return out


def _position_margin(conn, pos: Dict[str, Any], rules: Dict[str, Any]) -> float:
    pmap = C.product_map()
    root = pos.get("root") or C.root_from_symbol(str(pos.get("symbol", "")))
    spec = C.get_spec(root, rules)
    lots = float(pos.get("lots", 0))
    price = C.safe_float(pos.get("entry_price")) or 0.0
    bar = C.latest_bar(conn, C.main_symbol(root), "daily") if root in pmap else None
    if bar and C.safe_float(bar.get("close")):
        price = C.safe_float(bar["close"])
    return price * lots * float(spec["multiplier"]) * float(spec["margin_rate"])


def _round(x: Optional[float], nd: int = 4) -> Optional[float]:
    if x is None:
        return None
    return round(float(x), nd)


def main() -> None:
    parser = argparse.ArgumentParser(description="硬风控检查 + 按 ATR 硬止损反推建议手数")
    parser.add_argument("--candidates", default=str(C.SNAPSHOT_DIR / "screen_latest.json"))
    parser.add_argument("--for-date", default="", help="建议对应的交易日，如 2026-12-25；默认取候选快照 as_of 的下一个工作日")
    parser.add_argument("--positions-json", default="", help="可选：外部持仓 JSON；默认读取 data/trading.db 未平仓持仓")
    parser.add_argument("--equity", type=float, default=None, help="可选：覆盖当前权益（默认由模拟账户流水计算）")
    parser.add_argument("--day-start-equity", type=float, default=None, help="可选：覆盖当日初始权益")
    parser.add_argument("--no-write", action="store_true", help="只输出，不写快照与数据库 suggestions")
    args = parser.parse_args()

    rules = C.load_rules()
    rcfg = rules["risk"]
    liq = rules["liquidity"]
    stops = rules["stops"]
    scr = rules["screening"]

    max_risk_pct = float(rcfg["max_risk_per_trade_pct"])
    max_margin_pct = float(rcfg["max_total_margin_pct"])
    max_sector = int(rcfg["max_symbols_per_sector"])
    circuit_pct = float(rcfg["daily_drawdown_circuit_pct"])
    min_vol = float(liq["min_daily_volume"])
    min_oi = float(liq["min_open_interest"])
    delivery_days = int(liq["delivery_filter_days"])

    cand_path = Path(args.candidates)
    cand_doc = C.load_json(cand_path)
    candidates: List[Dict[str, Any]] = cand_doc.get("candidates", [])
    as_of = str(cand_doc.get("as_of") or C.today_str())[:10]
    for_date = args.for_date.strip() or C.next_trading_day(as_of)

    integrity = _rules_integrity()

    with C.db() as conn:
        positions = _load_open_positions(conn, args.positions_json)
        equity = float(args.equity) if args.equity is not None else C.equity_through(conn, for_date, rules)
        day_start_equity = (
            float(args.day_start_equity)
            if args.day_start_equity is not None
            else C.equity_before(conn, for_date, rules)
        )
        day_pnl = equity - day_start_equity
        day_dd_pct = (day_start_equity - equity) / day_start_equity * 100.0 if day_start_equity > 0 else 0.0
        circuit_triggered = day_dd_pct >= circuit_pct

        used_margin = sum(_position_margin(conn, p, rules) for p in positions)
        margin_limit = equity * max_margin_pct / 100.0
        available_margin = max(0.0, margin_limit - used_margin)

        open_symbols = {str(p.get("symbol", "")).upper() for p in positions}
        sector_counts: Dict[str, int] = {}
        pmap = C.product_map()
        for p in positions:
            root = p.get("root") or C.root_from_symbol(str(p.get("symbol", "")))
            sec = p.get("sector") or pmap.get(root, {}).get("sector")
            if sec:
                sector_counts[sec] = sector_counts.get(sec, 0) + 1

        risk_budget = equity * max_risk_pct / 100.0
        decisions: List[Dict[str, Any]] = []
        projected_margin = used_margin

        for c in candidates:
            symbol = str(c.get("symbol", "")).upper()
            root = c.get("root") or C.root_from_symbol(symbol)
            spec = C.get_spec(root, rules)
            multiplier = float(c.get("multiplier") or spec["multiplier"])
            margin_rate = float(c.get("margin_rate") or spec["margin_rate"])
            sector = c.get("sector") or pmap.get(root, {}).get("sector")
            direction = str(c.get("direction", "NEUTRAL")).upper()
            entry = C.safe_float(c.get("close"))
            atr14 = C.safe_float((c.get("indicators") or {}).get("atr14"))
            levels = c.get("levels") or {}
            stop_ref = C.safe_float(levels.get("stop_ref"))
            target_ref = C.safe_float(levels.get("target_ref"))
            reasons: List[str] = []

            decision: Dict[str, Any] = {
                "symbol": symbol,
                "root": root,
                "name": c.get("name"),
                "exchange": c.get("exchange"),
                "sector": sector,
                "direction": direction,
                "direction_cn": c.get("direction_cn"),
                "verdict": "REJECTED",
                "confidence": c.get("confidence"),
                "score": c.get("score"),
                "atr14": _round(atr14, 4),
                "entry": _round(entry, 4),
                "hard_stop": None,
                "target": None,
                "lots": 0,
                "risk_amount": None,
                "risk_pct": None,
                "margin_required": None,
                "rr_ratio": _round(levels.get("rr_ratio"), 4),
                "lots_by_risk": 0,
                "lots_by_margin": 0,
                "risk_per_lot": None,
                "main_contract": c.get("main_contract"),
                "days_to_delivery": c.get("days_to_delivery"),
                "reasons": reasons,
            }

            # 1) Data / candidate sanity
            if entry is None or atr14 is None or atr14 <= 0:
                reasons.append("候选缺少有效价格或 ATR，拒绝")
                decisions.append(decision)
                continue
            if not c.get("filters", {}).get("delivery_ok", True):
                reasons.append("候选未通过临近交割过滤")
            if float(c.get("volume") or 0) < min_vol:
                reasons.append(f"成交量 {c.get('volume')} < 门槛 {min_vol:.0f}")
            if float(c.get("open_interest") or 0) < min_oi:
                reasons.append(f"持仓量 {c.get('open_interest')} < 门槛 {min_oi:.0f}")
            dtd = c.get("days_to_delivery")
            if dtd is None or int(dtd) < delivery_days:
                reasons.append(f"距交割 {dtd} 天 < {delivery_days} 天")
            if reasons:
                decision["reasons"] = reasons
                decisions.append(decision)
                continue

            # 2) Daily drawdown circuit breaker
            if circuit_triggered:
                reasons.append(
                    f"触发单日回撤熔断：当日回撤 {day_dd_pct:.2f}% >= {circuit_pct:.2f}%，当日禁止新开仓"
                )
                decision["reasons"] = reasons
                decisions.append(decision)
                continue

            # 3) Neutral / watch
            if direction not in ("LONG", "SHORT"):
                decision["verdict"] = "WATCH"
                decision["direction"] = "NEUTRAL"
                decision["reasons"] = ["方向评分不足，列为观望"]
                decisions.append(decision)
                continue

            # 4) Duplicate / sector / margin pre-checks
            if symbol in open_symbols:
                reasons.append(f"已有 {symbol} 未平仓持仓，禁止重复开仓")
                decision["reasons"] = reasons
                decisions.append(decision)
                continue
            if stop_ref is None or target_ref is None:
                reasons.append("缺少硬止损/目标止盈参考价，拒绝")
                decision["reasons"] = reasons
                decisions.append(decision)
                continue
            if direction == "LONG" and not (stop_ref < entry < target_ref):
                reasons.append("多头止损/目标价位关系异常，拒绝")
            if direction == "SHORT" and not (target_ref < entry < stop_ref):
                reasons.append("空头止损/目标价位关系异常，拒绝")
            if reasons:
                decision["reasons"] = reasons
                decisions.append(decision)
                continue

            stop_dist = abs(entry - stop_ref)
            target_dist = abs(target_ref - entry)
            if stop_dist <= 0:
                reasons.append("止损距离为 0，拒绝")
                decision["reasons"] = reasons
                decisions.append(decision)
                continue

            cur_sec_count = sector_counts.get(sector, 0)
            if cur_sec_count >= max_sector:
                reasons.append(
                    f"板块「{sector}」持仓品种数 {cur_sec_count} 已达上限 {max_sector}，拒绝"
                )
                decision["reasons"] = reasons
                decisions.append(decision)
                continue

            risk_per_lot = stop_dist * multiplier
            margin_per_lot = entry * multiplier * margin_rate
            lots_by_risk = int(math.floor(risk_budget / risk_per_lot)) if risk_per_lot > 0 else 0
            lots_by_margin = int(math.floor(available_margin / margin_per_lot)) if margin_per_lot > 0 else 0
            lots = min(lots_by_risk, lots_by_margin)

            decision["hard_stop"] = _round(stop_ref, 4)
            decision["target"] = _round(target_ref, 4)
            decision["risk_per_lot"] = _round(risk_per_lot, 2)
            decision["lots_by_risk"] = lots_by_risk
            decision["lots_by_margin"] = lots_by_margin
            decision["rr_ratio"] = _round(target_dist / stop_dist, 4)

            if lots < 1:
                reasons.append(
                    f"风险/保证金预算不足：单笔风险预算 {risk_budget:.2f} 元，每手止损 {risk_per_lot:.2f} 元，"
                    f"单手保证金 {margin_per_lot:.2f} 元，可用保证金 {available_margin:.2f} 元 → 建议手数 0"
                )
                decision["reasons"] = reasons
                decisions.append(decision)
                continue

            margin_req = margin_per_lot * lots
            if projected_margin + margin_req > margin_limit + 1e-6:
                reasons.append(
                    f"总保证金将超上限：已用 {projected_margin:.2f} + 新增 {margin_req:.2f} > 上限 {margin_limit:.2f}"
                )
                decision["reasons"] = reasons
                decisions.append(decision)
                continue

            # Approved
            risk_amount = risk_per_lot * lots
            decision["verdict"] = "APPROVED"
            decision["lots"] = lots
            decision["risk_amount"] = _round(risk_amount, 2)
            decision["risk_pct"] = _round(risk_amount / equity * 100.0, 3) if equity > 0 else None
            decision["margin_required"] = _round(margin_req, 2)
            reasons.append(f"通过硬风控：建议 {lots} 手（风险预算上限 {lots_by_risk} 手 / 保证金上限 {lots_by_margin} 手）")
            reasons.append(
                f"单笔风险 {risk_amount:.2f} 元（{decision['risk_pct']:.2f}% 权益 ≤ {max_risk_pct:.2f}%），"
                f"保证金 {margin_req:.2f} 元，盈亏比 {decision['rr_ratio']:.2f}"
            )
            projected_margin += margin_req
            available_margin = max(0.0, margin_limit - projected_margin)
            open_symbols.add(symbol)
            if sector:
                sector_counts[sector] = sector_counts.get(sector, 0) + 1
            decisions.append(decision)

        projected_pct = projected_margin / equity * 100.0 if equity > 0 else None
        out = {
            "script": "risk_check.py",
            "ok": integrity["status"] != "MISMATCH",
            "generated_at": C.now_iso(),
            "for_date": for_date,
            "candidates_source": str(cand_path),
            "candidates_as_of": as_of,
            "rules_integrity": integrity,
            "account": {
                "initial_equity": C.initial_equity(rules),
                "day_start_equity": _round(day_start_equity, 2),
                "equity": _round(equity, 2),
                "day_pnl": _round(day_pnl, 2),
                "day_drawdown_pct": _round(day_dd_pct, 3),
                "circuit_breaker_triggered": bool(circuit_triggered),
            },
            "margin": {
                "limit_pct": max_margin_pct,
                "limit_amount": _round(margin_limit, 2),
                "used_margin": _round(used_margin, 2),
                "available_margin": _round(max(0.0, margin_limit - used_margin), 2),
                "projected_margin": _round(projected_margin, 2),
                "projected_margin_pct": _round(projected_pct, 3),
            },
            "risk_budget_per_trade": _round(risk_budget, 2),
            "open_positions": [
                {
                    "symbol": p.get("symbol"),
                    "direction": p.get("direction"),
                    "lots": p.get("lots"),
                    "entry_price": p.get("entry_price"),
                    "sector": p.get("sector"),
                }
                for p in positions
            ],
            "thresholds": {
                "max_risk_per_trade_pct": max_risk_pct,
                "max_total_margin_pct": max_margin_pct,
                "max_symbols_per_sector": max_sector,
                "daily_drawdown_circuit_pct": circuit_pct,
                "min_daily_volume": min_vol,
                "min_open_interest": min_oi,
                "delivery_filter_days": delivery_days,
                "atr_stop_multiple": float(stops["atr_stop_multiple"]),
                "atr_target_multiple": float(stops["atr_target_multiple"]),
                "min_abs_score": float(scr.get("min_abs_score", 25)),
            },
            "decisions": decisions,
            "summary": {
                "total": len(decisions),
                "approved": sum(1 for d in decisions if d["verdict"] == "APPROVED"),
                "watch": sum(1 for d in decisions if d["verdict"] == "WATCH"),
                "rejected": sum(1 for d in decisions if d["verdict"] == "REJECTED"),
            },
        }

        if not args.no_write:
            C.save_json(C.SNAPSHOT_DIR / "risk_check_latest.json", out)
            C.save_json(C.SNAPSHOT_DIR / f"risk_check_{for_date}.json", out)
            now = C.now_iso()
            for d in decisions:
                payload = json.dumps(d, ensure_ascii=False)
                conn.execute(
                    """INSERT INTO suggestions (
                           trade_date, symbol, root, name, exchange, sector, direction, verdict,
                           entry, hard_stop, target, lots, confidence, score, atr14,
                           margin_required, risk_amount, risk_pct, rr_ratio,
                           outcome, exit_price, pnl, r_multiple, reviewed_at,
                           reasons_json, payload_json, created_at
                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, NULL, ?, ?, ?)
                       ON CONFLICT(trade_date, symbol) DO UPDATE SET
                           root=excluded.root, name=excluded.name, exchange=excluded.exchange,
                           sector=excluded.sector, direction=excluded.direction, verdict=excluded.verdict,
                           entry=excluded.entry, hard_stop=excluded.hard_stop, target=excluded.target,
                           lots=excluded.lots, confidence=excluded.confidence, score=excluded.score,
                           atr14=excluded.atr14, margin_required=excluded.margin_required,
                           risk_amount=excluded.risk_amount, risk_pct=excluded.risk_pct,
                           rr_ratio=excluded.rr_ratio, outcome=NULL, exit_price=NULL, pnl=NULL,
                           r_multiple=NULL, reviewed_at=NULL,
                           reasons_json=excluded.reasons_json, payload_json=excluded.payload_json,
                           created_at=excluded.created_at""",
                    (
                        for_date, d["symbol"], d["root"], d["name"], d["exchange"], d["sector"],
                        d["direction"], d["verdict"], d["entry"], d["hard_stop"], d["target"],
                        d["lots"], d["confidence"], d["score"], d["atr14"],
                        d["margin_required"], d["risk_amount"], d["risk_pct"], d["rr_ratio"],
                        json.dumps(d["reasons"], ensure_ascii=False), payload, now,
                    ),
                )
            conn.commit()

    C.print_json(out)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        C.emit_error("risk_check.py", e)
        sys.exit(1)
