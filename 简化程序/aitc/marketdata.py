"""Market data engine: deterministic offline provider + bar/indicator access.

Offline synthetic data is used until a real vendor adapter is configured.
All bars carry data_version / quality_status / source so they can be swapped
for a licensed feed without changing research code.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import sqlite3
from typing import Any, Dict, List, Optional

from .calendar import recent_trading_days, seed_calendar
from .config import load_runtime
from .contracts import INSTRUMENTS, INSTRUMENT_MAP, seed_instruments


def seed_reference(conn: sqlite3.Connection) -> None:
    seed_instruments(conn)
    if conn.execute("SELECT COUNT(*) AS n FROM calendar_days").fetchone()["n"] == 0:
        seed_calendar(conn)


def _rng_for(inst_id: str, seed: int) -> random.Random:
    digest = hashlib.sha256(f"{seed}:{inst_id}".encode()).hexdigest()
    return random.Random(int(digest[:12], 16))


def generate_bars(conn: sqlite3.Connection, end_date: str, data_version: Optional[str] = None) -> int:
    """Generate deterministic daily bars for the whole universe up to end_date."""
    runtime = load_runtime()
    seed = int(runtime["data"]["seed"])
    days_wanted = int(runtime["data"]["history_days"])
    data_version = data_version or f"v{end_date.replace('-', '')}"
    trading_days = recent_trading_days(conn, end_date, days_wanted)
    if len(trading_days) < 60:
        seed_calendar(conn)
        trading_days = recent_trading_days(conn, end_date, days_wanted)
    if not trading_days:
        raise RuntimeError("no trading days available; seed calendar first")

    inserted = 0
    for inst in INSTRUMENTS:
        rng = _rng_for(inst["id"], seed)
        s = inst["synth"]
        price = float(s["base"])
        prev_close = price
        contract_id = inst["contract"]["id"]
        for idx, day in enumerate(trading_days):
            wave = 0.0009 * math.sin(idx / 11.0 + s["phase"])
            ret = s["drift"] + wave + rng.gauss(0.0, s["vol"])
            price = max(price * (1.0 + ret), 0.05)
            open_p = prev_close * (1.0 + rng.gauss(0.0, s["vol"] * 0.25))
            high = max(open_p, price) * (1.0 + abs(rng.gauss(0.0, s["vol"] * 0.35)))
            low = min(open_p, price) * (1.0 - abs(rng.gauss(0.0, s["vol"] * 0.35)))
            volume = max(1.0, s["base_volume"] * (1.0 + 0.25 * math.sin(idx / 7.0 + s["phase"]) + rng.gauss(0, 0.10)))
            oi = max(1.0, s["base_oi"] * (1.0 + 0.12 * math.sin(idx / 15.0) + rng.gauss(0, 0.04)))
            cur = conn.execute(
                "INSERT OR IGNORE INTO bars (contract_id, period, ts, open, high, low, close, volume, open_interest, data_version, quality_status, source) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (contract_id, "1d", day, round(open_p, 4), round(high, 4), round(low, 4), round(price, 4),
                 round(volume, 1), round(oi, 1), data_version, "ok", "synthetic"),
            )
            inserted += cur.rowcount
            prev_close = price
    conn.commit()
    return inserted


def load_bars(conn: sqlite3.Connection, contract_id: str, period: str = "1d", limit: Optional[int] = None) -> List[Dict[str, Any]]:
    sql = "SELECT * FROM bars WHERE contract_id=? AND period=? ORDER BY ts ASC"
    rows = conn.execute(sql, (contract_id, period)).fetchall()
    data = [dict(r) for r in rows]
    if limit:
        data = data[-limit:]
    return data


def latest_bar(conn: sqlite3.Connection, contract_id: str, period: str = "1d") -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT * FROM bars WHERE contract_id=? AND period=? ORDER BY ts DESC LIMIT 1", (contract_id, period)
    ).fetchone()
    return dict(row) if row else None


# ---------------- indicators ----------------
def sma(values: List[float], n: int) -> Optional[float]:
    if len(values) < n:
        return None
    return sum(values[-n:]) / n


def roc(values: List[float], n: int) -> Optional[float]:
    if len(values) <= n:
        return None
    base = values[-n - 1]
    if base == 0:
        return None
    return values[-1] / base - 1.0


def atr(bars: List[Dict[str, Any]], n: int = 14) -> Optional[float]:
    if len(bars) < n + 1:
        return None
    trs = []
    for i in range(1, len(bars)):
        h, l, pc = bars[i]["high"], bars[i]["low"], bars[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return sum(trs[-n:]) / n


def donchian(bars: List[Dict[str, Any]], n: int = 20) -> Optional[Dict[str, float]]:
    if len(bars) < n:
        return None
    window = bars[-n:]
    return {"high": max(b["high"] for b in window), "low": min(b["low"] for b in window)}


def pct_change(a: Optional[float], b: Optional[float]) -> Optional[float]:
    if a is None or b is None or b == 0:
        return None
    return a / b - 1.0


def contract_for(instrument_id: str) -> Dict[str, Any]:
    return INSTRUMENT_MAP[instrument_id]["contract"]


def seed_all(conn: sqlite3.Connection, end_date: str) -> Dict[str, Any]:
    seed_reference(conn)
    inserted = generate_bars(conn, end_date)
    return {"instruments": len(INSTRUMENTS), "bars_inserted": inserted, "end_date": end_date}
