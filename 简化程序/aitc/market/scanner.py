"""Market-state (regime) detection and scanning."""
from __future__ import annotations

import math
import sqlite3
from typing import Any, Dict, List, Optional

from ..contracts import INSTRUMENTS, INSTRUMENT_MAP
from ..marketdata import atr, load_bars, roc, sma


def analyze_instrument(conn: sqlite3.Connection, inst: Dict[str, Any], period: str = "1d") -> Optional[Dict[str, Any]]:
    contract_id = inst["contract"]["id"]
    bars = load_bars(conn, contract_id, period)
    if len(bars) < 65:
        return None
    closes = [b["close"] for b in bars]
    volumes = [b["volume"] for b in bars]
    ois = [b["open_interest"] for b in bars]
    last = bars[-1]
    close = closes[-1]

    sma20 = sma(closes, 20)
    sma60 = sma(closes, 60)
    atr14 = atr(bars, 14)
    atr_pct = (atr14 / close) if atr14 and close else 0.0
    roc5 = roc(closes, 5)
    roc20 = roc(closes, 20)
    vol_change = (volumes[-1] / (sum(volumes[-6:-1]) / 5.0) - 1.0) if len(volumes) >= 6 else 0.0
    oi_change = (ois[-1] / (sum(ois[-6:-1]) / 5.0) - 1.0) if len(ois) >= 6 else 0.0

    slope = (sma20 - sma(closes[:-5], 20)) if sma20 else 0.0
    above20 = close > (sma20 or close)
    above60 = close > (sma60 or close)
    trending_up = above20 and above60 and (sma20 or 0) > (sma60 or 0) and slope > 0
    trending_down = (not above20) and (not above60) and (sma20 or 0) < (sma60 or 0) and slope < 0

    if atr_pct > 0.030:
        regime = "high_vol"
    elif trending_up:
        regime = "trend_up"
    elif trending_down:
        regime = "trend_down"
    elif atr_pct < 0.012:
        regime = "range"
    else:
        regime = "event" if abs(roc5 or 0) > 0.05 else "range"

    # Deterministic composite scan score (0-100) and directional bias.
    trend_strength = 0.0
    if sma20 and sma60:
        trend_strength = (sma20 / sma60 - 1.0)
    momentum = roc5 or 0.0
    momentum20 = roc20 or 0.0
    direction = 1 if momentum + momentum20 >= 0 else -1

    score_raw = (
        50.0
        + 900.0 * abs(trend_strength) * direction
        + 500.0 * (momentum + momentum20 * 0.5)
        + 8.0 * max(-1.0, min(1.0, vol_change)) * direction
        + 6.0 * max(-1.0, min(1.0, oi_change)) * direction
    )
    if regime in ("trend_up", "trend_down"):
        score_raw += 6.0
    if regime == "high_vol":
        score_raw -= 4.0
    score = max(0.0, min(99.0, score_raw))

    bias = "偏多" if direction > 0 else "偏空"
    return {
        "instrument_id": inst["id"],
        "name": inst["name"],
        "contract_id": contract_id,
        "exchange": inst["exchange"],
        "sector": inst["sector"],
        "is_financial": inst["is_financial"],
        "ts": last["ts"],
        "close": close,
        "sma20": round(sma20, 4) if sma20 else None,
        "sma60": round(sma60, 4) if sma60 else None,
        "atr_pct": round(atr_pct, 5),
        "roc5": round(roc5, 5) if roc5 is not None else None,
        "roc20": round(roc20, 5) if roc20 is not None else None,
        "volume_change": round(vol_change, 4),
        "oi_change": round(oi_change, 4),
        "regime": regime,
        "score": round(score, 1),
        "bias": bias,
        "direction": direction,
        "data_version": last["data_version"],
        "source": last["source"],
    }


def scan_market(conn: sqlite3.Connection, period: str = "1d") -> List[Dict[str, Any]]:
    results = []
    for inst in INSTRUMENTS:
        info = analyze_instrument(conn, inst, period)
        if info:
            results.append(info)
    results.sort(key=lambda x: x["score"], reverse=True)
    return results


def save_regime_and_opportunities(conn: sqlite3.Connection, scan: List[Dict[str, Any]], trade_date: str) -> List[Dict[str, Any]]:
    candidates = []
    for item in scan:
        conn.execute(
            "INSERT OR REPLACE INTO market_regime (instrument_id, trade_date, regime, strength, metrics_json) VALUES (?,?,?,?,?)",
            (item["instrument_id"], trade_date, item["regime"], item["score"], __import__("json").dumps(item, ensure_ascii=False)),
        )
    conn.commit()
    for item in scan:
        if item["score"] < 58.0 or item["regime"] in ("high_vol",):
            continue
        opp_id = "OPP-" + item["instrument_id"] + "-" + trade_date.replace("-", "")
        exists = conn.execute("SELECT id FROM opportunities WHERE id=?", (opp_id,)).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO opportunities (id, instrument_id, contract_id, scanned_at, score, signals_json, status) VALUES (?,?,?,?,?,?,?)",
                (opp_id, item["instrument_id"], item["contract_id"], trade_date + "T15:05:00",
                 item["score"], __import__("json").dumps(item, ensure_ascii=False), "candidate"),
            )
        candidates.append({**item, "opportunity_id": opp_id})
    conn.commit()
    return candidates
