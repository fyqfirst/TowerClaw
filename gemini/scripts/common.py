"""共享基础设施：配置、路径、SQLite、交易日历、快照、合约解析。"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

ROOT = Path(__file__).resolve().parent.parent
# macOS 系统代理会导致 requests 访问部分行情域名超时，统一直连（不影响 curl/浏览器）
os.environ.setdefault("NO_PROXY", "*")
os.environ.setdefault("no_proxy", "*")
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
SNAPSHOT_DIR = DATA_DIR / "snapshots"
REVIEW_DIR = DATA_DIR / "reviews"
LOG_DIR = ROOT / "logs"
DB_PATH = DATA_DIR / "trading.db"
CN_TZ = ZoneInfo("Asia/Shanghai")


def now_cn() -> datetime:
    return datetime.now(CN_TZ)


def today_cn() -> date:
    return now_cn().date()


def load_env() -> dict:
    env_path = ROOT / ".env"
    values: dict[str, str] = {}
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            values[k] = v
            os.environ.setdefault(k, v)
    return values


def load_yaml(rel_path: str | Path) -> dict:
    path = Path(rel_path)
    if not path.is_absolute():
        path = ROOT / path
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_settings() -> dict:
    return load_yaml("config/settings.yaml")


def load_risk_rules() -> dict:
    return load_yaml("config/risk_rules.yaml")


def load_universe() -> dict:
    data = load_yaml("config/universe.yaml")
    products = data.get("products", [])
    by_product: dict[str, dict] = {}
    for p in products:
        item = dict(p)
        item["product"] = str(item["product"])
        by_product[item["product"].lower()] = item
    return {"products": products, "by_product": by_product}


def get_conn() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS market_snapshot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    trade_date TEXT,
    session TEXT,
    source TEXT,
    product TEXT,
    exchange TEXT,
    symbol TEXT,
    name TEXT,
    sector TEXT,
    last_price REAL,
    pre_close REAL,
    change_pct REAL,
    volume REAL,
    open_interest REAL,
    bid_price REAL,
    ask_price REAL,
    open REAL,
    high REAL,
    low REAL,
    settlement REAL,
    multiplier REAL,
    tick_size REAL,
    margin_ratio REAL,
    UNIQUE(ts, product)
);
CREATE INDEX IF NOT EXISTS idx_market_ts ON market_snapshot(ts);
CREATE TABLE IF NOT EXISTS kline_cache (
    product TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    ts TEXT NOT NULL,
    open REAL,
    high REAL,
    low REAL,
    close REAL,
    volume REAL,
    open_interest REAL,
    PRIMARY KEY (product, timeframe, ts)
);
CREATE TABLE IF NOT EXISTS signals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT,
    trade_date TEXT,
    session TEXT,
    source TEXT,
    symbol TEXT,
    product TEXT,
    exchange TEXT,
    name TEXT,
    sector TEXT,
    direction TEXT,
    score REAL,
    last_price REAL,
    atr REAL,
    atr_pct REAL,
    stop_price REAL,
    target_price REAL,
    entry_low REAL,
    entry_high REAL,
    volume REAL,
    open_interest REAL,
    multiplier REAL,
    tick_size REAL,
    margin_ratio REAL,
    reason TEXT,
    flags TEXT,
    risk_status TEXT DEFAULT 'pending',
    risk_reason TEXT,
    suggested_lots INTEGER,
    margin_estimate REAL,
    risk_amount REAL,
    risk_pct REAL,
    card_md TEXT
);
CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT,
    product TEXT,
    exchange TEXT,
    name TEXT,
    direction TEXT,
    lots INTEGER,
    entry_price REAL,
    stop_price REAL,
    target_price REAL,
    opened_at TEXT,
    status TEXT DEFAULT 'open',
    closed_at TEXT,
    exit_price REAL,
    pnl REAL,
    fee REAL,
    margin_estimate REAL,
    multiplier REAL,
    note TEXT,
    source TEXT DEFAULT 'manual'
);
CREATE TABLE IF NOT EXISTS account (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT,
    balance REAL,
    equity REAL,
    realized_pnl REAL,
    unrealized_pnl REAL,
    note TEXT
);
CREATE TABLE IF NOT EXISTS trades_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT,
    raw_text TEXT,
    action TEXT,
    symbol TEXT,
    direction TEXT,
    lots INTEGER,
    price REAL,
    position_id INTEGER,
    result_json TEXT
);
CREATE TABLE IF NOT EXISTS calendar (
    trade_date TEXT PRIMARY KEY,
    is_open INTEGER
);
CREATE TABLE IF NOT EXISTS intel (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT,
    trade_date TEXT,
    session TEXT,
    category TEXT,
    title TEXT,
    content TEXT,
    source TEXT
);
"""


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


