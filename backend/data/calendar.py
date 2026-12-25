"""Trading calendar & session status (V1.5, example rules).

- Timezone: Asia/Shanghai (explicit). Reference timezone for US data: America/New_York.
- Night session belongs to the NEXT trading day.
- Holiday set is an EXAMPLE; production must load the exchange trading calendar.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Dict, Optional
from zoneinfo import ZoneInfo

SHANGHAI = ZoneInfo("Asia/Shanghai")
NEW_YORK = ZoneInfo("America/New_York")

# 示例节假日（正式版接入交易所交易日历）
HOLIDAYS = {
    date(2027, 1, 1),
    date(2027, 2, 8), date(2027, 2, 9), date(2027, 2, 10),
    date(2027, 4, 5), date(2027, 5, 3), date(2027, 6, 9),
    date(2027, 9, 15), date(2027, 10, 1), date(2027, 10, 4), date(2027, 10, 5),
}

DAY_SESSIONS = [((9, 0), (10, 15)), ((10, 30), (11, 30)), ((13, 30), (15, 0))]

# night session end times; None = no night session
NIGHT_END: Dict[str, Optional[str]] = {
    "CU": "01:00", "AL": "01:00", "ZN": "01:00", "NI": "01:00", "AU": "01:00",
    "AG": "01:00", "RU": "01:00", "SC": "02:30",
    "RB": "23:00", "HC": "23:00", "I": "23:00", "JM": "23:00", "J": "23:00",
    "M": "23:00", "P": "23:00", "Y": "23:00", "SA": "23:00", "MA": "23:00",
    "TA": "23:00", "SR": "23:00", "FG": "23:00", "CF": "23:00", "AP": "23:00",
    "LH": "23:00",
    "IF": None, "T": None,
}


def to_shanghai(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=SHANGHAI)
    return dt.astimezone(SHANGHAI)


def is_trading_day(d: date) -> bool:
    if d.weekday() >= 5:
        return False
    if d in HOLIDAYS:
        return False
    return True


def next_trading_day(d: date) -> date:
    cur = d + timedelta(days=1)
    while not is_trading_day(cur):
        cur += timedelta(days=1)
    return cur


def trading_day_of(dt: datetime) -> date:
    """Night session belongs to the next trading day."""
    s = to_shanghai(dt)
    d, t = s.date(), s.time()
    if t >= time(21, 0):
        return next_trading_day(d)
    if t < time(8, 0):
        return d if is_trading_day(d) else next_trading_day(d)
    return d if is_trading_day(d) else next_trading_day(d)


def _mins(t: time) -> int:
    return t.hour * 60 + t.minute


def _night_end_minutes(product: str) -> Optional[int]:
    e = NIGHT_END.get(product.upper())
    if not e:
        return None
    h, m = e.split(":")
    return int(h) * 60 + int(m)


def _in_day(d: date, t: time) -> bool:
    if not is_trading_day(d):
        return False
    m = _mins(t)
    return any(a <= m < b for a, b in [(x[0] * 60 + x[1], y[0] * 60 + y[1]) for x, y in DAY_SESSIONS])


def _in_night(d: date, t: time, product: str) -> bool:
    end = _night_end_minutes(product)
    if end is None:
        return False
    m = _mins(t)
    if end > 21 * 60:  # same-day end (e.g. 23:00)
        return is_trading_day(d) and 21 * 60 <= m < end
    # crosses midnight (e.g. 01:00 / 02:30)
    if is_trading_day(d) and m >= 21 * 60:
        return True
    prev = d - timedelta(days=1)
    return is_trading_day(prev) and m < end


def session_status(dt: datetime, product: str) -> dict:
    s = to_shanghai(dt)
    d, t = s.date(), s.time()
    if _in_day(d, t):
        market, label = "day", "日盘交易中"
    elif _in_night(d, t, product):
        market, label = "night", "夜盘交易中"
    else:
        market, label = "closed", "非交易时段"
    return {
        "product": product.upper(),
        "market": market,
        "label": label,
        "trading_day": trading_day_of(s).isoformat(),
        "timezone": "Asia/Shanghai",
        "time": s.isoformat(),
        "note": "示例交易时段与节假日；正式版接入交易所日历",
    }
