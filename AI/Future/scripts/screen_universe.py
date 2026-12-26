#!/usr/bin/env python3
"""Screen the full commodity futures universe and output Top N candidates.

Deterministic funnel:
  all products -> data sufficiency -> liquidity -> near-delivery -> indicator scoring -> Top N.
All indicator numbers are computed in Python and written as JSON.
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path
from statistics import pstdev
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402


def _mean(xs: List[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def _sma(xs: List[float], n: int) -> Optional[float]:
    if len(xs) < n:
        return None
    return _mean(xs[-n:])


def _atr(highs: List[float], lows: List[float], closes: List[float], n: int = 14) -> Optional[float]:
    if len(closes) < n + 1:
        return None
    trs: List[float] = []
    for i in range(len(closes) - n, len(closes)):
        pc = closes[i - 1]
        tr = max(highs[i] - lows[i], abs(highs[i] - pc), abs(lows[i] - pc))
        trs.append(tr)
    return _mean(trs)


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _r(x: Optional[float], nd: int = 4) -> Optional[float]:
    if x is None:
        return None
    return round(float(x), nd)


def evaluate_product(
    conn,
    root: str,
    meta: Dict[str, str],
    as_of: Optional[str],
    rules: Dict[str, Any],
) -> Tuple[str, Dict[str, Any]]:
    """Return (status, payload). status in ok / data / liquidity / delivery."""
    scr = rules.get("screening", {})
    liq = rules.get("liquidity", {})
    min_bars = int(scr.get("min_bars", 60))
    min_vol = float(liq.get("min_daily_volume", 0))
    min_oi = float(liq.get("min_open_interest", 0))
    delivery_days = int(liq.get("delivery_filter_days", 15))

    sym = C.main_symbol(root)
    if as_of:
        rows = conn.execute(
            """SELECT datetime, open, high, low, close, volume, open_interest
               FROM bars WHERE symbol=? AND period='daily' AND datetime <= ?
               ORDER BY datetime ASC""",
            (sym, as_of),
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT datetime, open, high, low, close, volume, open_interest
               FROM bars WHERE symbol=? AND period='daily' ORDER BY datetime ASC""",
            (sym,),
        ).fetchall()

    if len(rows) < min_bars:
        return "data", {"root": root, "symbol": sym, "bars": len(rows), "reason": "日线数据不足"}

    # Keep a bounded window (enough for MA60 / Donchian / ATR)
    window = rows[-200:]
    dates = [r["datetime"] for r in window]
    highs = [float(r["high"]) for r in window]
    lows = [float(r["low"]) for r in window]
    closes = [float(r["close"]) for r in window]
    volumes = [float(r["volume"] or 0) for r in window]
    holds = [float(r["open_interest"] or 0) for r in window]

    last_date = dates[-1]
    close = closes[-1]
    volume = volumes[-1]
    oi = holds[-1]

    if volume < min_vol:
        return "liquidity", {
            "root": root, "symbol": sym, "volume": volume, "threshold": min_vol,
            "reason": f"成交量 {volume:.0f} < {min_vol:.0f}",
        }
    if oi < min_oi:
        return "liquidity", {
            "root": root, "symbol": sym, "open_interest": oi, "threshold": min_oi,
            "reason": f"持仓量 {oi:.0f} < {min_oi:.0f}",
        }

    # Near-delivery filter (fail-closed if main actual contract is unknown)
    contract = C.get_contract(conn, sym) or {}
    main_contract = contract.get("main_contract")
    if not main_contract:
        return "delivery", {
            "root": root, "symbol": sym, "reason": "无法确定主力实际合约月份，临近交割过滤不可验证（保守剔除）"
        }
    delivery = C.delivery_date_from_contract(str(main_contract))
    eval_day = datetime.strptime((as_of or last_date)[:10], "%Y-%m-%d").date()
    if delivery is None:
        return "delivery", {"root": root, "symbol": sym, "main_contract": main_contract, "reason": "无法解析交割月份"}
    days_to_delivery = (delivery - eval_day).days
    if days_to_delivery < delivery_days:
        return "delivery", {
            "root": root, "symbol": sym, "main_contract": main_contract,
            "days_to_delivery": days_to_delivery,
            "reason": f"距交割月不足 {delivery_days} 天（{days_to_delivery} 天）",
        }

    ma5 = _sma(closes, 5)
    ma10 = _sma(closes, 10)
    ma20 = _sma(closes, 20)
    ma60 = _sma(closes, 60)
    atr14 = _atr(highs, lows, closes, 14)
    if None in (ma5, ma10, ma20, ma60, atr14) or atr14 <= 0:
        return "data", {"root": root, "symbol": sym, "reason": "指标计算数据不足"}

    # Bollinger(20, 2)
    closes20 = closes[-20:]
    boll_mid = _mean(closes20)
    boll_std = pstdev(closes20) if len(closes20) > 1 else 0.0
    boll_upper = boll_mid + 2 * boll_std
    boll_lower = boll_mid - 2 * boll_std
    boll_width = boll_upper - boll_lower
    boll_pctb = (close - boll_lower) / boll_width if boll_width > 0 else 0.5

    # Donchian breakout vs prior 20 sessions (excluding today)
    prior_high = max(highs[-21:-1])
    prior_low = min(lows[-21:-1])
    breakout_up = close > prior_high
    breakout_down = close < prior_low

    # Volume ratio vs prior 20 sessions
    prior_vol = _mean(volumes[-21:-1])
    vol_ratio = volume / prior_vol if prior_vol > 0 else None

    # OI change over lookback
    k = int(scr.get("oi_change_lookback", 5))
    oi_prev = holds[-1 - k] if len(holds) > k else 0.0
    oi_change_pct = (oi - oi_prev) / oi_prev * 100.0 if oi_prev > 0 else None

    # 5-day momentum
    momentum_5d_pct = (close / closes[-6] - 1.0) * 100.0 if len(closes) > 6 and closes[-6] > 0 else 0.0
    atr_pct = atr14 / close * 100.0 if close > 0 else 0.0

    # Deterministic signed score in [-90, 90]
    score = 0.0
    reasons: List[str] = []
    if close > ma20 > ma60:
        score += 30.0
        reasons.append("多头排列：收盘>MA20>MA60 (+30)")
    elif close < ma20 < ma60:
        score -= 30.0
        reasons.append("空头排列：收盘<MA20<MA60 (-30)")
    elif close > ma20:
        score += 10.0
        reasons.append("收盘站上MA20 (+10)")
    elif close < ma20:
        score -= 10.0
        reasons.append("收盘跌破MA20 (-10)")

    if breakout_up:
        score += 25.0
        reasons.append("突破前20日高点 (+25)")
    if breakout_down:
        score -= 25.0
        reasons.append("跌破前20日低点 (-25)")

    mom_comp = _clamp(momentum_5d_pct * 1.5, -15.0, 15.0)
    score += mom_comp
    if abs(mom_comp) >= 1:
        reasons.append(f"5日动量 {momentum_5d_pct:.2f}% ({mom_comp:+.1f})")

    min_vol_ratio = float(scr.get("min_volume_ratio", 1.2))
    if vol_ratio is not None and vol_ratio >= min_vol_ratio and momentum_5d_pct != 0:
        sign = 1.0 if momentum_5d_pct > 0 else -1.0
        score += 10.0 * sign
        reasons.append(f"放量确认 量比 {vol_ratio:.2f} ({10.0 * sign:+.0f})")
    if oi_change_pct is not None and abs(oi_change_pct) >= 2.0 and momentum_5d_pct != 0:
        if (oi_change_pct > 0) == (momentum_5d_pct > 0):
            sign = 1.0 if momentum_5d_pct > 0 else -1.0
            score += 10.0 * sign
            reasons.append(f"持仓量5日 {oi_change_pct:+.2f}% 同向增仓 ({10.0 * sign:+.0f})")

    score = _clamp(score, -90.0, 90.0)
    min_abs = float(scr.get("min_abs_score", 25))
    if score >= min_abs:
        direction = "LONG"
        direction_cn = "偏多"
    elif score <= -min_abs:
        direction = "SHORT"
        direction_cn = "偏空"
    else:
        direction = "NEUTRAL"
        direction_cn = "观望"

    if abs(score) >= 60:
        confidence = "高"
    elif abs(score) >= 40:
        confidence = "中"
    elif abs(score) >= min_abs:
        confidence = "低"
    else:
        confidence = "观望"

    if close > ma20 and ma20 > ma60:
        trend = "多头排列"
    elif close < ma20 and ma20 < ma60:
        trend = "空头排列"
    else:
        trend = "震荡"

    stop_mult = float(rules.get("stops", {}).get("atr_stop_multiple", 1.5))
    target_mult = float(rules.get("stops", {}).get("atr_target_multiple", 2.5))
    stop_ref = target_ref = None
    if direction == "LONG":
        stop_ref = close - stop_mult * atr14
        target_ref = close + target_mult * atr14
    elif direction == "SHORT":
        stop_ref = close + stop_mult * atr14
        target_ref = close - target_mult * atr14

    spec = C.get_spec(root, rules)
    candidate = {
        "root": root,
        "symbol": sym,
        "name": meta["name"],
        "exchange": meta["exchange"],
        "sector": meta["sector"],
        "main_contract": main_contract,
        "days_to_delivery": days_to_delivery,
        "as_of": last_date,
        "close": _r(close, 4),
        "direction": direction,
        "direction_cn": direction_cn,
        "confidence": confidence,
        "score": _r(score, 2),
        "score_components": reasons,
        "trend": trend,
        "volume": _r(volume, 0),
        "open_interest": _r(oi, 0),
        "multiplier": spec["multiplier"],
        "tick_size": spec["tick_size"],
        "margin_rate": spec["margin_rate"],
        "indicators": {
            "ma5": _r(ma5, 4),
            "ma10": _r(ma10, 4),
            "ma20": _r(ma20, 4),
            "ma60": _r(ma60, 4),
            "atr14": _r(atr14, 4),
            "atr_pct": _r(atr_pct, 3),
            "boll_upper": _r(boll_upper, 4),
            "boll_mid": _r(boll_mid, 4),
            "boll_lower": _r(boll_lower, 4),
            "boll_pctb": _r(boll_pctb, 4),
            "prior_20d_high": _r(prior_high, 4),
            "prior_20d_low": _r(prior_low, 4),
            "breakout_up": bool(breakout_up),
            "breakout_down": bool(breakout_down),
            "volume_ratio_20d": _r(vol_ratio, 3),
            "oi_change_5d_pct": _r(oi_change_pct, 3),
            "momentum_5d_pct": _r(momentum_5d_pct, 3),
        },
        "levels": {
            "entry_ref": _r(close, 4),
            "stop_ref": _r(stop_ref, 4),
            "target_ref": _r(target_ref, 4),
            "stop_atr_multiple": stop_mult,
            "target_atr_multiple": target_mult,
            "rr_ratio": _r(target_mult / stop_mult, 4),
        },
        "filters": {
            "volume_ok": True,
            "open_interest_ok": True,
            "delivery_ok": True,
            "min_daily_volume": min_vol,
            "min_open_interest": min_oi,
            "delivery_filter_days": delivery_days,
        },
        "warnings": [],
    }
    return "ok", candidate


