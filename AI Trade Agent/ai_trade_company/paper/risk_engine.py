"""Deterministic risk control. All hard limits are enforced by code, not by the LLM."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from .specs import lookup_symbol


@dataclass
class RiskLimits:
    risk_budget_pct: float = 1.5
    max_margin_pct: float = 60.0
    max_positions: int = 6
    max_total_lots: int = 8
    max_single_lots: int = 3
    sector_cap_pct: float = 40.0
    min_reward_risk: float = 1.5
    min_stop_pct: float = 0.3
    max_stop_pct: float = 10.0
    max_entry_deviation_pct: float = 3.0
    fee_rate: float = 0.0001
    slippage_rate: float = 0.0002

    @classmethod
    def from_settings(cls, settings: Any) -> "RiskLimits":
        return cls(
            fee_rate=float(getattr(settings, "paper_fee_rate", cls.fee_rate)),
            slippage_rate=float(getattr(settings, "paper_slippage_rate", cls.slippage_rate)),
        )


def _to_float(value: Any) -> Tuple[bool, float]:
    if isinstance(value, bool) or value is None:
        return False, 0.0
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False, 0.0
    if math.isnan(number) or math.isinf(number):
        return False, 0.0
    return True, number


def evaluate_plan(
    plan: Dict[str, Any],
    symbol: str,
    account: Dict[str, Any],
    limits: RiskLimits,
) -> Dict[str, Any]:
    plan = plan if isinstance(plan, dict) else {}
    violations: List[str] = []
    checks: List[Dict[str, Any]] = []

    def check(name: str, ok: bool, detail: str) -> bool:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            violations.append(detail)
        return ok

    direction = str(plan.get("direction") or "").strip().lower()
    if direction == "wait":
        checks.append({"name": "direction", "ok": True, "detail": "计划方向为 wait，不交易"})
        return {
            "allowed": False, "action": "no_trade", "lots": 0,
            "violations": [], "checks": checks, "reason": "交易计划等待",
            "metrics": {},
        }
    if direction not in ("long", "short"):
        violations.append("plan.direction 必须为 long/short/wait")
        return {
            "allowed": False, "action": "reject", "lots": 0,
            "violations": violations, "checks": checks,
            "reason": "计划方向非法", "metrics": {},
        }
    spec = lookup_symbol(symbol)
    plan_symbol = plan.get("symbol")
    if plan_symbol and str(plan_symbol).strip().upper() != symbol.upper():
        violations.append("计划品种 %s 与任务品种 %s 不一致" % (plan_symbol, symbol))

    entry_ok, entry = _to_float(plan.get("entry"))
    stop_ok, stop = _to_float(plan.get("stop"))
    target_ok, target = _to_float(plan.get("target"))
    if not (entry_ok and stop_ok and target_ok and entry > 0 and stop > 0 and target > 0):
        violations.append("entry/stop/target 必须为正数")
        return {
            "allowed": False, "action": "reject", "lots": 0,
            "violations": violations, "checks": checks,
            "reason": "计划价格缺失或非法", "metrics": {},
        }

    if direction == "long":
        side_ok = stop < entry < target
    else:
        side_ok = target < entry < stop
    check("price_structure", side_ok,
          "%s 结构 %s" % (direction, "正确（止损/入场/目标方向一致）" if side_ok
                         else "错误：止损、入场、目标价方向不一致"))

    risk_per_unit = abs(entry - stop)
    stop_pct = risk_per_unit / entry * 100.0
    check("stop_distance", limits.min_stop_pct <= stop_pct <= limits.max_stop_pct,
          "止损距离 %.2f%%（允许 %.1f%%-%.1f%%）"
          % (stop_pct, limits.min_stop_pct, limits.max_stop_pct))

    reward_per_unit = abs(target - entry)
    reward_risk = reward_per_unit / risk_per_unit if risk_per_unit > 0 else 0.0
    check("reward_risk", reward_risk >= limits.min_reward_risk,
          "盈亏比 %.2f（要求 >= %.2f）" % (reward_risk, limits.min_reward_risk))

    last_price = (account.get("last_prices") or {}).get(symbol)
    if last_price:
        deviation = (entry - float(last_price)) / float(last_price) * 100.0
        check(
            "entry_deviation",
            abs(deviation) <= limits.max_entry_deviation_pct,
            "入场价 %.2f 偏离当前价 %.2f 为 %.2f%%（允许 ±%.1f%%）"
            % (entry, float(last_price), deviation, limits.max_entry_deviation_pct),
        )

    equity = float(account.get("equity") or 0.0)
    margin_used = float(account.get("margin_used") or 0.0)
    open_positions = list(account.get("open_positions") or [])
    multiplier = float(spec["multiplier"])
    margin_rate = float(spec["margin_rate"])
    sector = spec["sector"]

    if equity <= 0:
        violations.append("账户权益异常: %.2f" % equity)
        return {
            "allowed": False, "action": "reject", "lots": 0,
            "violations": violations, "checks": checks,
            "reason": "账户权益异常", "metrics": {},
        }

    risk_budget = equity * limits.risk_budget_pct / 100.0
    risk_per_lot = risk_per_unit * multiplier
    max_lots_by_risk = int(math.floor(risk_budget / risk_per_lot)) if risk_per_lot > 0 else 0

    duplicate = any(p.get("symbol") == symbol for p in open_positions)
    check("single_position_per_symbol", not duplicate,
          "同品种已有持仓，暂不支持加仓" if duplicate else "同品种无持仓")

    open_lots = sum(int(p.get("lots") or 0) for p in open_positions)
    remaining_total = limits.max_total_lots - open_lots
    remaining_positions = limits.max_positions - len(open_positions)

    requested_raw = plan.get("lots")
    requested: int = 0
    if requested_raw is not None and requested_raw != "":
        ok_req, parsed = _to_float(requested_raw)
        if ok_req and parsed > 0 and float(int(parsed)) == parsed:
            requested = int(parsed)
        elif ok_req and parsed <= 0:
            requested = 0
        else:
            violations.append("plan.lots 必须为正整数")

    if requested > 0:
        lots = requested
        check("risk_budget", lots <= max_lots_by_risk,
              "按风险预算最多可开 %d 手，计划请求 %d 手（单笔风险预算 %.2f 元）"
              % (max_lots_by_risk, lots, risk_budget))
        check("max_single_lots", lots <= limits.max_single_lots,
              "单品种手数 %d（上限 %d）" % (lots, limits.max_single_lots))
        check("max_total_lots", lots <= remaining_total,
              "总持仓手数将达 %d（上限 %d）" % (open_lots + lots, limits.max_total_lots))
    else:
        lots = min(max_lots_by_risk, limits.max_single_lots, remaining_total)
        check("risk_budget", max_lots_by_risk >= 1,
              "单笔风险预算 %.2f 元，每手风险 %.2f 元，最多可开 %d 手"
              % (risk_budget, risk_per_lot, max_lots_by_risk))
        check("max_single_lots", limits.max_single_lots >= 1,
              "单品种手数上限 %d" % limits.max_single_lots)
        check("max_total_lots", remaining_total >= 1,
              "总持仓手数剩余 %d（上限 %d）" % (remaining_total, limits.max_total_lots))

    check("max_positions", remaining_positions >= 1,
          "当前持仓 %d 个（上限 %d）" % (len(open_positions), limits.max_positions))

    lots = max(0, lots)
    margin_required = entry * multiplier * lots * margin_rate if lots > 0 else 0.0
    margin_after_pct = (margin_used + margin_required) / equity * 100.0
    check("max_margin", margin_after_pct <= limits.max_margin_pct,
          "开仓后保证金占用 %.2f%%（上限 %.1f%%）"
          % (margin_after_pct, limits.max_margin_pct))

    sector_before = sum(float(p.get("margin") or 0.0) for p in open_positions
                        if p.get("sector") == sector)
    sector_after_pct = (sector_before + margin_required) / equity * 100.0
    check("sector_cap", sector_after_pct <= limits.sector_cap_pct,
          "开仓后「%s」板块占用 %.2f%%（上限 %.1f%%）"
          % (sector, sector_after_pct, limits.sector_cap_pct))

    if lots < 1 and not violations:
        violations.append("可用风险预算或仓位上限不足以开仓 1 手")

    allowed = not violations and lots >= 1
    metrics = {
        "equity": round(equity, 4),
        "risk_budget_cny": round(risk_budget, 4),
        "risk_per_lot_cny": round(risk_per_lot, 4),
        "max_lots_by_risk": max_lots_by_risk,
        "lots": lots,
        "stop_pct": round(stop_pct, 4),
        "reward_risk": round(reward_risk, 4),
        "margin_required": round(margin_required, 4),
        "margin_after_pct": round(margin_after_pct, 4),
        "sector": sector,
        "sector_after_pct": round(sector_after_pct, 4),
    }
    return {
        "allowed": allowed,
        "action": "open" if allowed else "reject",
        "lots": lots if allowed else 0,
        "violations": violations,
        "checks": checks,
        "reason": "" if allowed else "；".join(violations[:3]),
        "metrics": metrics,
    }
