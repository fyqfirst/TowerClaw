from __future__ import annotations

import math
import unittest
from datetime import datetime, timedelta

from ai_trade_company.backtest.engine import DEFAULT_PARAMS, ENGINE_VERSION
from ai_trade_company.backtest.service import BacktestService, DEFAULT_STRATEGY_NAME
from ai_trade_company.db import Database
from tests.helpers import FixedClock


def make_trend_bars(count: int = 120, start: str = "2026-08-01"):
    bars = []
    base_date = datetime.strptime(start, "%Y-%m-%d")
    price = 100.0
    for index in range(count):
        wave = 1.8 * math.sin(index / 3.0)
        drift = 0.55 * index
        close = price + drift + wave
        open_ = close - 0.4
        high = max(open_, close) + 0.9
        low = min(open_, close) - 0.9
        bars.append({
            "trade_date": (base_date + timedelta(days=index)).strftime("%Y-%m-%d"),
            "open": round(open_, 2),
            "high": round(high, 2),
            "low": round(low, 2),
            "close": round(close, 2),
            "volume": 100000.0 + index * 100.0,
        })
    return bars


class TestBacktestService(unittest.TestCase):
    def setUp(self):
        self.clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        self.db = Database(":memory:")
        self.service = BacktestService(self.db, clock=self.clock)
        self.bars = make_trend_bars()

    def tearDown(self):
        self.db.close()

    def test_default_strategy_registration_idempotent(self):
        first = self.service.ensure_default_strategy()
        second = self.service.ensure_default_strategy()
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(first["current_version"], 1)
        self.assertEqual(first["params"], DEFAULT_PARAMS)
        self.assertEqual(len(self.service.list_strategies()), 1)
        self.assertEqual(self.service.get_strategy(first["id"])["name"], DEFAULT_STRATEGY_NAME)

    def test_run_backtest_creates_reproducible_record(self):
        record = self.service.run_backtest(symbol="RB", bars=self.bars)
        self.assertEqual(record["run_id"], "BTR-20261226-001")
        self.assertEqual(record["version"], 1)
        self.assertEqual(record["bars_count"], 120)
        self.assertEqual(record["engine_version"], ENGINE_VERSION)
        self.assertGreater(record["metrics"]["trades"], 0)
        self.assertIsNotNone(record["oos_metrics"])
        split = record["split"]
        self.assertEqual(split["is_bars"] + split["oos_bars"], 120)
        self.assertEqual(split["is_bars"], 84)
        self.assertGreater(record["sensitivity"]["grid_size"], 0)
        self.assertIn("positive_ratio", record["sensitivity"])
        self.assertEqual(set(record["regime"]), {"uptrend", "downtrend", "range"})
        self.assertTrue(record["checks"]["no_lookahead"])
        self.assertEqual(record["checks"]["signal_execution"], "close_t -> open_t+1")
        self.assertIn("overfit_warning", record["flags"])
        self.assertEqual(len(record["checksum"]), 16)
        self.assertEqual(len(record["result_hash"]), 16)

        verification = self.service.verify_run(record["run_id"])
        self.assertTrue(verification["matches"])
        self.assertTrue(verification["bars_hash_matches"])
        self.assertTrue(self.service.rerun_matches(record["run_id"]))

        stored = self.service.get_run(record["run_id"])
        self.assertEqual(stored["metrics"], record["metrics"])
        self.assertEqual(stored["result_hash"], record["result_hash"])
        self.assertEqual(stored["checksum"], record["checksum"])
        self.assertEqual(len(self.service.list_runs()), 1)

    def test_identical_rerun_matches_hash(self):
        first = self.service.run_backtest(symbol="RB", bars=self.bars)
        second = self.service.run_backtest(symbol="RB", bars=self.bars)
        self.assertNotEqual(first["run_id"], second["run_id"])
        self.assertEqual(first["result_hash"], second["result_hash"])
        self.assertEqual(first["checksum"], second["checksum"])

    def test_changed_data_changes_hash(self):
        first = self.service.run_backtest(symbol="RB", bars=self.bars)
        changed = [dict(bar) for bar in self.bars]
        changed[-1]["close"] = changed[-1]["close"] + 5.0
        second = self.service.run_backtest(symbol="RB", bars=changed)
        self.assertNotEqual(first["bars_hash"], second["bars_hash"])
        self.assertNotEqual(first["result_hash"], second["result_hash"])

    def test_changed_params_creates_new_version_and_keeps_old(self):
        first = self.service.run_backtest(symbol="RB", bars=self.bars)
        strategy_id = first["strategy_id"]
        params_changed = dict(DEFAULT_PARAMS, lookback_entry=15)
        second = self.service.run_backtest(
            symbol="RB", bars=self.bars, strategy_id=strategy_id,
            params=params_changed,
        )
        self.assertEqual(first["version"], 1)
        self.assertEqual(second["version"], 2)
        versions = self.service.list_versions(strategy_id)
        self.assertEqual(len(versions), 2)
        self.assertEqual(versions[0]["params"]["lookback_entry"], 20)
        self.assertEqual(versions[1]["params"]["lookback_entry"], 15)
        stored_first = self.service.get_run(first["run_id"])
        self.assertEqual(stored_first["version"], 1)
        self.assertEqual(stored_first["params"]["lookback_entry"], 20)

        third = self.service.run_backtest(
            symbol="RB", bars=self.bars, strategy_id=strategy_id,
            params=params_changed,
        )
        self.assertEqual(third["version"], 2)
        self.assertEqual(len(self.service.list_versions(strategy_id)), 2)

    def test_missing_bars_raises(self):
        with self.assertRaises(ValueError):
            self.service.run_backtest(symbol="ZZZ")

    def test_oos_ratio_validation(self):
        with self.assertRaises(ValueError):
            self.service.run_backtest(symbol="RB", bars=self.bars, oos_ratio=0.0)
        with self.assertRaises(ValueError):
            self.service.run_backtest(symbol="RB", bars=self.bars, oos_ratio=0.95)

    def test_tampered_record_fails_verification(self):
        record = self.service.run_backtest(symbol="RB", bars=self.bars)
        self.db.execute(
            "UPDATE backtest_runs SET result_hash = 'deadbeefdeadbeef' WHERE run_id = ?",
            (record["run_id"],),
        )
        verification = self.service.verify_run(record["run_id"])
        self.assertFalse(verification["matches"])
        self.assertTrue(verification["bars_hash_matches"])
        self.assertFalse(self.service.rerun_matches(record["run_id"]))

    def test_insufficient_data_flag(self):
        record = self.service.run_backtest(symbol="RB", bars=make_trend_bars(30))
        self.assertTrue(record["flags"]["insufficient_data"])
        self.assertTrue(record["flags"]["low_sample"] or record["metrics"]["trades"] < 5)


if __name__ == "__main__":
    unittest.main()
