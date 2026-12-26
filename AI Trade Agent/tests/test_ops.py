from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from ai_trade_company.backtest.service import BacktestService
from ai_trade_company.config import Settings
from ai_trade_company.db import Database
from ai_trade_company.gateway import BudgetExceeded, Gateway
from ai_trade_company.intel.store import IntelStore
from ai_trade_company.models import Status
from ai_trade_company.ops.metrics import PerformanceService
from ai_trade_company.ops.reports import ReportService, period_bounds, week_key
from ai_trade_company.ops.runtime import AutonomousRuntime
from ai_trade_company.ops.versions import VersionRegistry, collect_versions, prompt_checksum
from ai_trade_company.review.service import ReviewService
from tests.helpers import FixedClock, build_env, settings_for_test
from tests.intel_fixtures import fake_source
from tests.test_review import insert_bars


class TestTaskRecovery(unittest.TestCase):
    def test_stale_in_progress_task_requeued(self):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        tc = build_env(clock=clock)["tc"]
        task = tc.create_task(assignee="news_scanner", kind="news_scan", title="t")
        tc.claim(task.id, "news_scanner")
        clock.advance(minutes=31)

        recovered = tc.recover_stale(timeout_minutes=30, now=clock())
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0]["task_id"], task.id)
        self.assertEqual(recovered[0]["new_status"], Status.PENDING)
        after = tc.require(task.id)
        self.assertEqual(after.status, Status.PENDING)
        self.assertIn("超时", after.error)
        self.assertIn("recovered", [e["type"] for e in tc.events(task.id)])

    def test_stale_task_with_no_attempts_left_fails(self):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        tc = build_env(clock=clock)["tc"]
        task = tc.create_task(assignee="news_scanner", kind="news_scan", title="t",
                              max_attempts=1)
        tc.claim(task.id, "news_scanner")
        clock.advance(minutes=31)
        recovered = tc.recover_stale(timeout_minutes=30, now=clock())
        self.assertEqual(recovered[0]["new_status"], Status.FAILED)
        self.assertEqual(tc.require(task.id).status, Status.FAILED)

    def test_recent_in_progress_task_not_touched(self):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        tc = build_env(clock=clock)["tc"]
        task = tc.create_task(assignee="news_scanner", kind="news_scan", title="t")
        tc.claim(task.id, "news_scanner")
        clock.advance(minutes=5)
        self.assertEqual(tc.recover_stale(timeout_minutes=30, now=clock()), [])
        self.assertEqual(tc.require(task.id).status, Status.IN_PROGRESS)


class TestDailyBudget(unittest.TestCase):
    def test_daily_budget_blocks_calls(self):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        settings = Settings(db_path=":memory:", provider="mock",
                            monthly_budget_cny=1000.0, daily_budget_cny=0.5)
        db = Database(":memory:")
        gateway = Gateway(db, settings, prices={"mock": (1000.0, 1000.0)}, clock=clock)
        with self.assertRaises(BudgetExceeded) as ctx:
            gateway.complete([{"role": "user", "content": "hi"}])
        self.assertIn("日预算不足", str(ctx.exception))
        self.assertEqual(db.query_one("SELECT COUNT(*) AS n FROM llm_calls")["n"], 0)

    def test_daily_budget_status_and_allow_under_limit(self):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        settings = Settings(db_path=":memory:", provider="mock",
                            monthly_budget_cny=1000.0, daily_budget_cny=100.0)
        db = Database(":memory:")
        gateway = Gateway(db, settings, prices={"mock": (1000.0, 1000.0)}, clock=clock)
        gateway.complete([{"role": "user", "content": "hi"}], max_tokens=100)
        status = gateway.budget_status()
        self.assertEqual(status["day"], "2026-12-26")
        self.assertEqual(status["day_budget_cny"], 100.0)
        self.assertGreater(status["day_spent_cny"], 0.0)
        self.assertLess(status["day_spent_cny"], 100.0)


class TestEventDedupe(unittest.TestCase):
    def test_same_day_event_research_deduplicated(self):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        env = build_env(clock=clock)
        commander, tc = env["commander"], env["tc"]
        payload = {"title": "海外矿山停产", "symbol": "CU"}
        first = commander.handle_event("supply_shock", payload)
        self.assertFalse(first["deduplicated"])
        self.assertEqual(tc.require(first["task_id"]).status, Status.DONE)

        second = commander.handle_event("supply_shock", payload)
        self.assertTrue(second["deduplicated"])
        self.assertEqual(second["task_id"], first["task_id"])
        tasks = [t for t in tc.list_tasks(limit=100) if t.kind == "event_research"]
        self.assertEqual(len(tasks), 1)

        other = commander.handle_event("supply_shock", {"title": "另一事件", "symbol": "CU"})
        self.assertFalse(other["deduplicated"])
        self.assertNotEqual(other["task_id"], first["task_id"])


