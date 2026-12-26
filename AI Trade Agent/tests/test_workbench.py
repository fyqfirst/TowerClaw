from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from ai_trade_company.agents import build_agents
from ai_trade_company.backtest.service import BacktestService
from ai_trade_company.commander import Commander
from ai_trade_company.db import Database
from ai_trade_company.gateway import Gateway
from ai_trade_company.ops.reports import ReportService
from ai_trade_company.paper.broker import PaperBroker
from ai_trade_company.paper.risk_engine import RiskLimits
from ai_trade_company.task_center import TaskCenter
from ai_trade_company.workbench.api import create_app
from tests.helpers import FixedClock, settings_for_test
from tests.test_backtest_service import make_trend_bars


class TestWorkbenchApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.db_path = root / "company.db"
        self.reports_dir = root / "reports"
        self.settings = settings_for_test(db_path=self.db_path, reports_dir=self.reports_dir)
        self.clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        db = Database(self.db_path)
        tc = TaskCenter(db, clock=self.clock, default_task_cost=2.0)
        gateway = Gateway(db, self.settings, clock=self.clock)
        agents = build_agents(tc, gateway)
        paper = PaperBroker(db, RiskLimits(), initial_capital=30000.0, clock=self.clock)
        commander = Commander(tc, agents, paper=paper)
        self.cycle = commander.run_daily_cycle(symbols=("RB",))
        self.root_task_id = self.cycle["root_task_id"]
        self.db = db
        self.tc = tc
        self.approval = tc.create_approval("paid_data_add", {"vendor": "测试数据商"})
        ReportService(db, self.settings, clock=self.clock).daily_report("2026-12-26")
        BacktestService(db, clock=self.clock).run_backtest(
            symbol="RB", bars=make_trend_bars(80)
        )
        db.close()
        self.app = create_app(db_path=str(self.db_path), settings=self.settings)
        self.client = TestClient(self.app)

    def test_index_html_served(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("AI 交易智能体公司", response.text)
        self.assertIn("审批中心", response.text)

    def test_health(self):
        data = self.client.get("/api/health").json()
        self.assertTrue(data["ok"])

    def test_overview_contains_commander_agents_paper_reports(self):
        data = self.client.get("/api/overview").json()
        commander = data["commander"]
        self.assertIsNotNone(commander["root"])
        self.assertEqual(commander["root"]["id"], self.root_task_id)
        self.assertEqual(len(commander["children"]), 8)
        self.assertIsNotNone(commander["report"])
        self.assertEqual(commander["cross_validation"]["symbols"][0]["symbol"], "RB")

        self.assertTrue(data["agents"])
        self.assertIn("commander", [a["agent"] for a in data["agents"]])
        self.assertIsNotNone(data["paper"]["account"])
        self.assertEqual(data["paper"]["account"]["initial_capital"], 30000.0)
        self.assertEqual(data["pending_approvals"], 1)
        self.assertTrue(data["reports"])
        self.assertEqual(data["budget"]["monthly_budget_cny"], 1000.0)
        self.assertFalse(data["intel"]["available"])

    def test_tasks_and_task_detail(self):
        tasks = self.client.get("/api/tasks").json()
        self.assertTrue(any(t["id"] == self.root_task_id for t in tasks))
        detail = self.client.get("/api/tasks/%s" % self.root_task_id).json()
        self.assertEqual(detail["task"]["kind"], "cycle_synthesis")
        self.assertEqual(detail["task"]["status"], "done")
        self.assertTrue(detail["events"])
        self.assertTrue(any(r["agent"] == "commander" for r in detail["reports"]))
        self.assertEqual(self.client.get("/api/tasks/NOPE").status_code, 404)

    def test_paper_performance_and_predictions(self):
        paper = self.client.get("/api/paper").json()
        self.assertEqual(paper["account"]["equity"], 30000.0)
        self.assertEqual(paper["positions"], [])
        performance = self.client.get("/api/performance").json()
        self.assertIn("agents", performance)
        self.assertIn("predictions", performance)
        self.assertIn("llm", performance)
        predictions = self.client.get("/api/predictions").json()
        self.assertEqual(len(predictions), 1)
        knowledge = self.client.get("/api/knowledge").json()
        self.assertEqual(knowledge, [])
        intel = self.client.get("/api/intel/latest").json()
        self.assertFalse(intel["available"])

    def test_strategies_and_versions(self):
        strategies = self.client.get("/api/strategies").json()["strategies"]
        self.assertEqual(len(strategies), 1)
        self.assertEqual(len(strategies[0]["runs"]), 1)
        versions = self.client.get("/api/versions").json()
        self.assertIn("current", versions)
        self.assertIn("prompt_checksum", versions["current"])

    def test_approvals_list_and_resolve(self):
        approvals = self.client.get("/api/approvals").json()
        self.assertEqual(len(approvals), 1)
        self.assertEqual(approvals[0]["status"], "pending")
        self.assertEqual(approvals[0]["label"], "增加付费数据接口")

        response = self.client.post(
            "/api/approvals/%s/resolve" % self.approval.id,
            json={"approved": True, "note": "工作台批准"},
        )
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["status"], "approved")
        self.assertEqual(result["resolved_by"], "human")

        pending = self.client.get("/api/approvals?status=pending").json()
        self.assertEqual(pending, [])
        bad = self.client.post(
            "/api/approvals/%s/resolve" % self.approval.id,
            json={"approved": False},
        )
        self.assertEqual(bad.status_code, 400)
        missing = self.client.post(
            "/api/approvals/NOPE/resolve", json={"approved": True}
        )
        self.assertEqual(missing.status_code, 400)

    def test_reports_list_and_markdown_detail(self):
        reports = self.client.get("/api/reports").json()
        self.assertEqual(len(reports), 1)
        self.assertEqual(reports[0]["period_type"], "daily")
        detail = self.client.get("/api/reports/daily/2026-12-26").json()
        self.assertIn("# 每日经营报告 · 2026-12-26", detail["markdown"])
        self.assertEqual(detail["summary"]["tasks"]["total"] > 0, True)
        self.assertEqual(self.client.get("/api/reports/daily/1999-01-01").status_code, 404)
        self.assertEqual(self.client.get("/api/reports/unknown/2026-12-26").status_code, 400)


if __name__ == "__main__":
    unittest.main()
