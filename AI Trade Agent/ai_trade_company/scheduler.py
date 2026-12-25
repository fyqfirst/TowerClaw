"""Lightweight scheduler for timed research cycles (runtime mode C: timed + event triggered)."""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Callable, List, Optional, Tuple

TimeOfDay = Tuple[int, int]


def parse_times(spec: str) -> List[TimeOfDay]:
    result: List[TimeOfDay] = []
    for raw in spec.split(","):
        piece = raw.strip()
        if not piece:
            continue
        parts = piece.split(":")
        if len(parts) != 2:
            raise ValueError("时间格式应为 HH:MM: %s" % piece)
        hour, minute = int(parts[0]), int(parts[1])
        if not (0 <= hour < 24 and 0 <= minute < 60):
            raise ValueError("时间超出范围: %s" % piece)
        pair = (hour, minute)
        if pair not in result:
            result.append(pair)
    if not result:
        raise ValueError("至少需要提供一个运行时间")
    return sorted(result)


def next_run_at(times: List[TimeOfDay], now: datetime) -> datetime:
    candidates: List[datetime] = []
    for hour, minute in times:
        today = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if today > now:
            candidates.append(today)
    if candidates:
        return min(candidates)
    first_hour, first_minute = sorted(times)[0]
    tomorrow = now + timedelta(days=1)
    return tomorrow.replace(hour=first_hour, minute=first_minute, second=0, microsecond=0)


def run_forever(
    callback: Callable[[], None],
    times: List[TimeOfDay],
    now_fn: Callable[[], datetime] = datetime.now,
    sleep_fn: Callable[[float], None] = time.sleep,
    max_iterations: Optional[int] = None,
) -> None:
    iterations = 0
    while max_iterations is None or iterations < max_iterations:
        now = now_fn()
        target = next_run_at(times, now)
        delay = max(0.0, (target - now).total_seconds())
        if delay > 0:
            sleep_fn(delay)
        callback()
        iterations += 1
