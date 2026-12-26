"""Deterministic daily-bar backtest engine.

Rules enforced in code:
- signals are computed on completed bar t only and executed at bar t+1 open (no lookahead);
- roll/contract-switch gaps force-close at previous close and skip trading that day;
- limit-locked opens and zero-volume bars skip entries (conservative fill assumptions);
- if stop and target are both touched in the same bar, stop is assumed first.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

ENGINE_VERSION = "bt-1.0"
ROLL_GAP_PCT = 15.0
LIMIT_LOCK_PCT = 9.0

DEFAULT_PARAMS: Dict[str, Any] = {
    "lookback_entry": 20,
    "lookback_exit": 10,
    "stop_pct": 1.5,
    "target_rr": 2.0,
    "max_hold_days": 10,
    "allow_short": True,
}


def normalize_bar(bar: Any) -> Dict[str, Any]:
    if isinstance(bar, dict):
        return {
            "trade_date": str(bar.get("trade_date")),
            "open": float(bar.get("open") or 0.0),
            "high": float(bar.get("high") or 0.0),
            "low": float(bar.get("low") or 0.0),
            "close": float(bar.get("close") or 0.0),
            "volume": float(bar.get("volume") or 0.0),
        }
    return {
        "trade_date": str(bar.trade_date),
        "open": float(bar.open or 0.0),
        "high": float(bar.high or 0.0),
        "low": float(bar.low or 0.0),
        "close": float(bar.close or 0.0),
        "volume": float(bar.volume or 0.0),
    }


def normalize_bars(bars: List[Any]) -> List[Dict[str, Any]]:
    result = [normalize_bar(b) for b in bars]
    result = [b for b in result if b["close"] > 0]
    result.sort(key=lambda b: b["trade_date"])
    return result


def _make_trade(
    position: Dict[str, Any],
    exit_index: int,
    exit_date: str,
    exit_ref: float,
    reason: str,
    costs: Dict[str, float],
    apply_slippage: bool = True,
) -> Dict[str, Any]:
    sign = 1.0 if position["direction"] == "long" else -1.0
    slippage = costs["slippage_rate"] if apply_slippage else 0.0
    exit_fill = exit_ref * (1.0 - slippage) if sign > 0 else exit_ref * (1.0 + slippage)
    entry_fill = position["entry_price"]
    gross = (exit_fill - entry_fill) * sign
    fee = (entry_fill + exit_fill) * costs["fee_rate"]
    slippage_cost = abs(entry_fill - position["entry_ref"]) + abs(exit_fill - exit_ref)
    net = gross - fee
    return {
        "direction": position["direction"],
        "signal_date": position["signal_date"],
        "entry_date": position["entry_date"],
        "exit_date": exit_date,
        "entry_price": round(entry_fill, 6),
        "exit_price": round(exit_fill, 6),
        "stop": round(position["stop"], 6),
        "target": round(position["target"], 6),
        "bars_held": exit_index - position["entry_index"] + 1,
        "gross_pnl": round(gross, 6),
        "fee": round(fee, 6),
        "slippage_cost": round(slippage_cost, 6),
        "net_pnl": round(net, 6),
        "reason": reason,
    }


def compute_metrics(trades: List[Dict[str, Any]], bars: List[Dict[str, Any]]) -> Dict[str, Any]:
    net = [float(t["net_pnl"]) for t in trades]
    total = sum(net)
    base_price = float(bars[0]["close"]) if bars else 0.0
    wins = [p for p in net if p > 0]
    losses = [p for p in net if p < 0]
    gross_profit = sum(wins)
    gross_loss = sum(losses)
    equity = 0.0
    peak = 0.0
    max_dd = 0.0
    for pnl in net:
        equity += pnl
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)
    avg_win = sum(wins) / len(wins) if wins else 0.0
    avg_loss = sum(losses) / len(losses) if losses else 0.0
    return {
        "bars": len(bars),
        "trades": len(trades),
        "total_net_pnl": round(total, 4),
        "total_return_pct": round(total / base_price * 100.0, 4) if base_price else 0.0,
        "max_drawdown": round(max_dd, 4),
        "max_drawdown_pct": round(max_dd / base_price * 100.0, 4) if base_price else 0.0,
        "win_rate": round(len(wins) / len(trades), 4) if trades else 0.0,
        "avg_win": round(avg_win, 4),
        "avg_loss": round(avg_loss, 4),
        "payoff_ratio": round(avg_win / abs(avg_loss), 4) if avg_loss < 0 else None,
        "profit_factor": round(gross_profit / abs(gross_loss), 4) if gross_loss < 0 else None,
        "gross_profit": round(gross_profit, 4),
        "gross_loss": round(gross_loss, 4),
        "total_fees": round(sum(float(t["fee"]) for t in trades), 4),
        "total_slippage": round(sum(float(t["slippage_cost"]) for t in trades), 4),
        "avg_bars_held": round(
            sum(float(t["bars_held"]) for t in trades) / len(trades), 2
        ) if trades else 0.0,
    }


def run_backtest_engine(
    bars: List[Any],
    params: Optional[Dict[str, Any]] = None,
    costs: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    series = normalize_bars(bars)
    merged = dict(DEFAULT_PARAMS)
    merged.update(params or {})
    lookback_entry = max(2, int(merged["lookback_entry"]))
    lookback_exit = max(2, int(merged["lookback_exit"]))
    stop_pct = float(merged["stop_pct"])
    target_rr = float(merged["target_rr"])
    max_hold = max(1, int(merged["max_hold_days"]))
    allow_short = bool(merged["allow_short"])

    cost_cfg = {"fee_rate": 0.0, "slippage_rate": 0.0}
    cost_cfg.update(costs or {})
    fee_rate = float(cost_cfg["fee_rate"])
    slippage_rate = float(cost_cfg["slippage_rate"])
    cost_dict = {"fee_rate": fee_rate, "slippage_rate": slippage_rate}

    trades: List[Dict[str, Any]] = []
    position: Optional[Dict[str, Any]] = None
    pending_entry: Optional[Dict[str, Any]] = None
    roll_days = 0
    limit_lock_skips = 0
    liquidity_skips = 0

    for index, bar in enumerate(series):
        prev = series[index - 1] if index > 0 else None
        if prev is not None and prev["close"] > 0 and bar["open"] > 0:
            gap_pct = abs(bar["open"] / prev["close"] - 1.0) * 100.0
        else:
            gap_pct = 0.0
        is_roll = gap_pct >= ROLL_GAP_PCT
        is_limit_locked = LIMIT_LOCK_PCT <= gap_pct < ROLL_GAP_PCT

        if is_roll:
            roll_days += 1
            if position is not None:
                trades.append(_make_trade(
                    position, index - 1, prev["trade_date"], prev["close"], "roll",
                    cost_dict, apply_slippage=False,
                ))
                position = None
            pending_entry = None
            continue

        if position is not None and position.get("pending_exit"):
            trades.append(_make_trade(
                position, index, bar["trade_date"], bar["open"], "signal_exit",
                cost_dict, apply_slippage=True,
            ))
            position = None

        if position is None and pending_entry is not None:
            if is_limit_locked:
                limit_lock_skips += 1
                pending_entry = None
            elif bar["volume"] <= 0:
                liquidity_skips += 1
                pending_entry = None
            else:
                direction = pending_entry["direction"]
                sign = 1.0 if direction == "long" else -1.0
                entry_fill = bar["open"] * (1.0 + sign * slippage_rate)
                risk = entry_fill * stop_pct / 100.0
                stop = entry_fill - sign * risk
                target = entry_fill + sign * risk * target_rr
                position = {
                    "direction": direction,
                    "signal_date": pending_entry["signal_date"],
                    "entry_date": bar["trade_date"],
                    "entry_index": index,
                    "entry_ref": bar["open"],
                    "entry_price": entry_fill,
                    "stop": stop,
                    "target": target,
                    "pending_exit": False,
                }
                pending_entry = None

        if position is not None:
            sign = 1.0 if position["direction"] == "long" else -1.0
            hit_stop = (bar["low"] <= position["stop"]) if sign > 0 else (bar["high"] >= position["stop"])
            hit_target = (bar["high"] >= position["target"]) if sign > 0 else (bar["low"] <= position["target"])
            exited = False
            if hit_stop:
                trades.append(_make_trade(
                    position, index, bar["trade_date"], position["stop"], "stop_loss",
                    cost_dict, apply_slippage=True,
                ))
                exited = True
            elif hit_target:
                trades.append(_make_trade(
                    position, index, bar["trade_date"], position["target"], "take_profit",
                    cost_dict, apply_slippage=True,
                ))
                exited = True
            elif (index - position["entry_index"] + 1) >= max_hold:
                trades.append(_make_trade(
                    position, index, bar["trade_date"], bar["close"], "max_hold",
                    cost_dict, apply_slippage=True,
                ))
                exited = True
            else:
                window = series[index - lookback_exit:index]
                if len(window) == lookback_exit:
                    if sign > 0 and bar["close"] < min(b["low"] for b in window):
                        position["pending_exit"] = True
                    elif sign < 0 and bar["close"] > max(b["high"] for b in window):
                        position["pending_exit"] = True
            if exited:
                position = None

        if position is None and pending_entry is None and index >= lookback_entry:
            window = series[index - lookback_entry:index]
            prev_high = max(b["high"] for b in window)
            prev_low = min(b["low"] for b in window)
            if bar["close"] > prev_high:
                pending_entry = {"direction": "long", "signal_date": bar["trade_date"]}
            elif allow_short and bar["close"] < prev_low:
                pending_entry = {"direction": "short", "signal_date": bar["trade_date"]}

    if position is not None and series:
        last = series[-1]
        trades.append(_make_trade(
            position, len(series) - 1, last["trade_date"], last["close"], "end_of_data",
            cost_dict, apply_slippage=True,
        ))

    return {
        "metrics": compute_metrics(trades, series),
        "trades": trades,
        "diagnostics": {
            "bars": len(series),
            "roll_days": roll_days,
            "limit_lock_skips": limit_lock_skips,
            "liquidity_skips": liquidity_skips,
            "engine_version": ENGINE_VERSION,
        },
    }
