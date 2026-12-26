"""Instrument and contract master data (seed universe).

Contracts use real tradable contract codes; continuous series are research-only.
"""
from __future__ import annotations

import sqlite3
from typing import Any, Dict, List

INSTRUMENTS: List[Dict[str, Any]] = [
    {
        "id": "CU", "name": "沪铜", "exchange": "SHFE", "sector": "有色", "chain": "铜产业链",
        "is_financial": 0,
        "contract": {"id": "CU2702", "multiplier": 5.0, "tick_size": 10.0, "expire_date": "2027-02-15",
                      "margin_rate": 0.10, "fee_open": 17.0, "fee_close": 17.0, "fee_close_today": 17.0},
        "synth": {"base": 73500.0, "drift": 0.0006, "vol": 0.012, "phase": 0.4,
                  "base_volume": 80000, "base_oi": 420000},
    },
    {
        "id": "RB", "name": "螺纹钢", "exchange": "SHFE", "sector": "黑色", "chain": "黑色产业链",
        "is_financial": 0,
        "contract": {"id": "RB2705", "multiplier": 10.0, "tick_size": 1.0, "expire_date": "2027-05-15",
                      "margin_rate": 0.09, "fee_open": 4.0, "fee_close": 4.0, "fee_close_today": 4.0},
        "synth": {"base": 3300.0, "drift": -0.0005, "vol": 0.014, "phase": 1.7,
                  "base_volume": 1500000, "base_oi": 1800000},
    },
    {
        "id": "AU", "name": "沪金", "exchange": "SHFE", "sector": "贵金属", "chain": "贵金属",
        "is_financial": 0,
        "contract": {"id": "AU2706", "multiplier": 1000.0, "tick_size": 0.02, "expire_date": "2027-06-15",
                      "margin_rate": 0.10, "fee_open": 10.0, "fee_close": 10.0, "fee_close_today": 10.0},
        "synth": {"base": 620.0, "drift": 0.0004, "vol": 0.009, "phase": 2.6,
                  "base_volume": 200000, "base_oi": 300000},
    },
    {
        "id": "M", "name": "豆粕", "exchange": "DCE", "sector": "农产品", "chain": "农产品",
        "is_financial": 0,
        "contract": {"id": "M2705", "multiplier": 10.0, "tick_size": 1.0, "expire_date": "2027-05-15",
                      "margin_rate": 0.08, "fee_open": 2.0, "fee_close": 2.0, "fee_close_today": 2.0},
        "synth": {"base": 3000.0, "drift": -0.0003, "vol": 0.011, "phase": 3.3,
                  "base_volume": 900000, "base_oi": 1000000},
    },
    {
        "id": "SC", "name": "原油", "exchange": "INE", "sector": "能源化工", "chain": "能化",
        "is_financial": 0,
        "contract": {"id": "SC2702", "multiplier": 1000.0, "tick_size": 0.1, "expire_date": "2027-02-15",
                      "margin_rate": 0.12, "fee_open": 20.0, "fee_close": 20.0, "fee_close_today": 20.0},
        "synth": {"base": 520.0, "drift": 0.0007, "vol": 0.020, "phase": 4.1,
                  "base_volume": 120000, "base_oi": 150000},
    },
    {
        "id": "J", "name": "焦炭", "exchange": "DCE", "sector": "黑色", "chain": "黑色产业链",
        "is_financial": 0,
        "contract": {"id": "J2705", "multiplier": 100.0, "tick_size": 0.5, "expire_date": "2027-05-15",
                      "margin_rate": 0.20, "fee_open": 20.0, "fee_close": 20.0, "fee_close_today": 20.0},
        "synth": {"base": 2100.0, "drift": 0.0, "vol": 0.016, "phase": 0.9,
                  "base_volume": 30000, "base_oi": 45000},
    },
    {
        "id": "IF", "name": "沪深300", "exchange": "CFFEX", "sector": "金融期货", "chain": "股指",
        "is_financial": 1,
        "contract": {"id": "IF2703", "multiplier": 300.0, "tick_size": 0.2, "expire_date": "2027-03-15",
                      "margin_rate": 0.12, "fee_open": 30.0, "fee_close": 30.0, "fee_close_today": 30.0},
        "synth": {"base": 3900.0, "drift": 0.0003, "vol": 0.010, "phase": 5.0,
                  "base_volume": 90000, "base_oi": 120000},
    },
]

INSTRUMENT_MAP = {i["id"]: i for i in INSTRUMENTS}
CONTRACT_TO_INSTRUMENT = {i["contract"]["id"]: i["id"] for i in INSTRUMENTS}


def seed_instruments(conn: sqlite3.Connection) -> None:
    for item in INSTRUMENTS:
        conn.execute(
            "INSERT OR IGNORE INTO instruments (id, name, exchange, sector, chain, is_financial) VALUES (?,?,?,?,?,?)",
            (item["id"], item["name"], item["exchange"], item["sector"], item["chain"], item["is_financial"]),
        )
        c = item["contract"]
        fee_rule = {
            "type": "per_lot", "open": c["fee_open"], "close": c["fee_close"],
            "close_today": c["fee_close_today"],
        }
        conn.execute(
            "INSERT OR IGNORE INTO contracts (id, instrument_id, exchange_code, multiplier, tick_size, list_date, expire_date, is_main, margin_rate, fee_rule, delivery_note) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (c["id"], item["id"], c["id"], c["multiplier"], c["tick_size"],
             "2025-01-01", c["expire_date"], 1, str(c["margin_rate"]),
             __import__("json").dumps(fee_rule, ensure_ascii=False),
             "个人客户交割月前需按规定调整/离场"),
        )
    conn.commit()
