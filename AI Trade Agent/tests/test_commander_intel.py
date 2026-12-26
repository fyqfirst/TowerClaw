from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from ai_trade_company.intel.pipeline import IntelPipeline
from ai_trade_company.models import Status
from tests.helpers import FixedClock, build_env, settings_for_test
from tests.intel_fixtures import fake_source


class TestCommanderWithIntel(unittest.TestCase):
    def test_cycle_injects_intel_context_into_scan_tasks(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        env = build_env(clock=clock)
        settings = settings_for_test(reports_dir=Path(tmp.name))
        pipeline = IntelPipeline(env["db"], settings, source=fake_source(), clock=clock)
        snapshot = pipeline.run(symbols=["RB"], intl_symbols=["CL"], history=True,
                                history_workers=1, news_limit=5)

        result = env["commander"].run_daily_cycle(symbols=("RB",), intel_snapshot=snapshot)
        tc = env["tc"]
        children = tc.list_tasks(parent_id=result["root_task_id"], limit=50)
        market = [t for t in children if t.kind == "market_scan"][0]
        news = [t for t in children if t.kind == "news_scan"][0]

        market_ctx = market.input["intel_context"]
        self.assertEqual(market_ctx["quotes"]["count"], 2)
        self.assertTrue(
            any(a["kind"] == "breakout_up_20d" for a in market_ctx["anomalies"])
        )
        news_ctx = news.input["intel_context"]
        self.assertEqual(news_ctx["news"]["count"], 2)
        self.assertTrue(news_ctx["news"]["major"])
        self.assertEqual(tc.require(result["root_task_id"]).status, Status.DONE)
        self.assertTrue(all(t.status == Status.DONE for t in children))


if __name__ == "__main__":
    unittest.main()
