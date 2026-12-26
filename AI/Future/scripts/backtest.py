#!/usr/bin/env python3
"""Deterministic trend/breakout backtest on main continuous contracts.

Strategy: MA(fast) vs MA(slow) trend filter + Donchian breakout entry,
ATR hard stop and ATR target, risk-based position sizing.
Outputs win rate, payoff ratio, max drawdown, trade list as JSON.
"""
import argparse
import math
import sys
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402


def _ensure_daily_bars(symbol: str) -> int:
    with C.db() as conn:
        n = conn.execute(
            "SELECT COUNT(*) AS n FROM bars WHERE symbol=? AND period='daily'", (symbol,)
        ).fetchone()["n"]
        if n >= 100:
            return int(n)
    try:
        import akshare as ak

        df = ak.futures_zh_daily_sina(symbol=symbol)
        rows = [
            (
                symbol, "daily", str(r["date"])[:10],
                C.safe_float(r.get("open")), C.safe_float(r.get("high")), C.safe_float(r.get("low")),
                C.safe_float(r.get("close")), C.safe_float(r.get("volume")), C.safe_float(r.get("hold")),
            )
            for _, r in df.iterrows()
        ]
        with C.db() as conn:
            conn.executemany(
                """INSERT INTO bars (symbol, period, datetime, open, high, low, close, volume, open_interest)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(symbol, period, datetime) DO UPDATE SET
                       open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close,
                       volume=excluded.volume, open_interest=excluded.open_interest""",
                rows,
            )
            conn.commit()
        return len(rows)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"{symbol} 无日线数据且自动拉取失败: {type(e).__name__}: {e}")


