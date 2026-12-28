#!/usr/bin/env python3
"""全市场行情采集：TqSdk 优先 -> AkShare 兜底 -> DEMO 合成（仅 dry-run 测试用）。

输出：
  - data/trading.db: market_snapshot / kline_cache
  - data/snapshots/latest_market.json (及当日带 slot/session 快照)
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

import numpy as np
import pandas as pd

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))

from common import (  # noqa: E402
    get_conn,
    load_env,
    load_settings,
    load_universe,
    log,
    now_cn,
    parse_symbol,
    session_by_time,
    write_snapshot,
)

TIMEFRAMES = {"daily": 86400, "h1": 3600, "m15": 900, "m5": 300}


def _norm_kline(df: pd.DataFrame, tf: str) -> pd.DataFrame | None:
    if df is None or len(df) == 0:
        return None
    cols = {c.lower(): c for c in df.columns}
    def pick(*names):
        for n in names:
            if n in cols:
                return cols[n]
        return None
    dt_c = pick("datetime", "date", "日期", "时间", "trade_date")
    o, h, l, c = pick("open", "开盘"), pick("high", "最高"), pick("low", "最低"), pick("close", "收盘")
    v = pick("volume", "成交量", "vol")
    oi = pick("close_oi", "hold", "持仓量", "open_interest", "position")
    if not all([dt_c, o, h, l, c]):
        return None
    out = pd.DataFrame({
        "ts": pd.to_datetime(df[dt_c]).dt.strftime("%Y-%m-%d %H:%M:%S"),
        "open": pd.to_numeric(df[o], errors="coerce"),
        "high": pd.to_numeric(df[h], errors="coerce"),
        "low": pd.to_numeric(df[l], errors="coerce"),
        "close": pd.to_numeric(df[c], errors="coerce"),
        "volume": pd.to_numeric(df[v], errors="coerce") if v else np.nan,
        "open_interest": pd.to_numeric(df[oi], errors="coerce") if oi else np.nan,
    })
    if out["open_interest"].isna().all() and "open_oi" in cols:
        out["open_interest"] = pd.to_numeric(df[cols["open_oi"]], errors="coerce")
    out = out.dropna(subset=["ts", "open", "high", "low", "close"]).drop_duplicates("ts", keep="last")
    return out.sort_values("ts").reset_index(drop=True)


def _tq_symbols(ex: str, prod: str) -> str:
    code = prod if ex == "CZCE" else prod.lower()
    return f"KQ.m@{ex}.{code}"


def _q(quote, attr: str, default=None):
    try:
        v = getattr(quote, attr, default)
        if v is None:
            return default
        fv = float(v)
        if math.isnan(fv):
            return default
        return fv
    except Exception:
        return default


def fetch_tqsdk(products: list[dict], settings: dict) -> tuple[list[dict], dict]:
    env = load_env()
    user, pwd = env.get("TQ_USER", "").strip(), env.get("TQ_PASS", "").strip()
    if not user or not pwd:
        raise RuntimeError("缺少 TQ_USER / TQ_PASS（请写入本地 .env）")
    with redirect_stdout(io.StringIO()):
        from tqsdk import TqApi, TqAuth
    bars_cfg = settings["data"]["kline_bars"]
    margin_default = float(settings["strategy"].get("default_margin_ratio", 0.12))
    batch_size = int(settings["data"].get("tqsdk_batch_size", 10))
    ts = now_cn().strftime("%Y-%m-%d %H:%M:%S")
    session = session_by_time()

    def _timeout_handler(signum, frame):
        raise TimeoutError("TqSdk 请求超时")

    old_handler = signal.signal(signal.SIGALRM, _timeout_handler)
    actual_map: dict[str, str] | None = None
    out: list[dict] = []
    klines_out: dict = {}
    batches = [products[i:i + batch_size] for i in range(0, len(products), batch_size)]
    try:
        for bi, batch in enumerate(batches, 1):
            t_batch = time.time()
            api = None
            selected: list[tuple[dict, str]] = []
            try:
                signal.alarm(90)
                with redirect_stdout(io.StringIO()):
                    api = TqApi(auth=TqAuth(user, pwd))
                    if actual_map is None:
                        cont_symbols = list(api.query_cont_quotes() or [])
                if actual_map is None:
                    actual_map = {}
                    for s in cont_symbols:
                        parts = str(s).split(".")
                        if len(parts) == 2:
                            prod = "".join(ch for ch in parts[1] if ch.isalpha()).lower()
                            actual_map[prod] = str(s)
                for p in batch:
                    actual = actual_map.get(p["product"].lower())
                    if actual and actual.upper().startswith(p["exchange"].upper() + "."):
                        selected.append((p, actual))
                if not selected:
                    continue
                quotes = {}
                series = []
                with redirect_stdout(io.StringIO()):
                    for p, actual in selected:
                        quotes[p["product"].lower()] = api.get_quote(actual)
                    for p, actual in selected:
                        ex_part, code_part = actual.split(".", 1)
                        prod_code = "".join(ch for ch in code_part if ch.isalpha())
                        main_sym = f"KQ.m@{ex_part}.{prod_code}"
                        for tf, dur in TIMEFRAMES.items():
                            df = api.get_kline_serial(main_sym, dur, data_length=int(bars_cfg.get(tf, 300)))
                            series.append((p, main_sym, tf, df))
                deadline = time.time() + 35
                while time.time() < deadline:
                    with redirect_stdout(io.StringIO()):
                        api.wait_update()
                    ready = True
                    for _p, _sym, _tf, df in series:
                        try:
                            v = float(df["close"].iloc[-1])
                            if not np.isfinite(v):
                                ready = False
                                break
                        except Exception:
                            ready = False
                            break
                    if ready:
                        break
                    time.sleep(0.1)
                per_prod: dict[str, dict[str, pd.DataFrame]] = {}
                for p, _sym, tf, df in series:
                    norm = _norm_kline(df, tf)
                    if norm is not None and len(norm) > 0:
                        per_prod.setdefault(p["product"].lower(), {})[tf] = norm
                for p, actual in selected:
                    prod = p["product"].lower()
                    kls = per_prod.get(prod, {})
                    if not kls:
                        continue
                    klines_out[prod] = kls
                    q = quotes.get(prod)
                    last = _q(q, "last_price")
                    price_source = "last_price"
                    if last is None and "daily" in kls:
                        last = float(kls["daily"]["close"].iloc[-1])
                        price_source = "daily_close"
                    if last is None:
                        continue
                    pre_close = _q(q, "pre_close") or _q(q, "settlement")
                    if pre_close is None and "daily" in kls and len(kls["daily"]) > 1:
                        pre_close = float(kls["daily"]["close"].iloc[-2])
                    multiplier = _q(q, "volume_multiple") or float(p.get("multiplier") or 1)
                    tick = _q(q, "price_tick") or float(p.get("tick") or 1)
                    bid = _q(q, "bid_price1") or last
                    ask = _q(q, "ask_price1") or last
                    daily_last = kls.get("daily")
                    volume = _q(q, "volume")
                    oi = _q(q, "open_interest")
                    if daily_last is not None and len(daily_last) > 0:
                        volume = volume if volume is not None else float(daily_last["volume"].iloc[-1])
                        oi = oi if oi is not None else float(daily_last["open_interest"].iloc[-1])
                    out.append({
                        "ts": ts, "trade_date": ts[:10], "session": session, "source": "tqsdk",
                        "product": prod, "exchange": p["exchange"],
                        "symbol": actual.split(".")[-1], "name": p["name"], "sector": p["sector"],
                        "last_price": float(last), "pre_close": float(pre_close) if pre_close is not None else None,
                        "change_pct": ((float(last) / float(pre_close) - 1) * 100) if pre_close else None,
                        "volume": volume, "open_interest": oi,
                        "bid_price": bid, "ask_price": ask,
                        "open": _q(q, "open"), "high": _q(q, "high"), "low": _q(q, "low"),
                        "settlement": _q(q, "settlement"),
                        "multiplier": multiplier, "tick_size": tick, "margin_ratio": margin_default,
                        "night": bool(p.get("night", True)), "price_source": price_source,
                    })
                log(f"TqSdk 批次 {bi}/{len(batches)} 品种={len(selected)} 用时={time.time() - t_batch:.1f}s")
            finally:
                signal.alarm(0)
                if api is not None:
                    try:
                        with redirect_stdout(io.StringIO()):
                            api.close()
                    except Exception:
                        pass
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_handler)
    if not out:
        raise RuntimeError("TqSdk 未返回任何行情")
    return out, klines_out


def fetch_akshare(products: list[dict], settings: dict) -> tuple[list[dict], dict]:
    import akshare as ak
    bars_cfg = settings["data"]["kline_bars"]
    margin_default = float(settings["strategy"].get("default_margin_ratio", 0.12))
    ts = now_cn().strftime("%Y-%m-%d %H:%M:%S")
    session = session_by_time()
    out: list[dict] = []
    klines_out: dict[str, dict[str, pd.DataFrame]] = {}
    failures = 0
    for p in products:
        code = p["product"].upper() + "0"
        try:
            daily_df = _norm_kline(ak.futures_zh_daily_sina(symbol=code), "daily")
            if daily_df is None or len(daily_df) < 70:
                raise RuntimeError("日线数据不足")
            kls = {"daily": daily_df.tail(int(bars_cfg.get("daily", 180))).reset_index(drop=True)}
            for tf, period, key in (("h1", "60", "h1"), ("m15", "15", "m15"), ("m5", "5", "m5")):
                try:
                    mdf = _norm_kline(ak.futures_zh_min_sina(symbol=code, period=period), key)
                    if mdf is not None and len(mdf) > 0:
                        kls[tf] = mdf.tail(int(bars_cfg.get(tf, 300))).reset_index(drop=True)
                except Exception:
                    pass
            klines_out[p["product"].lower()] = kls
            last_bar = daily_df.iloc[-1]
            prev = daily_df.iloc[-2] if len(daily_df) > 1 else last_bar
            last = float(last_bar["close"])
            pre_close = float(prev["close"])
            tick = float(p.get("tick") or 1)
            out.append({
                "ts": ts, "trade_date": ts[:10], "session": session, "source": "akshare",
                "product": p["product"].lower(), "exchange": p["exchange"],
                "symbol": code, "name": p["name"], "sector": p["sector"],
                "last_price": last, "pre_close": pre_close,
                "change_pct": (last / pre_close - 1) * 100 if pre_close else None,
                "volume": float(last_bar["volume"]) if pd.notna(last_bar["volume"]) else None,
                "open_interest": float(last_bar["open_interest"]) if pd.notna(last_bar["open_interest"]) else None,
                "bid_price": last - tick, "ask_price": last + tick,
                "open": float(last_bar["open"]), "high": float(last_bar["high"]), "low": float(last_bar["low"]),
                "settlement": pre_close,
                "multiplier": float(p.get("multiplier") or 1),
                "tick_size": tick, "margin_ratio": margin_default,
                "night": bool(p.get("night", True)),
            })
            failures = 0
        except Exception as e:
            failures += 1
            log(f"AkShare 获取 {p['product']} 失败: {e}", "WARN")
            if failures >= 3 and not out:
                raise RuntimeError(f"AkShare 连续失败，网络可能不可用: {e}")
    if not out:
        raise RuntimeError("AkShare 未返回任何行情")
    return out, klines_out


def _demo_klines(prod: str, exchange: str, base_price: float, direction: int, settings: dict, end_dt: datetime) -> dict[str, pd.DataFrame]:
    rng = np.random.RandomState(int(hashlib.md5(f"{prod}-{end_dt:%Y%m%d}".encode()).hexdigest()[:8], 16))
    kls: dict[str, pd.DataFrame] = {}

    def walk(n: int, start: float, drift: float, vol: float, freq: str, trending_tail: int = 0) -> pd.DataFrame:
        ts = pd.date_range(end=end_dt, periods=n, freq=freq)
        rets = rng.normal(drift, vol, n)
        if trending_tail:
            rets[-trending_tail:] = rng.normal(drift * 2.2, vol * 0.55, trending_tail)
        closes = start * np.exp(np.cumsum(rets))
        opens = np.r_[closes[0] * (1 - rets[0] * 0.3), closes[:-1]]
        spread = np.abs(rng.normal(0, vol * 0.6, n)) + 0.0005
        highs = np.maximum(opens, closes) * (1 + spread)
        lows = np.minimum(opens, closes) * (1 - spread)
        volumes = rng.uniform(80000, 220000, n)
        volumes[-trending_tail:] *= rng.uniform(1.4, 2.1, trending_tail)
        oi = rng.uniform(80000, 300000)
        df = pd.DataFrame({
            "ts": ts.strftime("%Y-%m-%d %H:%M:%S"),
            "open": opens, "high": highs, "low": lows, "close": closes,
            "volume": volumes, "open_interest": np.full(n, oi),
        })
        return df

    daily = walk(220, base_price, 0.0018 * direction, 0.008, "B", trending_tail=45)
    last_close = float(daily["close"].iloc[-1])
    h1 = walk(int(settings["data"]["kline_bars"].get("h1", 260)), last_close * 0.94, 0.0012 * direction, 0.0025, "h", trending_tail=30)
    last_h1 = float(h1["close"].iloc[-1])
    m15 = walk(int(settings["data"]["kline_bars"].get("m15", 300)), last_h1 * 0.985, 0.0005 * direction, 0.0012, "15min", trending_tail=24)
    last_m15 = float(m15["close"].iloc[-1])
    m5 = walk(int(settings["data"]["kline_bars"].get("m5", 300)), last_m15 * 0.996, 0.00018 * direction, 0.0006, "5min", trending_tail=18)
    # 让最新价统一：将各周期最后收盘缩放一致不现实，直接以 m5 最后价作为现值
    kls["daily"], kls["h1"], kls["m15"], kls["m5"] = daily, h1, m15, m5
    return kls


def fetch_demo(products: list[dict], settings: dict) -> tuple[list[dict], dict]:
    ts = now_cn().strftime("%Y-%m-%d %H:%M:%S")
    session = session_by_time()
    end_dt = now_cn().replace(tzinfo=None, second=0, microsecond=0)
    margin_default = float(settings["strategy"].get("default_margin_ratio", 0.12))
    up_products = {"rb", "au", "m", "i", "lc", "CF", "cu", "TA", "sa", "si"}
    down_products = {"sc", "j", "jm", "p", "y", "ag", "eg", "UR", "ec", "PS"}
    demo_prices = {
        "au": 580, "ag": 7800, "sc": 550, "rb": 3400, "i": 780, "cu": 78000,
        "al": 20500, "zn": 25000, "ni": 125000, "sn": 240000, "m": 3100, "y": 8200,
        "p": 9000, "c": 2400, "CF": 14500, "TA": 5000, "lc": 75000,
    }
    out: list[dict] = []
    klines_out: dict[str, dict[str, pd.DataFrame]] = {}
    for idx, p in enumerate(products):
        prod_raw = p["product"]
        prod = prod_raw.lower()
        seed = int(hashlib.md5(prod.encode()).hexdigest()[:8], 16)
        base = float(demo_prices.get(prod_raw, demo_prices.get(prod, 3000 + (seed % 8000))))
        direction = 1 if prod_raw in up_products or prod in up_products else (-1 if prod_raw in down_products or prod in down_products else (1 if idx % 2 == 0 else -1))
        kls = _demo_klines(prod, p["exchange"], base, direction, settings, end_dt)
        # 少量品种模拟弱信号/不合格，避免全部入选
        klines_out[prod] = kls
        daily = kls["daily"]
        last_bar, prev_bar = daily.iloc[-1], daily.iloc[-2]
        last = float(last_bar["close"])
        tick = float(p.get("tick") or 1)
        out.append({
            "ts": ts, "trade_date": ts[:10], "session": session, "source": "demo",
            "product": prod, "exchange": p["exchange"],
            "symbol": f"{prod_raw}2705" if p["exchange"] == "CZCE" else f"{prod_raw.lower()}2705",
            "name": p["name"], "sector": p["sector"],
            "last_price": last, "pre_close": float(prev_bar["close"]),
            "change_pct": (last / float(prev_bar["close"]) - 1) * 100,
            "volume": float(last_bar["volume"]), "open_interest": float(last_bar["open_interest"]),
            "bid_price": last - tick, "ask_price": last + tick,
            "open": float(last_bar["open"]), "high": float(last_bar["high"]), "low": float(last_bar["low"]),
            "settlement": float(prev_bar["close"]),
            "multiplier": float(p.get("multiplier") or 1), "tick_size": tick,
            "margin_ratio": margin_default, "night": bool(p.get("night", True)),
        })
    return out, klines_out


def save_klines(conn, klines_out: dict[str, dict[str, pd.DataFrame]]) -> None:
    for prod, tf_map in klines_out.items():
        for tf, df in tf_map.items():
            conn.execute("DELETE FROM kline_cache WHERE product=? AND timeframe=?", (prod, tf))
            rows = [
                (prod, tf, str(r.ts), float(r.open), float(r.high), float(r.low), float(r.close),
                 float(r.volume) if pd.notna(r.volume) else None,
                 float(r.open_interest) if pd.notna(r.open_interest) else None)
                for r in df.itertuples(index=False)
                if pd.notna(r.open) and pd.notna(r.close)
            ]
            conn.executemany(
                "INSERT OR REPLACE INTO kline_cache(product, timeframe, ts, open, high, low, close, volume, open_interest) "
                "VALUES (?,?,?,?,?,?,?,?,?)", rows,
            )
    conn.commit()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="auto", choices=["auto", "tqsdk", "akshare", "demo"])
    ap.add_argument("--products", default="", help="逗号分隔品种，默认全市场")
    ap.add_argument("--slot", default="", help="快照前缀，如 morning/night")
    args = ap.parse_args()

    settings = load_settings()
    universe = load_universe()
    products = universe["products"]
    if args.products:
        wanted = {x.strip().lower() for x in args.products.split(",") if x.strip()}
        products = [p for p in products if p["product"].lower() in wanted]

    candidates = [args.source] if args.source != "auto" else list(settings["data"]["source_priority"])
    quotes: list[dict] = []
    klines_out: dict = {}
    last_err = None
    for src in candidates:
        try:
            if src == "tqsdk":
                quotes, klines_out = fetch_tqsdk(products, settings)
            elif src == "akshare":
                quotes, klines_out = fetch_akshare(products, settings)
            else:
                quotes, klines_out = fetch_demo(products, settings)
            if quotes:
                log(f"行情源={src} 品种数={len(quotes)} K线品种数={len(klines_out)}")
                break
        except Exception as e:
            last_err = e
            log(f"行情源 {src} 失败: {e}", "WARN")
            if args.source != "auto":
                print(f"[ERROR] 行情源 {src} 失败: {e}", file=sys.stderr)
                return 2
    if not quotes:
        print(f"[ERROR] 所有行情源失败: {last_err}", file=sys.stderr)
        return 1

    conn = get_conn()
    ts = quotes[0]["ts"]
    session = quotes[0]["session"]
    cols = ["ts", "trade_date", "session", "source", "product", "exchange", "symbol", "name", "sector",
            "last_price", "pre_close", "change_pct", "volume", "open_interest", "bid_price", "ask_price",
            "open", "high", "low", "settlement", "multiplier", "tick_size", "margin_ratio"]
    for q in quotes:
        conn.execute(
            f"INSERT OR REPLACE INTO market_snapshot({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            [q.get(c) for c in cols],
        )
    save_klines(conn, klines_out)
    conn.commit()

    snapshot = {
        "ts": ts, "trade_date": ts[:10], "session": session,
        "source": quotes[0]["source"], "is_demo": quotes[0]["source"] == "demo",
        "count": len(quotes), "quotes": quotes,
    }
    path = write_snapshot("market", snapshot, slot=args.slot or None, session=session)
    top_up = sorted([q for q in quotes if q.get("change_pct") is not None], key=lambda x: x["change_pct"], reverse=True)[:5]
    top_dn = sorted([q for q in quotes if q.get("change_pct") is not None], key=lambda x: x["change_pct"])[:5]
    print(f"行情采集完成 source={quotes[0]['source']} count={len(quotes)} snapshot={path}")
    print("涨幅前5: " + ", ".join(f"{q['name']}({q['product']}) {q['change_pct']:+.2f}%" for q in top_up))
    print("跌幅前5: " + ", ".join(f"{q['name']}({q['product']}) {q['change_pct']:+.2f}%" for q in top_dn))
    if quotes[0]["source"] == "demo":
        print("[WARN] 当前使用 DEMO 合成行情，仅用于流程测试，禁止据此实盘下单！")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
