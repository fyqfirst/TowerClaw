from __future__ import annotations

import json
import unittest
from datetime import datetime, timedelta

from ai_trade_company.backtest.service import BacktestService
from ai_trade_company.db import Database
from ai_trade_company.gateway import mock_report_for
from ai_trade_company.intel.models import DailyBar, IntelSnapshot
from ai_trade_company.intel.store import IntelStore
from ai_trade_company.models import Status
from ai_trade_company.review.service import ReviewService
from tests.helpers import FixedClock, build_env
from tests.test_intel_scanner import make_quote


def insert_bars(db, symbol, closes, start="2026-12-29"):
    store = IntelStore(db)
    base = datetime.strptime(start, "%Y-%m-%d")
    bars = []
    for index, close in enumerate(closes):
        bars.append(DailyBar(
            market="domestic", symbol=symbol,
            trade_date=(base + timedelta(days=index)).strftime("%Y-%m-%d"),
            open=close - 5.0, high=close + 5.0, low=close - 10.0, close=close,
            settle=close, volume=100000.0, open_interest=1000000.0,
        ))
    store.upsert_bars(bars)


class TestReviewService(unittest.TestCase):
    def setUp(self):
        self.clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        self.db = Database(":memory:")
        self.service = ReviewService(self.db, clock=self.clock)

    def tearDown(self):
        self.db.close()

    def test_record_prediction_idempotent(self):
        first = self.service.record_prediction("2026-12-26", "RB", "看多", reference_price=3000.0,
                                               strategy_task_id="T1", summary="test",
                                               invalidates_if=["跌破2955"])
        self.assertEqual(first["id"], "PRD-20261226-001")
        self.assertEqual(first["status"], "pending")
        self.assertEqual(first["invalidates_if"], ["跌破2955"])
        second = self.service.record_prediction("2026-12-26", "RB", "看空", reference_price=3000.0)
        self.assertIsNone(second)
        self.assertEqual(len(self.service.list_predictions()), 1)

    def test_evaluate_due_classifies_stances(self):
        symbols = [("RB", "看多", True), ("HC", "看空", False),
                   ("I", "中性", False), ("J", "待定", None)]
        for symbol, stance, _ in symbols:
            self.service.record_prediction("2026-12-26", symbol, stance, reference_price=3000.0)
            insert_bars(self.db, symbol, [3010, 3030, 3060, 3090, 3100])
        evaluations = self.service.evaluate_due("2027-01-05")
        self.assertEqual(len(evaluations), 4)
        by_symbol = {item["symbol"]: item for item in evaluations}
        self.assertTrue(by_symbol["RB"]["correct"])
        self.assertEqual(by_symbol["RB"]["status"], "evaluated")
        self.assertAlmostEqual(by_symbol["RB"]["actual_return_pct"], 3.3333, places=3)
        self.assertEqual(by_symbol["RB"]["eval_date"], "2027-01-02")
        self.assertIsNone(by_symbol["RB"]["error_source"])

        self.assertFalse(by_symbol["HC"]["correct"])
        self.assertIn("待复盘员分析", by_symbol["HC"]["error_source"])
        self.assertFalse(by_symbol["I"]["correct"])
        self.assertIsNone(by_symbol["J"]["correct"])
        self.assertEqual(by_symbol["J"]["status"], "not_applicable")

        self.assertEqual(self.service.evaluate_due("2027-01-05"), [])
        stored = {p["symbol"]: p for p in self.service.list_predictions()}
        self.assertEqual(stored["RB"]["status"], "evaluated")
        self.assertTrue(stored["RB"]["correct"])

    def test_neutral_within_band_is_correct(self):
        self.service.record_prediction("2026-12-26", "RB", "中性", reference_price=3000.0)
        insert_bars(self.db, "RB", [3005, 3008, 3010, 3012, 3015])
        evaluations = self.service.evaluate_due("2027-01-05")
        self.assertEqual(len(evaluations), 1)
        self.assertTrue(evaluations[0]["correct"])
        self.assertAlmostEqual(evaluations[0]["actual_return_pct"], 0.5, places=4)

    def test_insufficient_bars_stay_pending(self):
        self.service.record_prediction("2026-12-26", "RB", "看多", reference_price=3000.0)
        insert_bars(self.db, "RB", [3010, 3030, 3060])
        self.assertEqual(self.service.evaluate_due("2027-01-05"), [])
        self.assertEqual(self.service.list_pending_predictions()[0]["status"], "pending")

    def test_record_cycle_predictions_uses_cv_and_latest_close(self):
        insert_bars(self.db, "RB", [3000, 3010, 3020, 3030, 3040], start="2026-12-20")
        cross_validation = [{"symbol": "RB", "strategy_stance": "看多"}]
        strategy_info = {"RB": {"task_id": "T9", "summary": "看多理由",
                                "invalidates_if": ["跌破2955"]}}
        recorded = self.service.record_cycle_predictions(
            "2026-12-26", ["RB"], cross_validation, strategy_info, prices={}
        )
        self.assertEqual(recorded, 1)
        pred = self.service.list_predictions()[0]
        self.assertEqual(pred["stance"], "看多")
        self.assertAlmostEqual(pred["reference_price"], 3040.0)
        self.assertEqual(pred["strategy_task_id"], "T9")
        self.assertEqual(pred["invalidates_if"], ["跌破2955"])
        again = self.service.record_cycle_predictions(
            "2026-12-26", ["RB"], cross_validation, strategy_info, prices={}
        )
        self.assertEqual(again, 0)

    def test_save_review_knowledge_is_unverified(self):
        ids = self.service.save_review_knowledge("T1", {
            "lessons": ["预测偏差主因是库存数据缺失"],
            "adjustments": ["建议收紧入场条件（需回测验证）"],
        })
        self.assertEqual(len(ids), 2)
        entries = self.service.list_knowledge()
        self.assertEqual({e["kind"] for e in entries}, {"lesson", "adjustment"})
        self.assertTrue(all(e["verified"] is False for e in entries))
        self.assertTrue(all(e["source_task_id"] == "T1" for e in entries))
        self.assertEqual(len(self.service.list_knowledge(kind="lesson")), 1)


