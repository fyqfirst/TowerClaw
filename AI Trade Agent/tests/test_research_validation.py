from __future__ import annotations

import unittest
from datetime import datetime

from ai_trade_company.gateway import UNIVERSAL_MOCK_KEYS
from ai_trade_company.models import KIND_TO_ROLE, Status
from ai_trade_company.research.stance import extract_stance, normalize_stance
from ai_trade_company.research.validator import validate_report
from tests.helpers import FixedClock, build_env


def valid_research_payload() -> dict:
    return {
        "summary": "研究报告",
        "market_state": "震荡偏强",
        "stance": "看多",
        "evidence": [{"claim": "价格突破20日高点", "source": "sina_daily",
                      "as_of": "2026-12-25"}],
        "bull_case": ["量仓齐增"],
        "bear_case": ["需求走弱"],
        "scenarios": [
            {"name": "基准", "probability": 0.6, "condition": "站稳均线"},
            {"name": "转弱", "probability": 0.4, "condition": "跌破支撑"},
        ],
        "invalidates_if": ["收盘跌破支撑位"],
        "data_gaps": [],
        "next_checks": ["跟踪库存数据"],
        "confidence": 0.6,
    }


class TestStance(unittest.TestCase):
    def test_normalize_stance(self):
        self.assertEqual(normalize_stance("看多"), "看多")
        self.assertEqual(normalize_stance("强烈偏空"), "看空")
        self.assertEqual(normalize_stance("观望"), "中性")
        self.assertEqual(normalize_stance("待定"), "待定")
        self.assertEqual(normalize_stance("不确定，需要观察"), "待定")
        self.assertIsNone(normalize_stance("buy"))
        self.assertIsNone(normalize_stance(""))
        self.assertIsNone(normalize_stance(None))

    def test_extract_stance(self):
        self.assertEqual(extract_stance({"stance": "看空"}), "看空")
        self.assertEqual(extract_stance({"recommendation": "建议逢高做空"}), "看空")
        self.assertEqual(extract_stance({"summary": "短期看涨"}), "看多")
        self.assertEqual(extract_stance({}), "待定")
        self.assertEqual(extract_stance(None), "待定")


class TestValidator(unittest.TestCase):
    def test_valid_research_payload_passes(self):
        result = validate_report("tech_analysis", valid_research_payload())
        self.assertTrue(result["ok"], result["issues"])
        self.assertEqual(result["score"], 1.0)

    def test_strategy_requires_recommendation_and_disagreements(self):
        payload = valid_research_payload()
        result = validate_report("strategy_research", payload)
        self.assertFalse(result["ok"])
        messages = [i["message"] for i in result["issues"]]
        self.assertTrue(any("recommendation" in m for m in messages))
        self.assertTrue(any("disagreements" in m for m in messages))

        payload["recommendation"] = "逢低试多"
        payload["disagreements"] = []
        self.assertTrue(validate_report("strategy_research", payload)["ok"])

    def test_missing_bull_case_is_critical(self):
        payload = valid_research_payload()
        payload["bull_case"] = []
        result = validate_report("fundamental_analysis", payload)
        self.assertFalse(result["ok"])
        self.assertTrue(any("bull_case" in i["message"] for i in result["issues"]))

    def test_evidence_must_be_traceable(self):
        payload = valid_research_payload()
        payload["evidence"] = [{"claim": "无来源结论"}]
        result = validate_report("macro_analysis", payload)
        self.assertFalse(result["ok"])
        messages = [i["message"] for i in result["issues"]]
        self.assertTrue(any("source" in m for m in messages))
        self.assertTrue(any("as_of" in m for m in messages))

        payload["evidence"] = []
        self.assertFalse(validate_report("macro_analysis", payload)["ok"])

    def test_confidence_and_stance_and_scenarios(self):
        payload = valid_research_payload()
        payload["confidence"] = 1.5
        payload["stance"] = "buy"
        payload["scenarios"] = [{"name": "基准", "probability": 0.6}]
        result = validate_report("tech_analysis", payload)
        self.assertFalse(result["ok"])
        messages = [i["message"] for i in result["issues"]]
        self.assertTrue(any("confidence" in m for m in messages))
        self.assertTrue(any("stance" in m for m in messages))
        self.assertTrue(any("condition" in m for m in messages))

    def test_probability_sum_is_warning_not_critical(self):
        payload = valid_research_payload()
        payload["scenarios"] = [
            {"name": "基准", "probability": 0.8, "condition": "a"},
            {"name": "转弱", "probability": 0.7, "condition": "b"},
        ]
        result = validate_report("tech_analysis", payload)
        self.assertTrue(result["ok"])
        self.assertGreaterEqual(result["warning_count"], 1)

    def test_risk_verdict_validated(self):
        base = dict(UNIVERSAL_MOCK_KEYS)
        base["verdict"] = "maybe"
        self.assertFalse(validate_report("risk_review", base)["ok"])
        base["verdict"] = "approve"
        self.assertTrue(validate_report("risk_review", base)["ok"])

    def test_trade_plan_direction_validated(self):
        base = dict(UNIVERSAL_MOCK_KEYS)
        base["plan"] = {"symbol": "RB", "direction": "unknown"}
        self.assertFalse(validate_report("trade_plan", base)["ok"])
        base["plan"] = {"symbol": "RB", "direction": "long"}
        self.assertTrue(validate_report("trade_plan", base)["ok"])

    def test_mock_payload_passes_every_known_kind(self):
        for kind in KIND_TO_ROLE:
            result = validate_report(kind, dict(UNIVERSAL_MOCK_KEYS))
            self.assertTrue(result["ok"], "%s: %s" % (kind, result["issues"]))

    def test_non_dict_payload_fails(self):
        self.assertFalse(validate_report("tech_analysis", "not a dict")["ok"])


class TestAgentValidationGate(unittest.TestCase):
    def _env(self, responder=None):
        clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        responders = {"mock": responder} if responder else None
        return build_env(clock=clock, responders=responders)

    def test_invalid_report_is_rejected_and_retried(self):
        env = self._env(lambda messages: {"summary": "只有摘要"})
        tc, agents = env["tc"], env["agents"]
        task = tc.create_task(assignee="tech_analyst", kind="tech_analysis", title="t")
        outcome = agents["tech_analyst"].run(task.id)
        self.assertEqual(outcome["status"], Status.PENDING)
        self.assertIn("交付标准", outcome["error"])
        self.assertIsNone(tc.report_for_task(task.id))

        outcome2 = agents["tech_analyst"].run(task.id)
        self.assertEqual(outcome2["status"], Status.FAILED)
        self.assertEqual(tc.require(task.id).attempts, 2)
        self.assertIsNone(tc.report_for_task(task.id))

    def test_valid_report_records_validation(self):
        env = self._env()
        tc, agents = env["tc"], env["agents"]
        task = tc.create_task(assignee="tech_analyst", kind="tech_analysis", title="t")
        outcome = agents["tech_analyst"].run(task.id)
        self.assertEqual(outcome["status"], Status.DONE)
        report = tc.report_for_task(task.id)
        self.assertTrue(report["payload"]["validation"]["ok"])
        self.assertEqual(report["payload"]["validation"]["score"], 1.0)


if __name__ == "__main__":
    unittest.main()
