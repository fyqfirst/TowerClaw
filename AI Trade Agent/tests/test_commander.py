from __future__ import annotations

import unittest
from datetime import datetime

from ai_trade_company.commander import Commander
from ai_trade_company.models import Priority, Status
from tests.helpers import FixedClock, build_env


class TestCommander(unittest.TestCase):
    def _env(self, **kwargs):
        clock = FixedClock(datetime(2026, 12, 25, 8, 30))
        return build_env(clock=clock, **kwargs)

    def test_daily_cycle_assigns_and_collects_results(self):
        env = self._env()
        tc, commander = env["tc"], env["commander"]

        result = commander.run_daily_cycle(symbols=("RB", "SC"))
        root = tc.require(result["root_task_id"])
        self.assertEqual(root.status, Status.DONE)
        self.assertEqual(root.kind, "cycle_synthesis")
        self.assertEqual(root.assignee, "commander")

        children = tc.list_tasks(parent_id=root.id, limit=100)
        self.assertEqual(len(children), 12)
        self.assertEqual(len(result["tasks"]), 12)
        for child in children:
            self.assertEqual(child.status, Status.DONE, child.title)
            self.assertIsNotNone(tc.report_for_task(child.id), child.id)

        kinds = sorted(child.kind for child in children)
        self.assertEqual(kinds.count("tech_analysis"), 2)
        self.assertEqual(kinds.count("fundamental_analysis"), 2)
        self.assertEqual(kinds.count("strategy_research"), 2)
        self.assertEqual(kinds.count("risk_review"), 2)
        self.assertEqual(kinds.count("news_scan"), 1)
        self.assertEqual(kinds.count("market_scan"), 1)
        self.assertEqual(kinds.count("data_quality"), 1)
        self.assertEqual(kinds.count("macro_analysis"), 1)

        for child in children:
            if child.kind == "risk_review":
                self.assertEqual(child.sender, "commander")
                self.assertEqual(child.assignee, "risk_officer")
                self.assertEqual(len(child.depends_on), 1)
            if child.kind == "strategy_research":
                self.assertEqual(len(child.depends_on), 3)

        report = tc.report_for_task(root.id)
        self.assertIsNotNone(report)
        payload = report["payload"]
        self.assertEqual(payload["completeness"], 1.0)
        self.assertEqual(payload["agent"], "commander")
        self.assertIn("consensus", payload["data"])
        self.assertEqual(result["synthesis"]["status"], Status.DONE)
        summary = Commander.report_summary(result)
        self.assertIn("mock 报告（role=commander）", summary)
        self.assertIn("consensus", summary)

        budget = env["gateway"].budget_status()
        self.assertEqual(budget["spent_cny"], 0.0)
        self.assertEqual(budget["calls"], 13)

    def test_synthesis_receives_all_upstream_reports(self):
        env = self._env()
        tc, commander, agents = env["tc"], env["commander"], env["agents"]
        result = commander.run_daily_cycle(symbols=("RB", "SC"))
        root = tc.require(result["root_task_id"])
        messages = agents["commander"].build_messages(root)
        import json
        user = json.loads(messages[1]["content"])
        self.assertEqual(user["kind"], "cycle_synthesis")
        upstream = user["upstream_reports"]
        self.assertEqual(len(upstream), 12)
        reported = [u for u in upstream if u["report"] is not None]
        self.assertEqual(len(reported), 12)

    def test_dependency_failure_cancels_dependents_but_root_still_runs(self):
        def responder(messages):
            import json
            from ai_trade_company.gateway import mock_report_for
            payload = json.loads(messages[1]["content"])
            if payload.get("kind") == "tech_analysis":
                raise RuntimeError("model unavailable")
            return mock_report_for(messages)

        env = self._env(responders={"mock": responder})
        tc, commander = env["tc"], env["commander"]
        result = commander.run_daily_cycle(symbols=("RB", "SC"))

        children = tc.list_tasks(parent_id=result["root_task_id"], limit=100)
        by_kind = {}
        for child in children:
            by_kind.setdefault(child.kind, []).append(child)

        for task in by_kind["tech_analysis"]:
            self.assertEqual(task.status, Status.FAILED)
            self.assertEqual(task.attempts, 2)
        for task in by_kind["strategy_research"]:
            self.assertEqual(task.status, Status.CANCELLED)
            self.assertIn("依赖任务失败", task.error)
        for task in by_kind["risk_review"]:
            self.assertEqual(task.status, Status.CANCELLED)
        for task in by_kind["fundamental_analysis"]:
            self.assertEqual(task.status, Status.DONE)
        self.assertEqual(tc.require(result["root_task_id"]).status, Status.DONE)

    def test_budget_exhaustion_fails_closed(self):
        env = self._env(prices={"mock": (1000.0, 1000.0)}, monthly_budget_cny=0.5)
        tc, commander, gateway = env["tc"], env["commander"], env["gateway"]
        result = commander.run_daily_cycle(symbols=("RB",))

        tasks = tc.list_tasks(limit=100)
        self.assertTrue(all(t.status != Status.DONE for t in tasks))
        self.assertEqual(tc.require(result["root_task_id"]).status, Status.FAILED)
        self.assertEqual(gateway.budget_status()["spent_cny"], 0.0)
        self.assertEqual(gateway.budget_status()["calls"], 0)

    def test_event_trigger_creates_and_runs_research_task(self):
        env = self._env()
        tc, commander = env["tc"], env["commander"]
        result = commander.handle_event(
            "supply_shock", {"title": "海外矿山停产", "symbol": "CU"}
        )
        task = tc.require(result["task_id"])
        self.assertEqual(task.kind, "event_research")
        self.assertEqual(task.assignee, "strategy_analyst")
        self.assertEqual(task.symbol, "CU")
        self.assertEqual(task.priority, Priority.HIGH)
        self.assertEqual(task.status, Status.DONE)
        self.assertIsNotNone(tc.report_for_task(task.id))


if __name__ == "__main__":
    unittest.main()