class TestReviewCycleFlow(unittest.TestCase):
    def _responder(self):
        def responder(messages):
            payload = json.loads(messages[1]["content"])
            kind = payload.get("kind")
            base = mock_report_for(messages)
            if kind in ("tech_analysis", "fundamental_analysis"):
                base["stance"] = "看多"
            elif kind == "strategy_research":
                base["stance"] = "看多"
                base["recommendation"] = "逢低做多"
                base["disagreements"] = []
            elif kind == "review":
                base["lessons"] = ["预测正确时也需关注失效条件"]
                base["adjustments"] = ["建议保持现有参数（待回测确认）"]
                base["prediction_vs_actual"] = payload.get("instructions", {}).get(
                    "evaluations", []
                )
            return base

        return responder

    def test_cycle_records_predictions_then_reviews_when_due(self):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        env = build_env(clock=clock, responders={"mock": self._responder()})
        commander = env["commander"]
        tc = env["tc"]

        quote = make_quote("RB", "domestic", last=3000.0, prev=2990.0, open_=2995.0,
                           high=3010.0, low=2990.0, volume=100000.0, oi=1000000.0,
                           trade_date="2026-12-26")
        snapshot = IntelSnapshot(date="2026-12-26",
                                 generated_at="2026-12-26T09:00:00", quotes=[quote])
        first = commander.run_daily_cycle(symbols=("RB",), intel_snapshot=snapshot)
        review_stage = first["review"]
        self.assertEqual(review_stage["predictions_recorded"], 1)
        self.assertEqual(review_stage["evaluations"], [])
        self.assertIsNone(review_stage["review_task_id"])
        predictions = commander.review.list_predictions()
        self.assertEqual(len(predictions), 1)
        self.assertEqual(predictions[0]["stance"], "看多")
        self.assertAlmostEqual(predictions[0]["reference_price"], 3000.0)
        self.assertIn("review", tc.require(first["root_task_id"]).input)

        insert_bars(env["db"], "RB", [3010, 3030, 3060, 3090, 3100])
        clock.when = datetime(2027, 1, 5, 9, 0)
        second = commander.run_daily_cycle(symbols=("RB",))
        stage = second["review"]
        self.assertEqual(stage["predictions_recorded"], 1)
        self.assertEqual(len(stage["evaluations"]), 1)
        evaluation = stage["evaluations"][0]
        self.assertEqual(evaluation["symbol"], "RB")
        self.assertTrue(evaluation["correct"])
        self.assertAlmostEqual(evaluation["actual_return_pct"], 3.3333, places=3)

        review_task = tc.require(stage["review_task_id"])
        self.assertEqual(review_task.kind, "review")
        self.assertEqual(review_task.assignee, "reviewer")
        self.assertEqual(review_task.status, Status.DONE)
        self.assertIsNone(review_task.parent_id)

        self.assertEqual(len(stage["knowledge_ids"]), 2)
        entries = commander.review.list_knowledge()
        self.assertEqual(len(entries), 2)
        self.assertTrue(all(e["verified"] is False for e in entries))
        self.assertEqual({e["kind"] for e in entries}, {"lesson", "adjustment"})

        strategies = BacktestService(env["db"], clock=clock).list_strategies()
        self.assertEqual(strategies, [])


if __name__ == "__main__":
    unittest.main()
