"""Trading calendar seed and helpers (timezone / night session ownership)."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from typing import List, Optional

from .contracts import INSTRUMENTS

# Exchanges with night sessions and their session ownership rule.
NIGHT_SESSIONS = {"SHFE", "DCE", "INE"}
TIMEZONE = "Asia/Shanghai"


def seed_calendar(conn: sqlite3.Connection, start: str = "2026-06-01", end: str = "2027-06-30") -> int:
    exchanges = sorted({i["exchange"] for i in INSTRUMENTS})
    d = datetime.strptime(start, "%Y-%m-%d").date()
    end_d = datetime.strptime(end, "%Y-%m-%d").date()
    count = 0
    while d <= end_d:
        if d.weekday() < 5:
            ds = d.isoformat()
            for ex in exchanges:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO calendar_days (trade_date, exchange, session, trading_date, is_holiday, timezone) VALUES (?,?,?,?,?,?)",
                    (ds, ex, "day", ds, 0, TIMEZONE),
                )
                count += cur.rowcount
                if ex in NIGHT_SESSIONS:
                    nxt = d + timedelta(days=1)
                    while nxt.weekday() >= 5:
                        nxt += timedelta(days=1)
                    cur = conn.execute(
                        "INSERT OR IGNORE INTO calendar_days (trade_date, exchange, session, trading_date, is_holiday, timezone) VALUES (?,?,?,?,?,?)",
                        (ds, ex, "night", nxt.isoformat(), 0, TIMEZONE),
                    )
                    count += cur.rowcount
        d += timedelta(days=1)
    conn.commit()
    return count


def recent_trading_days(conn: sqlite3.Connection, end_date: str, count: int) -> List[str]:
    rows = conn.execute(
        "SELECT DISTINCT trade_date FROM calendar_days WHERE session='day' AND trade_date <= ? ORDER BY trade_date DESC LIMIT ?",
        (end_date, count),
    ).fetchall()
    return sorted(r["trade_date"] for r in rows)


def is_trading_day(conn: sqlite3.Connection, day: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM calendar_days WHERE trade_date=? AND session='day' AND is_holiday=0 LIMIT 1", (day,)
    ).fetchone()
    return row is not None


def night_belongs_to(conn: sqlite3.Connection, night_date: str, exchange: str) -> Optional[str]:
    row = conn.execute(
        "SELECT trading_date FROM calendar_days WHERE trade_date=? AND exchange=? AND session='night'",
        (night_date, exchange),
    ).fetchone()
    return row["trading_date"] if row else None
