#!/usr/bin/env python3
"""Shared helpers for the domestic commodity futures multi-agent trading system (MVP).

All numbers are produced deterministically by Python; no LLM arithmetic.
This module never places live orders.
"""
import json
import math
import os
import sqlite3
import warnings
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
SNAPSHOT_DIR = DATA_DIR / "snapshots"
REVIEW_DIR = DATA_DIR / "reviews"
BACKTEST_DIR = DATA_DIR / "backtests"
LOG_DIR = DATA_DIR / "logs"
DB_PATH = Path(os.environ.get("TRADING_DB", str(DATA_DIR / "trading.db")))

CN_TZ = timezone(timedelta(hours=8))


def ensure_dirs() -> None:
    for d in (DATA_DIR, SNAPSHOT_DIR, REVIEW_DIR, BACKTEST_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)


def shanghai_now() -> datetime:
    return datetime.now(CN_TZ)


def now_iso() -> str:
    return shanghai_now().strftime("%Y-%m-%dT%H:%M:%S+08:00")


def today_str() -> str:
    return shanghai_now().strftime("%Y-%m-%d")


def load_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, default=_json_default)
        f.write("\n")
    os.replace(tmp, path)


def _json_default(o: Any) -> Any:
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    if hasattr(o, "item"):
        try:
            return o.item()
        except Exception:
            pass
    return str(o)


def to_jsonable(obj: Any) -> Any:
    return json.loads(json.dumps(obj, ensure_ascii=False, default=_json_default))


def print_json(obj: Any) -> None:
    print(json.dumps(to_jsonable(obj), ensure_ascii=False, indent=2, default=_json_default))


def load_yaml(path: Path) -> Any:
    import yaml

    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def rules_path() -> Path:
    return Path(os.environ.get("RISK_RULES_PATH", str(CONFIG_DIR / "risk_rules.yaml")))


def load_rules() -> Dict[str, Any]:
    return load_yaml(rules_path())


def load_sectors() -> Dict[str, Any]:
    return load_json(CONFIG_DIR / "sectors.json")


def product_map() -> Dict[str, Dict[str, str]]:
    """Return {ROOT: {name, exchange, sector}} for all 79 commodity products."""
    data = load_sectors()
    out: Dict[str, Dict[str, str]] = {}
    for sector, products in data["sectors"].items():
        for root, meta in products.items():
            out[root] = {
                "name": meta["name"],
                "exchange": meta["exchange"],
                "sector": sector,
            }
    return out


def load_specs() -> Dict[str, Dict[str, float]]:
    data = load_json(CONFIG_DIR / "contract_specs.json")
    return data.get("specs", {})


def get_spec(root: str, rules: Optional[Dict[str, Any]] = None) -> Dict[str, float]:
    specs = load_specs()
    if root in specs:
        return dict(specs[root])
    rules = rules or load_rules()
    return {
        "multiplier": 10.0,
        "tick_size": 1.0,
        "margin_rate": float(rules.get("margin", {}).get("default_margin_rate", 0.12)),
        "fallback": True,
    }


def main_symbol(root: str) -> str:
    return f"{root}0"


def root_from_symbol(symbol: str) -> str:
    s = symbol.strip().upper()
    if s.endswith("0") and not s[-2:].isdigit():
        return s[:-1]
    letters = ""
    for ch in s:
        if ch.isalpha():
            letters += ch
        else:
            break
    return letters


def next_trading_day(date_str: str) -> str:
    """Next weekday after date_str (exchange holidays are not modelled in MVP)."""
    d = datetime.strptime(date_str, "%Y-%m-%d").date()
    d = d + timedelta(days=1)
    while d.weekday() >= 5:
        d = d + timedelta(days=1)
    return d.isoformat()


def delivery_date_from_contract(contract: str) -> Optional[date]:
    """Estimate delivery month 15th from contract code such as RB2705 / AP2701."""
    if not contract:
        return None
    digits = "".join(ch for ch in contract if ch.isdigit())
    if len(digits) < 4:
        return None
    yy = int(digits[-4:-2])
    mm = int(digits[-2:])
    year = 2000 + yy
    if not (1 <= mm <= 12):
        return None
    try:
        return date(year, mm, 15)
    except ValueError:
        return None


def safe_float(x: Any) -> Optional[float]:
    try:
        if x is None:
            return None
        v = float(x)
        if math.isnan(v) or math.isinf(v):
            return None
        return v
    except Exception:
        return None


