#!/usr/bin/env python3
"""策略历史回测（主力连续合约，确定性规则，输出胜率/盈亏比/最大回撤）。

方法说明:
  - 日线定方向（EMA20/60 + ADX>20），60m 触发入场，次日/下一根 K 线开盘成交
  - 成交价含 1 跳滑点，手续费按费率双边估算
  - 止损 1.5×日线 ATR(14)，止盈 2R，盈利达 1R 后止损移至开仓价
  - 各品种独立以初始权益回测，汇总统计；组合级最大回撤未建模（结果中标注）
"""
from __future__ import annotations

import argparse
import hashlib
import io
import math
import signal
import sys
import time
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    load_env,
    load_settings,
    load_universe,
    log,
    now_cn,
    write_snapshot,
)
from indicators import adx, atr, ema, macd  # noqa: E402


def _tq_series(products: list[dict], years: int) -> dict[str, dict[str, pd.DataFrame]]:
    env = load_env()
    user, pwd = env.get("TQ_USER", "").strip(), env.get("TQ_PASS", "").strip()
    if not user or not pwd:
        raise RuntimeError("缺少 TQ_USER / TQ_PASS")
    with redirect_stdout(io.StringIO()):
        from tqsdk import TqApi, TqAuth
    days = int(years * 260 + 120)
    h1_bars = min(10000, int(years * 250 * 10 + 200))
    old = signal.signal(signal.SIGALRM, lambda s, f: (_ for _ in ()).throw(TimeoutError("TqSdk 超时")))
    signal.alarm(120)
    api = None
    out: dict[str, dict[str, pd.DataFrame]] = {}
    try:
        with redirect_stdout(io.StringIO()):
            api = TqApi(auth=TqAuth(user, pwd))
            cont = list(api.query_cont_quotes() or [])
        actual_map = {}
        for s in cont:
            parts = str(s).split(".")
            if len(parts) == 2:
                actual_map["".join(ch for ch in parts[1] if ch.isalpha()).lower()] = str(s)
        wanted = []
        for p in products:
            prod = p["product"].lower()
            actual = actual_map.get(prod)
            if not actual or not actual.upper().startswith(p["exchange"].upper() + "."):
                continue
            code = actual.split(".")[1]
            prod_code = "".join(ch for ch in code if ch.isalpha())
            wanted.append((p, f"KQ.m@{p['exchange']}.{prod_code}"))
        series = []
        with redirect_stdout(io.StringIO()):
            for p, sym in wanted:
                d = api.get_kline_serial(sym, 86400, data_length=days)
                h = api.get_kline_serial(sym, 3600, data_length=h1_bars)
                series.append((p, d, h))
        deadline = time.time() + 60
        while time.time() < deadline:
            with redirect_stdout(io.StringIO()):
                api.wait_update()
            if all(len(d) > 0 and len(h) > 0 and pd.notna(d["close"].iloc[-1]) and pd.notna(h["close"].iloc[-1])
                   for _, d, h in series):
                break
            time.sleep(0.1)
        for p, d, h in series:
            prod = p["product"].lower()
            out[prod] = {"daily": _norm(d), "h1": _norm(h)}
        return out
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
        if api is not None:
            try:
                with redirect_stdout(io.StringIO()):
                    api.close()
            except Exception:
                pass


