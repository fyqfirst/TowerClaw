from __future__ import annotations

import unittest
from datetime import datetime

from ai_trade_company.config import Settings
from ai_trade_company.db import Database
from ai_trade_company.gateway import (
    BudgetExceeded,
    Gateway,
    GatewayError,
    MockProvider,
    compute_cost,
)
from tests.helpers import FixedClock


class FailingProvider:
    def complete(self, model, messages, max_tokens=1024):
        raise RuntimeError("boom")


class TestGateway(unittest.TestCase):
    def _gateway(self, clock=None, prices=None, **overrides):
        settings = Settings(db_path=":memory:", provider="mock")
        for key, value in overrides.items():
            setattr(settings, key, value)
        db = Database(":memory:")
        return db, Gateway(db, settings, prices=prices, clock=clock)

    def test_cost_calculation(self):
        self.assertEqual(compute_cost("deepseek-chat", 1_000_000, 1_000_000), 5.0)
        self.assertEqual(compute_cost("deepseek-reasoner", 1_000_000, 1_000_000), 20.0)
        self.assertEqual(compute_cost("local:qwen2.5", 1_000_000, 1_000_000), 0.0)
        self.assertEqual(compute_cost("mock", 1_000_000, 1_000_000), 0.0)

    def test_route_mock_and_tiers(self):
        _, gw = self._gateway()
        self.assertEqual(gw.route_for("light"), ("mock", "mock"))

        settings = Settings(db_path=":memory:", provider="deepseek", deepseek_api_key="k")
        db = Database(":memory:")
        gw = Gateway(db, settings)
        self.assertEqual(gw.route_for("light"), ("deepseek", "deepseek-chat"))
        self.assertEqual(gw.route_for("deep"), ("deepseek", "deepseek-reasoner"))

        settings = Settings(db_path=":memory:", provider="deepseek", deepseek_api_key="k",
                            model_light="local:qwen2.5:7b")
        gw = Gateway(Database(":memory:"), settings)
        self.assertEqual(gw.route_for("light"), ("local", "qwen2.5:7b"))

        settings = Settings(db_path=":memory:", provider="local", local_model="qwen2.5:7b")
        gw = Gateway(Database(":memory:"), settings)
        self.assertEqual(gw.route_for("deep"), ("local", "qwen2.5:7b"))

    def test_mock_call_is_zero_cost_and_logged(self):
        clock = FixedClock(datetime(2026, 12, 25, 9, 0))
        db, gw = self._gateway(clock=clock)
        resp = gw.complete([{"role": "user", "content": "hi"}], tier="light", task_id="T1")
        self.assertEqual(resp.provider, "mock")
        self.assertEqual(resp.model, "mock")
        self.assertEqual(resp.cost_cny, 0.0)
        self.assertIn("summary", resp.content)
        status = gw.budget_status()
        self.assertEqual(status["month"], "2026-12")
        self.assertEqual(status["calls"], 1)
        self.assertEqual(status["spent_cny"], 0.0)
        self.assertEqual(status["budget_cny"], 1000.0)

    def test_monthly_budget_hard_limit(self):
        db, gw = self._gateway(
            prices={"mock": (1000.0, 1000.0)}, monthly_budget_cny=0.5
        )
        with self.assertRaises(BudgetExceeded):
            gw.complete([{"role": "user", "content": "hi"}])
        self.assertEqual(db.query_one("SELECT COUNT(*) AS n FROM llm_calls")["n"], 0)

    def test_per_task_budget_limit(self):
        db, gw = self._gateway(prices={"mock": (1000.0, 1000.0)}, monthly_budget_cny=1000.0)
        with self.assertRaises(BudgetExceeded):
            gw.complete([{"role": "user", "content": "hi"}], max_cost_cny=0.01)
        self.assertEqual(db.query_one("SELECT COUNT(*) AS n FROM llm_calls")["n"], 0)

    def test_spend_ledger_and_month_rollover(self):
        clock = FixedClock(datetime(2026, 12, 25, 9, 0))
        db, gw = self._gateway(
            clock=clock, prices={"mock": (1000.0, 1000.0)}, monthly_budget_cny=1000.0
        )
        resp = gw.complete(
            [{"role": "user", "content": "hi"}], task_id="T1", max_tokens=100
        )
        self.assertGreater(resp.cost_cny, 0.0)
        self.assertAlmostEqual(gw.month_spend("2026-12"), resp.cost_cny, places=6)
        self.assertAlmostEqual(gw.budget_status()["spent_cny"], resp.cost_cny, places=4)

        clock.advance(days=10)
        clock.when = clock.when.replace(year=2027, month=1)
        self.assertEqual(gw.month_spend("2027-01"), 0.0)
        self.assertEqual(gw.budget_status()["remaining_cny"], 1000.0)

    def test_provider_failure_is_recorded(self):
        db, gw = self._gateway()
        gw.providers["mock"] = FailingProvider()
        with self.assertRaises(GatewayError):
            gw.complete([{"role": "user", "content": "hi"}])
        row = db.query_one("SELECT * FROM llm_calls ORDER BY id DESC LIMIT 1")
        self.assertEqual(row["ok"], 0)
        self.assertIn("boom", row["error"])

    def test_mock_responder_can_be_overridden(self):
        db, gw = self._gateway()
        gw.providers["mock"] = MockProvider(lambda messages: {"summary": "custom", "verdict": "reject"})
        resp = gw.complete([{"role": "user", "content": "hi"}])
        self.assertIn("custom", resp.content)


if __name__ == "__main__":
    unittest.main()
