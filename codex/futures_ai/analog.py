"""Deterministic historical analog lookup for next-day context.

Finds past windows with similar return patterns for a product and summarises
what happened over the following `horizon` trading days. Pure Python; no LLM.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from . import common as U
from . import config as C
from . import market_query as MQ


def _cosine(a: List[float], b: List[float]) -> Optional[float]:
    if len(a) != len(b) or not a:
        return None
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    if na == 0 or nb == 0:
        return None
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def analog_stats(conn, root: str, lookback: int = 20, horizon: int = 5, top_k: int = 5) -> Dict[str, Any]:
    root = root.upper()
    symbol = U.main_symbol(root)
    bars = MQ.recent_bars(conn, symbol, "daily", limit=420)
    closes = [float(b["close"]) for b in bars if b.get("close") is not None]
    dates = [b["datetime"] for b in bars if b.get("close") is not None]
    if len(closes) < lookback + horizon + 12:
        return {
            "ok": False, "root": root, "symbol": symbol,
            "reason": "历史数据不足（%d 根，需至少 %d 根）" % (len(closes), lookback + horizon + 12),
            "samples": [], "up_rate_pct": None, "avg_forward_pct": None,
        }
    returns: List[float] = []
    ret_dates: List[str] = []
    for i in range(1, len(closes)):
        if closes[i - 1] == 0:
            continue
        returns.append((closes[i] - closes[i - 1]) / closes[i - 1] * 100.0)
        ret_dates.append(dates[i])
    if len(returns) < lookback + horizon + 10:
        return {"ok": False, "root": root, "symbol": symbol, "reason": "有效收益序列不足", "samples": []}
    current = returns[-lookback:]
    candidates: List[Dict[str, Any]] = []
    last_allowed_end = len(returns) - lookback - horizon
    for end in range(lookback, last_allowed_end):
        window = returns[end - lookback:end]
        sim = _cosine(window, current)
        if sim is None:
            continue
        fwd = returns[end:end + horizon]
        cum = 1.0
        for x in fwd:
            cum *= (1.0 + x / 100.0)
        forward_pct = (cum - 1.0) * 100.0
        candidates.append({
            "date": ret_dates[end - 1] if end - 1 < len(ret_dates) else None,
            "similarity": round(sim, 3),
            "forward_pct": round(forward_pct, 3),
        })
    if not candidates:
        return {"ok": True, "root": root, "symbol": symbol, "lookback": lookback, "horizon": horizon,
                "samples": [], "up_rate_pct": None, "avg_forward_pct": None}
    candidates.sort(key=lambda x: -x["similarity"])
    samples = candidates[:top_k]
    ups = sum(1 for s in samples if s["forward_pct"] > 0)
    avg_fwd = sum(s["forward_pct"] for s in samples) / len(samples)
    return {
        "ok": True, "root": root, "symbol": symbol, "lookback": lookback, "horizon": horizon,
        "samples": samples, "sample_count": len(samples),
        "up_rate_pct": round(ups / len(samples) * 100.0, 2),
        "avg_forward_pct": round(avg_fwd, 3),
        "method": "最近 %d 日收益序列余弦相似度，回看后续 %d 交易日累计收益" % (lookback, horizon),
        "generated_at": C.now_iso(),
    }
