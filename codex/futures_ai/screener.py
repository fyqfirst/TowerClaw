"""Deterministic universe screener: liquidity/delivery filter -> indicator score -> Top N."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from . import common as U
from . import config as C
from . import db as D
from . import indicators as IND
from . import market_query as MQ


def _score_bucket(score: float, min_abs: float) -> str:
    if score >= min_abs:
        return "LONG"
    if score <= -min_abs:
        return "SHORT"
    return "NEUTRAL"


def evaluate_root(conn, root: str, pmap: Dict[str, Any], rules: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    scr = rules["screening"]
    liq = rules["liquidity"]
    stops = rules["stops"]
    min_bars = int(scr["min_bars"])
    min_abs = float(scr["min_abs_score"])
    min_vol_ratio = float(scr["min_volume_ratio"])
    lookback = int(scr["oi_change_lookback"])

    symbol = U.main_symbol(root)
    bars = MQ.recent_bars(conn, symbol, "daily", limit=max(min_bars + 20, 120))
    if len(bars) < min_bars:
        return {"root": root, "filtered": "insufficient_bars", "bars": len(bars)}
    last = bars[-1]
    vol = U.safe_float(last.get("volume"))
    oi = U.safe_float(last.get("open_interest"))
    if vol is None or oi is None:
        return {"root": root, "filtered": "missing_liquidity_fields"}
    if vol < float(liq["min_daily_volume"]):
        return {"root": root, "filtered": "volume_below_min", "volume": vol}
    if oi < float(liq["min_open_interest"]):
        return {"root": root, "filtered": "oi_below_min", "open_interest": oi}

    main_contract = symbol
    crow = conn.execute("SELECT main_contract FROM contracts WHERE root = ? LIMIT 1", (root,)).fetchone()
    if crow and crow["main_contract"]:
        main_contract = crow["main_contract"]
    delivery_date = U.delivery_date_from_contract(main_contract)
    if delivery_date:
        today = C.now().date()
        days_to_delivery = (delivery_date - today).days
        if days_to_delivery < int(liq["delivery_filter_days"]):
            return {"root": root, "filtered": "near_delivery", "days_to_delivery": days_to_delivery}
    else:
        days_to_delivery = None

    closes = [float(b["close"]) for b in bars if b.get("close") is not None]
    highs = [float(b["high"]) for b in bars if b.get("high") is not None]
    lows = [float(b["low"]) for b in bars if b.get("low") is not None]
    vols = [float(b["volume"]) for b in bars if b.get("volume") is not None]
    ois = [float(b["open_interest"]) for b in bars if b.get("open_interest") is not None]
    if len(closes) < min_bars:
        return {"root": root, "filtered": "insufficient_valid_closes"}

    close = closes[-1]
    sma5 = IND.sma(closes, 5)
    sma10 = IND.sma(closes, 10)
    sma20 = IND.sma(closes, 20)
    sma60 = IND.sma(closes, 60)
    atr14 = IND.atr(highs, lows, closes, 14)
    rsi14 = IND.rsi(closes, 14)
    vr = IND.volume_ratio(vols, 20)
    mom5 = IND.pct_change(closes, 5)
    mom20 = IND.pct_change(closes, 20)
    oi_chg = None
    if len(ois) > lookback and ois[-1 - lookback] != 0:
        oi_chg = (ois[-1] - ois[-1 - lookback]) / ois[-1 - lookback] * 100.0

    score = 0.0
    comps: Dict[str, float] = {}
    if sma20:
        v = 15.0 if close > sma20 else -15.0
        comps["price_vs_sma20"] = v
    if sma5 and sma20:
        v = 10.0 if sma5 > sma20 else -10.0
        comps["sma5_vs_sma20"] = v
    if sma20 and sma60:
        v = 10.0 if sma20 > sma60 else -10.0
        comps["sma20_vs_sma60"] = v
    if mom20 is not None:
        comps["momentum_20d"] = max(-20.0, min(20.0, mom20 * 2.0))
    if mom5 is not None:
        comps["momentum_5d"] = max(-10.0, min(10.0, mom5 * 2.0))
    direction_sign = 1.0 if (mom5 or 0.0) >= 0 else -1.0
    if vr is not None and vr >= min_vol_ratio:
        comps["volume_breakout"] = 5.0 * direction_sign
    if oi_chg is not None:
        comps["oi_change"] = max(-5.0, min(5.0, oi_chg / 5.0)) * direction_sign
    if rsi14 is not None:
        if rsi14 >= 75:
            comps["rsi_penalty"] = -8.0
        elif rsi14 <= 25:
            comps["rsi_penalty"] = 8.0
    score = max(-100.0, min(100.0, sum(comps.values())))
    trend = _score_bucket(score, min_abs)

    if trend == "LONG":
        opportunity = "突破观察" if (vr or 0) >= min_vol_ratio else "回调观察"
    elif trend == "SHORT":
        opportunity = "跌破观察" if (vr or 0) >= min_vol_ratio else "反弹观察"
    else:
        opportunity = "暂不交易"

    stop_mult = float(stops["atr_stop_multiple"])
    target_mult = float(stops["atr_target_multiple"])
    stop_ref = target_ref = None
    if atr14 is not None:
        if trend == "LONG":
            stop_ref = close - stop_mult * atr14
            target_ref = close + target_mult * atr14
        elif trend == "SHORT":
            stop_ref = close + stop_mult * atr14
            target_ref = close - target_mult * atr14

    info = pmap[root]
    prev_close = closes[-2] if len(closes) >= 2 else None
    change_pct = ((close - prev_close) / prev_close * 100.0) if (prev_close and prev_close != 0) else None
    return {
        "filtered": None,
        "root": root, "symbol": symbol, "contract": main_contract,
        "name": info["name"], "exchange": info["exchange"], "sector": info["sector"],
        "as_of": last["datetime"], "source": last.get("source") or "unknown",
        "close": round(close, 4),
        "prev_close": U.round_or_none(prev_close, 4),
        "change_pct": U.round_or_none(change_pct, 3),
        "sma5": U.round_or_none(sma5, 4), "sma10": U.round_or_none(sma10, 4),
        "sma20": U.round_or_none(sma20, 4), "sma60": U.round_or_none(sma60, 4),
        "atr14": U.round_or_none(atr14, 4), "rsi14": U.round_or_none(rsi14, 2),
        "volume_ratio_20d": U.round_or_none(vr, 3),
        "momentum_5d_pct": U.round_or_none(mom5, 3),
        "momentum_20d_pct": U.round_or_none(mom20, 3),
        "oi_change_5d_pct": U.round_or_none(oi_chg, 3),
        "volume": vol, "open_interest": oi,
        "days_to_delivery": days_to_delivery,
        "score": round(score, 2), "score_components": {k: round(v, 3) for k, v in comps.items()},
        "direction": trend, "trend": trend, "opportunity": opportunity,
        "stop_ref": U.round_or_none(stop_ref, 4), "target_ref": U.round_or_none(target_ref, 4),
    }


def screen_universe(conn, top_n: Optional[int] = None, db_path: Optional[str] = None) -> Dict[str, Any]:
    rules = C.load_rules()
    pmap = C.product_map()
    n = top_n or int(rules["screening"]["top_n"])
    evaluated: List[Dict[str, Any]] = []
    filtered: Dict[str, int] = {}
    for root in sorted(pmap.keys()):
        res = evaluate_root(conn, root, pmap, rules)
        if res is None:
            filtered["unknown"] = filtered.get("unknown", 0) + 1
            continue
        if res.get("filtered"):
            key = res["filtered"]
            filtered[key] = filtered.get(key, 0) + 1
            continue
        evaluated.append(res)
    evaluated.sort(key=lambda x: (-abs(float(x["score"])), x["root"]))
    candidates = evaluated[:n]
    latest = MQ.latest_daily_date(conn)
    out = {
        "script": "screener.screen_universe", "ok": True,
        "generated_at": C.now_iso(), "as_of": latest,
        "universe_total": len(pmap),
        "funnel": {"total": len(pmap), "evaluated": len(evaluated), "filtered": filtered, "top_n": n},
        "candidates": candidates,
        "rules_snapshot": {
            "top_n": n, "min_abs_score": rules["screening"]["min_abs_score"],
            "atr_stop_multiple": rules["stops"]["atr_stop_multiple"],
            "atr_target_multiple": rules["stops"]["atr_target_multiple"],
        },
    }
    U.save_json(C.snapshots_dir() / "screen_latest.json", out)
    D.save_snapshot(conn, "screen_latest", out, as_of=latest)
    return out
