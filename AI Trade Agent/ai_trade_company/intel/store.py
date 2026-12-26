"""Unified intel data store: quotes, daily bars, news, anomalies and daily reports."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from ..db import Database
from .models import Anomaly, DailyBar, NewsItem, Quote

SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS quotes (
      trade_date TEXT NOT NULL, market TEXT NOT NULL, symbol TEXT NOT NULL, name TEXT,
      last REAL, open REAL, high REAL, low REAL, prev_settle REAL,
      volume REAL, open_interest REAL, change_pct REAL, quote_time TEXT,
      source TEXT, fetched_at TEXT,
      PRIMARY KEY (trade_date, market, symbol)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS daily_bars (
      market TEXT NOT NULL, symbol TEXT NOT NULL, trade_date TEXT NOT NULL,
      open REAL, high REAL, low REAL, close REAL, settle REAL,
      volume REAL, open_interest REAL, source TEXT,
      PRIMARY KEY (market, symbol, trade_date)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS news_items (
      id TEXT PRIMARY KEY, title_hash TEXT UNIQUE, source TEXT, source_id TEXT,
      title TEXT, content TEXT, published_at TEXT, symbols TEXT,
      direction_hint TEXT, period_hint TEXT, credibility REAL,
      credibility_label TEXT, is_major INTEGER, url TEXT, fetched_at TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS anomalies (
      id INTEGER PRIMARY KEY AUTOINCREMENT, run_date TEXT NOT NULL,
      market TEXT, symbol TEXT, name TEXT, kind TEXT, severity TEXT,
      summary TEXT, metrics TEXT, observed_at TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS intel_reports (
      run_date TEXT PRIMARY KEY, created_at TEXT, report_path TEXT, summary TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_anomalies_date ON anomalies(run_date)",
    "CREATE INDEX IF NOT EXISTS idx_news_published ON news_items(published_at)",
)


class IntelStore:
    def __init__(self, db: Database):
        self.db = db
        for statement in SCHEMA:
            self.db.execute(statement)

    def upsert_quotes(self, run_date: str, quotes: List[Quote], fetched_at: str) -> None:
        self.db.executemany(
            """
            INSERT OR REPLACE INTO quotes (
              trade_date, market, symbol, name, last, open, high, low, prev_settle,
              volume, open_interest, change_pct, quote_time, source, fetched_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    run_date, q.market, q.symbol, q.name, q.last, q.open, q.high, q.low,
                    q.prev_settle, q.volume, q.open_interest, q.change_pct, q.quote_time,
                    q.source, fetched_at,
                )
                for q in quotes
            ],
        )

    def upsert_bars(self, bars: List[DailyBar], source: str = "sina_daily") -> None:
        self.db.executemany(
            """
            INSERT OR REPLACE INTO daily_bars (
              market, symbol, trade_date, open, high, low, close, settle,
              volume, open_interest, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    b.market, b.symbol, b.trade_date, b.open, b.high, b.low, b.close,
                    b.settle, b.volume, b.open_interest, source,
                )
                for b in bars
            ],
        )

    def get_bars(self, market: str, symbol: str, limit: int = 60) -> List[DailyBar]:
        rows = self.db.query_all(
            """
            SELECT * FROM daily_bars WHERE market = ? AND symbol = ?
            ORDER BY trade_date DESC LIMIT ?
            """,
            (market, symbol, limit),
        )
        bars = [
            DailyBar(
                market=r["market"], symbol=r["symbol"], trade_date=r["trade_date"],
                open=r["open"], high=r["high"], low=r["low"], close=r["close"],
                settle=r["settle"], volume=r["volume"], open_interest=r["open_interest"],
            )
            for r in rows
        ]
        bars.reverse()
        return bars

    def insert_news(self, items: List[NewsItem], fetched_at: str) -> int:
        new_count = 0
        for item in items:
            cur = self.db.execute(
                """
                INSERT OR IGNORE INTO news_items (
                  id, title_hash, source, source_id, title, content, published_at, symbols,
                  direction_hint, period_hint, credibility, credibility_label, is_major,
                  url, fetched_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.id, item.title_hash, item.source, item.source_id, item.title,
                    item.content, item.published_at, json.dumps(item.symbols, ensure_ascii=False),
                    item.direction_hint, item.period_hint, item.credibility,
                    item.credibility_label, 1 if item.is_major else 0, item.url, fetched_at,
                ),
            )
            new_count += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
        return new_count

    def recent_news(self, limit: int = 50) -> List[Dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM news_items ORDER BY published_at DESC LIMIT ?", (limit,)
        )
        result = []
        for row in rows:
            entry = dict(row)
            entry["symbols"] = json.loads(entry["symbols"] or "[]")
            entry["is_major"] = bool(entry["is_major"])
            result.append(entry)
        return result

    def replace_anomalies(self, run_date: str, anomalies: List[Anomaly]) -> None:
        self.db.execute("DELETE FROM anomalies WHERE run_date = ?", (run_date,))
        self.db.executemany(
            """
            INSERT INTO anomalies (
              run_date, market, symbol, name, kind, severity, summary, metrics, observed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    run_date, a.market, a.symbol, a.name, a.kind, a.severity, a.summary,
                    json.dumps(a.metrics, ensure_ascii=False), a.observed_at,
                )
                for a in anomalies
            ],
        )

    def anomalies_for_date(self, run_date: str) -> List[Dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM anomalies WHERE run_date = ? ORDER BY id", (run_date,)
        )
        result = []
        for row in rows:
            entry = dict(row)
            entry["metrics"] = json.loads(entry["metrics"] or "{}")
            result.append(entry)
        return result

    def save_report(self, run_date: str, created_at: str, report_path: str,
                    summary: Dict[str, Any]) -> None:
        self.db.execute(
            """
            INSERT OR REPLACE INTO intel_reports (run_date, created_at, report_path, summary)
            VALUES (?, ?, ?, ?)
            """,
            (run_date, created_at, report_path, json.dumps(summary, ensure_ascii=False)),
        )

    def latest_report(self) -> Optional[Dict[str, Any]]:
        row = self.db.query_one(
            "SELECT * FROM intel_reports ORDER BY run_date DESC LIMIT 1"
        )
        if row is None:
            return None
        entry = dict(row)
        entry["summary"] = json.loads(entry["summary"] or "{}")
        return entry
