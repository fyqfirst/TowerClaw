from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from ai_trade_company.config import Settings
from ai_trade_company.db import Database
from ai_trade_company.intel.pipeline import IntelPipeline
from ai_trade_company.intel.store import IntelStore
from tests.helpers import FixedClock
from tests.intel_fixtures import FakeIntelSource, fake_source, sample_intel_data


class TestIntelPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = Settings(db_path=":memory:", reports_dir=Path(self.tmp.name),
                                 provider="mock")
        self.clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        self.db = Database(":memory:")
        self.data = sample_intel_data()

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def _pipeline(self, source):
        return IntelPipeline(self.db, self.settings, source=source, clock=self.clock)

    def test_full_pipeline_builds_report_and_store(self):
        source = FakeIntelSource(self.data["quotes"], self.data["bars"], self.data["news"])
        snapshot = self._pipeline(source).run(
            symbols=["RB", "SC"], intl_symbols=["CL"], history=True,
            history_workers=2, news_limit=10,
        )

        self.assertEqual(snapshot.date, "2026-12-26")
        self.assertEqual(len(snapshot.quotes), 3)
        kinds = {a.kind for a in snapshot.anomalies}
        self.assertIn("breakout_up_20d", kinds)
        self.assertIn("intraday_move", kinds)
        self.assertEqual(len(snapshot.news), 2)
        self.assertEqual(snapshot.news_new_count, 2)

        self.assertIsNotNone(snapshot.report_path)
        report_path = Path(snapshot.report_path)
        self.assertTrue(report_path.exists())
        text = report_path.read_text(encoding="utf-8")
        self.assertIn("# 每日市场情报报告 · 2026-12-26", text)
        self.assertIn("## 2. 市场异常", text)
        self.assertIn("breakout_up_20d", text.replace("突破20日区间上沿", "breakout_up_20d"))
        self.assertIn("## 3. 重大资讯预警", text)
        self.assertIn("OPEC宣布原油减产", text)
        self.assertIn("## 7. 数据缺失与局限说明", text)

        store = IntelStore(self.db)
        self.assertEqual(
            self.db.query_one("SELECT COUNT(*) AS n FROM quotes")["n"], 3
        )
        self.assertEqual(
            self.db.query_one("SELECT COUNT(*) AS n FROM daily_bars")["n"], 75
        )
        self.assertEqual(
            self.db.query_one("SELECT COUNT(*) AS n FROM news_items")["n"], 2
        )
        stored_anomalies = store.anomalies_for_date("2026-12-26")
        self.assertEqual(len(stored_anomalies), len(snapshot.anomalies))
        report_row = store.latest_report()
        self.assertEqual(report_row["run_date"], "2026-12-26")
        self.assertEqual(report_row["summary"]["quotes"], 3)

        summary = snapshot.summary_dict()
        self.assertEqual(summary["news_new"], 2)
        self.assertGreaterEqual(summary["major_news"], 1)
        context = snapshot.agent_context()
        self.assertEqual(context["quotes"]["count"], 3)
        self.assertTrue(context["anomalies"])
        self.assertEqual(context["news"]["count"], 2)
        self.assertTrue(context["news"]["major"])

    def test_second_run_dedupes_news_and_reuses_stored_bars(self):
        source = FakeIntelSource(self.data["quotes"], self.data["bars"], self.data["news"])
        pipeline = self._pipeline(source)
        first = pipeline.run(symbols=["RB", "SC"], intl_symbols=["CL"], history=True,
                             history_workers=2, news_limit=10)
        self.assertEqual(first.news_new_count, 2)

        offline_source = FakeIntelSource(self.data["quotes"], {}, self.data["news"])
        second = IntelPipeline(self.db, self.settings, source=offline_source,
                               clock=self.clock).run(
            symbols=["RB", "SC"], intl_symbols=["CL"], history=False, news_limit=10
        )
        self.assertEqual(second.news_new_count, 0)
        kinds = {a.kind for a in second.anomalies}
        self.assertIn("breakout_up_20d", kinds)
        stored = IntelStore(self.db).anomalies_for_date("2026-12-26")
        self.assertEqual(len(stored), len(second.anomalies))
        self.assertEqual(
            self.db.query_one("SELECT COUNT(*) AS n FROM news_items")["n"], 2
        )

    def test_source_failure_is_graceful_and_reported(self):
        source = FakeIntelSource(quotes_error="quotes down", news_error="news down")
        snapshot = self._pipeline(source).run(
            symbols=["RB"], intl_symbols=["CL"], history=False, news_limit=5
        )
        self.assertEqual(snapshot.quotes, [])
        self.assertEqual(snapshot.anomalies, [])
        self.assertEqual(snapshot.news, [])
        issues = [item["issue"] for item in snapshot.quality_issues]
        self.assertIn("行情获取失败", issues)
        self.assertIn("资讯获取失败", issues)
        text = Path(snapshot.report_path).read_text(encoding="utf-8")
        self.assertIn("行情获取失败", text)
        self.assertIn("数据源 sina_quotes: 失败", text)

    def test_partial_history_failure_still_scans_realtime(self):
        source = FakeIntelSource(
            self.data["quotes"], self.data["bars"], self.data["news"],
            daily_errors={("domestic", "RB"): "daily timeout"},
        )
        snapshot = self._pipeline(source).run(
            symbols=["RB", "SC"], intl_symbols=["CL"], history=True,
            history_workers=2, news_limit=5,
        )
        issues = [item["issue"] for item in snapshot.quality_issues]
        self.assertIn("部分品种日线获取失败", issues)
        kinds_rb = {a.kind for a in snapshot.anomalies if a.symbol == "RB"}
        self.assertIn("intraday_move", kinds_rb)
        self.assertNotIn("breakout_up_20d", kinds_rb)
        kinds_sc = {a.kind for a in snapshot.anomalies if a.symbol == "SC"}
        self.assertEqual(kinds_sc, set())

    def test_missing_quote_reported(self):
        source = FakeIntelSource(
            [q for q in self.data["quotes"] if q.symbol != "SC"],
            self.data["bars"], [], daily_errors=None,
        )
        snapshot = self._pipeline(source).run(
            symbols=["RB", "SC"], intl_symbols=["CL"], history=True,
            history_workers=2, news_limit=5,
        )
        issues = [item["issue"] for item in snapshot.quality_issues]
        self.assertIn("部分品种行情缺失", issues)


if __name__ == "__main__":
    unittest.main()
