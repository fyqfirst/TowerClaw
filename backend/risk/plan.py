"""Unified trade plan + position sizing engine.

Fix vs V1.1:
  available margin = equity*max_margin_pct - current_margin (not full limit).
  lots = min(risk_lots, margin_lots, concentration_lots, position_lots)
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, Optional

from backend.core.config import Config
from backend.core.models import Instrument, Plan, PlanResult, Position
from backend.risk.exposure import current_exposure


def round_to_tick(price: float, tick: float) -> float:
    if not tick:
        tick = 1.0
    n = math.floor(price / tick + 0.5)
    return round(n * tick, 10)


def build_plan(instrument: Instrument, config: Config, direction: Optional[str] = None) -> Plan:
    d = direction or instrument.signal_dir
    is_long = d == "long"
    tick = instrument.tick or 1.0
    entry = round_to_tick(instrument.price, tick)
    stop_pct = config.stop_pct / 100.0
    stop = round_to_tick(entry * (1 - stop_pct if is_long else 1 + stop_pct), tick)
    target1 = round_to_tick(entry * (1 + stop_pct * 2 if is_long else 1 - stop_pct * 2), tick)
    target2 = round_to_tick(entry * (1 + stop_pct * 3 if is_long else 1 - stop_pct * 3), tick)
    risk = abs(entry - stop)
    rr = (abs(target1 - entry) / risk) if risk > 0 else 0.0
    return Plan(
        dir=d,
        entry=entry,
        stop=stop,
        target1=target1,
        target2=target2,
        stop_method="固定比例（%s%%）· 结构位" % config.stop_pct,
        rr=rr,
        max_hold_days=10,
        version="plan-v1",
        tick=tick,
        stop_pct=config.stop_pct,
    )


def plan_for(
    instrument: Instrument,
    positions: Iterable[Position],
    instruments: Dict[str, Instrument],
    config: Config,
) -> PlanResult:
    positions = list(positions)
    plan = build_plan(instrument, config)
    contract_value = plan.entry * instrument.mult
    stop_dist = abs(plan.entry - plan.stop)
    risk_per_lot_price = stop_dist * instrument.mult
    cost_per_lot = contract_value * (config.fee_rate + config.slippage_rate)
    risk_per_lot = risk_per_lot_price + cost_per_lot
    margin_per_lot = contract_value * (instrument.margin_rate + config.broker_buffer)

    risk_budget = config.equity * config.risk_budget_pct / 100.0
    expo = current_exposure(positions, instruments, config)
    max_margin_amt = config.equity * config.max_margin_pct / 100.0
    avail_margin = max(0.0, max_margin_amt - expo.total_margin)  # deduct existing margin
    sector_cap = config.equity * config.sector_cap_pct / 100.0
    sector_used = expo.by_sector.get(instrument.sector, 0.0)
    sector_remain = max(0.0, sector_cap - sector_used)

    risk_lots = int(math.floor(risk_budget / risk_per_lot)) if risk_per_lot > 0 else 0
    margin_lots = int(math.floor(avail_margin / margin_per_lot)) if margin_per_lot > 0 else 0
    conc_lots = int(math.floor(sector_remain / margin_per_lot)) if margin_per_lot > 0 else 0

    contracts_left = max(0, config.max_contracts - expo.contracts)
    lots_left = max(0, config.max_total_lots - expo.total_lots)
    single_used = expo.by_code_lot.get(instrument.code, 0)
    single_left = max(0, config.max_single_lots - single_used)
    pos_lots = min(contracts_left, lots_left, single_left)

    candidates = [
        ("单笔风险", risk_lots),
        ("可用保证金", margin_lots),
        ("板块集中度", conc_lots),
        ("持仓数量", pos_lots),
    ]
    binding = "—"
    minimum = None
    for name, lots in candidates:
        if minimum is None or lots < minimum:
            minimum = lots
            binding = name

    final_lots = max(0, min(risk_lots, margin_lots, conc_lots, pos_lots))
    total_margin = final_lots * margin_per_lot
    total_risk = final_lots * risk_per_lot
    return PlanResult(
        plan=plan,
        contract_value=contract_value,
        stop_dist=stop_dist,
        risk_per_lot_price=risk_per_lot_price,
        cost_per_lot=cost_per_lot,
        risk_per_lot=risk_per_lot,
        margin_per_lot=margin_per_lot,
        risk_budget=risk_budget,
        max_margin_amt=max_margin_amt,
        avail_margin=avail_margin,
        sector_cap=sector_cap,
        sector_used=sector_used,
        sector_remain=sector_remain,
        risk_lots=risk_lots,
        margin_lots=margin_lots,
        conc_lots=conc_lots,
        pos_lots=pos_lots,
        contracts_left=contracts_left,
        lots_left=lots_left,
        single_left=single_left,
        final_lots=final_lots,
        binding=binding,
        total_margin=total_margin,
        total_risk=total_risk,
        margin_ratio=(total_margin / config.equity) if config.equity else 0.0,
        risk_ratio=(total_risk / config.equity) if config.equity else 0.0,
        passed=final_lots >= 1,
    )
