from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from ai_trade_company.commander import Commander
from ai_trade_company.gateway import mock_report_for
from ai_trade_company.intel.models import IntelSnapshot
from ai_trade_company.models import Status
from ai_trade_company.paper.broker import PaperBroker
from ai_trade_company.paper.risk_engine import RiskLimits
from tests.helpers import FixedClock, build_env, settings_for_test
from tests.test_intel_scanner import make_quote


def make_responder(stance="看多", verdict="approve", plan=None):
    def responder(messages):
        payload = json.loads(messages[1]["content"])
        kind = payload.get("kind")
        base = mock_report_for(messages)
        if kind in ("tech_analysis", "fundamental_analysis"):
            base["stance"] = stance
        elif kind == "macro_analysis":
            base["stance"] = "中性"
        elif kind == "strategy_research":
            base["stance"] = stance
            base["recommendation"] = "逢低做多" if stance == "看多" else "观望"
            base["disagreements"] = []
        elif kind == "risk_review":
            base["verdict"] = verdict
        elif kind == "trade_plan":
            base["summary"] = "模拟交易计划：RB 回调做多"
            base["plan"] = plan or {
                "symbol": "RB", "direction": "long",
                "entry": 3000.0, "stop": 2955.0, "target": 3100.0, "lots": 1,
            }
            base["conditions"] = ["价格回踩企稳"]
            base["risk_notes"] = ["严格按计划止损"]
            base["data_gaps"] = []
        return base

    return responder


