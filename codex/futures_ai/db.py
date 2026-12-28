"""SQLite schema and connection helpers. Single writer, WAL off for portability."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from . import config as C

_INITIALIZED: set = set()


def _key(path: Optional[str] = None) -> str:
    return str(Path(path or str(C.db_path())).resolve())

SCHEMA = """
CREATE TABLE IF NOT EXISTS bars (
    symbol TEXT NOT NULL,
    period TEXT NOT NULL,
    datetime TEXT NOT NULL,
    open REAL, high REAL, low REAL, close REAL,
    volume REAL, open_interest REAL,
    source TEXT,
    fetched_at TEXT,
    PRIMARY KEY (symbol, period, datetime)
);
CREATE INDEX IF NOT EXISTS idx_bars_period_dt ON bars (period, datetime);

CREATE TABLE IF NOT EXISTS contracts (
    symbol TEXT PRIMARY KEY,
    root TEXT, name TEXT, exchange TEXT, sector TEXT,
    main_contract TEXT,
    multiplier REAL, tick_size REAL, margin_rate REAL,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS signals (
    signal_id TEXT PRIMARY KEY,
    trade_date TEXT NOT NULL,
    for_date TEXT,
    symbol TEXT NOT NULL,
    contract TEXT,
    root TEXT, name TEXT, exchange TEXT, sector TEXT,
    direction TEXT,
    verdict TEXT,
    status TEXT,
    strategy TEXT,
    entry REAL, entry_low REAL, entry_high REAL,
    hard_stop REAL, target REAL, lots INTEGER,
    confidence TEXT, score REAL, atr14 REAL,
    price REAL, price_time TEXT, price_source TEXT,
    risk_amount REAL, margin_required REAL, risk_pct REAL, rr_ratio REAL,
    reasons_json TEXT, invalidations_json TEXT, logic TEXT,
    data_status TEXT,
    outcome TEXT, exit_price REAL, pnl REAL, r_multiple REAL,
    created_at TEXT, updated_at TEXT, reviewed_at TEXT, expires_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_signals_date ON signals (trade_date);
CREATE INDEX IF NOT EXISTS idx_signals_status ON signals (status);

CREATE TABLE IF NOT EXISTS trade_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,
    client_msg_id TEXT,
    dedupe_key TEXT,
    event_type TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'manual_declared',
    book TEXT NOT NULL DEFAULT 'manual',
    symbol TEXT NOT NULL,
    contract TEXT,
    root TEXT, sector TEXT,
    direction TEXT,
    lots INTEGER,
    price REAL,
    stop_loss REAL,
    take_profit REAL,
    trade_time TEXT NOT NULL,
    trade_date TEXT NOT NULL,
    signal_id TEXT,
    fee REAL DEFAULT 0,
    realized_pnl REAL,
    note TEXT,
    payload_json TEXT,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_trade_events_date ON trade_events (trade_date);
CREATE INDEX IF NOT EXISTS idx_trade_events_dedupe ON trade_events (dedupe_key);
CREATE UNIQUE INDEX IF NOT EXISTS idx_trade_events_client_msg ON trade_events (client_msg_id) WHERE client_msg_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    contract TEXT,
    root TEXT, sector TEXT,
    direction TEXT NOT NULL,
    lots INTEGER NOT NULL,
    entry_price REAL NOT NULL,
    stop_loss REAL, take_profit REAL,
    margin_used REAL,
    opened_at TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'manual_declared',
    book TEXT NOT NULL DEFAULT 'manual',
    signal_id TEXT,
    status TEXT NOT NULL DEFAULT 'OPEN',
    closed_at TEXT, exit_price REAL, pnl REAL,
    note TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_positions_status ON positions (status);

CREATE TABLE IF NOT EXISTS equity_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    book TEXT NOT NULL DEFAULT 'manual',
    source TEXT NOT NULL,
    ref TEXT NOT NULL UNIQUE,
    pnl REAL NOT NULL DEFAULT 0,
    fee REAL NOT NULL DEFAULT 0,
    note TEXT,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_equity_book_date ON equity_events (book, date);

CREATE TABLE IF NOT EXISTS paper_trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trade_date TEXT NOT NULL,
    signal_id TEXT,
    symbol TEXT,
    direction TEXT,
    entry REAL, exit_price REAL,
    hard_stop REAL, target REAL,
    lots INTEGER,
    outcome TEXT, pnl REAL, r_multiple REAL,
    updated_at TEXT,
    UNIQUE (trade_date, signal_id)
);

CREATE TABLE IF NOT EXISTS reviews (
    trade_date TEXT PRIMARY KEY,
    md_path TEXT,
    json_path TEXT,
    summary_json TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    run_key TEXT,
    started_at TEXT,
    finished_at TEXT,
    ok INTEGER,
    summary_json TEXT,
    error TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    actor TEXT,
    action TEXT,
    target TEXT,
    detail_json TEXT,
    prev_hash TEXT,
    hash TEXT
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    intent TEXT,
    meta_json TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS snapshots (
    key TEXT PRIMARY KEY,
    as_of TEXT,
    payload_json TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def _ro(path: Optional[str] = None) -> sqlite3.Connection:
    p = path or str(C.db_path())
    conn = sqlite3.connect(p, timeout=20.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=20000")
    return conn


def init_db(path: Optional[str] = None) -> None:
    C.ensure_dirs()
    p = path or str(C.db_path())
    conn = sqlite3.connect(p, timeout=20.0)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()
    _INITIALIZED.add(_key(p))


@contextmanager
def connect(path: Optional[str] = None) -> Iterator[sqlite3.Connection]:
    p = path or str(C.db_path())
    if _key(p) not in _INITIALIZED:
        init_db(p)
    conn = _ro(p)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def query_all(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def query_one(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row else None


def get_meta(conn: sqlite3.Connection, key: str, default: Optional[str] = None) -> Optional[str]:
    row = query_one(conn, "SELECT value FROM meta WHERE key = ?", (key,))
    return row["value"] if row else default


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def save_snapshot(conn: sqlite3.Connection, key: str, payload: Any, as_of: Optional[str] = None) -> None:
    import json

    from .common import to_jsonable

    conn.execute(
        "INSERT INTO snapshots (key, as_of, payload_json, created_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(key) DO UPDATE SET as_of=excluded.as_of, payload_json=excluded.payload_json, created_at=excluded.created_at",
        (key, as_of, json.dumps(to_jsonable(payload), ensure_ascii=False), C.now_iso()),
    )


def load_snapshot(conn: sqlite3.Connection, key: str) -> Optional[Dict[str, Any]]:
    import json

    row = query_one(conn, "SELECT * FROM snapshots WHERE key = ?", (key,))
    if not row:
        return None
    try:
        payload = json.loads(row["payload_json"]) if row["payload_json"] else None
    except Exception:
        payload = None
    return {"key": key, "as_of": row["as_of"], "payload": payload, "created_at": row["created_at"]}
