from __future__ import annotations

import unittest

from backend.core.config import Config
from backend.core.models import Position, Trade
from backend.risk.exposure import account_summary, current_exposure, pos_pnl, pos_risk
from backend.tests import fixtures as fx


class TestExposure(unittest.TestCase):
    def setUp(self):
        self.inst = fx.instruments()
        self.pos = fx.positions()
        self.cfg = Config()

    def test_empty_exposure(self):
        e = current_exposure([], self.inst, self.cfg)
        self.assertEqual(e.total_margin, 0.0)
        self.assertEqual(e.contracts, 0)
        self.assertEqual(e.total_lots, 0)
        self.assertEqual(e.by_sector, {})
        self.assertEqual(e.by_code_lot, {})

    def test_exposure_with_positions(self):
        e = current_exposure(self.pos, self.inst, self.cfg)
        self.assertEqual(e.contracts, 4)
        self.assertEqual(e.total_lots, 4)
        self.assertAlmostEqual(e.total_margin, 16976.7, places=1)
        self.assertAlmostEqual(e.by_sector["黑色"], 4581.2 + 4794.4, places=1)
        self.assertAlmostEqual(e.by_sector["能化"], 4278.0, places=1)
        self.assertAlmostEqual(e.by_sector["农产品"], 3323.1, places=1)
        self.assertEqual(e.by_code_lot, {"RB": 1, "M": 1, "SA": 1, "HC": 1})

    def test_count_vs_lots_are_distinct(self):
        p = [Position("RB", "RB2705", "螺纹钢", "long", 3, 3480, 3524, 10, 3418)]
        e = current_exposure(p, self.inst, self.cfg)
        self.assertEqual(e.contracts, 1)
        self.assertEqual(e.total_lots, 3)
        self.assertEqual(e.by_code_lot["RB"], 3)
        self.assertAlmostEqual(e.total_margin, 3524 * 10 * 0.13 * 3, places=2)

    def test_pos_pnl_and_risk(self):
        rb = self.pos[0]
        self.assertEqual(pos_pnl(rb), 440)
        self.assertEqual(pos_risk(rb), 620)
        sa = self.pos[2]  # short 1450 -> 1426
        self.assertEqual(pos_pnl(sa), 480)
        self.assertEqual(pos_risk(sa), 520)

    def test_account_summary_from_trades(self):
        acc = account_summary(self.pos, fx.trades(), fx.equity_curve(), today="12-25")
        self.assertEqual(acc.realized, 1850)
        self.assertEqual(acc.floating, 1610)
        self.assertEqual(acc.equity, 53460)
        self.assertEqual(acc.wins, 4)
        self.assertEqual(acc.losses, 3)
        self.assertAlmostEqual(acc.win_rate, 4 / 7 * 100, places=3)
        self.assertAlmostEqual(acc.pl_ratio, 700 / (950 / 3), places=2)
        self.assertEqual(acc.today_pnl, 1050)
        self.assertEqual(acc.consec_loss, 2)
        self.assertEqual(acc.trade_count, 7)

    def test_drawdown_from_curve(self):
        curve = [100, 120, 90, 110]
        acc = account_summary([], [], curve)
        self.assertAlmostEqual(acc.mdd, 25.0, places=6)

    def test_consecutive_losses_from_trades(self):
        ts = [
            Trade("12-10", "RB", "x", "long", 1, 10, 9, -10),
            Trade("12-11", "RB", "x", "long", 1, 10, 9, -10),
            Trade("12-12", "RB", "x", "long", 1, 10, 9, -10),
            Trade("12-13", "RB", "x", "long", 1, 10, 12, 20),
            Trade("12-14", "RB", "x", "long", 1, 10, 9, -10),
        ]
        acc = account_summary([], ts)
        self.assertEqual(acc.consec_loss, 3)


if __name__ == "__main__":
    unittest.main()
