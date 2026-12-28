"""Indicators: pure deterministic math, no LLM arithmetic."""
from __future__ import annotations

from typing import Dict, List, Optional


def sma(values: List[float], n: int) -> Optional[float]:
    if len(values) < n or n <= 0:
        return None
    return sum(values[-n:]) / float(n)


def ema(values: List[float], n: int) -> Optional[float]:
    if len(values) < n or n <= 0:
        return None
    k = 2.0 / (n + 1.0)
    e = sum(values[:n]) / float(n)
    for v in values[n:]:
        e = v * k + e * (1.0 - k)
    return e


def atr(highs: List[float], lows: List[float], closes: List[float], n: int = 14) -> Optional[float]:
    m = min(len(highs), len(lows), len(closes))
    if m < n + 1 or n <= 0:
        return None
    trs: List[float] = []
    for i in range(1, m):
        h, l, pc = highs[i], lows[i], closes[i - 1]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if len(trs) < n:
        return None
    return sum(trs[-n:]) / float(n)


def rsi(closes: List[float], n: int = 14) -> Optional[float]:
    if len(closes) < n + 1:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        if d >= 0:
            gains.append(d)
            losses.append(0.0)
        else:
            gains.append(0.0)
            losses.append(-d)
    avg_g = sum(gains[-n:]) / float(n)
    avg_l = sum(losses[-n:]) / float(n)
    if avg_l == 0:
        return 100.0 if avg_g > 0 else 50.0
    rs = avg_g / avg_l
    return 100.0 - (100.0 / (1.0 + rs))


def volume_ratio(volumes: List[float], n: int = 20) -> Optional[float]:
    if len(volumes) < n + 1 or n <= 0:
        return None
    today = volumes[-1]
    hist = volumes[-(n + 1):-1]
    avg = sum(hist) / float(n)
    if avg <= 0:
        return None
    return today / avg


def pct_change(values: List[float], lookback: int) -> Optional[float]:
    if len(values) <= lookback or lookback <= 0:
        return None
    base = values[-1 - lookback]
    if base == 0:
        return None
    return (values[-1] - base) / base * 100.0
