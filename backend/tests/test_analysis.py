from __future__ import annotations

import unittest
from dataclasses import replace

from backend.analysis.engine import analysis_for
from backend.core.config import Config
from backend.risk.plan import build_plan, plan_for
from backend.tests import fixtures as fx


class TestEvidenceDrivenAnalysis(unittest.TestCase):
    def setUp(self):
        self.inst = fx.instruments()
        self.funds = fx.fundamentals()
        self.news = fx.news()
        self.glob = fx.globals_()
        self.cfg = Config()

    def _run(self, code):
        return analysis_for(
            self.inst[code], self.cfg,
            fundamental=self.funds.get(code),
            flow=fx.flow.get(code, 0.0),
            news=self.news, globals_=self.glob,
        )

    def test_bullish_copper(self):
        a = self._run("CU")
        self.assertEqual(a.direction, "long")
        self.assertGreater(a.long_score, a.short_score)
        self.assertEqual(a.long_score, 81)
        self.assertEqual(a.short_score, 19)
        self.assertEqual(a.conclusion, "方向初步成立")
        self.assertEqual(a.confidence, "中")
        self.assertEqual(a.sufficiency, "充分")
        self.assertFalse(a.mismatch)

    def test_bearish_crude(self):
        a = self._run("SC")
        self.assertEqual(a.direction, "short")
        self.assertGreater(a.short_score, a.long_score)
        self.assertEqual(a.long_score, 32)
        self.assertEqual(a.short_score, 68)
        self.assertEqual(a.conclusion, "方向初步成立")

    def test_independent_of_preset_signal_direction(self):
        long_inst = replace(self.inst["CU"], signal_dir="long")
        short_inst = replace(self.inst["CU"], signal_dir="short")
        a1 = analysis_for(long_inst, self.cfg, self.funds["CU"], fx.flow["CU"], self.news, self.glob)
        a2 = analysis_for(short_inst, self.cfg, self.funds["CU"], fx.flow["CU"], self.news, self.glob)
        self.assertEqual(a1.direction, a2.direction)
        self.assertEqual(a1.long_score, a2.long_score)
        self.assertEqual(a1.short_score, a2.short_score)
        self.assertEqual(a1.conclusion, a2.conclusion)
        self.assertFalse(a1.mismatch)
        self.assertTrue(a2.mismatch)  # derived long vs preset short

    def test_deterministic_no_randomness(self):
        a1 = self._run("CU")
        a2 = self._run("CU")
        self.assertEqual((a1.long_score, a1.short_score, round(a1.net, 6), a1.direction),
                         (a2.long_score, a2.short_score, round(a2.net, 6), a2.direction))
        self.assertEqual(a1.invalidations, a2.invalidations)

    def test_insufficient_data_allows_cannot_judge(self):
        a = analysis_for(self.inst["IF"], self.cfg, fundamental=None, flow=0.0, news=[], globals_=[])
        self.assertEqual(a.direction, "neutral")
        self.assertEqual(a.conclusion, "无法判断（数据不足）")
        self.assertEqual(a.long_score, 50)
        self.assertEqual(a.short_score, 50)
        self.assertIn("部分不足", a.sufficiency)
        self.assertIsNone(a.dims["基本面"])
        self.assertTrue(any(e["status"] == "未接入" for e in a.evidence))

    def test_missing_fund_still_can_conclude_with_lower_confidence(self):
        inst = replace(self.inst["IF"], trend=88, chg_pct=2.0, tags=["趋势启动"])
        news = [fx.NewsItem(["IF"], "up", "高")]
        a = analysis_for(inst, self.cfg, fundamental=None, flow=8.0, news=news, globals_=[])
        self.assertEqual(a.direction, "long")
        self.assertEqual(a.conclusion, "方向初步成立")
        self.assertEqual(a.confidence, "中")
        self.assertIn("部分不足", a.sufficiency)

    def test_invalidation_uses_unified_plan_stop(self):
        a = self._run("CU")
        plan = build_plan(self.inst["CU"], self.cfg, "long")
        self.assertEqual(plan.stop, 72990.0)
        self.assertEqual(a.plan.stop, plan.stop)
        self.assertEqual(a.invalidations[0], "日线跌破 72,990（结构失效）")
        pr = plan_for(self.inst["CU"], fx.positions(), self.inst, self.cfg)
        self.assertEqual(pr.plan.stop, plan.stop)

    def test_evidence_ids_and_dimensions(self):
        a = self._run("CU")
        ids = [e["id"] for e in a.evidence]
        self.assertEqual(ids, ["E1", "E2", "E3", "E4", "E5", "E6"])
        self.assertEqual(len(a.pairs), 6)
        self.assertEqual(len(a.analysts), 6)
        for k in ("技术", "资金", "基本面", "资讯", "宏观", "跨市场"):
            self.assertIn(k, a.rationale)


if __name__ == "__main__":
    unittest.main()
