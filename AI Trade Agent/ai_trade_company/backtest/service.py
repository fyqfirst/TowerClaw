"""Strategy registry, versioning and reproducible backtest records."""
from __future__ import annotations

import hashlib
import json
import statistics
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from ..db import Database
from .engine import (
    DEFAULT_PARAMS,
    ENGINE_VERSION,
    ROLL_GAP_PCT,
    normalize_bars,
    run_backtest_engine,
)

DEFAULT_STRATEGY_NAME = "主连20日突破趋势策略"

SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS strategies (
      id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, kind TEXT NOT NULL,
      current_version INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS strategy_versions (
      strategy_id TEXT NOT NULL, version INTEGER NOT NULL, params_json TEXT NOT NULL,
      code_version TEXT NOT NULL, checksum TEXT NOT NULL, created_at TEXT NOT NULL,
      PRIMARY KEY (strategy_id, version)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS backtest_runs (
      run_id TEXT PRIMARY KEY, strategy_id TEXT NOT NULL, version INTEGER NOT NULL,
      symbol TEXT NOT NULL, data_start TEXT, data_end TEXT, bars_count INTEGER,
      params_json TEXT, costs_json TEXT, oos_ratio REAL,
      metrics_json TEXT, is_json TEXT, oos_json TEXT, sensitivity_json TEXT,
      regime_json TEXT, checks_json TEXT, flags_json TEXT, trades_json TEXT,
      bars_json TEXT, bars_hash TEXT, checksum TEXT, result_hash TEXT,
      engine_version TEXT, created_at TEXT, notes TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_runs_strategy ON backtest_runs(strategy_id)",
)


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def params_checksum(params: Dict[str, Any], code_version: str = ENGINE_VERSION) -> str:
    return _sha1(_dumps({"params": params, "engine": code_version}))


class BacktestService:
    def __init__(self, db: Database, clock: Optional[Callable[[], datetime]] = None):
        self.db = db
        self.clock = clock or datetime.now
        for statement in SCHEMA:
            self.db.execute(statement)

    def now_iso(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    def _day_prefix(self, stem: str) -> str:
        return "%s-%s-" % (stem, self.clock().strftime("%Y%m%d"))

    def _next_id(self, table: str, column: str, prefix: str) -> str:
        rows = self.db.query_all(
            "SELECT %s AS id FROM %s WHERE %s LIKE ?" % (column, table, column),
            (prefix + "%",),
        )
        max_n = 0
        for row in rows:
            suffix = row["id"][len(prefix):]
            if suffix.isdigit():
                max_n = max(max_n, int(suffix))
        return "%s%03d" % (prefix, max_n + 1)

    def register_strategy(
        self, name: str, params: Optional[Dict[str, Any]] = None,
        kind: str = "technical_breakout",
    ) -> Dict[str, Any]:
        params = dict(DEFAULT_PARAMS, **(params or {}))
        row = self.db.query_one("SELECT * FROM strategies WHERE name = ?", (name,))
        if row is not None:
            strategy = self.get_strategy(row["id"])
            current = self._version_params(strategy["id"], strategy["current_version"])
            if params != current:
                self.add_version(strategy["id"], params)
                strategy = self.get_strategy(strategy["id"])
            return strategy
        now = self.now_iso()
        strategy_id = self._next_id("strategies", "id", self._day_prefix("STR"))
        self.db.execute(
            """
            INSERT INTO strategies (id, name, kind, current_version, created_at, updated_at)
            VALUES (?, ?, ?, 1, ?, ?)
            """,
            (strategy_id, name, kind, now, now),
        )
        checksum = params_checksum(params)
        self.db.execute(
            """
            INSERT INTO strategy_versions (
              strategy_id, version, params_json, code_version, checksum, created_at
            ) VALUES (?, 1, ?, ?, ?, ?)
            """,
            (strategy_id, _dumps(params), ENGINE_VERSION, checksum, now),
        )
        return self.get_strategy(strategy_id)

    def ensure_default_strategy(self) -> Dict[str, Any]:
        return self.register_strategy(DEFAULT_STRATEGY_NAME, dict(DEFAULT_PARAMS))

    def add_version(self, strategy_id: str, params: Dict[str, Any]) -> Dict[str, Any]:
        strategy = self.get_strategy(strategy_id)
        if strategy is None:
            raise ValueError("策略不存在: %s" % strategy_id)
        merged = dict(DEFAULT_PARAMS, **(params or {}))
        current = self._version_params(strategy_id, strategy["current_version"])
        if merged == current:
            return {"strategy_id": strategy_id, "version": strategy["current_version"],
                    "params": current, "checksum": params_checksum(current)}
        row = self.db.query_one(
            "SELECT MAX(version) AS v FROM strategy_versions WHERE strategy_id = ?",
            (strategy_id,),
        )
        new_version = int(row["v"] or 0) + 1
        now = self.now_iso()
        checksum = params_checksum(merged)
        self.db.execute(
            """
            INSERT INTO strategy_versions (
              strategy_id, version, params_json, code_version, checksum, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (strategy_id, new_version, _dumps(merged), ENGINE_VERSION, checksum, now),
        )
        self.db.execute(
            "UPDATE strategies SET current_version = ?, updated_at = ? WHERE id = ?",
            (new_version, now, strategy_id),
        )
        return {"strategy_id": strategy_id, "version": new_version, "params": merged,
                "checksum": checksum}

    def _version_params(self, strategy_id: str, version: int) -> Dict[str, Any]:
        row = self.db.query_one(
            "SELECT params_json FROM strategy_versions WHERE strategy_id = ? AND version = ?",
            (strategy_id, version),
        )
        if row is None:
            raise ValueError("策略版本不存在: %s v%s" % (strategy_id, version))
        return json.loads(row["params_json"])

    def _version_checksum(self, strategy_id: str, version: int) -> str:
        row = self.db.query_one(
            "SELECT checksum FROM strategy_versions WHERE strategy_id = ? AND version = ?",
            (strategy_id, version),
        )
        return row["checksum"] if row else ""

    def get_strategy(self, strategy_id: str) -> Optional[Dict[str, Any]]:
        row = self.db.query_one("SELECT * FROM strategies WHERE id = ?", (strategy_id,))
        if row is None:
            return None
        strategy = dict(row)
        strategy["params"] = self._version_params(strategy_id, strategy["current_version"])
        strategy["checksum"] = self._version_checksum(strategy_id, strategy["current_version"])
        return strategy

    def list_strategies(self) -> List[Dict[str, Any]]:
        rows = self.db.query_all("SELECT id FROM strategies ORDER BY created_at, id")
        return [self.get_strategy(row["id"]) for row in rows]

    def list_versions(self, strategy_id: str) -> List[Dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM strategy_versions WHERE strategy_id = ? ORDER BY version",
            (strategy_id,),
        )
        return [
            {
                "strategy_id": r["strategy_id"], "version": r["version"],
                "params": json.loads(r["params_json"]), "code_version": r["code_version"],
                "checksum": r["checksum"], "created_at": r["created_at"],
            }
            for r in rows
        ]

    def _compute(
        self,
        bars: List[Dict[str, Any]],
        params: Dict[str, Any],
        oos_ratio: float,
        costs: Dict[str, float],
    ) -> Dict[str, Any]:
        full = run_backtest_engine(bars, params, costs)
        split_index = max(1, int(len(bars) * (1.0 - oos_ratio)))
        is_bars = bars[:split_index]
        oos_bars = bars[split_index:]
        is_result = run_backtest_engine(is_bars, params, costs)
        oos_result = (
            run_backtest_engine(oos_bars, params, costs)
            if len(oos_bars) >= 5
            else {"metrics": None, "trades": [], "diagnostics": {"bars": len(oos_bars)}}
        )
        sensitivity = self._sensitivity(is_bars, params, costs)
        regime = self._regime(full["trades"], bars)
        diagnostics = full["diagnostics"]
        checks = {
            "engine_version": ENGINE_VERSION,
            "no_lookahead": True,
            "signal_execution": "close_t -> open_t+1",
            "roll_gap_pct": ROLL_GAP_PCT,
            "roll_days": diagnostics["roll_days"],
            "limit_lock_skips": diagnostics["limit_lock_skips"],
            "liquidity_skips": diagnostics["liquidity_skips"],
            "allow_short": bool(params.get("allow_short", True)),
            "fee_rate": float(costs.get("fee_rate", 0.0)),
            "slippage_rate": float(costs.get("slippage_rate", 0.0)),
        }
        is_net = is_result["metrics"]["total_net_pnl"]
        oos_metrics = oos_result["metrics"]
        oos_net = oos_metrics["total_net_pnl"] if oos_metrics else 0.0
        flags = {
            "insufficient_data": len(bars) < 40,
            "low_sample": full["metrics"]["trades"] < 5,
            "overfit_warning": bool(is_net > 0 and oos_metrics is not None and oos_net <= 0),
            "oos_positive": bool(oos_metrics is not None and oos_net > 0),
            "sensitivity_stable": bool(sensitivity.get("positive_ratio", 0.0) >= 0.6),
        }
        payload = {
            "metrics": full["metrics"],
            "is_metrics": is_result["metrics"],
            "oos_metrics": oos_metrics,
            "sensitivity": sensitivity,
            "regime": regime,
            "trades": full["trades"],
        }
        return {
            "metrics": full["metrics"],
            "is_metrics": is_result["metrics"],
            "oos_metrics": oos_metrics,
            "sensitivity": sensitivity,
            "regime": regime,
            "checks": checks,
            "flags": flags,
            "trades": full["trades"],
            "result_hash": _sha1(_dumps(payload)),
            "split": {"is_bars": len(is_bars), "oos_bars": len(oos_bars)},
        }

    def _sensitivity(
        self, bars: List[Dict[str, Any]], params: Dict[str, Any], costs: Dict[str, float]
    ) -> Dict[str, Any]:
        base = dict(params)
        lookback = int(base.get("lookback_entry", 20))
        stop_pct = float(base.get("stop_pct", 1.5))
        target_rr = float(base.get("target_rr", 2.0))
        lookbacks: List[int] = []
        for delta in (-5, 0, 5):
            value = max(2, lookback + delta)
            if value not in lookbacks:
                lookbacks.append(value)
        rr_values = sorted(set([max(1.0, round(target_rr * 0.8, 4)), target_rr,
                                round(target_rr * 1.2, 4)]))
        stop_values = [round(stop_pct * 0.8, 4), stop_pct, round(stop_pct * 1.2, 4)]
        net_pnls: List[float] = []
        for lookback_value in lookbacks:
            if lookback_value >= len(bars):
                continue
            for stop_value in stop_values:
                for rr_value in rr_values:
                    trial = dict(base)
                    trial["lookback_entry"] = lookback_value
                    trial["stop_pct"] = stop_value
                    trial["target_rr"] = rr_value
                    result = run_backtest_engine(bars, trial, costs)
                    net_pnls.append(float(result["metrics"]["total_net_pnl"]))
        if not net_pnls:
            return {"grid_size": 0, "positive_ratio": 0.0, "min_net_pnl": 0.0,
                    "max_net_pnl": 0.0, "median_net_pnl": 0.0, "stable": False}
        positives = sum(1 for pnl in net_pnls if pnl > 0)
        return {
            "grid_size": len(net_pnls),
            "positive_ratio": round(positives / len(net_pnls), 4),
            "min_net_pnl": round(min(net_pnls), 4),
            "max_net_pnl": round(max(net_pnls), 4),
            "median_net_pnl": round(statistics.median(net_pnls), 4),
            "stable": positives / len(net_pnls) >= 0.6,
        }

    def _regime(
        self, trades: List[Dict[str, Any]], bars: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        closes = [float(b["close"]) for b in bars]
        regime_by_date: Dict[str, str] = {}
        for index, bar in enumerate(bars):
            if index < 19:
                regime_by_date[bar["trade_date"]] = "range"
                continue
            ma20 = sum(closes[index - 19:index + 1]) / 20.0
            if closes[index] > ma20 * 1.005:
                regime_by_date[bar["trade_date"]] = "uptrend"
            elif closes[index] < ma20 * 0.995:
                regime_by_date[bar["trade_date"]] = "downtrend"
            else:
                regime_by_date[bar["trade_date"]] = "range"
        buckets: Dict[str, Dict[str, float]] = {
            "uptrend": {"trades": 0, "wins": 0, "net_pnl": 0.0},
            "downtrend": {"trades": 0, "wins": 0, "net_pnl": 0.0},
            "range": {"trades": 0, "wins": 0, "net_pnl": 0.0},
        }
        for trade in trades:
            regime = regime_by_date.get(trade["entry_date"], "range")
            bucket = buckets[regime]
            bucket["trades"] += 1
            bucket["wins"] += 1 if float(trade["net_pnl"]) > 0 else 0
            bucket["net_pnl"] += float(trade["net_pnl"])
        return {
            key: {
                "trades": int(value["trades"]),
                "net_pnl": round(value["net_pnl"], 4),
                "win_rate": round(value["wins"] / value["trades"], 4)
                if value["trades"] else 0.0,
            }
            for key, value in buckets.items()
        }

    def run_backtest(
        self,
        symbol: str = "RB",
        bars: Optional[List[Any]] = None,
        strategy_id: Optional[str] = None,
        params: Optional[Dict[str, Any]] = None,
        oos_ratio: float = 0.3,
        costs: Optional[Dict[str, float]] = None,
        notes: str = "",
    ) -> Dict[str, Any]:
        if strategy_id is None:
            strategy = self.ensure_default_strategy()
        else:
            strategy = self.get_strategy(strategy_id)
            if strategy is None:
                raise ValueError("策略不存在: %s" % strategy_id)
        current_version = strategy["current_version"]
        current_params = self._version_params(strategy["id"], current_version)
        if params is not None:
            merged = dict(DEFAULT_PARAMS, **params)
            if merged == current_params:
                version = current_version
            else:
                version = self.add_version(strategy["id"], merged)["version"]
        else:
            version = current_version
        params_used = self._version_params(strategy["id"], version)
        version_checksum = self._version_checksum(strategy["id"], version)

        if bars is None:
            has_table = self.db.query_one(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'daily_bars'"
            )
            if has_table is None:
                bars = []
            else:
                rows = self.db.query_all(
                    """
                    SELECT trade_date, open, high, low, close, volume FROM daily_bars
                    WHERE market = 'domestic' AND symbol = ? ORDER BY trade_date
                    """,
                    (symbol,),
                )
                bars = [dict(row) for row in rows]
        normalized = normalize_bars(bars)
        if not normalized:
            raise ValueError("缺少 %s 的历史日线，请先运行 intel 采集行情" % symbol)

        costs_used = {"fee_rate": 0.0, "slippage_rate": 0.0}
        costs_used.update(costs or {})
        oos_ratio = float(oos_ratio)
        if not (0.0 < oos_ratio < 0.9):
            raise ValueError("oos_ratio 必须在 0 与 0.9 之间")

        bundle = self._compute(normalized, params_used, oos_ratio, costs_used)
        bars_json = _dumps(normalized)
        bars_hash = _sha1(bars_json)
        checksum = _sha1("%s|%s|%s|%s" % (version_checksum, bars_hash, oos_ratio,
                                         _dumps(costs_used)))
        run_id = self._next_id("backtest_runs", "run_id", self._day_prefix("BTR"))
        now = self.now_iso()
        self.db.execute(
            """
            INSERT INTO backtest_runs (
              run_id, strategy_id, version, symbol, data_start, data_end, bars_count,
              params_json, costs_json, oos_ratio, metrics_json, is_json, oos_json,
              sensitivity_json, regime_json, checks_json, flags_json, trades_json,
              bars_json, bars_hash, checksum, result_hash, engine_version,
              created_at, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id, strategy["id"], version, symbol,
                normalized[0]["trade_date"], normalized[-1]["trade_date"],
                len(normalized), _dumps(params_used), _dumps(costs_used), oos_ratio,
                _dumps(bundle["metrics"]), _dumps(bundle["is_metrics"]),
                _dumps(bundle["oos_metrics"]), _dumps(bundle["sensitivity"]),
                _dumps(bundle["regime"]), _dumps(bundle["checks"]),
                _dumps(bundle["flags"]), _dumps(bundle["trades"]), bars_json,
                bars_hash, checksum, bundle["result_hash"], ENGINE_VERSION, now, notes,
            ),
        )
        return {
            "run_id": run_id,
            "strategy_id": strategy["id"],
            "strategy_name": strategy["name"],
            "version": version,
            "symbol": symbol,
            "bars_count": len(normalized),
            "data_start": normalized[0]["trade_date"],
            "data_end": normalized[-1]["trade_date"],
            "params": params_used,
            "costs": costs_used,
            "oos_ratio": oos_ratio,
            "split": bundle["split"],
            "metrics": bundle["metrics"],
            "is_metrics": bundle["is_metrics"],
            "oos_metrics": bundle["oos_metrics"],
            "sensitivity": bundle["sensitivity"],
            "regime": bundle["regime"],
            "checks": bundle["checks"],
            "flags": bundle["flags"],
            "bars_hash": bars_hash,
            "checksum": checksum,
            "result_hash": bundle["result_hash"],
            "engine_version": ENGINE_VERSION,
            "created_at": now,
            "notes": notes,
        }

    def _run_row(self, run_id: str) -> Optional[Any]:
        return self.db.query_one("SELECT * FROM backtest_runs WHERE run_id = ?", (run_id,))

    def get_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        row = self._run_row(run_id)
        if row is None:
            return None
        return {
            "run_id": row["run_id"],
            "strategy_id": row["strategy_id"],
            "version": row["version"],
            "symbol": row["symbol"],
            "data_start": row["data_start"],
            "data_end": row["data_end"],
            "bars_count": row["bars_count"],
            "params": json.loads(row["params_json"]),
            "costs": json.loads(row["costs_json"]),
            "oos_ratio": row["oos_ratio"],
            "metrics": json.loads(row["metrics_json"]),
            "is_metrics": json.loads(row["is_json"]),
            "oos_metrics": json.loads(row["oos_json"]),
            "sensitivity": json.loads(row["sensitivity_json"]),
            "regime": json.loads(row["regime_json"]),
            "checks": json.loads(row["checks_json"]),
            "flags": json.loads(row["flags_json"]),
            "trades": json.loads(row["trades_json"] or "[]"),
            "bars_hash": row["bars_hash"],
            "checksum": row["checksum"],
            "result_hash": row["result_hash"],
            "engine_version": row["engine_version"],
            "created_at": row["created_at"],
            "notes": row["notes"],
        }

    def list_runs(self, strategy_id: Optional[str] = None,
                  limit: int = 20) -> List[Dict[str, Any]]:
        if strategy_id:
            rows = self.db.query_all(
                """
                SELECT run_id FROM backtest_runs WHERE strategy_id = ?
                ORDER BY created_at DESC, run_id DESC LIMIT ?
                """,
                (strategy_id, limit),
            )
        else:
            rows = self.db.query_all(
                "SELECT run_id FROM backtest_runs ORDER BY created_at DESC, run_id DESC LIMIT ?",
                (limit,),
            )
        return [self.get_run(row["run_id"]) for row in rows]

    def verify_run(self, run_id: str) -> Dict[str, Any]:
        row = self._run_row(run_id)
        if row is None:
            raise ValueError("回测记录不存在: %s" % run_id)
        stored_bars = json.loads(row["bars_json"])
        normalized = normalize_bars(stored_bars)
        bars_hash = _sha1(_dumps(normalized))
        params = json.loads(row["params_json"])
        costs = json.loads(row["costs_json"])
        oos_ratio = float(row["oos_ratio"] or 0.3)
        bundle = self._compute(normalized, params, oos_ratio, costs)
        return {
            "run_id": run_id,
            "matches": bool(
                bars_hash == row["bars_hash"] and bundle["result_hash"] == row["result_hash"]
            ),
            "bars_hash_matches": bars_hash == row["bars_hash"],
            "stored_result_hash": row["result_hash"],
            "recomputed_result_hash": bundle["result_hash"],
            "engine_version": row["engine_version"],
        }

    def rerun_matches(self, run_id: str) -> bool:
        return bool(self.verify_run(run_id)["matches"])
