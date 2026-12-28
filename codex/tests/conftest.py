import json
import math
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from futures_ai import common as U  # noqa: E402
from futures_ai import config as C  # noqa: E402
from futures_ai import db as D  # noqa: E402
from futures_ai import market_data as MD  # noqa: E402

PROFILES = {
    "RB": {"base": 3500.0, "drift": 0.0040, "vol": 200000, "oi": 300000, "pattern": "up"},
    "CU": {"base": 70000.0, "drift": 0.0030, "vol": 90000, "oi": 140000, "pattern": "up"},
    "AL": {"base": 20000.0, "drift": 0.0025, "vol": 110000, "oi": 160000, "pattern": "up"},
    "I": {"base": 800.0, "drift": 0.0035, "vol": 130000, "oi": 170000, "pattern": "up"},
    "M": {"base": 3000.0, "drift": -0.0035, "vol": 160000, "oi": 210000, "pattern": "down"},
    "TA": {"base": 5000.0, "drift": -0.0030, "vol": 120000, "oi": 130000, "pattern": "down"},
    "AU": {"base": 600.0, "drift": 0.0020, "vol": 100000, "oi": 100000, "pattern": "up"},
    "SA": {"base": 1500.0, "drift": 0.0000, "vol": 100000, "oi": 120000, "pattern": "chop"},
}


def trading_days(end_date: str, n: int = 80):
    d = datetime.strptime(end_date, "%Y-%m-%d").date()
    days = []
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d.isoformat())
        d -= timedelta(days=1)
    return list(reversed(days))


class Env:
    def __init__(self, tmp_path: Path, monkeypatch):
        self.tmp = tmp_path
        self.monkeypatch = monkeypatch

    def set_now(self, iso: str):
        self.monkeypatch.setenv("FUTURES_NOW", iso)

    def seed_bars(self, end_date: str = "2026-12-25", profiles=None, n: int = 80):
        profiles = profiles or PROFILES
        days = trading_days(end_date, n)
        rows = []
        with D.connect() as conn:
            for root, p in profiles.items():
                sym = U.main_symbol(root)
                prev_close = None
                for i, day in enumerate(days):
                    if p["pattern"] == "chop":
                        close = p["base"] * (1.0 + 0.03 * math.sin(i * 0.9))
                    else:
                        close = p["base"] * ((1.0 + p["drift"]) ** i)
                    open_ = prev_close if prev_close is not None else close * 0.998
                    high = max(open_, close) * 1.004
                    low = min(open_, close) * 0.996
                    vol = p["vol"] * (1.0 + 0.02 * math.sin(i))
                    oi = p["oi"] * (1.0 + 0.001 * i)
                    rows.append({
                        "symbol": sym, "period": "daily", "datetime": day,
                        "open": open_, "high": high, "low": low, "close": close,
                        "volume": vol, "open_interest": oi, "source": "test-fixture",
                    })
                    prev_close = close
                spec = C.get_spec(root)
                contract = root + "2705"
                conn.execute(
                    """INSERT INTO contracts (symbol, root, name, exchange, sector, main_contract, multiplier, tick_size, margin_rate, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(symbol) DO UPDATE SET main_contract=excluded.main_contract""",
                    (sym, root, C.product_map()[root]["name"], C.product_map()[root]["exchange"],
                     C.product_map()[root]["sector"], contract, spec["multiplier"], spec["tick_size"],
                     spec["margin_rate"], C.now_iso()),
                )
            MD.upsert_bars(conn, rows)
        return days

    def seed_intel(self, as_of: str = "2026-12-28T08:30:00+08:00"):
        payload = {
            "script": "intel.refresh_intel", "ok": True, "generated_at": as_of,
            "disclaimer": "test fixture intel",
            "foreign": {"ok": True, "items": [
                {"symbol": "CL", "name": "NYMEX原油", "change_pct": 1.2, "last": 72.5},
                {"symbol": "GC", "name": "COMEX黄金", "change_pct": -0.4, "last": 2100.0},
            ], "errors": []},
            "top_foreign_movers": [
                {"symbol": "CL", "name": "NYMEX原油", "change_pct": 1.2},
                {"symbol": "GC", "name": "COMEX黄金", "change_pct": -0.4},
            ],
            "news": {"ok": True, "source": "SHMET", "items": [
                {"time": as_of[:16].replace("T", " "), "title": "测试资讯标题", "summary": "测试摘要", "source": "SHMET"}
            ]},
            "macro_events": {"ok": True, "date": as_of[:10], "items": [
                {"date": as_of[:10], "time": "09:30", "region": "CN", "event": "测试宏观事件", "importance": 3}
            ]},
            "warnings": [],
        }
        U.save_json(C.snapshots_dir() / "intel_latest.json", payload)
        with D.connect() as conn:
            D.save_snapshot(conn, "intel_latest", payload, as_of=as_of)
        return payload


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("FUTURES_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("FUTURES_DB", raising=False)
    monkeypatch.setenv("FUTURES_NOW", "2026-12-28T09:30:00+08:00")
    monkeypatch.setenv("LLM_MODE", "off")
    e = Env(tmp_path, monkeypatch)
    D.init_db()
    return e
