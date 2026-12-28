#!/usr/bin/env python3
"""全市场初筛漏斗：读取本地 K 线缓存，输出 Top N 高信号品种（确定性计算，AI 不得改公式）。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    get_conn,
    is_near_delivery,
    load_risk_rules,
    load_settings,
    log,
    now_cn,
    read_snapshot,
    today_cn,
    write_snapshot,
)
from indicators import adx, atr, ema, macd  # noqa: E402


def load_kline(conn, product: str, tf: str) -> pd.DataFrame:
    rows = conn.execute(
        "SELECT ts, open, high, low, close, volume, open_interest FROM kline_cache "
        "WHERE product=? AND timeframe=? ORDER BY ts", (product, tf),
    ).fetchall()
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame([dict(r) for r in rows])


def _f(v, nd=2) -> str:
    try:
        return f"{float(v):.{nd}f}"
    except Exception:
        return "N/A"


def evaluate(quote: dict, kls: dict[str, pd.DataFrame], settings: dict) -> dict | None:
    st = settings["strategy"]
    d = kls.get("daily")
    h1 = kls.get("h1")
    m15 = kls.get("m15")
    m5 = kls.get("m5")
    if any(df is None or len(df) < 30 for df in (d, h1, m15, m5)):
        return None
    if len(d) < max(st["direction"]["ema_slow"] + 5, st["direction"]["adx_period"] + 5):
        return None

    close_d = d["close"].astype(float)
    ef = ema(close_d, int(st["direction"]["ema_fast"]))
    es = ema(close_d, int(st["direction"]["ema_slow"]))
    adx_df = adx(d, int(st["direction"]["adx_period"]))
    atr_s = atr(d, int(st["stop_atr_period"]))
    last = float(quote["last_price"])
    atr_v = float(atr_s.iloc[-1])
    if not np.isfinite(atr_v) or atr_v <= 0:
        return None
    adx_v = float(adx_df["adx"].iloc[-1])
    if not np.isfinite(adx_v) or adx_v < float(st["direction"]["adx_min"]):
        return None

    ef_v, es_v = float(ef.iloc[-1]), float(es.iloc[-1])
    daily_long = ef_v > es_v and last > ef_v
    daily_short = ef_v < es_v and last < ef_v
    if daily_long and not daily_short:
        direction = "long"
    elif daily_short and not daily_long:
        direction = "short"
    else:
        return None

    score = 35.0  # 日线方向(25) + ADX 达标(10)
    reason_parts = [
        f"日线EMA{st['direction']['ema_fast']}={_f(ef_v)} {'>' if direction == 'long' else '<'} "
        f"EMA{st['direction']['ema_slow']}={_f(es_v)}, ADX={_f(adx_v, 1)}"
    ]

    def tf_confirm(df: pd.DataFrame, label: str, weight: float, vol_weight: float) -> bool:
        nonlocal score
        c = df["close"].astype(float)
        f = ema(c, int(st["entry"]["ema_fast"])).iloc[-1]
        s = ema(c, int(st["entry"]["ema_slow"])).iloc[-1]
        mc = macd(c, int(st["entry"]["macd_fast"]), int(st["entry"]["macd_slow"]), int(st["entry"]["macd_signal"]))
        hist = mc["hist"]
        hist_now, hist_prev = float(hist.iloc[-1]), float(hist.iloc[-2])
        ema_ok = (f > s) if direction == "long" else (f < s)
        macd_ok = (hist_now > 0) if direction == "long" else (hist_now < 0)
        macd_rising = (hist_now > hist_prev) if direction == "long" else (hist_now < hist_prev)
        vol = df["volume"].astype(float)
        vol_ma = float(vol.tail(int(st["entry"]["volume_ma"])).mean())
        vol_ratio = float(vol.iloc[-1]) / vol_ma if vol_ma > 0 else 0.0
        vol_ok = vol_ratio >= float(st["entry"]["volume_mult"])
        if ema_ok:
            score += weight * 0.5
        if macd_ok:
            score += weight * 0.35
        if macd_ok and macd_rising:
            score += weight * 0.15
        if vol_ok:
            score += vol_weight
        bits = []
        if ema_ok:
            bits.append(f"EMA{st['entry']['ema_fast']}{'>' if direction == 'long' else '<'}EMA{st['entry']['ema_slow']}")
        if macd_ok:
            bits.append(f"MACD柱{'转正' if direction == 'long' else '转负'}")
        if vol_ok:
            bits.append(f"量比{vol_ratio:.2f}")
        reason_parts.append(f"{label}: " + (", ".join(bits) if bits else "未共振"))
        return (ema_ok and macd_ok) or (vol_ok and (ema_ok or macd_ok))

    trig_h1 = tf_confirm(h1, "60m", 20.0, 5.0)
    trig_m15 = tf_confirm(m15, "15m", 20.0, 5.0)
    if not (trig_h1 or trig_m15):
        return None
    if trig_h1 and trig_m15:
        score += 5.0

    # 5m 择时
    c5 = m5["close"].astype(float)
    f5 = float(ema(c5, int(st["timing"]["ema_fast"])).iloc[-1])
    s5 = float(ema(c5, int(st["timing"]["ema_slow"])).iloc[-1])
    timing_ok = (f5 > s5) if direction == "long" else (f5 < s5)
    if timing_ok:
        score += 10.0
    reason_parts.append(
        f"5m EMA{st['timing']['ema_fast']}{'>' if f5 > s5 else '<'}EMA{st['timing']['ema_slow']}"
        + ("(顺向)" if timing_ok else "(未共振)")
    )

    score = min(100.0, score)
    stop_dist = float(st["stop_atr_mult"]) * atr_v
    if direction == "long":
        stop_price = round(last - stop_dist, 3)
        target_price = round(last + float(st["take_profit_r"]) * stop_dist, 3)
        entry_low, entry_high = round(last - 0.3 * atr_v, 3), round(last + 0.3 * atr_v, 3)
    else:
        stop_price = round(last + stop_dist, 3)
        target_price = round(last - float(st["take_profit_r"]) * stop_dist, 3)
        entry_low, entry_high = round(last - 0.3 * atr_v, 3), round(last + 0.3 * atr_v, 3)

    atr_pct = atr_v / last * 100 if last else 0.0
    flags = []
    high_risk = {p.lower() for p in settings.get("high_risk_products", [])}
    if quote["product"].lower() in high_risk:
        flags.append("特殊高波动品种")
    if atr_pct >= 3.0:
        flags.append(f"ATR波动率{atr_pct:.2f}%偏高")
    if not quote.get("night", True):
        flags.append("无夜盘")
    if quote.get("price_source") == "daily_close":
        flags.append("盘前/非交易时点参考收盘价")
    if not timing_ok:
        flags.append("5m未共振")

    return {
        "ts": quote["ts"], "trade_date": quote["trade_date"], "session": quote["session"],
        "source": quote["source"], "symbol": quote["symbol"],
        "product": quote["product"], "exchange": quote["exchange"],
        "name": quote["name"], "sector": quote["sector"],
        "direction": direction, "score": round(score, 1),
        "last_price": last, "atr": round(atr_v, 4), "atr_pct": round(atr_pct, 3),
        "stop_price": stop_price, "target_price": target_price,
        "entry_low": entry_low, "entry_high": entry_high,
        "volume": quote.get("volume"), "open_interest": quote.get("open_interest"),
        "multiplier": quote.get("multiplier"), "tick_size": quote.get("tick_size"),
        "margin_ratio": quote.get("margin_ratio"),
        "reason": "; ".join(reason_parts),
        "flags": flags,
        "risk_status": "pending", "is_demo": quote["source"] == "demo",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", default="")
    ap.add_argument("--session", default="", choices=["", "day", "night"])
    ap.add_argument("--top-n", type=int, default=0)
    args = ap.parse_args()

    settings = load_settings()
    rules = load_risk_rules()
    market = read_snapshot("market")
    if not market:
        print("[ERROR] 未找到行情快照，请先运行 fetch_market.py", file=sys.stderr)
        return 1
    quotes = market.get("quotes", [])
    session = args.session or market.get("session") or "day"
    top_n = args.top_n or int(settings["screening"]["top_n"])
    min_score = float(settings["screening"]["min_score"])
    conn = get_conn()

    candidates: list[dict] = []
    skipped = {"夜盘过滤": 0, "流动性": 0, "临近交割": 0, "K线不足/无信号": 0}
    today = today_cn()
    for q in quotes:
        if session == "night" and not q.get("night", True):
            skipped["夜盘过滤"] += 1
            continue
        vol = q.get("volume") or 0
        oi = q.get("open_interest") or 0
        if float(vol) < float(rules["min_daily_volume"]) or float(oi) < float(rules["min_open_interest"]):
            skipped["流动性"] += 1
            continue
        near, _ = is_near_delivery(q["symbol"], int(rules["delivery_avoid_days"]), today)
        if near:
            skipped["临近交割"] += 1
            continue
        kls = {tf: load_kline(conn, q["product"], tf) for tf in ("daily", "h1", "m15", "m5")}
        sig = evaluate(q, kls, settings)
        if sig is None:
            skipped["K线不足/无信号"] += 1
            continue
        if sig["score"] < min_score:
            continue
        candidates.append(sig)

    candidates.sort(key=lambda x: (x["score"], x["volume"] or 0), reverse=True)
    selected = candidates[:top_n]

    conn.execute(
        "DELETE FROM signals WHERE trade_date=? AND session=?",
        (market.get("trade_date"), session),
    )
    for s in selected:
        cols = [k for k in s.keys() if k in {
            "ts", "trade_date", "session", "source", "symbol", "product", "exchange", "name", "sector",
            "direction", "score", "last_price", "atr", "atr_pct", "stop_price", "target_price",
            "entry_low", "entry_high", "volume", "open_interest", "multiplier", "tick_size",
            "margin_ratio", "reason", "risk_status",
        }]
        cur = conn.execute(
            f"INSERT INTO signals({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            [s[c] for c in cols],
        )
        s["id"] = cur.lastrowid
        s["flags"] = ",".join(s["flags"])
        s["reason"] = s["reason"]
    conn.commit()

    meta = {
        "ts": now_cn().strftime("%Y-%m-%d %H:%M:%S"),
        "trade_date": market.get("trade_date"), "session": session,
        "source": market.get("source"), "is_demo": market.get("is_demo", False),
        "universe_count": len(quotes), "candidate_count": len(candidates),
        "selected_count": len(selected), "skipped": skipped,
        "rule_min_score": min_score, "rule_top_n": top_n,
        "signals": selected,
    }
    path = write_snapshot("signals", meta, slot=args.slot or None, session=session)
    log(f"初筛完成 session={session} 候选={len(candidates)} 入选={len(selected)} 跳过={skipped}")
    print(f"初筛结果 (source={meta['source']}, 全市场 {len(quotes)} 品种, 候选 {len(candidates)}, Top {len(selected)})")
    for i, s in enumerate(selected, 1):
        print(f"{i}. {s['name']}({s['product']}/{s['symbol']}) {s['direction']} 评分={s['score']:.1f} "
              f"价={s['last_price']} 止损={s['stop_price']} 目标={s['target_price']} {('[' + s['flags'] + ']') if s['flags'] else ''}")
    if not selected:
        print("今日无满足条件的信号（宁缺毋滥，不强行开仓）。")
    print(f"snapshot={path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
