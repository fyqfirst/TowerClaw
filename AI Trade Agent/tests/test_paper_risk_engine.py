from __future__ import annotations

import unittest

from ai_trade_company.paper.risk_engine import RiskLimits, evaluate_plan
from ai_trade_company.paper.specs import lookup_symbol, symbol_spec


def base_account(**overrides):
    account = {
        "equity": 30000.0,
        "margin_used": 0.0,
        "open_positions": [],
    }
    account.update(overrides)
    return account


def long_plan(**overrides):
    plan = {
        "symbol": "RB",
        "direction": "long",
        "entry": 3000.0,
        "stop": 2955.0,
        "target": 3100.0,
    }
    plan.update(overrides)
    return plan


class TestSpecs(unittest.TestCase):
    def test_known_and_fallback_spec(self):
        rb = lookup_symbol("RB")
        self.assertEqual(rb["multiplier"], 10.0)
        self.assertEqual(rb["margin_rate"], 0.10)
        self.assertEqual(rb["sector"], "黑色")
        self.assertEqual(rb["name"], "螺纹钢")

        unknown = symbol_spec("ZZZ")
        self.assertEqual(unknown["multiplier"], 10.0)
        self.assertEqual(unknown["margin_rate"], 0.12)


class TestRiskEngine(unittest.TestCase):
    def setUp(self):
        self.limits = RiskLimits()

    def test_valid_long_plan_allowed_with_computed_lots(self):
        decision = evaluate_plan(long_plan(), "RB", base_account(), self.limits)
        self.assertTrue(decision["allowed"], decision["violations"])
        self.assertEqual(decision["action"], "open")
        self.assertEqual(decision["lots"], 1)
        metrics = decision["metrics"]
        self.assertAlmostEqual(metrics["risk_budget_cny"], 450.0)
        self.assertAlmostEqual(metrics["risk_per_lot_cny"], 450.0)
        self.assertAlmostEqual(metrics["margin_required"], 3000.0)
        self.assertAlmostEqual(metrics["margin_after_pct"], 10.0)
        self.assertEqual(metrics["sector"], "黑色")
        self.assertAlmostEqual(metrics["stop_pct"], 1.5)
        self.assertAlmostEqual(metrics["reward_risk"], 100.0 / 45.0, places=3)

    def test_requested_lots_exceeding_risk_budget_rejected(self):
        decision = evaluate_plan(long_plan(lots=3), "RB", base_account(), self.limits)
        self.assertFalse(decision["allowed"])
        self.assertTrue(any("风险预算" in v for v in decision["violations"]))

    def test_single_lot_cap(self):
        decision = evaluate_plan(long_plan(lots=5), "RB", base_account(), self.limits)
        self.assertFalse(decision["allowed"])
        self.assertTrue(any("单品种手数" in v for v in decision["violations"]))

    def test_wrong_price_structure(self):
        decision = evaluate_plan(long_plan(stop=3050.0), "RB", base_account(), self.limits)
        self.assertFalse(decision["allowed"])
        self.assertTrue(any("结构" in v for v in decision["violations"]))

        short_bad = long_plan(direction="short", stop=2950.0, target=3100.0)
        self.assertFalse(evaluate_plan(short_bad, "RB", base_account(), self.limits)["allowed"])

    def test_reward_risk_too_low(self):
        decision = evaluate_plan(long_plan(target=3030.0), "RB", base_account(), self.limits)
        self.assertFalse(decision["allowed"])
        self.assertTrue(any("盈亏比" in v for v in decision["violations"]))

    def test_stop_distance_bounds(self):
        too_wide = evaluate_plan(long_plan(stop=2600.0), "RB", base_account(), self.limits)
        self.assertFalse(too_wide["allowed"])
        self.assertTrue(any("止损距离" in v for v in too_wide["violations"]))

        too_narrow = evaluate_plan(long_plan(stop=2995.0), "RB", base_account(), self.limits)
        self.assertFalse(too_narrow["allowed"])
        self.assertTrue(any("止损距离" in v for v in too_narrow["violations"]))

    def test_risk_budget_too_small_for_one_lot(self):
        decision = evaluate_plan(long_plan(), "RB", base_account(equity=10000.0), self.limits)
        self.assertFalse(decision["allowed"])
        self.assertTrue(any("风险预算" in v for v in decision["violations"]))

    def test_margin_cap(self):
        limits = RiskLimits(max_margin_pct=5.0)
        decision = evaluate_plan(long_plan(), "RB", base_account(), limits)
        self.assertFalse(decision["allowed"])
        self.assertTrue(any("保证金" in v for v in decision["violations"]))

    def test_sector_cap(self):
        limits = RiskLimits(sector_cap_pct=5.0)
        decision = evaluate_plan(long_plan(), "RB", base_account(), limits)
        self.assertFalse(decision["allowed"])
        self.assertTrue(any("板块" in v for v in decision["violations"]))

    def test_duplicate_symbol_rejected(self):
        account = base_account(open_positions=[{
            "symbol": "RB", "direction": "long", "lots": 1, "margin": 3000.0,
            "sector": "黑色",
        }], margin_used=3000.0)
        decision = evaluate_plan(long_plan(), "RB", account, self.limits)
        self.assertFalse(decision["allowed"])
        self.assertTrue(any("同品种已有持仓" in v for v in decision["violations"]))

    def test_max_positions_and_total_lots(self):
        open_position = {
            "symbol": "I", "direction": "long", "lots": 1, "margin": 6000.0,
            "sector": "黑色",
        }
        limits = RiskLimits(max_positions=1)
        decision = evaluate_plan(
            long_plan(), "RB",
            base_account(open_positions=[open_position], margin_used=6000.0), limits,
        )
        self.assertFalse(decision["allowed"])
        self.assertTrue(any("持仓" in v for v in decision["violations"]))

        limits = RiskLimits(max_total_lots=1)
        decision = evaluate_plan(
            long_plan(), "RB",
            base_account(open_positions=[open_position], margin_used=6000.0), limits,
        )
        self.assertFalse(decision["allowed"])
        self.assertTrue(any("总持仓手数" in v for v in decision["violations"]))

    def test_entry_deviation_against_current_price(self):
        account = base_account(last_prices={"RB": 2800.0})
        decision = evaluate_plan(long_plan(), "RB", account, self.limits)
        self.assertFalse(decision["allowed"])
        self.assertTrue(any("偏离当前价" in v for v in decision["violations"]))

    def test_wait_plan_is_no_trade(self):
        decision = evaluate_plan(long_plan(direction="wait"), "RB", base_account(), self.limits)
        self.assertFalse(decision["allowed"])
        self.assertEqual(decision["action"], "no_trade")
        self.assertEqual(decision["violations"], [])

    def test_invalid_direction_symbol_and_prices(self):
        bad_dir = evaluate_plan(long_plan(direction="buy"), "RB", base_account(), self.limits)
        self.assertFalse(bad_dir["allowed"])
        self.assertEqual(bad_dir["action"], "reject")

        mismatch = evaluate_plan(long_plan(symbol="I"), "RB", base_account(), self.limits)
        self.assertTrue(any("不一致" in v for v in mismatch["violations"]))

        missing = evaluate_plan(long_plan(entry="abc"), "RB", base_account(), self.limits)
        self.assertFalse(missing["allowed"])
        self.assertEqual(missing["action"], "reject")


if __name__ == "__main__":
    unittest.main()
