from __future__ import annotations

import unittest

from ai_trade_company.models import (
    APPROVAL_KIND_LABELS,
    APPROVAL_REQUIRED_KINDS,
    KIND_TO_ROLE,
)
from ai_trade_company.registry import REGISTRY, ROLE_IDS


class TestRegistry(unittest.TestCase):
    def test_twelve_logical_roles(self):
        self.assertEqual(len(REGISTRY), 12)
        self.assertEqual(
            set(ROLE_IDS),
            {
                "commander", "news_scanner", "market_scanner", "data_quality",
                "tech_analyst", "fundamental_analyst", "macro_analyst",
                "strategy_analyst", "paper_trader", "risk_officer",
                "backtester", "reviewer",
            },
        )

    def test_centers(self):
        centers = {spec.center for spec in REGISTRY.values()}
        self.assertEqual(
            centers,
            {"指挥中心", "情报中心", "研究中心", "交易中心", "风控中心", "验证中心"},
        )
        self.assertEqual(REGISTRY["commander"].center, "指挥中心")
        self.assertEqual(REGISTRY["risk_officer"].center, "风控中心")
        self.assertEqual(REGISTRY["backtester"].center, "验证中心")
        self.assertEqual(REGISTRY["reviewer"].center, "验证中心")

    def test_every_kind_maps_to_registered_role(self):
        for kind, role in KIND_TO_ROLE.items():
            self.assertIn(role, REGISTRY, "任务类型 %s 指向未注册岗位 %s" % (kind, role))

    def test_risk_officer_is_independent_and_cannot_trade(self):
        officer = REGISTRY["risk_officer"]
        self.assertTrue(officer.independent)
        self.assertNotIn("paper_account", officer.tools)
        self.assertTrue({s.id for s in REGISTRY.values() if s.independent} == {"risk_officer"})
        traders = {s.id for s in REGISTRY.values() if "paper_account" in s.tools}
        self.assertEqual(traders, {"paper_trader"})

    def test_every_role_has_prompt_outputs_and_tier(self):
        for spec in REGISTRY.values():
            self.assertTrue(spec.prompt.strip(), spec.id)
            self.assertGreaterEqual(len(spec.outputs), 4, spec.id)
            self.assertIn(spec.tier, {"light", "standard", "deep"})
            self.assertTrue(spec.duties.strip(), spec.id)

    def test_approval_labels_cover_kinds(self):
        self.assertEqual(set(APPROVAL_KIND_LABELS), set(APPROVAL_REQUIRED_KINDS))
        for kind in APPROVAL_REQUIRED_KINDS:
            self.assertIn(kind, KIND_TO_ROLE)


if __name__ == "__main__":
    unittest.main()