# ---------------- 快照 ----------------

def _snapshot_paths(name: str, slot: str | None, session: str | None) -> list[Path]:
    day_dir = SNAPSHOT_DIR / today_cn().isoformat()
    day_dir.mkdir(parents=True, exist_ok=True)
    prefix = "_".join(x for x in [slot, session] if x)
    dated = day_dir / (f"{prefix}_{name}.json" if prefix else f"{name}.json")
    return [dated, SNAPSHOT_DIR / f"latest_{name}.json"]


def write_snapshot(name: str, data: dict | list, slot: str | None = None, session: str | None = None) -> Path:
    paths = _snapshot_paths(name, slot, session)
    text = json.dumps(data, ensure_ascii=False, indent=2, default=str)
    for p in paths:
        p.write_text(text, encoding="utf-8")
    return paths[0]


def read_snapshot(name: str) -> dict | list | None:
    latest = SNAPSHOT_DIR / f"latest_{name}.json"
    if latest.exists():
        return json.loads(latest.read_text(encoding="utf-8"))
    return None


def write_text_snapshot(name: str, text: str, slot: str | None = None, session: str | None = None) -> Path:
    paths = _snapshot_paths(name, slot, session)
    paths[0] = paths[0].with_suffix(".md")
    paths[1] = paths[1].with_suffix(".md")
    for p in paths:
        p.write_text(text, encoding="utf-8")
    return paths[0]


def atomic_write_latest_md(name: str, text: str) -> Path:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    p = SNAPSHOT_DIR / f"latest_{name}.md"
    p.write_text(text, encoding="utf-8")
    return p


# ---------------- 日志 ----------------

