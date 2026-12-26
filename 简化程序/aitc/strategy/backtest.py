"""Deterministic strategy signals and backtest engine (no lookahead)."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple


def _sma_series(values: List[float], n: int) -> List[Optional[float]]:
    out: List[Optional[float]] = []
    running = 0.0
    for i, v in enumerate(values):
        running += v
        if i >= n:
            running -= values[i - n]
        out.append(running / n if i >= n - 1 else None)
    return out


def _atr_series(bars: List[Dict[str, Any]], n: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(bars)
    trs: List[float] = []
    for i in range(1, len(bars)):
        h, l, pc = bars[i]["high"], bars[i]["low"], bars[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
        if len(trs) >= n:
            out[i] = sum(trs[-n:]) / n
    return out


def dual_ma_signals(bars: List[Dict[str, Any]], fast: int = 10, slow: int = 30) -> List[int]:
    closes = [b["close"] for b in bars]
    f = _sma_series(closes, fast)
    s = _sma_series(closes, slow)
    sig: List[int] = []
    for i in range(len(bars)):
        if f[i] is None or s[i] is None:
            sig.append(0)
        else:
            sig.append(1 if f[i] > s[i] else -1)
    return sig


def donchian_signals(bars: List[Dict[str, Any]], entry: int = 20, exit_n: int = 10) -> List[int]:
    sig: List[int] = []
    pos = 0
    for i in range(len(bars)):
        if i < entry + 1:
            sig.append(0)
            continue
        hi_entry = max(b["high"] for b in bars[i - entry:i])
        lo_entry = min(b["low"] for b in bars[i - entry:i])
        hi_exit = max(b["high"] for b in bars[i - exit_n:i])
        lo_exit = min(b["low"] for b in bars[i - exit_n:i])
        close = bars[i]["close"]
        if close > hi_entry:
            pos = 1
        elif close < lo_entry:
            pos = -1
        elif pos == 1 and close < lo_exit:
            pos = 0
        elif pos == -1 and close > hi_exit:
            pos = 0
        sig.append(pos)
    return sig


def ai_filter_signals(bars: List[Dict[str, Any]]) -> List[int]:
    """Traditional dual-MA signal filtered by momentum/regime and volatility."""
    base = dual_ma_signals(bars, 10, 30)
    closes = [b["close"] for b in bars]
    atrs = _atr_series(bars, 14)
    sig: List[int] = []
    for i in range(len(bars)):
        if base[i] == 0:
            sig.append(0)
            continue
        roc5 = (closes[i] / closes[i - 5] - 1.0) if i >= 5 else 0.0
        atr_pct = (atrs[i] / closes[i]) if atrs[i] else 0.0
        if atr_pct > 0.03:
            sig.append(0)
        elif base[i] == 1 and roc5 > 0:
            sig.append(1)
        elif base[i] == -1 and roc5 < 0:
            sig.append(-1)
        else:
            sig.append(0)
    return sig


def ai_composite_signals(bars: List[Dict[str, Any]]) -> List[int]:
    """AI-style composite rule: trend + momentum + volume/OI confirmation."""
    closes = [b["close"] for b in bars]
    vols = [b["volume"] for b in bars]
    ois = [b["open_interest"] for b in bars]
    s20 = _sma_series(closes, 20)
    s60 = _sma_series(closes, 60)
    atrs = _atr_series(bars, 14)
    sig: List[int] = []
    for i in range(len(bars)):
        if s20[i] is None or s60[i] is None:
            sig.append(0)
            continue
        roc5 = (closes[i] / closes[i - 5] - 1.0) if i >= 5 else 0.0
        vol_chg = (vols[i] / (sum(vols[i - 5:i]) / 5.0) - 1.0) if i >= 5 else 0.0
        oi_chg = (ois[i] / (sum(ois[i - 5:i]) / 5.0) - 1.0) if i >= 5 else 0.0
        atr_pct = (atrs[i] / closes[i]) if atrs[i] else 0.0
        if atr_pct > 0.03:
            sig.append(0)
            continue
        if s20[i] > s60[i] and closes[i] > s20[i] and roc5 > 0 and (vol_chg + oi_chg) > -0.1:
            sig.append(1)
        elif s20[i] < s60[i] and closes[i] < s20[i] and roc5 < 0 and (vol_chg + oi_chg) > -0.1:
            sig.append(-1)
        else:
            sig.append(0)
    return sig


def run_backtest(
    bars: List[Dict[str, Any]],
    signals: List[int],
    contract: Dict[str, Any],
    initial_capital: float = 1_000_000.0,
    slippage_bps: float = 1.0,
    cost_multiplier: float = 1.0,
) -> Dict[str, Any]:
    if len(bars) < 5:
        return {"error": "insufficient bars", "trades": 0}
    mult = float(contract["multiplier"])
    fee_per_lot = (float(contract["fee_open"]) + float(contract["fee_close"])) / 2.0
    equity = initial_capital
    pos = 0
    entry_equity = equity
    entry_price: Optional[float] = None
    entry_side = 0
    trades: List[Dict[str, Any]] = []
    equity_curve: List[float] = [equity]
    cost_total = 0.0
    turnover_total = 0.0

    def close_trade(price: float) -> None:
        nonlocal entry_equity, entry_price, entry_side
        if pos != 0 and entry_price:
            trades.append({
                "side": pos, "entry": entry_price, "exit": price,
                "ret": equity / entry_equity - 1.0 if entry_equity else 0.0,
            })
        entry_price = None
        entry_side = 0

    for i in range(1, len(bars)):
        bar = bars[i]
        desired = signals[i - 1]
        open_p = float(bar["open"]) or float(bar["close"])
        if desired != pos:
            turnover = abs(desired - pos)
            fee_rate = fee_per_lot / (open_p * mult) if open_p and mult else 0.0
            slip_rate = (slippage_bps / 10000.0)
            cost_rate = (fee_rate + slip_rate) * turnover * cost_multiplier
            cost_amt = equity * cost_rate
            equity -= cost_amt
            cost_total += cost_amt
            turnover_total += turnover
            if pos != 0:
                close_trade(open_p)
            if desired != 0:
                entry_equity = equity
                entry_price = open_p
                entry_side = desired
            pos = desired
        if pos != 0:
            intraday_ret = (float(bar["close"]) / open_p - 1.0) if open_p else 0.0
            equity *= (1.0 + pos * intraday_ret)
        equity_curve.append(equity)
    if pos != 0:
        close_trade(float(bars[-1]["close"]))

    total_return = equity / initial_capital - 1.0
    days = len(bars)
    annualized = (equity / initial_capital) ** (252.0 / max(days, 1)) - 1.0
    peak = equity_curve[0]
    max_dd = 0.0
    for v in equity_curve:
        peak = max(peak, v)
        if peak > 0:
            max_dd = max(max_dd, 1.0 - v / peak)
    daily_returns = []
    for j in range(1, len(equity_curve)):
        prev = equity_curve[j - 1]
        if prev:
            daily_returns.append(equity_curve[j] / prev - 1.0)
    if daily_returns:
        mean = sum(daily_returns) / len(daily_returns)
        var = sum((r - mean) ** 2 for r in daily_returns) / max(len(daily_returns) - 1, 1)
        std = math.sqrt(var)
        sharpe = (mean / std * math.sqrt(252)) if std > 0 else 0.0
    else:
        sharpe = 0.0
    wins = [t["ret"] for t in trades if t["ret"] > 0]
    losses = [t["ret"] for t in trades if t["ret"] <= 0]
    gross_win = sum(wins)
    gross_loss = abs(sum(losses))
    profit_factor = (gross_win / gross_loss) if gross_loss > 0 else (gross_win if gross_win > 0 else 0.0)
    return {
        "initial_capital": initial_capital,
        "final_equity": round(equity, 2),
        "total_return": round(total_return, 5),
        "annualized_return": round(annualized, 5),
        "max_drawdown": round(max_dd, 5),
        "sharpe": round(sharpe, 4),
        "profit_factor": round(profit_factor, 3),
        "trades": len(trades),
        "win_rate": round(len(wins) / len(trades), 4) if trades else 0.0,
        "avg_win": round(sum(wins) / len(wins), 5) if wins else 0.0,
        "avg_loss": round(sum(losses) / len(losses), 5) if losses else 0.0,
        "cost_total": round(cost_total, 2),
        "cost_ratio": round(cost_total / initial_capital, 5),
        "turnover": round(turnover_total, 2),
        "bars": days,
        "equity_curve": [round(v, 2) for v in equity_curve],
    }


STRATEGY_SPECS = {
    "A_dual_ma": {
        "name": "A 双均线趋势", "version": "1.0.0",
        "params": {"fast": 10, "slow": 30},
        "fn": lambda bars: dual_ma_signals(bars, 10, 30),
    },
    "B_donchian": {
        "name": "B 唐奇安通道突破", "version": "1.0.0",
        "params": {"entry": 20, "exit": 10},
        "fn": lambda bars: donchian_signals(bars, 20, 10),
    },
    "C_ai_filter": {
        "name": "C 传统策略 + AI 过滤", "version": "1.0.0",
        "params": {"base": "dual_ma", "filter": "momentum+vol"},
        "fn": ai_filter_signals,
    },
    "D_ai_composite": {
        "name": "D AI 独立复合信号", "version": "1.0.0",
        "params": {"trend": "sma20/60", "momentum": "roc5", "confirm": "volume+oi"},
        "fn": ai_composite_signals,
    },
}