SCHEMA = """
CREATE TABLE IF NOT EXISTS bars (
    symbol TEXT NOT NULL,
    period TEXT NOT NULL,
    datetime TEXT NOT NULL,
    open REAL, high REAL, low REAL, close REAL,
    volume REAL, open_interest REAL,
    PRIMARY KEY (symbol, period, datetime)
);
CREATE INDEX IF NOT EXISTS idx_bars_period_dt ON bars (period, datetime);

CREATE TABLE IF NOT EXISTS contracts (
    symbol TEXT PRIMARY KEY,
    root TEXT,
    name TEXT,
    exchange TEXT,
    sector TEXT,
    main_contract TEXT,
    multiplier REAL,
    tick_size REAL,
    margin_rate REAL,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    root TEXT,
    sector TEXT,
    direction TEXT NOT NULL,
    lots INTEGER NOT NULL,
    entry_price REAL NOT NULL,
    stop_loss REAL,
    take_profit REAL,
    margin_used REAL,
    opened_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN',
    closed_at TEXT,
    exit_price REAL,
    pnl REAL,
    note TEXT
);

CREATE TABLE IF NOT EXISTS suggestions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trade_date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    root TEXT,
    name TEXT,
    exchange TEXT,
    sector TEXT,
    direction TEXT,
    verdict TEXT,
    entry REAL,
    hard_stop REAL,
    target REAL,
    lots INTEGER,
    confidence TEXT,
    score REAL,
    atr14 REAL,
    margin_required REAL,
    risk_amount REAL,
    risk_pct REAL,
    rr_ratio REAL,
    outcome TEXT,
    exit_price REAL,
    pnl REAL,
    r_multiple REAL,
    reviewed_at TEXT,
    reasons_json TEXT,
    payload_json TEXT,
    created_at TEXT,
    UNIQUE (trade_date, symbol)
);

CREATE TABLE IF NOT EXISTS paper_trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trade_date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    direction TEXT,
    entry REAL,
    exit_price REAL,
    hard_stop REAL,
    target REAL,
    lots INTEGER,
    outcome TEXT,
    pnl REAL,
    r_multiple REAL,
    updated_at TEXT,
    UNIQUE (trade_date, symbol)
);

CREATE TABLE IF NOT EXISTS equity_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    source TEXT NOT NULL,
    ref TEXT NOT NULL UNIQUE,
    pnl REAL NOT NULL,
    note TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def ensure_db() -> None:
    ensure_dirs()
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.executescript(SCHEMA)


@contextmanager
def db():
    ensure_db()
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def initial_equity(rules: Optional[Dict[str, Any]] = None) -> float:
    rules = rules or load_rules()
    return float(rules["account"]["initial_equity"])


def equity_before(conn: sqlite3.Connection, date_str: str, rules: Optional[Dict[str, Any]] = None) -> float:
    """Equity at start of date_str = initial + realized events strictly before date."""
    cur = conn.execute(
        "SELECT COALESCE(SUM(pnl), 0) AS s FROM equity_events WHERE date < ?", (date_str,)
    ).fetchone()
    return initial_equity(rules) + float(cur["s"] or 0.0)


def equity_through(conn: sqlite3.Connection, date_str: str, rules: Optional[Dict[str, Any]] = None) -> float:
    """Equity including realized events dated <= date_str."""
    cur = conn.execute(
        "SELECT COALESCE(SUM(pnl), 0) AS s FROM equity_events WHERE date <= ?", (date_str,)
    ).fetchone()
    return initial_equity(rules) + float(cur["s"] or 0.0)


def latest_bar(conn: sqlite3.Connection, symbol: str, period: str = "daily") -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT * FROM bars WHERE symbol = ? AND period = ? ORDER BY datetime DESC LIMIT 1",
        (symbol, period),
    ).fetchone()
    return dict(row) if row else None


def latest_daily_date(conn: sqlite3.Connection) -> Optional[str]:
    row = conn.execute(
        "SELECT MAX(datetime) AS d FROM bars WHERE period = 'daily'"
    ).fetchone()
    return row["d"] if row and row["d"] else None


def get_contract(conn: sqlite3.Connection, symbol: str) -> Optional[Dict[str, Any]]:
    row = conn.execute("SELECT * FROM contracts WHERE symbol = ?", (symbol,)).fetchone()
    return dict(row) if row else None


def upsert_equity_event(conn: sqlite3.Connection, date_str: str, source: str, ref: str, pnl: float, note: str = "") -> None:
    conn.execute(
        """INSERT INTO equity_events (date, source, ref, pnl, note, created_at)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(ref) DO UPDATE SET date=excluded.date, pnl=excluded.pnl,
               note=excluded.note, created_at=excluded.created_at""",
        (date_str, source, ref, float(pnl), note, now_iso()),
    )


def emit_error(script: str, err: Exception, **extra: Any) -> None:
    out = {"script": script, "ok": False, "error": f"{type(err).__name__}: {err}", "generated_at": now_iso()}
    out.update(extra)
    print_json(out)
