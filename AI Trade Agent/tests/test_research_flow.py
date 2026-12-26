from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from ai_trade_company.gateway import mock_report_for
from ai_trade_company.intel.pipeline import IntelPipeline
from ai_trade_company.models import Status
from ai_trade_company.research.cross_check import cross_check_symbol
from tests.helpers import FixedClock, build_env, settings_for_test
from tests.intel_fixtures import FakeIntelSource, sample_intel_data

RESEARCH_KEYS = ("summary", "market_state", "stance", "evidence", "bull_case", "bear_case",
                 "scenarios", "invalidates_if", "data_gaps", "next_checks", "confidence")


def report_payload(stance="中性", invalidates=True, disagreements=None):
    payload = {
        "summary": "测试报告",
        "market_state": "震荡",
        "stance": stance,
        "evidence": [{"claim": "c", "source": "s", "as_of": "2026-12-25"}],
        "bull_case": ["多"],
        "bear_case": ["空"],
        "scenarios": [{"name": "基准", "probability": 0.7, "condition": "条件"}],
        "invalidates_if": ["失效条件"] if invalidates else [],
        "data_gaps": [],
        "next_checks": [],
        "confidence": 0.5,
    }
    if disagreements is not None:
        payload["disagreements"] = disagreements
    return payload


class TestCrossCheck(unittest.TestCase):
    def test_consistent_when_all_aligned(self):
        result = cross_check_symbol("RB", {
            "tech_analysis": report_payload("看多"),
            "fundamental_analysis": report_payload("看多"),
            "macro_analysis": report_payload("中性"),
            "strategy_research": report_payload("看多", disagreements=[]),
            "risk_review": {"verdict": "approve"},
        })
        self.assertEqual(result["status"], "consistent")
        self.assertEqual(result["conflicts"], [])
        self.assertEqual(result["strategy_stance"], "看多")
        self.assertEqual(result["upstream_stances"],
                         {"tech_analysis": "看多", "fundamental_analysis": "看多",
                          "macro_analysis": "中性"})

    def test_strategy_against_majority(self):
        result = cross_check_symbol("RB", {
            "tech_analysis": report_payload("看多"),
            "fundamental_analysis": report_payload("看多"),
            "macro_analysis": report_payload("中性"),
            "strategy_research": report_payload("看空", disagreements=["与研究员一致"]),
            "risk_review": {"verdict": "approve"},
        })
        self.assertEqual(result["status"], "conflict")
        types = [c["type"] for c in result["conflicts"]]
        self.assertIn("strategy_against_majority", types)

    def test_upstream_disagreement_undeclared(self):
        result = cross_check_symbol("RB", {
            "tech_analysis": report_payload("看多"),
            "fundamental_analysis": report_payload("看空"),
            "macro_analysis": report_payload("中性"),
            "strategy_research": report_payload("中性", disagreements=[]),
            "risk_review": {"verdict": "approve"},
        })
        types = [c["type"] for c in result["conflicts"]]
        self.assertIn("upstream_disagreement", types)
        self.assertIn("disagreement_not_declared", types)

    def test_upstream_disagreement_declared(self):
        result = cross_check_symbol("RB", {
            "tech_analysis": report_payload("看多"),
            "fundamental_analysis": report_payload("看空"),
            "macro_analysis": report_payload("中性"),
            "strategy_research": report_payload("中性", disagreements=["技术面与基本面分歧"]),
            "risk_review": {"verdict": "approve"},
        })
        types = [c["type"] for c in result["conflicts"]]
        self.assertIn("upstream_disagreement", types)
        self.assertNotIn("disagreement_not_declared", types)

    def test_missing_invalidation_is_conflict(self):
        result = cross_check_symbol("RB", {
            "tech_analysis": report_payload("中性"),
            "strategy_research": report_payload("中性", invalidates=False, disagreements=[]),
            "risk_review": {"verdict": "approve"},
        })
        types = [c["type"] for c in result["conflicts"]]
        self.assertIn("missing_invalidation", types)
        checks = {c["name"]: c["ok"] for c in result["checks"]}
        self.assertFalse(checks["invalidates_if"])

    def test_risk_rejected_and_needs_evidence(self):
        base = {
            "tech_analysis": report_payload("中性"),
            "strategy_research": report_payload("中性", disagreements=[]),
        }
        rejected = cross_check_symbol("RB", dict(base, risk_review={"verdict": "reject"}))
        self.assertEqual(rejected["status"], "risk_rejected")
        self.assertIn("risk_rejected", [c["type"] for c in rejected["conflicts"]])

        needs = cross_check_symbol("RB", dict(base, risk_review={"verdict": "needs_more_evidence"}))
        self.assertEqual(needs["status"], "needs_evidence")

    def test_missing_strategy_does_not_crash(self):
        result = cross_check_symbol("RB", {"tech_analysis": report_payload("看多")})
        self.assertEqual(result["status"], "consistent")
        self.assertIsNone(result["strategy_stance"])


