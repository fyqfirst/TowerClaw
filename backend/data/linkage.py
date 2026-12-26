"""Cross-market linkage calculation (V1.5).

Replaces hardcoded correlation / lead-lag with a real calculation on aligned
price series. Production must feed time-aligned, currency-converted and
unit-normalized historical data from the data layer.
"""
from __future__ import annotations

import math
from typing import List


def _returns(prices: List[float]) -> List[float]:
    out = []
    for i in range(1, len(prices)):
        prev = prices[i - 1]
        if prev:
            out.append(prices[i] / prev - 1.0)
    return out


def correlation(a: List[float], b: List[float]) -> float:
    n = min(len(a), len(b))
    if n < 2:
        return 0.0
    a, b = a[:n], b[:n]
    ma = sum(a) / n
    mb = sum(b) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    da = math.sqrt(sum((x - ma) ** 2 for x in a))
    db = math.sqrt(sum((y - mb) ** 2 for y in b))
    if da == 0 or db == 0:
        return 0.0
    return round(num / (da * db), 4)


def compute_linkage(domestic: List[float], foreign: List[float], fx: float = 1.0, max_lag: int = 5) -> dict:
    """Compute ratio / spread / return correlation / lead-lag.

    domestic, foreign: aligned price series (same dates, oldest first).
    fx: multiplier converting foreign price into domestic unit/currency.
    best_lag > 0 => foreign leads domestic by best_lag periods;
    best_lag < 0 => domestic leads foreign by |best_lag| periods.
    """
    n = min(len(domestic), len(foreign))
    if n < 3:
        return {"aligned_points": n, "ratio": None, "spread_pct": None,
                "correlation": 0.0, "best_lag": 0, "best_corr": 0.0,
                "lead": "数据不足，无法计算"}

    dom = domestic[:n]
    for_ = foreign[:n]
    dr = _returns(dom)
    fr = _returns(for_)

    best_lag, best_corr = 0, -2.0
    for lag in range(-max_lag, max_lag + 1):
        if lag > 0:
            a, b = fr[: len(fr) - lag], dr[lag:]
        elif lag < 0:
            k = -lag
            a, b = dr[: len(dr) - k], fr[k:]
        else:
            a, b = dr, fr
        if len(a) < 2 or len(b) < 2:
            continue
        c = correlation(a, b)
        # prefer larger correlation; ties prefer smaller |lag|
        if c > best_corr + 1e-9:
            best_corr, best_lag = c, lag

    conv_last = for_[-1] * fx
    ratio = (dom[-1] / conv_last) if conv_last else None
    spread_pct = ((dom[-1] - conv_last) / conv_last * 100.0) if conv_last else None
    if best_lag > 0:
        lead = "外盘领先 %d 期" % best_lag
    elif best_lag < 0:
        lead = "内盘领先 %d 期" % (-best_lag)
    else:
        lead = "基本同步"
    return {
        "aligned_points": n,
        "ratio": round(ratio, 4) if ratio is not None else None,
        "spread_pct": round(spread_pct, 2) if spread_pct is not None else None,
        "correlation": correlation(dr, fr),
        "best_lag": best_lag,
        "best_corr": round(max(-1.0, min(1.0, best_corr)), 4),
        "lead": lead,
    }


def prices_from_returns(start: float, returns: List[float]) -> List[float]:
    """Helper to build a price series from returns (useful for tests/simulation)."""
    out = [start]
    for r in returns:
        out.append(out[-1] * (1.0 + r))
    return out