def log(msg: str, level: str = "INFO") -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    ts = now_cn().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] [{level}] {msg}"
    print(line if level in ("INFO", "WARN", "ERROR") else f"[{ts}] {msg}")
    with open(LOG_DIR / "pipeline.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ---------------- 交易日历 ----------------

def _load_calendar_from_db(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT trade_date FROM calendar WHERE is_open=1").fetchall()
    return {r[0] for r in rows}


def refresh_calendar(conn: sqlite3.Connection) -> set[str]:
    dates: set[str] = set()
    try:
        import akshare as ak
        df = ak.tool_trade_date_hist_sina()
        col = "trade_date" if "trade_date" in df.columns else df.columns[0]
        for v in df[col].tolist():
            dates.add(str(v)[:10])
        if dates:
            conn.executemany(
                "INSERT OR REPLACE INTO calendar(trade_date, is_open) VALUES (?, 1)",
                [(d,) for d in sorted(dates)],
            )
            conn.commit()
    except Exception:
        pass
    return dates


def is_trading_day(d: date | None = None) -> tuple[bool, str]:
    d = d or today_cn()
    key = d.isoformat()
    conn = get_conn()
    cached = _load_calendar_from_db(conn)
    if not cached:
        cached = refresh_calendar(conn)
    if cached:
        if key in cached:
            return True, "calendar"
        if d.year >= 2005:
            # akshare 日历覆盖范围外或当年未发布时，按周末/节假日兜底
            if d.weekday() >= 5:
                return False, "weekend"
            settings = load_settings()
            if key in set(settings.get("holidays") or []):
                return False, "holiday"
            return True, "fallback"
    if d.weekday() >= 5:
        return False, "weekend"
    settings = load_settings()
    if key in set(settings.get("holidays") or []):
        return False, "holiday"
    return True, "fallback"


# ---------------- 合约解析 ----------------

def parse_symbol(symbol: str, universe: dict | None = None) -> dict:
    universe = universe or load_universe()
    raw = str(symbol).strip().upper()
    m = re.match(r"^([A-Z]+)(\d{3,4})$", raw)
    if not m:
        prod = raw.lower()
        info = universe["by_product"].get(prod)
        if not info:
            raise ValueError(f"无法识别的合约代码: {symbol}")
        return {**info, "symbol": raw}
    prod_raw = m.group(1).lower()
    info = universe["by_product"].get(prod_raw)
    if not info:
        raise ValueError(f"未收录的品种: {prod_raw}")
    return {**info, "symbol": raw}


def contract_month(symbol: str) -> tuple[int, int] | None:
    m = re.search(r"(\d{3,4})$", str(symbol).strip())
    if not m:
        return None
    digits = m.group(1)
    today = today_cn()
    if len(digits) == 4:
        yy, mm = int(digits[:2]), int(digits[2:])
        return 2000 + yy, mm
    y, mm = int(digits[0]), int(digits[1:])
    candidates = []
    for decade in (2020, 2030):
        yr = decade + y
        try:
            dt = date(yr, mm, 1)
        except ValueError:
            continue
        candidates.append(dt)
    if not candidates:
        return None
    # 选择距离今天最近且不过早过期(6个月前)的年份
    valid = [c for c in candidates if c >= date(today.year - 1, today.month, 1)]
    chosen = min(valid or candidates, key=lambda c: abs((c - today).days))
    return chosen.year, chosen.month


def is_near_delivery(symbol: str, avoid_days: int, today: date | None = None) -> tuple[bool, str]:
    today = today or today_cn()
    ym = contract_month(symbol)
    if ym is None:
        return False, "未知交割月"
    first = date(ym[0], ym[1], 1)
    days_left = (first - today).days
    if days_left <= avoid_days:
        return True, f"临近交割月 {ym[0]}-{ym[1]:02d} (剩余 {days_left} 天 <= {avoid_days})"
    return False, ""


# ---------------- 账户与持仓 ----------------

def get_equity(conn: sqlite3.Connection, settings: dict | None = None) -> tuple[float, float, float]:
    """返回 (权益, 已实现盈亏, 占用保证金估算)。权益 = 初始资金 + 已实现盈亏。"""
    settings = settings or load_settings()
    initial = float(settings["account"]["initial_equity"])
    row = conn.execute("SELECT COALESCE(SUM(pnl),0) FROM positions WHERE status='closed'").fetchone()
    realized = float(row[0] or 0)
    row2 = conn.execute(
        "SELECT COALESCE(SUM(margin_estimate),0) FROM positions WHERE status='open'"
    ).fetchone()
    used_margin = float(row2[0] or 0)
    return initial + realized, realized, used_margin


def get_open_positions(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM positions WHERE status='open' ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def latest_market(conn: sqlite3.Connection) -> list[dict]:
    row = conn.execute("SELECT MAX(ts) FROM market_snapshot").fetchone()
    if not row or not row[0]:
        return []
    rows = conn.execute("SELECT * FROM market_snapshot WHERE ts=? ORDER BY product", (row[0],)).fetchall()
    return [dict(r) for r in rows]


def session_by_time(dt: datetime | None = None) -> str:
    dt = dt or now_cn()
    return "day" if dt.hour < 15 else "night"