class TestResearchFlow(unittest.TestCase):
    def _setup(self, responders=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        env = build_env(clock=clock, responders=responders)
        settings = settings_for_test(reports_dir=Path(tmp.name))
        data = sample_intel_data()
        data["news"].append({
            "source": "sina_live", "source_id": "104",
            "text": "【螺纹钢库存下降】多家钢厂检修增多，市场供应收缩。",
            "published_at": "2026-12-26 08:30:00",
        })
        data["news"].append({
            "source": "sina_live", "source_id": "105",
            "text": "【央行宣布降准】释放长期流动性。",
            "published_at": "2026-12-26 08:40:00",
        })
        source = FakeIntelSource(data["quotes"], data["bars"], data["news"])
        pipeline = IntelPipeline(env["db"], settings, source=source, clock=clock)
        snapshot = pipeline.run(symbols=["RB"], intl_symbols=["CL"], history=True,
                                history_workers=1, news_limit=10)
        return env, snapshot

    def test_research_tasks_receive_symbol_and_macro_context(self):
        env, snapshot = self._setup()
        tc, commander = env["tc"], env["commander"]
        result = commander.run_daily_cycle(symbols=("RB",), intel_snapshot=snapshot)
        children = tc.list_tasks(parent_id=result["root_task_id"], limit=50)

        def find(kind):
            return [t for t in children if t.kind == kind][0]

        tech_ctx = find("tech_analysis").input["intel_context"]
        self.assertEqual(tech_ctx["quote"]["symbol"], "RB")
        self.assertTrue(any(a["kind"] == "breakout_up_20d" for a in tech_ctx["anomalies"]))
        self.assertTrue(any("螺纹钢" in n["title"] for n in tech_ctx["news"]))

        fundamental_ctx = find("fundamental_analysis").input["intel_context"]
        self.assertEqual(fundamental_ctx["quote"]["symbol"], "RB")

        macro_ctx = find("macro_analysis").input["intel_context"]
        self.assertTrue(any("降准" in n["title"] for n in macro_ctx["macro_news"]))
        self.assertTrue(macro_ctx["top_movers"])

        self.assertTrue(find("strategy_research").input["intel_context"]["quote"]["symbol"], "RB")

    def test_cross_validation_saved_and_injected_into_synthesis(self):
        env, snapshot = self._setup()
        tc, commander, agents = env["tc"], env["commander"], env["agents"]
        result = commander.run_daily_cycle(symbols=("RB",), intel_snapshot=snapshot)

        cv = result["cross_validation"]
        self.assertEqual(len(cv), 1)
        self.assertEqual(cv[0]["symbol"], "RB")
        self.assertEqual(cv[0]["status"], "consistent")
        self.assertEqual(cv[0]["strategy_stance"], "中性")

        root = tc.require(result["root_task_id"])
        self.assertEqual(root.status, Status.DONE)
        self.assertIn("cross_validation", root.input)
        report_ids = [r["agent"] for r in tc.reports_for_task(root.id)]
        self.assertIn("cross_check", report_ids)
        self.assertIn("commander", report_ids)

        messages = agents["commander"].build_messages(root)
        user = json.loads(messages[1]["content"])
        self.assertEqual(user["instructions"]["cross_validation"][0]["symbol"], "RB")

    def test_conflict_detected_in_cycle(self):
        def responder(messages):
            payload = json.loads(messages[1]["content"])
            base = mock_report_for(messages)
            kind = payload.get("kind")
            if kind == "tech_analysis":
                base["stance"] = "看多"
            elif kind == "fundamental_analysis":
                base["stance"] = "看多"
            elif kind == "macro_analysis":
                base["stance"] = "中性"
            elif kind == "strategy_research":
                base["stance"] = "看空"
                base["disagreements"] = []
            return base

        env, snapshot = self._setup(responders={"mock": responder})
        result = env["commander"].run_daily_cycle(symbols=("RB",), intel_snapshot=snapshot)
        cv = result["cross_validation"][0]
        self.assertEqual(cv["status"], "conflict")
        self.assertEqual(cv["upstream_stances"]["tech_analysis"], "看多")
        self.assertEqual(cv["strategy_stance"], "看空")
        types = [c["type"] for c in cv["conflicts"]]
        self.assertIn("strategy_against_majority", types)
        self.assertEqual(env["tc"].require(result["root_task_id"]).status, Status.DONE)

    def test_risk_rejection_visible_in_cycle(self):
        def responder(messages):
            base = mock_report_for(messages)
            payload = json.loads(messages[1]["content"])
            if payload.get("kind") == "risk_review":
                base["verdict"] = "reject"
                base["risks"] = ["证据不足"]
            return base

        env, snapshot = self._setup(responders={"mock": responder})
        result = env["commander"].run_daily_cycle(symbols=("RB",), intel_snapshot=snapshot)
        cv = result["cross_validation"][0]
        self.assertEqual(cv["status"], "risk_rejected")
        self.assertEqual(cv["risk_verdict"], "reject")
        self.assertIn("risk_rejected", [c["type"] for c in cv["conflicts"]])


if __name__ == "__main__":
    unittest.main()