def _atr_series(highs: List[float], lows: List[float], closes: List[float], n: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(closes)
    trs: List[float] = [0.0] * len(closes)
    for i in range(1, len(closes)):
        pc = closes[i - 1]
        trs[i] = max(highs[i] - lows[i], abs(highs[i] - pc), abs(lows[i] - pc))
    for i in range(n, len(closes)):
        out[i] = sum(trs[i - n + 1:i + 1]) / n
    return out


def backtest_symbol(
    symbol: str,
    params: Dict[str, Any],
    rules: Dict[str, Any],
    initial_equity: float,
) -> Dict[str, Any]:
    _ensure_daily_bars(symbol)
    with C.db() as conn:
        rows = conn.execute(
            "SELECT datetime, open, high, low, close, volume FROM bars WHERE symbol=? AND period='daily' ORDER BY datetime ASC",
            (symbol,),
        ).fetchall()
    rows = rows[-int(params["days"]):]
    dates = [r["datetime"] for r in rows]
    highs = [float(r["high"]) for r in rows]
    lows = [float(r["low"]) for r in rows]
    closes = [float(r["close"]) for r in rows]
    n = len(closes)
    root = C.root_from_symbol(symbol)
    spec = C.get_spec(root, rules)
    mult = float(spec["multiplier"])
    margin_rate = float(spec["margin_rate"])
    fee_rate = float(params["fee_rate"])
    fast, slow, brk = int(params["fast"]), int(params["slow"]), int(params["breakout"])
    stop_mult, target_mult = float(params["stop_atr"]), float(params["target_atr"])
    risk_pct = float(params["risk_pct"])
    max_margin_pct = float(rules["risk"]["max_total_margin_pct"])
    atr = _atr_series(highs, lows, closes, 14)

    equity = initial_equity
    peak = initial_equity
    max_dd_pct = 0.0
    max_dd_amt = 0.0
    trades: List[Dict[str, Any]] = []
    pos: Optional[Dict[str, Any]] = None

    start_i = max(slow, brk, 14) + 1
    for i in range(start_i, n):
        # Manage open position with today's bar
        if pos is not None:
            exit_price = None
            exit_reason = None
            if pos["direction"] == "LONG":
                if lows[i] <= pos["stop"]:
                    exit_price, exit_reason = pos["stop"], "STOP"
                elif highs[i] >= pos["target"]:
                    exit_price, exit_reason = pos["target"], "TARGET"
            else:
                if highs[i] >= pos["stop"]:
                    exit_price, exit_reason = pos["stop"], "STOP"
                elif lows[i] <= pos["target"]:
                    exit_price, exit_reason = pos["target"], "TARGET"
            if exit_price is not None:
                sign = 1.0 if pos["direction"] == "LONG" else -1.0
                gross = (exit_price - pos["entry"]) * pos["lots"] * mult * sign
                fees = (pos["entry"] + exit_price) * pos["lots"] * mult * fee_rate
                pnl = gross - fees
                stop_dist = abs(pos["entry"] - pos["stop"])
                r_mult = (exit_price - pos["entry"]) * sign / stop_dist if stop_dist > 0 else None
                equity += pnl
                peak = max(peak, equity)
                dd_amt = peak - equity
                dd_pct = dd_amt / peak * 100.0 if peak > 0 else 0.0
                max_dd_amt = max(max_dd_amt, dd_amt)
                max_dd_pct = max(max_dd_pct, dd_pct)
                trades.append(
                    {
                        "symbol": symbol,
                        "direction": pos["direction"],
                        "entry_date": pos["entry_date"],
                        "exit_date": dates[i],
                        "entry": round(pos["entry"], 4),
                        "exit": round(exit_price, 4),
                        "stop": round(pos["stop"], 4),
                        "target": round(pos["target"], 4),
                        "lots": pos["lots"],
                        "pnl": round(pnl, 2),
                        "r_multiple": round(r_mult, 4) if r_mult is not None else None,
                        "exit_reason": exit_reason,
                    }
                )
                pos = None
                continue  # no same-day re-entry after exit

        if pos is not None:
            continue

        ma_fast = mean(closes[i - fast + 1:i + 1])
        ma_slow = mean(closes[i - slow + 1:i + 1])
        prior_high = max(highs[i - brk:i])
        prior_low = min(lows[i - brk:i])
        close = closes[i]
        atr_i = atr[i]
        if atr_i is None or atr_i <= 0:
            continue
        direction = None
        if ma_fast > ma_slow and close > prior_high:
            direction = "LONG"
        elif ma_fast < ma_slow and close < prior_low:
            direction = "SHORT"
        if direction is None:
            continue

        if direction == "LONG":
            stop = close - stop_mult * atr_i
            target = close + target_mult * atr_i
        else:
            stop = close + stop_mult * atr_i
            target = close - target_mult * atr_i
        stop_dist = abs(close - stop)
        risk_per_lot = stop_dist * mult
        if risk_per_lot <= 0:
            continue
        lots_by_risk = int(math.floor(equity * risk_pct / 100.0 / risk_per_lot))
        margin_per_lot = close * mult * margin_rate
        lots_by_margin = int(math.floor(equity * max_margin_pct / 100.0 / margin_per_lot)) if margin_per_lot > 0 else 0
        lots = min(lots_by_risk, lots_by_margin)
        if lots < 1:
            continue
        pos = {
            "direction": direction,
            "entry": close,
            "stop": stop,
            "target": target,
            "lots": lots,
            "entry_date": dates[i],
            "entry_i": i,
        }

    if pos is not None:
        exit_price = closes[-1]
        sign = 1.0 if pos["direction"] == "LONG" else -1.0
        gross = (exit_price - pos["entry"]) * pos["lots"] * mult * sign
        fees = (pos["entry"] + exit_price) * pos["lots"] * mult * fee_rate
        pnl = gross - fees
        stop_dist = abs(pos["entry"] - pos["stop"])
        r_mult = (exit_price - pos["entry"]) * sign / stop_dist if stop_dist > 0 else None
        equity += pnl
        peak = max(peak, equity)
        dd_amt = peak - equity
        dd_pct = dd_amt / peak * 100.0 if peak > 0 else 0.0
        max_dd_amt = max(max_dd_amt, dd_amt)
        max_dd_pct = max(max_dd_pct, dd_pct)
        trades.append(
            {
                "symbol": symbol,
                "direction": pos["direction"],
                "entry_date": pos["entry_date"],
                "exit_date": dates[-1],
                "entry": round(pos["entry"], 4),
                "exit": round(exit_price, 4),
                "stop": round(pos["stop"], 4),
                "target": round(pos["target"], 4),
                "lots": pos["lots"],
                "pnl": round(pnl, 2),
                "r_multiple": round(r_mult, 4) if r_mult is not None else None,
                "exit_reason": "END_OF_DATA",
            }
        )

    metrics = _metrics(trades, initial_equity, equity, max_dd_pct, max_dd_amt)
    return {
        "symbol": symbol,
        "name": C.product_map().get(root, {}).get("name", root),
        "bars": n,
        "start_date": dates[0] if dates else None,
        "end_date": dates[-1] if dates else None,
        "params": {
            "fast": fast, "slow": slow, "breakout": brk,
            "stop_atr": stop_mult, "target_atr": target_mult,
            "risk_pct": risk_pct, "fee_rate": fee_rate,
            "multiplier": mult, "margin_rate": margin_rate,
        },
        "metrics": metrics,
        "trades": trades,
    }


def _metrics(trades: List[Dict[str, Any]], initial: float, final: float, max_dd_pct: float, max_dd_amt: float) -> Dict[str, Any]:
    n = len(trades)
    pnls = [float(t["pnl"]) for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    breakeven = n - len(wins) - len(losses)
    avg_win = mean(wins) if wins else 0.0
    avg_loss = abs(mean(losses)) if losses else 0.0
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    return {
        "trades": n,
        "wins": len(wins),
        "losses": len(losses),
        "breakeven": breakeven,
        "win_rate_pct": round(len(wins) / n * 100.0, 2) if n else None,
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
        "payoff_ratio": round(avg_win / avg_loss, 4) if avg_loss > 0 else None,
        "profit_factor": round(gross_profit / gross_loss, 4) if gross_loss > 0 else None,
        "avg_r_multiple": round(mean([t["r_multiple"] for t in trades if t["r_multiple"] is not None]), 4) if any(t["r_multiple"] is not None for t in trades) else None,
        "total_pnl": round(final - initial, 2),
        "total_return_pct": round((final - initial) / initial * 100.0, 3) if initial > 0 else None,
        "max_drawdown_pct": round(max_dd_pct, 3),
        "max_drawdown_amount": round(max_dd_amt, 2),
        "final_equity": round(final, 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="主力连续合约趋势/突破回测")
    parser.add_argument("--symbols", default="", help="逗号分隔，如 RB0,I0,AU0；默认取 screen_latest 前 5 或 RB0,I0,AU0")
    parser.add_argument("--days", type=int, default=1500)
    parser.add_argument("--fast", type=int, default=20)
    parser.add_argument("--slow", type=int, default=60)
    parser.add_argument("--breakout", type=int, default=20)
    parser.add_argument("--stop-atr", type=float, default=0.0, help="默认取 risk_rules.yaml stops.atr_stop_multiple")
    parser.add_argument("--target-atr", type=float, default=0.0, help="默认取 risk_rules.yaml stops.atr_target_multiple")
    parser.add_argument("--risk-pct", type=float, default=0.0, help="默认取 risk_rules.yaml risk.max_risk_per_trade_pct")
    parser.add_argument("--fee-rate", type=float, default=0.0001, help="单边手续费率（按名义价值）")
    parser.add_argument("--no-write", action="store_true")
    args = parser.parse_args()

    rules = C.load_rules()
    params = {
        "days": args.days,
        "fast": args.fast,
        "slow": args.slow,
        "breakout": args.breakout,
        "stop_atr": args.stop_atr or float(rules["stops"]["atr_stop_multiple"]),
        "target_atr": args.target_atr or float(rules["stops"]["atr_target_multiple"]),
        "risk_pct": args.risk_pct or float(rules["risk"]["max_risk_per_trade_pct"]),
        "fee_rate": args.fee_rate,
    }

    if args.symbols.strip():
        symbols = []
        for tok in args.symbols.split(","):
            t = tok.strip().upper()
            if not t:
                continue
            root = C.root_from_symbol(t)
            symbols.append(C.main_symbol(root))
    else:
        screen_path = C.SNAPSHOT_DIR / "screen_latest.json"
        if screen_path.exists():
            doc = C.load_json(screen_path)
            symbols = [c["symbol"] for c in doc.get("candidates", [])[:5]]
        else:
            symbols = ["RB0", "I0", "AU0"]
    if not symbols:
        symbols = ["RB0", "I0", "AU0"]

    initial = C.initial_equity(rules)
    results = []
    all_trades: List[Dict[str, Any]] = []
    for sym in symbols:
        try:
            res = backtest_symbol(sym, params, rules, initial)
            results.append(res)
            all_trades.extend(res["trades"])
        except Exception as e:  # noqa: BLE001
            results.append({"symbol": sym, "error": f"{type(e).__name__}: {e}"})
    all_trades.sort(key=lambda t: (t["exit_date"], t["symbol"]))
    combined_final = initial + sum(float(t["pnl"]) for t in all_trades)
    # combined max drawdown by chronological trade exits
    eq = initial
    peak = initial
    max_dd_pct = 0.0
    max_dd_amt = 0.0
    for t in all_trades:
        eq += float(t["pnl"])
        peak = max(peak, eq)
        dd = peak - eq
        max_dd_amt = max(max_dd_amt, dd)
        max_dd_pct = max(max_dd_pct, dd / peak * 100.0 if peak > 0 else 0.0)

    out = {
        "script": "backtest.py",
        "ok": True,
        "generated_at": C.now_iso(),
        "strategy": "MA trend filter + Donchian breakout, ATR stop/target, risk-based sizing",
        "params": params,
        "initial_equity": initial,
        "symbols": symbols,
        "combined": _metrics(all_trades, initial, combined_final, max_dd_pct, max_dd_amt),
        "per_symbol": [
            {
                "symbol": r["symbol"],
                "name": r.get("name"),
                "bars": r.get("bars"),
                "start_date": r.get("start_date"),
                "end_date": r.get("end_date"),
                "metrics": r.get("metrics"),
                "error": r.get("error"),
            }
            for r in results
        ],
        "trades_detail": results,
    }
    out["ok"] = all("metrics" in r for r in results)
    if not args.no_write:
        C.save_json(C.BACKTEST_DIR / "backtest_latest.json", out)
        stamp = C.today_str()
        C.save_json(C.BACKTEST_DIR / f"backtest_{stamp}.json", out)
    C.print_json({k: v for k, v in out.items() if k != "trades_detail"})


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        C.emit_error("backtest.py", e)
        sys.exit(1)