class TestPerformanceService(unittest.TestCase):
    def test_agent_performance_after_cycle(self):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        env = build_env(clock=clock)
        env["commander"].run_daily_cycle(symbols=("RB",))
        service = PerformanceService(env["db"])
        agents = {row["agent"]: row for row in service.agent_performance()}
        self.assertIn("commander", agents)
        self.assertIn("tech_analyst", agents)
        commander = agents["commander"]
        self.assertGreaterEqual(commander["tasks_total"], 1)
        self.assertEqual(commander["success_rate"], 1.0)
        self.assertEqual(commander["failed"], 0)
        self.assertEqual(commander["stability"], 1.0)
        self.assertEqual(commander["total_cost_cny"], 0.0)
        self.assertEqual(commander["avg_validation_score"], 1.0)
        usage = service.llm_usage()
        self.assertEqual(usage["calls"], 9)
        self.assertEqual(usage["failed_calls"], 0)
        self.assertIn("mock", usage["by_model"])

    def test_prediction_accuracy(self):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        db = Database(":memory:")
        review = ReviewService(db, clock=clock)
        review.record_prediction("2026-12-26", "RB", "看多", reference_price=3000.0)
        review.record_prediction("2026-12-26", "HC", "看空", reference_price=3000.0)
        insert_bars(db, "RB", [3010, 3030, 3060, 3090, 3100])
        insert_bars(db, "HC", [3010, 3030, 3060, 3090, 3100])
        review.evaluate_due("2027-01-05")
        stats = PerformanceService(db).prediction_accuracy()
        self.assertEqual(stats["predictions"], 2)
        self.assertEqual(stats["evaluated"], 2)
        self.assertEqual(stats["correct"], 1)
        self.assertEqual(stats["accuracy"], 0.5)
        self.assertEqual(stats["by_stance"]["看多"]["accuracy"], 1.0)
        self.assertEqual(stats["by_stance"]["看空"]["accuracy"], 0.0)


class TestVersions(unittest.TestCase):
    def test_version_snapshot_recorded_and_deduplicated(self):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        db = Database(":memory:")
        registry = VersionRegistry(db, clock=clock)
        settings = settings_for_test()
        first = registry.record(settings)
        self.assertTrue(first["created"])
        self.assertEqual(len(first["checksum"]), 16)
        self.assertEqual(first["prompt_checksum"], prompt_checksum())
        self.assertEqual(first["program_version"], "0.1.0")
        self.assertEqual(first["backtest_engine_version"], "bt-1.0")
        self.assertEqual(first["model_routes"]["light"], "mock")

        second = registry.record(settings)
        self.assertFalse(second["created"])
        self.assertEqual(second["checksum"], first["checksum"])
        self.assertEqual(len(registry.list()), 1)

        changed = settings_for_test(model_light="gpt-4o-mini", provider="deepseek",
                                    deepseek_api_key="k")
        third = registry.record(changed)
        self.assertTrue(third["created"])
        self.assertNotEqual(third["checksum"], first["checksum"])
        self.assertEqual(third["model_routes"]["light"], "gpt-4o-mini")
        self.assertEqual(len(registry.list()), 2)
        self.assertEqual(collect_versions(settings)["prompt_checksum"], prompt_checksum())


class TestPeriodBounds(unittest.TestCase):
    def test_period_bounds(self):
        self.assertEqual(period_bounds("daily", "2026-12-26"), ("2026-12-26", "2026-12-27"))
        self.assertEqual(period_bounds("weekly", "2026-W52"), ("2026-12-21", "2026-12-28"))
        self.assertEqual(period_bounds("monthly", "2026-12"), ("2026-12-01", "2027-01-01"))
        self.assertEqual(period_bounds("monthly", "2026-01"), ("2026-01-01", "2026-02-01"))
        self.assertEqual(week_key(datetime(2026, 12, 26)), "2026-W52")