def main() -> None:
    parser = argparse.ArgumentParser(description="全市场商品期货初筛漏斗，输出 Top N 候选")
    parser.add_argument("--as-of", default="", help="只使用该日期（含）之前的日线，如 2026-12-24；默认最新交易日")
    parser.add_argument("--top-n", type=int, default=0, help="输出候选数量，默认读取 risk_rules.yaml")
    parser.add_argument("--out", default="", help="自定义输出 JSON 路径")
    args = parser.parse_args()

    rules = C.load_rules()
    pmap = C.product_map()
    scr = rules.get("screening", {})
    top_n = args.top_n or int(scr.get("top_n", 8))
    as_of = args.as_of.strip() or None

    funnel = {
        "total_products": len(pmap),
        "data_insufficient": 0,
        "filtered_liquidity": 0,
        "filtered_delivery": 0,
        "passed_filters": 0,
        "candidates_scored": 0,
        "output_count": 0,
        "filter_reasons": [],
    }
    passed: List[Dict[str, Any]] = []

    with C.db() as conn:
        data_latest = C.latest_daily_date(conn)
        if data_latest is None:
            raise RuntimeError("数据库无日线数据，请先运行 scripts/fetch_market.py")
        for root in sorted(pmap.keys()):
            status, payload = evaluate_product(conn, root, pmap[root], as_of, rules)
            if status == "ok":
                passed.append(payload)
            elif status == "data":
                funnel["data_insufficient"] += 1
                funnel["filter_reasons"].append({"symbol": payload.get("symbol"), "stage": "data", "reason": payload.get("reason")})
            elif status == "liquidity":
                funnel["filtered_liquidity"] += 1
                funnel["filter_reasons"].append({"symbol": payload.get("symbol"), "stage": "liquidity", "reason": payload.get("reason")})
            elif status == "delivery":
                funnel["filtered_delivery"] += 1
                funnel["filter_reasons"].append({"symbol": payload.get("symbol"), "stage": "delivery", "reason": payload.get("reason")})

    funnel["passed_filters"] = len(passed)
    funnel["candidates_scored"] = len(passed)
    passed.sort(key=lambda c: (-abs(float(c["score"])), -float(c["volume"] or 0), c["root"]))
    candidates = passed[:top_n]
    for i, c in enumerate(candidates, start=1):
        c["rank"] = i
    funnel["output_count"] = len(candidates)

    # Use the actual bar date of candidates when --as-of is non-trading day
    eval_date = as_of or data_latest
    out = {
        "script": "screen_universe.py",
        "ok": True,
        "generated_at": C.now_iso(),
        "as_of": eval_date,
        "data_latest_date": data_latest,
        "rules_snapshot": {
            "min_daily_volume": rules["liquidity"]["min_daily_volume"],
            "min_open_interest": rules["liquidity"]["min_open_interest"],
            "delivery_filter_days": rules["liquidity"]["delivery_filter_days"],
            "min_bars": scr.get("min_bars", 60),
            "min_abs_score": scr.get("min_abs_score", 25),
            "top_n": top_n,
            "atr_stop_multiple": rules["stops"]["atr_stop_multiple"],
            "atr_target_multiple": rules["stops"]["atr_target_multiple"],
        },
        "funnel": funnel,
        "candidates": candidates,
    }

    C.save_json(C.SNAPSHOT_DIR / "screen_latest.json", out)
    C.save_json(C.SNAPSHOT_DIR / f"screen_{eval_date}.json", out)
    if args.out:
        C.save_json(Path(args.out), out)
    C.print_json(out)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        C.emit_error("screen_universe.py", e)
        sys.exit(1)