def _norm(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame({
        "ts": pd.to_datetime(df["datetime"], unit="ns").dt.strftime("%Y-%m-%d %H:%M:%S"),
        "open": df["open"].astype(float), "high": df["high"].astype(float),
        "low": df["low"].astype(float), "close": df["close"].astype(float),
        "volume": df["volume"].astype(float),
        "open_interest": df["close_oi"].astype(float) if "close_oi" in df.columns else np.nan,
    }).dropna(subset=["open", "high", "low", "close"])
    return out.reset_index(drop=True)


def _ak_series(products: list[dict], years: int) -> dict[str, dict[str, pd.DataFrame]]:
    import akshare as ak
    out: dict[str, dict[str, pd.DataFrame]] = {}
    for p in products:
        code = p["product"].upper() + "0"
        try:
            d = ak.futures_zh_daily_sina(symbol=code)
            d = _norm_ak(d)
            if d is None or len(d) < 100:
                continue
            h = None
            try:
                h = _norm_ak(ak.futures_zh_min_sina(symbol=code, period="60"))
            except Exception:
                pass
            if h is None or len(h) < 100:
                continue
            out[p["product"].lower()] = {"daily": d.tail(600).reset_index(drop=True), "h1": h.tail(6000).reset_index(drop=True)}
        except Exception as e:
            log(f"回测 AkShare {code} 失败: {e}", "WARN")
    if not out:
        raise RuntimeError("AkShare 回测数据为空")
    return out


def _norm_ak(df: pd.DataFrame) -> pd.DataFrame | None:
    if df is None or len(df) == 0:
        return None
    cols = {c.lower(): c for c in df.columns}
    def pick(*names):
        for n in names:
            if n in cols:
                return cols[n]
        return None
    dt_c = pick("datetime", "date", "日期")
    o, h, l, c = pick("open", "开盘"), pick("high", "最高"), pick("low", "最低"), pick("close", "收盘")
    v = pick("volume", "成交量")
    oi = pick("hold", "持仓量", "open_interest")
    if not all([dt_c, o, h, l, c]):
        return None
    out = pd.DataFrame({
        "ts": pd.to_datetime(df[dt_c]).dt.strftime("%Y-%m-%d %H:%M:%S"),
        "open": pd.to_numeric(df[o], errors="coerce"), "high": pd.to_numeric(df[h], errors="coerce"),
        "low": pd.to_numeric(df[l], errors="coerce"), "close": pd.to_numeric(df[c], errors="coerce"),
        "volume": pd.to_numeric(df[v], errors="coerce") if v else np.nan,
        "open_interest": pd.to_numeric(df[oi], errors="coerce") if oi else np.nan,
    }).dropna(subset=["ts", "open", "high", "low", "close"])
    return out.sort_values("ts").reset_index(drop=True)


def _demo_series(products: list[dict], years: int, settings: dict) -> dict[str, dict[str, pd.DataFrame]]:
    end_dt = now_cn().replace(tzinfo=None, second=0, microsecond=0)
    out: dict[str, dict[str, pd.DataFrame]] = {}
    n_days = int(years * 250 + 260)
    n_h1 = int(years * 250 * 8 + 400)
    for idx, p in enumerate(products):
        prod = p["product"].lower()
        rng = np.random.RandomState(int(hashlib.md5(f"bt-{prod}".encode()).hexdigest()[:8], 16))
        base = 3000.0 + (idx % 7) * 800.0
        regime = np.array([1, -1, 1, 1, -1, 0.5, -0.7, 0.8, -1, 0.6][idx % 10] or 1)
        daily_rets = rng.normal(0.0012 * regime, 0.009, n_days)
        phase = np.sin(np.linspace(0, 8 * math.pi, n_days)) * 0.0015
        daily_rets = daily_rets + phase * regime
        d_close = base * np.exp(np.cumsum(daily_rets))
        d_open = np.r_[d_close[0] * (1 - daily_rets[0] * 0.3), d_close[:-1]]
        dts = pd.date_range(end=end_dt, periods=n_days, freq="B")
        d_spread = np.abs(rng.normal(0, 0.008, n_days)) + 0.002
        daily = pd.DataFrame({
            "ts": dts.strftime("%Y-%m-%d %H:%M:%S"),
            "open": d_open, "high": np.maximum(d_open, d_close) * (1 + d_spread),
            "low": np.minimum(d_open, d_close) * (1 - d_spread), "close": d_close,
            "volume": rng.uniform(80000, 250000, n_days),
            "open_interest": np.full(n_days, 120000.0),
        })
        h1_rets = rng.normal(0.00015 * regime, 0.0028, n_h1) + rng.normal(0, 0.0015, n_h1)
        h1_close = d_close[0] * np.exp(np.cumsum(np.cumsum(h1_rets) * 0.002 + h1_rets * 0.5))
        h1_close = np.maximum(h1_close, base * 0.2)
        h1_open = np.r_[h1_close[0], h1_close[:-1]]
        hts = pd.date_range(end=end_dt, periods=n_h1, freq="h")
        h_spread = np.abs(rng.normal(0, 0.0025, n_h1)) + 0.0008
        h1 = pd.DataFrame({
            "ts": hts.strftime("%Y-%m-%d %H:%M:%S"),
            "open": h1_open, "high": np.maximum(h1_open, h1_close) * (1 + h_spread),
            "low": np.minimum(h1_open, h1_close) * (1 - h_spread), "close": h1_close,
            "volume": rng.uniform(5000, 30000, n_h1),
            "open_interest": np.full(n_h1, 120000.0),
        })
        out[prod] = {"daily": daily, "h1": h1}
    return out


def backtest_product(product: str, name: str, daily: pd.DataFrame, h1: pd.DataFrame, p: dict, settings: dict,
                     equity0: float) -> dict:
    st = settings["strategy"]
    bt = settings["backtest"]
    tick = float(p.get("tick") or 1)
    mult = float(p.get("multiplier") or 1)
    slip = tick * float(bt.get("slippage_ticks", 1))
    fee_rate = float(bt.get("fee_rate", 0.0001))
    risk_pct = float(bt.get("risk_per_trade_pct", 1.5))

    d = daily.copy()
    d["date"] = d["ts"].str[:10]
    d_close = d["close"].astype(float)
    d["ema_f"] = ema(d_close, int(st["direction"]["ema_fast"]))
    d["ema_s"] = ema(d_close, int(st["direction"]["ema_slow"]))
    d["adx"] = adx(d, int(st["direction"]["adx_period"]))["adx"]
    d["atr"] = atr(d, int(st["stop_atr_period"]))
    long_d = (d["ema_f"] > d["ema_s"]) & (d_close > d["ema_f"]) & (d["adx"] > float(st["direction"]["adx_min"]))
    short_d = (d["ema_f"] < d["ema_s"]) & (d_close < d["ema_f"]) & (d["adx"] > float(st["direction"]["adx_min"]))
    d["dir"] = np.where(long_d, 1, np.where(short_d, -1, 0))
    d["prev_dir"] = d["dir"].shift(1)
    d["prev_atr"] = d["atr"].shift(1)
    d["date"] = d["date"]

    x = h1.copy()
    x["date"] = x["ts"].str[:10]
    x = x.merge(d[["date", "prev_dir", "prev_atr"]], on="date", how="left")
    x["prev_dir"] = x["prev_dir"].fillna(0)
    x["prev_atr"] = x["prev_atr"].ffill()
    c = x["close"].astype(float)
    x["ema_f"] = ema(c, int(st["entry"]["ema_fast"]))
    x["ema_s"] = ema(c, int(st["entry"]["ema_slow"]))
    mc = macd(c, int(st["entry"]["macd_fast"]), int(st["entry"]["macd_slow"]), int(st["entry"]["macd_signal"]))
    x["hist"] = mc["hist"]
    x["vol_ma"] = x["volume"].astype(float).rolling(int(st["entry"]["volume_ma"]), min_periods=1).mean()
    x = x.reset_index(drop=True)

    equity = equity0
    peak = equity0
    max_dd_amt = 0.0
    max_dd_pct = 0.0
    trades = []
    pos = None
    for i in range(1, len(x) - 1):
        row = x.iloc[i]
        if pos is not None:
            high, low = float(row["high"]), float(row["low"])
            entry = pos["entry"]
            stop, target = pos["stop"], pos["target"]
            exit_price = None
            if pos["dir"] == 1:
                if pos["reached_1r"]:
                    stop = max(stop, entry)
                if low <= stop:
                    exit_price = stop - slip
                elif high >= target:
                    exit_price = target - slip
                elif high >= entry + pos["stop_dist"]:
                    pos["reached_1r"] = True
            else:
                if pos["reached_1r"]:
                    stop = min(stop, entry)
                if high >= stop:
                    exit_price = stop + slip
                elif low <= target:
                    exit_price = target + slip
                elif low <= entry - pos["stop_dist"]:
                    pos["reached_1r"] = True
            if exit_price is not None:
                sign = pos["dir"]
                gross = (exit_price - entry) * mult * pos["lots"] * sign
                fee = (entry + exit_price) * mult * pos["lots"] * fee_rate
                pnl = gross - fee
                equity += pnl
                peak = max(peak, equity)
                dd = peak - equity
                max_dd_amt = max(max_dd_amt, dd)
                max_dd_pct = max(max_dd_pct, dd / peak * 100 if peak else 0)
                trades.append({
                    "entry_ts": pos["entry_ts"], "exit_ts": str(row["ts"]),
                    "direction": "long" if sign == 1 else "short", "entry": round(entry, 3),
                    "exit": round(exit_price, 3), "lots": pos["lots"], "pnl": round(pnl, 2),
                })
                pos = None

        if pos is None:
            d_dir = int(row["prev_dir"]) if pd.notna(row["prev_dir"]) else 0
            if d_dir == 0 or pd.isna(row["prev_atr"]) or float(row["prev_atr"]) <= 0:
                continue
            ema_ok = (row["ema_f"] > row["ema_s"]) if d_dir == 1 else (row["ema_f"] < row["ema_s"])
            macd_ok = (row["hist"] > 0) if d_dir == 1 else (row["hist"] < 0)
            vol_ok = float(row["volume"]) >= float(row["vol_ma"]) * float(st["entry"]["volume_mult"])
            if not ((ema_ok and macd_ok) or (vol_ok and (ema_ok or macd_ok))):
                continue
            nxt = x.iloc[i + 1]
            entry = float(nxt["open"]) + slip * (1 if d_dir == 1 else -1)
            stop_dist = float(st["stop_atr_mult"]) * float(row["prev_atr"])
            if stop_dist <= 0:
                continue
            risk_budget = equity * risk_pct / 100.0
            risk_per_lot = stop_dist * mult
            lots = int(math.floor(risk_budget / risk_per_lot)) if risk_per_lot > 0 else 0
            margin_ratio = float(st.get("default_margin_ratio", 0.12))
            lots_margin = int(math.floor(equity * 0.40 / (entry * mult * margin_ratio))) if entry > 0 else 0
            lots = min(lots, lots_margin)
            if lots < 1:
                continue
            stop = entry - stop_dist if d_dir == 1 else entry + stop_dist
            target = entry + float(st["take_profit_r"]) * stop_dist if d_dir == 1 else entry - float(st["take_profit_r"]) * stop_dist
            pos = {
                "dir": d_dir, "entry": entry, "stop": stop, "target": target, "lots": lots,
                "stop_dist": stop_dist, "entry_ts": str(row["ts"]), "reached_1r": False,
            }

    wins = [t["pnl"] for t in trades if t["pnl"] > 0]
    losses = [t["pnl"] for t in trades if t["pnl"] <= 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    pf = (gross_profit / gross_loss) if gross_loss > 0 else (None if not wins else float("inf"))
    return {
        "product": product, "name": name, "trades": len(trades),
        "win_rate_pct": round(len(wins) / len(trades) * 100, 2) if trades else None,
        "profit_factor": round(pf, 3) if pf not in (None, float("inf")) else pf,
        "avg_win": round(sum(wins) / len(wins), 2) if wins else 0.0,
        "avg_loss": round(sum(losses) / len(losses), 2) if losses else 0.0,
        "total_pnl": round(equity - equity0, 2),
        "final_equity": round(equity, 2),
        "return_pct": round((equity / equity0 - 1) * 100, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "max_drawdown_amount": round(max_dd_amt, 2),
        "trade_list": trades,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="auto", choices=["auto", "tqsdk", "akshare", "demo"])
    ap.add_argument("--products", default="", help="逗号分隔品种；all=全部；默认使用 settings.backtest.products")
    ap.add_argument("--years", type=int, default=0)
    args = ap.parse_args()

    settings = load_settings()
    universe = load_universe()
    years = args.years or int(settings["backtest"].get("years", 2))
    if args.products:
        if args.products.lower() == "all":
            products = universe["products"]
        else:
            wanted = {x.strip().lower() for x in args.products.split(",")}
            products = [p for p in universe["products"] if p["product"].lower() in wanted]
    else:
        default_list = settings["backtest"].get("products") or ["rb", "i", "cu", "au", "ag", "sc", "m", "y", "p", "TA", "MA", "lc"]
        wanted = {x.lower() for x in default_list}
        products = [p for p in universe["products"] if p["product"].lower() in wanted]
    if not products:
        print("[ERROR] 回测品种为空", file=sys.stderr)
        return 1

    candidates = [args.source] if args.source != "auto" else list(settings["data"]["source_priority"])
    series = None
    used_source = None
    for src in candidates:
        try:
            if src == "tqsdk":
                series = _tq_series(products, years)
            elif src == "akshare":
                series = _ak_series(products, years)
            else:
                series = _demo_series(products, years, settings)
            if series:
                used_source = src
                break
        except Exception as e:
            log(f"回测数据源 {src} 失败: {e}", "WARN")
            if args.source != "auto":
                print(f"[ERROR] {e}", file=sys.stderr)
                return 2
    if not series:
        print("[ERROR] 无可用回测数据", file=sys.stderr)
        return 1

    equity0 = float(settings["backtest"].get("initial_equity", 100000))
    results = []
    for p in products:
        prod = p["product"].lower()
        if prod not in series:
            continue
        kls = series[prod]
        res = backtest_product(prod, p["name"], kls["daily"], kls["h1"], p, settings, equity0)
        results.append(res)

    total_trades = sum(r["trades"] for r in results)
    total_wins = sum(1 for r in results for t in r["trade_list"] if t["pnl"] > 0)
    total_pnl = sum(r["total_pnl"] for r in results)
    gross_profit = sum(t["pnl"] for r in results for t in r["trade_list"] if t["pnl"] > 0)
    gross_loss = abs(sum(t["pnl"] for r in results for t in r["trade_list"] if t["pnl"] <= 0))
    agg = {
        "products": len(results), "trades": total_trades,
        "win_rate_pct": round(total_wins / total_trades * 100, 2) if total_trades else None,
        "profit_factor": round(gross_profit / gross_loss, 3) if gross_loss > 0 else None,
        "total_pnl_per_product_sum": round(total_pnl, 2),
        "avg_return_pct": round(sum(r["return_pct"] for r in results) / len(results), 2) if results else 0,
        "worst_max_drawdown_pct": max((r["max_drawdown_pct"] for r in results), default=0),
        "avg_max_drawdown_pct": round(sum(r["max_drawdown_pct"] for r in results) / len(results), 2) if results else 0,
    }
    out = {
        "ts": now_cn().strftime("%Y-%m-%d %H:%M:%S"),
        "source": used_source, "is_demo": used_source == "demo", "years": years,
        "methodology": "各品种独立回测(初始权益相同)，按风险预算定手数；组合级回撤未建模；1跳滑点+费率双边估算",
        "aggregate": agg, "results": results,
    }
    path = write_snapshot("backtest", out)
    log(f"回测完成 source={used_source} 品种={len(results)} 交易={total_trades}")
    print(f"回测完成 source={used_source} years={years} 品种={len(results)} 总交易={total_trades}")
    print(f"汇总: 胜率={agg['win_rate_pct']}% 盈亏比(PF)={agg['profit_factor']} "
          f"平均收益={agg['avg_return_pct']}% 平均最大回撤={agg['avg_max_drawdown_pct']}% "
          f"最差单品种回撤={agg['worst_max_drawdown_pct']}%")
    print(f"{'品种':<8}{'交易':>6}{'胜率%':>8}{'盈亏比':>8}{'收益%':>8}{'最大回撤%':>10}")
    for r in results:
        print(f"{r['product']:<8}{r['trades']:>6}{str(r['win_rate_pct']):>8}{str(r['profit_factor']):>8}"
              f"{r['return_pct']:>8}{r['max_drawdown_pct']:>10}")
    if used_source == "demo":
        print("[WARN] 当前为 DEMO 合成数据回测，仅用于流程验证，不代表真实策略表现。")
    print(f"snapshot={path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