class TestRuntimeAndReports(unittest.TestCase):
    def _runtime(self, clock, source=None, responder=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        settings = settings_for_test(reports_dir=Path(tmp.name))
        db = Database(":memory:")
        self.addCleanup(db.close)
        gateway = Gateway(db, settings, clock=clock)
        if responder:
            from ai_trade_company.gateway import MockProvider
            gateway.providers["mock"] = MockProvider(responder)
        runtime = AutonomousRuntime(
            db, settings, source=source, gateway=gateway, clock=clock
        )
        return runtime, settings, db

    def test_run_once_collects_events_and_generates_daily_report(self):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        runtime, settings, db = self._runtime(
            clock, source=fake_source(), responder=None
        )
        result = runtime.run_once(symbols=("RB", "SC"))
        self.assertIsNotNone(result["intel"])
        self.assertEqual(result["intel"]["quotes"], 3)
        self.assertEqual(result["cycle"]["root_task_id"][:5], "TASK-")
        self.assertEqual(
            runtime.tc.require(result["cycle"]["root_task_id"]).status, Status.DONE
        )
        self.assertEqual(len(result["events"]), 2)
        self.assertTrue(all(not e["deduplicated"] for e in result["events"]))
        for event in result["events"]:
            task = runtime.tc.require(event["task_id"])
            self.assertEqual(task.kind, "event_research")
            self.assertEqual(task.status, Status.DONE)

        self.assertIsNotNone(result["report_path"])
        report_path = Path(result["report_path"])
        self.assertTrue(report_path.exists())
        text = report_path.read_text(encoding="utf-8")
        self.assertIn("# 每日经营报告 · 2026-12-26", text)
        self.assertIn("## 智能体绩效", text)
        self.assertIn("## 预测验证", text)
        self.assertIn("## 成本与预算", text)

        report = runtime.reports.get_report("daily", "2026-12-26")
        self.assertEqual(report["summary"]["tasks"]["total"] > 0, True)
        self.assertEqual(report["summary"]["intel"]["reports"], 1)
        self.assertEqual(len(report["summary"]["agents"]) > 0, True)

        second = runtime.run_once(symbols=("RB", "SC"))
        self.assertTrue(all(e["deduplicated"] for e in second["events"]))
        event_tasks = [t for t in runtime.tc.list_tasks(limit=500)
                       if t.kind == "event_research"]
        self.assertEqual(len(event_tasks), 2)

    def test_weekly_and_monthly_reports_generated(self):
        clock = FixedClock(datetime(2026, 12, 28, 9, 0))  # Monday
        runtime, settings, db = self._runtime(clock, source=None)
        runtime.run_once(symbols=("RB",), intel=False, events=False)
        self.assertIsNotNone(runtime.reports.get_report("weekly", "2026-W52"))
        weekly_path = settings.reports_dir / "company_weekly_2026-W52.md"
        self.assertTrue(weekly_path.exists())
        self.assertIn("# 每周经营报告", weekly_path.read_text(encoding="utf-8"))

    def test_monthly_report_generated_on_first_day(self):
        clock = FixedClock(datetime(2027, 1, 1, 9, 0))
        runtime, settings, db = self._runtime(clock, source=None)
        runtime.run_once(symbols=("RB",), intel=False, events=False)
        report = runtime.reports.get_report("monthly", "2026-12")
        self.assertIsNotNone(report)
        monthly_path = settings.reports_dir / "company_monthly_2026-12.md"
        self.assertTrue(monthly_path.exists())
        self.assertIn("# 月度经营报告 · 2026-12", monthly_path.read_text(encoding="utf-8"))

    def test_runtime_recovers_stale_tasks(self):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        runtime, settings, db = self._runtime(clock, source=None)
        stale = runtime.tc.create_task(assignee="news_scanner", kind="news_scan", title="stale")
        runtime.tc.claim(stale.id, "news_scanner")
        clock.advance(minutes=45)
        result = runtime.run_once(symbols=("RB",), intel=False, events=False)
        self.assertEqual(len(result["recovered"]), 1)
        self.assertEqual(result["recovered"][0]["task_id"], stale.id)
        events = runtime.tc.events(stale.id)
        self.assertIn("recovered", [e["type"] for e in events])
        self.assertEqual(runtime.tc.require(stale.id).status, Status.DONE)

    def test_report_service_daily_manual(self):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        runtime, settings, db = self._runtime(clock, source=None)
        runtime.commander.run_daily_cycle(symbols=("RB",))
        service = ReportService(db, settings, clock=clock)
        path = service.daily_report("2026-12-26")
        self.assertTrue(Path(path).exists())
        summary = service.get_report("daily", "2026-12-26")["summary"]
        self.assertTrue(summary["tasks"]["total"] > 0)
        self.assertEqual(summary["approvals_pending"], 0)
        service.weekly_report("2026-W52")
        service.monthly_report("2026-12")
        self.assertEqual(len(service.list_reports()), 3)


if __name__ == "__main__":
    unittest.main()
