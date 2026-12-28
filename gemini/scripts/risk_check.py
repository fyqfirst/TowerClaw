#!/usr/bin/env python3
"""硬风控：读取锁定规则，逐条计算手数并一票否决。AI 不得修改本脚本或 risk_rules.yaml。"""
from __future__ import annotations

import argparse
import hashlib
import math
import os
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    CONFIG_DIR,
    ROOT,
    get_conn,
    get_equity,
    get_open_positions,
    is_near_delivery,
    load_settings,
    load_universe,
    log,
    now_cn,
    read_snapshot,
    today_cn,
    write_snapshot,
)


class RiskLockError(RuntimeError):
    pass


def verify_rules_lock(settings: dict) -> dict:
    import yaml
    rules_path = ROOT / settings["risk"]["rules_file"]
    checksum_path = ROOT / settings["risk"]["checksum_file"]
    if not rules_path.exists():
        raise RiskLockError(f"风控规则文件缺失: {rules_path}")
    if not checksum_path.exists():
        raise RiskLockError(f"风控校验文件缺失: {checksum_path}")
    actual = hashlib.sha256(rules_path.read_bytes()).hexdigest()
    expected = checksum_path.read_text(encoding="utf-8").strip().split()[0]
    if actual != expected:
        raise RiskLockError("风控规则文件被修改且未重新锁定！请人工运行 scripts/lock_risk_rules.py --relock 确认。")
    rules = yaml.safe_load(rules_path.read_text(encoding="utf-8")) or {}
    if not rules.get("locked", False):
        raise RiskLockError("risk_rules.yaml 的 locked 不为 true，拒绝执行。")
    required = [
        "max_risk_per_trade_pct", "max_total_margin_pct", "max_same_sector_positions",
        "max_daily_drawdown_pct", "min_daily_volume", "min_open_interest", "delivery_avoid_days",
    ]
    missing = [k for k in required if k not in rules]
    if missing:
        raise RiskLockError(f"风控规则缺少必要字段: {missing}")
    mode = rules_path.stat().st_mode
    if mode & stat.S_IWUSR:
        log(f"警告: {rules_path} 仍可写，建议执行 scripts/lock_risk_rules.py", "WARN")
    return rules


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", default="")
    args = ap.parse_args()

    settings = load_settings()
    try:
        rules = verify_rules_lock(settings)
    except RiskLockError as e:
        log(str(e), "ERROR")
        print(f"[VETO] {e}", file=sys.stderr)
        return 3

    sig_snap = read_snapshot("signals")
    if not sig_snap:
        print("[ERROR] 未找到初筛信号快照，请先运行 screen_universe.py", file=sys.stderr)
        return 1
    signals = sig_snap.get("signals", [])
    session = sig_snap.get("session") or "day"
    st = settings["strategy"]
    universe = load_universe()

    conn = get_conn()
    equity, realized, used_margin = get_equity(conn, settings)
    open_positions = get_open_positions(conn)
    today = today_cn()

    # 单日回撤熔断（基于当日已实现盈亏）
    today_realized = conn.execute(
        "SELECT COALESCE(SUM(pnl),0) FROM positions WHERE status='closed' AND substr(closed_at,1,10)=?",
        (today.isoformat(),),
    ).fetchone()[0] or 0.0
    day_start_equity = equity - today_realized
    daily_dd_pct = (-today_realized / day_start_equity * 100) if today_realized < 0 and day_start_equity > 0 else 0.0
    circuit_triggered = daily_dd_pct >= float(rules["max_daily_drawdown_pct"])

    sector_counts: dict[str, int] = {}
    open_products: set[str] = set()
    for pos in open_positions:
        sector = (universe["by_product"].get(pos["product"], {}) or {}).get("sector", "未知")
        sector_counts[sector] = sector_counts.get(sector, 0) + 1
        open_products.add(pos["product"].lower())

    reserved_margin = 0.0
    decisions: list[dict] = []
    for s in signals:
        reasons: list[str] = []
        product = s["product"].lower()
        direction = s["direction"]
        multiplier = float(s.get("multiplier") or 0)
        tick = float(s.get("tick_size") or 0)
        last_price = float(s["last_price"])
        atr_v = float(s["atr"])
        margin_ratio = float(s.get("margin_ratio") or st.get("default_margin_ratio", 0.12))
        sector = s.get("sector") or (universe["by_product"].get(product, {}) or {}).get("sector", "未知")

        approved = True
        if circuit_triggered:
            approved = False
            reasons.append(f"单日回撤熔断触发: 当日已实现亏损 {abs(today_realized):.2f} 元 = {daily_dd_pct:.2f}% >= {rules['max_daily_drawdown_pct']}%")

        if direction not in ("long", "short"):
            approved = False
            reasons.append("方向非法")
        if multiplier <= 0:
            approved = False
            reasons.append("合约乘数缺失")

        # 校验止损/止盈是否与策略公式一致（防篡改）
        stop_dist_expected = float(st["stop_atr_mult"]) * atr_v
        if direction == "long":
            stop_expected = last_price - stop_dist_expected
            target_expected = last_price + float(st["take_profit_r"]) * stop_dist_expected
        else:
            stop_expected = last_price + stop_dist_expected
            target_expected = last_price - float(st["take_profit_r"]) * stop_dist_expected
        tol = max(tick, 0.01)
        if abs(float(s["stop_price"]) - stop_expected) > tol * 2 or abs(float(s["target_price"]) - target_expected) > tol * 2:
            approved = False
            reasons.append("止损/止盈与策略公式不一致（疑似被篡改）")
        stop_price = round(stop_expected, 3)
        target_price = round(target_expected, 3)

        # 流动性 / 交割月 / 夜盘
        if float(s.get("volume") or 0) < float(rules["min_daily_volume"]):
            approved = False
            reasons.append(f"成交量 {s.get('volume')} < {rules['min_daily_volume']}")
        if float(s.get("open_interest") or 0) < float(rules["min_open_interest"]):
            approved = False
            reasons.append(f"持仓量 {s.get('open_interest')} < {rules['min_open_interest']}")
        near, near_reason = is_near_delivery(s.get("symbol", ""), int(rules["delivery_avoid_days"]), today)
        if near:
            approved = False
            reasons.append(near_reason)
        pinfo = universe["by_product"].get(product)
        if session == "night" and pinfo and not pinfo.get("night", True):
            approved = False
            reasons.append("该品种无夜盘")

        # 持仓限制
        if not rules.get("allow_same_product_add", False) and product in open_products:
            approved = False
            reasons.append("已有同品种持仓，不重复开仓")
        if sector_counts.get(sector, 0) >= int(rules["max_same_sector_positions"]):
            approved = False
            reasons.append(f"同板块「{sector}」持仓数已达上限 {rules['max_same_sector_positions']}")

        # 手数计算：先按风险预算，再按保证金上限
        lots = 0
        risk_amount = 0.0
        risk_pct = 0.0
        margin_estimate = 0.0
        if approved and multiplier > 0:
            risk_per_lot = abs(last_price - stop_price) * multiplier
            if risk_per_lot <= 0:
                approved = False
                reasons.append("止损距离为 0")
            else:
                risk_budget = equity * float(rules["max_risk_per_trade_pct"]) / 100.0
                lots_by_risk = int(math.floor(risk_budget / risk_per_lot))
                margin_per_lot = last_price * multiplier * margin_ratio
                margin_cap = equity * float(rules["max_total_margin_pct"]) / 100.0
                available_margin = max(0.0, margin_cap - used_margin - reserved_margin)
                lots_by_margin = int(math.floor(available_margin / margin_per_lot)) if margin_per_lot > 0 else 0
                lots = min(lots_by_risk, lots_by_margin)
                if lots < 1:
                    approved = False
                    if lots_by_risk < 1:
                        reasons.append(
                            f"风险预算不足 1 手: 预算 {risk_budget:.2f} 元, 每手风险 {risk_per_lot:.2f} 元 "
                            f"(止损距离 {abs(last_price - stop_price):.2f} × 乘数 {multiplier:g})"
                        )
                    else:
                        reasons.append(
                            f"保证金不足: 可用 {available_margin:.2f} 元, 每手保证金约 {margin_per_lot:.2f} 元"
                        )
                    lots = 0
                else:
                    risk_amount = risk_per_lot * lots
                    risk_pct = risk_amount / equity * 100 if equity else 0.0
                    margin_estimate = margin_per_lot * lots
                    if risk_pct > float(rules["max_risk_per_trade_pct"]) + 1e-6:
                        approved = False
                        reasons.append("风险占比超限")
                    if (used_margin + reserved_margin + margin_estimate) / equity * 100 > float(rules["max_total_margin_pct"]) + 1e-6:
                        approved = False
                        reasons.append("保证金占比超限")

        status = "approved" if approved else "vetoed"
        risk_reason = "; ".join(reasons) if reasons else "全部硬风控规则通过"
        if approved:
            sector_counts[sector] = sector_counts.get(sector, 0) + 1
            open_products.add(product)
            reserved_margin += margin_estimate

        update = {
            "risk_status": status,
            "risk_reason": risk_reason,
            "suggested_lots": lots,
            "margin_estimate": round(margin_estimate, 2),
            "risk_amount": round(risk_amount, 2),
            "risk_pct": round(risk_pct, 3),
            "stop_price": stop_price,
            "target_price": target_price,
        }
        if s.get("id"):
            conn.execute(
                "UPDATE signals SET risk_status=?, risk_reason=?, suggested_lots=?, margin_estimate=?, "
                "risk_amount=?, risk_pct=?, stop_price=?, target_price=? WHERE id=?",
                (status, risk_reason, lots, round(margin_estimate, 2), round(risk_amount, 2),
                 round(risk_pct, 3), stop_price, target_price, s["id"]),
            )
        decision = {**s, **update}
        decisions.append(decision)

    conn.commit()

    out = {
        "ts": now_cn().strftime("%Y-%m-%d %H:%M:%S"),
        "trade_date": sig_snap.get("trade_date"), "session": session,
        "source": sig_snap.get("source"), "is_demo": sig_snap.get("is_demo", False),
        "equity": round(equity, 2), "realized_pnl": round(realized, 2),
        "used_margin": round(used_margin, 2),
        "margin_usage_pct": round(used_margin / equity * 100, 2) if equity else 0.0,
        "today_realized": round(today_realized, 2),
        "daily_drawdown_pct": round(daily_dd_pct, 3),
        "circuit_triggered": circuit_triggered,
        "rules": rules,
        "approved_count": sum(1 for d in decisions if d["risk_status"] == "approved"),
        "vetoed_count": sum(1 for d in decisions if d["risk_status"] == "vetoed"),
        "decisions": decisions,
    }
    path = write_snapshot("risk", out, slot=args.slot or None, session=session)
    log(f"风控完成 approved={out['approved_count']} vetoed={out['vetoed_count']} circuit={circuit_triggered}")
    for d in decisions:
        tag = "通过" if d["risk_status"] == "approved" else "否决"
        lots_txt = f"{d['suggested_lots']}手" if d["risk_status"] == "approved" else ""
        print(f"[{tag}] {d['name']}({d['product']}) {d['direction']} {lots_txt} | {d['risk_reason']}")
    if not decisions:
        print("无待风控信号。")
    print(f"snapshot={path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