class TestPaperTradingFlow(unittest.TestCase):
    def _setup(self, responder):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        env = build_env(clock=clock, responders={"mock": responder})
        settings = settings_for_test(reports_dir=Path(tmp.name))
        broker = PaperBroker(env["db"], RiskLimits(), initial_capital=30000.0, clock=clock)
        commander = Commander(env["tc"], env["agents"], paper=broker)
        return env, commander, broker, settings

    def test_full_cycle_executes_paper_trade(self):
        env, commander, broker, _ = self._setup(make_responder("看多", "approve"))
        tc = env["tc"]
        result = commander.run_daily_cycle(symbols=("RB",))

        stage = result["paper_trading"]
        self.assertIsNotNone(stage)
        self.assertEqual(len(stage["decisions"]), 1)
        decision = stage["decisions"][0]
        self.assertEqual(decision["status"], "executed")
        self.assertEqual(decision["action"], "open")
        self.assertEqual(decision["lots"], 1)
        self.assertEqual(decision["symbol"], "RB")

        position = broker.get_position(decision["position_id"])
        self.assertEqual(position["status"], "open")
        self.assertEqual(position["symbol"], "RB")
        self.assertEqual(position["plan_task_id"], decision["plan_task_id"])
        self.assertEqual(position["strategy_task_id"], decision["strategy_task_id"])
        self.assertEqual(position["risk_task_id"], decision["risk_task_id"])
        self.assertEqual(position["research"]["plan"]["entry"], 3000.0)

        plan_task = tc.require(decision["plan_task_id"])
        self.assertEqual(plan_task.kind, "trade_plan")
        self.assertEqual(plan_task.assignee, "paper_trader")
        self.assertEqual(plan_task.status, Status.DONE)
        self.assertIsNotNone(tc.report_for_task(plan_task.id))

        self.assertEqual(len(broker.open_positions()), 1)
        self.assertEqual(len(broker.trades()), 1)
        account = broker.account_snapshot()
        self.assertAlmostEqual(account["margin_used"], 3000.0, places=4)
        self.assertAlmostEqual(account["equity"], 29996.9994, places=4)

        root = tc.require(result["root_task_id"])
        self.assertEqual(root.status, Status.DONE)
        self.assertIn("paper_trading", root.input)
        self.assertIn("cross_validation", root.input)
        self.assertEqual(stage["account"]["open_positions"][0]["symbol"], "RB")

    def test_risk_officer_reject_blocks_trade_plan(self):
        env, commander, broker, _ = self._setup(make_responder("看多", "reject"))
        result = commander.run_daily_cycle(symbols=("RB",))
        stage = result["paper_trading"]
        decision = stage["decisions"][0]
        self.assertEqual(decision["status"], "blocked_by_risk_officer")
        self.assertEqual(decision["action"], "no_trade")
        self.assertIsNone(decision["plan_task_id"])
        children = env["tc"].list_tasks(parent_id=result["root_task_id"], limit=100)
        self.assertNotIn("trade_plan", [t.kind for t in children])
        self.assertEqual(broker.open_positions(), [])
        self.assertEqual(len(broker.decisions()), 1)

    def test_neutral_stance_skips_trading(self):
        env, commander, broker, _ = self._setup(make_responder("中性", "approve"))
        result = commander.run_daily_cycle(symbols=("RB",))
        decision = result["paper_trading"]["decisions"][0]
        self.assertEqual(decision["status"], "no_trade")
        self.assertEqual(decision["action"], "no_trade")
        self.assertIn("策略立场", decision["reason"])
        self.assertEqual(broker.open_positions(), [])
        children = env["tc"].list_tasks(parent_id=result["root_task_id"], limit=100)
        self.assertNotIn("trade_plan", [t.kind for t in children])

    def test_risk_engine_rejects_oversized_plan(self):
        plan = {
            "symbol": "RB", "direction": "long",
            "entry": 3000.0, "stop": 2955.0, "target": 3100.0, "lots": 5,
        }
        env, commander, broker, _ = self._setup(make_responder("看多", "approve", plan))
        result = commander.run_daily_cycle(symbols=("RB",))
        decision = result["paper_trading"]["decisions"][0]
        self.assertEqual(decision["status"], "rejected")
        self.assertEqual(decision["action"], "reject")
        self.assertTrue(decision["violations"])
        self.assertIn("单品种手数", "；".join(decision["violations"]))
        self.assertEqual(broker.open_positions(), [])
        decisions = broker.decisions()
        self.assertEqual(decisions[0]["status"], "rejected")

    def test_stop_exit_and_stale_entry_rejected_next_cycle(self):
        env, commander, broker, _ = self._setup(make_responder("看多", "approve"))
        first = commander.run_daily_cycle(symbols=("RB",))
        position_id = first["paper_trading"]["decisions"][0]["position_id"]
        self.assertEqual(broker.get_position(position_id)["status"], "open")

        crash_quote = make_quote(
            "RB", "domestic", last=2800.0, prev=2900.0, open_=2900.0,
            high=2920.0, low=2790.0, volume=100000.0, oi=1800000.0,
            trade_date="2026-12-26",
        )
        snapshot = IntelSnapshot(
            date="2026-12-26", generated_at="2026-12-26T09:10:00",
            quotes=[crash_quote],
        )
        second = commander.run_daily_cycle(symbols=("RB",), intel_snapshot=snapshot)
        stage = second["paper_trading"]
        self.assertEqual(len(stage["exits"]), 1)
        self.assertEqual(stage["exits"][0]["reason"], "stop_loss")
        self.assertEqual(stage["exits"][0]["position_id"], position_id)
        self.assertEqual(broker.get_position(position_id)["status"], "closed")
        self.assertEqual(broker.get_position(position_id)["exit_reason"], "stop_loss")
        self.assertEqual(broker.open_positions(), [])

        decision = stage["decisions"][0]
        self.assertEqual(decision["status"], "rejected")
        self.assertIn("偏离当前价", "；".join(decision["violations"]))
        self.assertEqual(broker.open_positions(), [])
        self.assertLess(stage["account"]["equity"], 30000.0)

    def test_absent_paper_broker_keeps_previous_behavior(self):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        env = build_env(clock=clock)
        result = env["commander"].run_daily_cycle(symbols=("RB",))
        self.assertIsNone(result["paper_trading"])
        children = env["tc"].list_tasks(parent_id=result["root_task_id"], limit=100)
        self.assertNotIn("trade_plan", [t.kind for t in children])


if __name__ == "__main__":
    unittest.main()
