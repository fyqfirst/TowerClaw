"""Prediction tracking, deterministic evaluation and long-term knowledge base (Phase 5)."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from ..db import Database

HORIZON_DAYS = 5
NEUTRAL_BAND_PCT = 1.0
VALID_STANCES = ("看多", "看空", "中性", "待定")

SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS predictions (
      id TEXT PRIMARY KEY, prediction_date TEXT NOT NULL, created_at TEXT NOT NULL,
      symbol TEXT NOT NULL, stance TEXT NOT NULL, reference_price REAL,
      horizon_days INTEGER NOT NULL, strategy_task_id TEXT, summary TEXT,
      invalidates_if TEXT, status TEXT NOT NULL, evaluated_at TEXT,
      eval_date TEXT, eval_price REAL, actual_return_pct REAL, correct INTEGER,
      error_source TEXT, notes TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS knowledge_entries (
      id TEXT PRIMARY KEY, created_at TEXT NOT NULL, kind TEXT NOT NULL,
      title TEXT NOT NULL, content TEXT NOT NULL, source_task_id TEXT,
      verified INTEGER NOT NULL DEFAULT 0, tags TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_predictions_status ON predictions(status)",
)


class ReviewService:
    def __init__(self, db: Database, clock: Optional[Callable[[], datetime]] = None):
        self.db = db
        self.clock = clock or datetime.now
        for statement in SCHEMA:
            self.db.execute(statement)

    def now_iso(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    def _day_prefix(self, stem: str) -> str:
        return "%s-%s-" % (stem, self.clock().strftime("%Y%m%d"))

    def _next_id(self, table: str, prefix: str) -> str:
        rows = self.db.query_all(
            "SELECT id FROM %s WHERE id LIKE ?" % table, (prefix + "%",)
        )
        max_n = 0
        for row in rows:
            suffix = row["id"][len(prefix):]
            if suffix.isdigit():
                max_n = max(max_n, int(suffix))
        return "%s%03d" % (prefix, max_n + 1)

    def _prediction_exists(self, prediction_date: str, symbol: str) -> bool:
        row = self.db.query_one(
            "SELECT id FROM predictions WHERE prediction_date = ? AND symbol = ?",
            (prediction_date, symbol),
        )
        return row is not None

    def _has_daily_bars(self) -> bool:
        row = self.db.query_one(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'daily_bars'"
        )
        return row is not None

    def _latest_close(self, symbol: str) -> Optional[float]:
        if not self._has_daily_bars():
            return None
        row = self.db.query_one(
            """
            SELECT close FROM daily_bars
            WHERE market = 'domestic' AND symbol = ? ORDER BY trade_date DESC LIMIT 1
            """,
            (symbol,),
        )
        if row is None or not row["close"]:
            return None
        return float(row["close"])

    def record_prediction(
        self,
        prediction_date: str,
        symbol: str,
        stance: str,
        reference_price: Optional[float] = None,
        horizon_days: int = HORIZON_DAYS,
        strategy_task_id: Optional[str] = None,
        summary: str = "",
        invalidates_if: Optional[List[Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        if self._prediction_exists(prediction_date, symbol):
            return None
        if stance not in VALID_STANCES:
            stance = "待定"
        prediction_id = self._next_id("predictions", self._day_prefix("PRD"))
        self.db.execute(
            """
            INSERT INTO predictions (
              id, prediction_date, created_at, symbol, stance, reference_price,
              horizon_days, strategy_task_id, summary, invalidates_if, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
            """,
            (
                prediction_id, prediction_date, self.now_iso(), symbol, stance,
                float(reference_price) if reference_price else None, int(horizon_days),
                strategy_task_id, summary,
                json.dumps(invalidates_if or [], ensure_ascii=False),
            ),
        )
        return self.get_prediction(prediction_id)

    def get_prediction(self, prediction_id: str) -> Optional[Dict[str, Any]]:
        row = self.db.query_one("SELECT * FROM predictions WHERE id = ?", (prediction_id,))
        return self._prediction_from_row(row) if row else None

    @staticmethod
    def _prediction_from_row(row: Any) -> Dict[str, Any]:
        entry = dict(row)
        entry["invalidates_if"] = json.loads(entry["invalidates_if"] or "[]")
        if entry["correct"] is not None:
            entry["correct"] = bool(entry["correct"])
        return entry

    def record_cycle_predictions(
        self,
        prediction_date: str,
        symbols: List[str],
        cross_validation: List[Dict[str, Any]],
        strategy_info: Dict[str, Dict[str, Any]],
        prices: Optional[Dict[str, float]] = None,
    ) -> int:
        prices = prices or {}
        cv_map = {item.get("symbol"): item for item in cross_validation or []}
        recorded = 0
        for symbol in symbols:
            cv = cv_map.get(symbol) or {}
            stance = cv.get("strategy_stance")
            if stance not in VALID_STANCES:
                continue
            info = strategy_info.get(symbol) or {}
            reference_price = prices.get(symbol) or self._latest_close(symbol)
            row = self.record_prediction(
                prediction_date=prediction_date,
                symbol=symbol,
                stance=stance,
                reference_price=reference_price,
                strategy_task_id=info.get("task_id"),
                summary=info.get("summary") or "",
                invalidates_if=info.get("invalidates_if") or [],
            )
            if row is not None:
                recorded += 1
        return recorded

    def evaluate_due(self, as_of_date: Optional[str] = None) -> List[Dict[str, Any]]:
        if not self._has_daily_bars():
            return []
        rows = self.db.query_all(
            "SELECT * FROM predictions WHERE status = 'pending' ORDER BY prediction_date, id"
        )
        evaluations: List[Dict[str, Any]] = []
        for row in rows:
            horizon = int(row["horizon_days"] or HORIZON_DAYS)
            bars = self.db.query_all(
                """
                SELECT trade_date, close FROM daily_bars
                WHERE market = 'domestic' AND symbol = ? AND trade_date > ?
                ORDER BY trade_date LIMIT ?
                """,
                (row["symbol"], row["prediction_date"], horizon),
            )
            if len(bars) < horizon:
                continue
            eval_bar = bars[-1]
            eval_close = float(eval_bar["close"] or 0.0)
            reference = row["reference_price"]
            now = self.now_iso()
            if not reference or float(reference) <= 0 or eval_close <= 0:
                self.db.execute(
                    "UPDATE predictions SET status = 'skipped', evaluated_at = ?, "
                    "notes = ? WHERE id = ?",
                    (now, "缺少参考价或评估价", row["id"]),
                )
                continue
            reference = float(reference)
            return_pct = round((eval_close - reference) / reference * 100.0, 4)
            stance = row["stance"]
            if stance == "看多":
                correct: Optional[bool] = return_pct > 0
                status = "evaluated"
            elif stance == "看空":
                correct = return_pct < 0
                status = "evaluated"
            elif stance == "中性":
                correct = abs(return_pct) <= NEUTRAL_BAND_PCT
                status = "evaluated"
            else:
                correct = None
                status = "not_applicable"
            error_source = (
                "待复盘员分析（数据/逻辑/策略/执行）" if correct is False else None
            )
            self.db.execute(
                """
                UPDATE predictions SET status = ?, evaluated_at = ?, eval_date = ?,
                  eval_price = ?, actual_return_pct = ?, correct = ?, error_source = ?
                WHERE id = ?
                """,
                (
                    status, now, eval_bar["trade_date"], eval_close, return_pct,
                    None if correct is None else (1 if correct else 0),
                    error_source, row["id"],
                ),
            )
            evaluations.append({
                "prediction_id": row["id"],
                "symbol": row["symbol"],
                "stance": stance,
                "prediction_date": row["prediction_date"],
                "reference_price": reference,
                "horizon_days": horizon,
                "eval_date": eval_bar["trade_date"],
                "eval_price": eval_close,
                "actual_return_pct": return_pct,
                "correct": correct,
                "status": status,
                "error_source": error_source,
                "summary": row["summary"],
                "invalidates_if": json.loads(row["invalidates_if"] or "[]"),
            })
        return evaluations

    def list_predictions(self, limit: int = 50) -> List[Dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM predictions ORDER BY prediction_date DESC, id DESC LIMIT ?",
            (limit,),
        )
        return [self._prediction_from_row(row) for row in rows]

    def list_pending_predictions(self) -> List[Dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM predictions WHERE status = 'pending' ORDER BY prediction_date, id"
        )
        return [self._prediction_from_row(row) for row in rows]

    def add_knowledge(
        self,
        kind: str,
        title: str,
        content: str,
        source_task_id: Optional[str] = None,
        verified: bool = False,
        tags: Optional[List[str]] = None,
    ) -> str:
        knowledge_id = self._next_id("knowledge_entries", self._day_prefix("KN"))
        self.db.execute(
            """
            INSERT INTO knowledge_entries (
              id, created_at, kind, title, content, source_task_id, verified, tags
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                knowledge_id, self.now_iso(), kind, title[:80], content,
                source_task_id, 1 if verified else 0,
                json.dumps(tags or [], ensure_ascii=False),
            ),
        )
        return knowledge_id

    def save_review_knowledge(
        self, task_id: str, payload: Dict[str, Any]
    ) -> List[str]:
        ids: List[str] = []
        for kind, key in (("lesson", "lessons"), ("adjustment", "adjustments")):
            items = payload.get(key) or []
            if not isinstance(items, list):
                continue
            for item in items:
                content = (
                    item if isinstance(item, str)
                    else json.dumps(item, ensure_ascii=False)
                )
                content = content.strip()
                if not content:
                    continue
                ids.append(self.add_knowledge(
                    kind=kind, title=content[:40], content=content,
                    source_task_id=task_id, verified=False, tags=[kind, "复盘"],
                ))
        return ids

    def list_knowledge(
        self, limit: int = 50, kind: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        if kind:
            rows = self.db.query_all(
                "SELECT * FROM knowledge_entries WHERE kind = ? "
                "ORDER BY created_at DESC, id DESC LIMIT ?",
                (kind, limit),
            )
        else:
            rows = self.db.query_all(
                "SELECT * FROM knowledge_entries ORDER BY created_at DESC, id DESC LIMIT ?",
                (limit,),
            )
        result = []
        for row in rows:
            entry = dict(row)
            entry["verified"] = bool(entry["verified"])
            entry["tags"] = json.loads(entry["tags"] or "[]")
            result.append(entry)
        return result
