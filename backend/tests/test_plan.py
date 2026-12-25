from __future__ import annotations

import unittest

from backend.core.config import Config
from backend.core.models import Position
from backend.risk.plan import build_plan, plan_for, round_to_tick
from backend.tests import fixtures as fx


class TestPlanEngine(unittest.TestCase):
    def setUp(self):
        self.inst = fx.instruments()
        self.pos = fx.positions()
        self.cfg = fx.config()

    def test_round_to_tick(self):
        self.assertEqual(round_to_tick(3460.568, 1), 3461.0)
        self.assertEqual(round_to_tick(798.5 * 0.982, 0.5), 784.0)
        self.assertEqual(round_to_tick(74230 * 0.982, 10), 72890.0)

    def test_unified_plan_levels_and_rounding(self):
        p = build_plan(self.inst["RB"], self.cfg)
        self.assertEqual(p.entry, 3524.0)
        self.assertEqual(p.stop, 3461.0)
        self.assertEqual(p.dir, "long")
        self.assertEqual(p.stop % self.inst["RB"].tick, 0.0)
        self.assertAlmostEqual(p.rr, 127.0 / 63.0, places=6)
        self.assertEqual(p.version, "plan-v1")
        self.assertEqual(p.max_hold_days, 10)

    def test_empty_positions_margin_lots_full_limit(self):
        res = plan_for(self.inst["RB"], [], self.inst, self.cfg)
        # equity*60% = 30000, margin/lot = 3524*10*0.13 = 4581.2 -> 6 lots
        self.assertAlmostEqual(res.avail_margin, 30000.0, places=2)
        self.assertEqual(res.margin_lots, 6)
        self.assertEqual(res.final_lots, 1)
        self.assertTrue(res.passed)

    def test_margin_deducts_existing_positions(self):
        res = plan_for(self.inst["RB"], self.pos, self.inst, self.cfg)
        self.assertAlmostEqual(res.avail_margin, 13023.3, places=1)
        self.assertEqual(res.margin_lots, 2)  # was 6 before fix
        self.assertEqual(res.risk_lots, 1)
        self.assertEqual(res.final_lots, 1)
        self.assertEqual(res.binding, "单笔风险")
        self.assertTrue(res.passed)
        self.assertAlmostEqual(res.risk_per_lot_price, 630.0, places=1)
        self.assertAlmostEqual(res.cost_per_lot, 7.048, places=2)
        self.assertAlmostEqual(res.risk_per_lot, 637.048, places=1)
        self.assertAlmostEqual(res.margin_per_lot, 4581.2, places=1)

    def test_cu_intercepted(self):
        res = plan_for(self.inst["CU"], self.pos, self.inst, self.cfg)
        self.assertFalse(res.passed)
        self.assertEqual(res.final_lots, 0)
        self.assertEqual(res.margin_lots, 0)

    def test_iron_ore_intercepted_by_risk_budget(self):
        res = plan_for(self.inst["I"], self.pos, self.inst, self.cfg)
        self.assertFalse(res.passed)
        self.assertEqual(res.final_lots, 0)
        self.assertEqual(res.risk_lots, 0)

    def test_sa_and_m_passed(self):
        for code in ("SA", "M"):
            res = plan_for(self.inst[code], self.pos, self.inst, self.cfg)
            self.assertTrue(res.passed, code)
            self.assertEqual(res.final_lots, 1, code)

    def test_margin_insufficient_blocks(self):
        cfg = Config(equity=8000.0)
        res = plan_for(self.inst["RB"], [], self.inst, cfg)
        self.assertFalse(res.passed)
        self.assertEqual(res.final_lots, 0)

    def test_sector_concentration_limit_binds(self):
        cfg = Config(max_total_lots=10, max_contracts=10, max_single_lots=10)
        heavy = [Position("HC", "HC2705", "热卷", "long", 4, 3650, 3688, 10, 3584)]
        res = plan_for(self.inst["RB"], heavy, self.inst, cfg)
        self.assertEqual(res.conc_lots, 0)
        self.assertEqual(res.final_lots, 0)
        self.assertEqual(res.binding, "板块集中度")
        self.assertFalse(res.passed)

    def test_max_contracts_blocks(self):
        cfg = Config(max_contracts=4)
        res = plan_for(self.inst["RB"], self.pos, self.inst, cfg)
        self.assertEqual(res.contracts_left, 0)
        self.assertEqual(res.pos_lots, 0)
        self.assertEqual(res.binding, "持仓数量")
        self.assertFalse(res.passed)

    def test_max_total_lots_blocks(self):
        cfg = Config(max_total_lots=4)
        res = plan_for(self.inst["RB"], self.pos, self.inst, cfg)
        self.assertEqual(res.lots_left, 0)
        self.assertEqual(res.pos_lots, 0)
        self.assertFalse(res.passed)

    def test_single_variety_lots_blocks(self):
        cfg = Config(max_single_lots=1)
        res = plan_for(self.inst["RB"], self.pos, self.inst, cfg)
        self.assertEqual(res.single_left, 0)
        self.assertEqual(res.pos_lots, 0)
        self.assertFalse(res.passed)

    def test_risk_budget_binds(self):
        cfg = Config(risk_budget_pct=0.5)  # budget 250 < risk/lot 637
        res = plan_for(self.inst["RB"], self.pos, self.inst, cfg)
        self.assertEqual(res.risk_lots, 0)
        self.assertEqual(res.final_lots, 0)

    def test_fee_and_slippage_rules_change_risk(self):
        base = plan_for(self.inst["RB"], self.pos, self.inst, self.cfg)
        cfg0 = Config(fee_rate=0.0, slippage_rate=0.0)
        zero = plan_for(self.inst["RB"], self.pos, self.inst, cfg0)
        self.assertAlmostEqual(zero.cost_per_lot, 0.0, places=6)
        self.assertLess(zero.risk_per_lot, base.risk_per_lot)

        cfg_hi = Config(fee_rate=0.01, slippage_rate=0.01)
        hi = plan_for(self.inst["RB"], self.pos, self.inst, cfg_hi)
        self.assertGreater(hi.risk_per_lot, base.risk_per_lot)
        self.assertEqual(hi.risk_lots, 0)

    def test_multiple_positions_cumulative_exposure_affects_plan(self):
        one = [Position("HC", "HC2705", "热卷", "long", 1, 3650, 3688, 10, 3584)]
        two = one + [Position("M", "M2705", "豆粕", "long", 1, 2990, 3021, 10, 2936)]
        r1 = plan_for(self.inst["RB"], one, self.inst, self.cfg)
        r2 = plan_for(self.inst["RB"], two, self.inst, self.cfg)
        self.assertLess(r2.avail_margin, r1.avail_margin)
        self.assertAlmostEqual(r1.avail_margin - r2.avail_margin, 3021 * 10 * (0.08 + 0.03), places=2)


if __name__ == "__main__":
    unittest.main()
