"""Exposure and account summary. Values are computed from positions & trades (no hardcoded metrics)."""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional

from backend.core.config import Config
from backend.core.models import AccountSummary, Exposure, Instrument, Position, Trade


def current_exposure(
    positions: Iterable[Position],
    instruments: Dict[str, Instrument],
    config: Config,
) -> Exposure:
    by_sector: Dict[str, float] = {}
    by_code_lot: Dict[str, int] = {}
    total_margin = 0.0
    total_lots = 0
    contracts = 0
    for p in positions:
        inst = instruments[p.code]
        margin = p.price * inst.mult * (inst.margin_rate + config.broker_buffer) * p.lots
        by_sector[inst.sector] = by_sector.get(inst.sector, 0.0) + margin
        total_margin += margin
        total_lots += p.lots
        by_code_lot[p.code] = by_code_lot.get(p.code, 0) + p.lots
        contracts += 1
    return Exposure(
        total_margin=total_margin,
        by_sector=by_sector,
        by_code_lot=by_code_lot,
        contracts=contracts,
        total_lots=total_lots,
    )


def pos_pnl(p: Position) -> float:
    return ((p.price - p.open) if p.dir == "long" else (p.open - p.price)) * p.mult * p.lots


def pos_risk(p: Position) -> float:
    return abs(p.open - p.stop) * p.mult * p.lots


def account_summary(
    positions: Iterable[Position],
    trades: Iterable[Trade],
    equity_curve: Optional[List[float]] = None,
    initial: float = 50000.0,
    today: str = "12-25",
) -> AccountSummary:
    positions = list(positions)
    trades_list = list(trades)
    realized = sum(t.pnl for t in trades_list)
    floating = sum(pos_pnl(p) for p in positions)
    equity = initial + realized + floating

    wins = [t for t in trades_list if t.pnl > 0]
    losses = [t for t in trades_list if t.pnl < 0]
    win_rate = (len(wins) / len(trades_list) * 100.0) if trades_list else 0.0
    avg_win = (sum(t.pnl for t in wins) / len(wins)) if wins else 0.0
    avg_loss = (abs(sum(t.pnl for t in losses) / len(losses))) if losses else 0.0
    pl_ratio = (avg_win / avg_loss) if avg_loss else 0.0

    cur = 0
    max_consec = 0
    for t in sorted(trades_list, key=lambda x: x.date):
        if t.pnl < 0:
            cur += 1
            max_consec = max(max_consec, cur)
        else:
            cur = 0

    mdd = 0.0
    if equity_curve:
        peak = float("-inf")
        for x in equity_curve:
            if x > peak:
                peak = x
            dd = (peak - x) / peak * 100.0 if peak else 0.0
            if dd > mdd:
                mdd = dd

    today_pnl = sum(t.pnl for t in trades_list if t.date == today)
    return AccountSummary(
        realized=realized,
        floating=floating,
        initial=initial,
        equity=equity,
        win_rate=win_rate,
        pl_ratio=pl_ratio,
        mdd=mdd,
        consec_loss=max_consec,
        today_pnl=today_pnl,
        trade_count=len(trades_list),
        wins=len(wins),
        losses=len(losses),
    )
