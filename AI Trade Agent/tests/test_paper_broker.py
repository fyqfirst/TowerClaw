from __future__ import annotations

import unittest
from datetime import datetime

from ai_trade_company.db import Database
from ai_trade_company.paper.broker import PaperBroker
from ai_trade_company.paper.risk_engine import RiskLimits
from tests.helpers import FixedClock


class TestPaperBroker(unittest.TestCase):
    def setUp(self):
        self.clock = FixedClock(datetime(2026, 12, 26, 9, 0))
        self.db = Database(":memory:")
        self.broker = PaperBroker(
            self.db, RiskLimits(), initial_capital=30000.0, clock=self.clock
        )

    def tearDown(self):
        self.db.close()

    def _plan(self, **overrides):
        plan = {
            "symbol": "RB", "direction": "long",
            "entry": 3000.0, "stop": 2955.0, "target": 3100.0,
        }
        plan.update(overrides)
        return plan

    def _open_long(self):
        return self.broker.execute_plan(
            task_id="T1", symbol="RB", plan=self._plan(), risk_verdict="approve",
            strategy_task_id="S1", risk_task_id="R1",
        )

    def test_initial_account(self):
        snapshot = self.broker.account_snapshot()
        self.assertEqual(snapshot["initial_capital"], 30000.0)
        self.assertEqual(snapshot["equity"], 30000.0)
        self.assertEqual(snapshot["cash"], 30000.0)
        self.assertEqual(snapshot["margin_used"], 0.0)
        self.assertEqual(snapshot["realized_pnl"], 0.0)
        self.assertEqual(snapshot["open_positions"], [])

    def test_open_long_position_fees_and_margin(self):
        decision = self._open_long()
        self.assertEqual(decision["status"], "executed")
        self.assertEqual(decision["action"], "open")
        self.assertEqual(decision["lots"], 1)
        self.assertAlmostEqual(decision["fill_price"], 3000.6, places=4)
        self.assertAlmostEqual(decision["fee"], 3.0006, places=4)
        self.assertAlmostEqual(decision["margin"], 3000.0, places=4)
        self.assertEqual(decision["position_id"], "POS-20261226-001")
        self.assertEqual(decision["trade_id"], "TRD-20261226-001")

        position = self.broker.get_position(decision["position_id"])
        self.assertEqual(position["status"], "open")
        self.assertEqual(position["direction"], "long")
        self.assertEqual(position["lots"], 1)
        self.assertEqual(position["stop_price"], 2955.0)
        self.assertEqual(position["target_price"], 3100.0)
        self.assertEqual(position["plan_task_id"], "T1")
        self.assertEqual(position["strategy_task_id"], "S1")
        self.assertEqual(position["risk_task_id"], "R1")
        self.assertEqual(position["research"]["plan"]["entry"], 3000.0)

        trade = self.broker.get_trade(decision["trade_id"])
        self.assertEqual(trade["action"], "open")
        self.assertEqual(trade["pnl"], 0.0)
        self.assertAlmostEqual(trade["fee"], 3.0006, places=4)
        self.assertAlmostEqual(trade["slippage_cost"], 6.0, places=4)
        self.assertEqual(trade["reference_price"], 3000.0)

        snapshot = self.broker.account_snapshot()
        self.assertAlmostEqual(snapshot["margin_used"], 3000.0, places=4)
        self.assertAlmostEqual(snapshot["realized_pnl"], -3.0006, places=4)
        self.assertAlmostEqual(snapshot["equity"], 29996.9994, places=4)
        self.assertAlmostEqual(snapshot["cash"], 26996.9994, places=4)
        self.assertEqual(len(self.broker.decisions()), 1)

    def test_duplicate_symbol_and_blocked_verdict(self):
        self._open_long()
        again = self.broker.execute_plan(
            task_id="T2", symbol="RB", plan=self._plan(), risk_verdict="approve"
        )
        self.assertEqual(again["status"], "rejected")
        self.assertTrue(any("同品种已有持仓" in v for v in again["violations"]))
        self.assertEqual(len(self.broker.open_positions()), 1)

        self.db.close()
        self.db = Database(":memory:")
        fresh = PaperBroker(self.db, RiskLimits(), initial_capital=30000.0, clock=self.clock)
        blocked = fresh.execute_plan(
            task_id="T3", symbol="RB", plan=self._plan(), risk_verdict="reject"
        )
        self.assertEqual(blocked["status"], "blocked_by_risk_officer")
        self.assertEqual(blocked["action"], "no_trade")
        self.assertEqual(fresh.open_positions(), [])
        self.assertEqual(len(fresh.decisions()), 1)

    def test_wait_plan_is_no_trade(self):
        decision = self.broker.execute_plan(
            task_id="T1", symbol="RB", plan=self._plan(direction="wait"),
            risk_verdict="approve",
        )
        self.assertEqual(decision["status"], "no_trade")
        self.assertEqual(decision["action"], "no_trade")
        self.assertEqual(self.broker.open_positions(), [])

    def test_manual_close_pnl_and_account(self):
        decision = self._open_long()
        closed = self.broker.close_position(decision["position_id"], 3100.0, reason="manual")
        self.assertAlmostEqual(closed["trade"]["price"], 3099.38, places=4)
        self.assertAlmostEqual(closed["pnl"], 984.70062, places=4)
        position = self.broker.get_position(decision["position_id"])
        self.assertEqual(position["status"], "closed")
        self.assertEqual(position["exit_reason"], "manual")
        self.assertAlmostEqual(position["pnl"], 984.70062, places=4)

        snapshot = self.broker.account_snapshot()
        self.assertAlmostEqual(snapshot["realized_pnl"], 981.70002, places=4)
        self.assertAlmostEqual(snapshot["margin_used"], 0.0, places=4)
        self.assertAlmostEqual(snapshot["equity"], 30981.70002, places=4)
        self.assertEqual(len(self.broker.trades()), 2)
        close_trade = self.broker.trades()[0]
        self.assertEqual(close_trade["action"], "close")
        self.assertEqual(close_trade["reason"], "manual")
        self.assertAlmostEqual(close_trade["slippage_cost"], 6.2, places=4)

        with self.assertRaises(ValueError):
            self.broker.close_position(decision["position_id"], 3150.0)

    def test_stop_loss_exit(self):
        decision = self._open_long()
        exits = self.broker.check_exits({"RB": 2950.0})
        self.assertEqual(len(exits), 1)
        self.assertEqual(exits[0]["reason"], "stop_loss")
        self.assertAlmostEqual(exits[0]["exit_price"], 2954.409, places=4)
        self.assertAlmostEqual(exits[0]["pnl"], -464.864409, places=4)
        position = self.broker.get_position(decision["position_id"])
        self.assertEqual(position["status"], "closed")
        self.assertEqual(position["exit_reason"], "stop_loss")
        self.assertEqual(self.broker.check_exits({"RB": 2900.0}), [])
        self.assertLess(self.broker.account_snapshot()["equity"], 30000.0)

    def test_take_profit_exit(self):
        self._open_long()
        exits = self.broker.check_exits({"RB": 3105.0})
        self.assertEqual(len(exits), 1)
        self.assertEqual(exits[0]["reason"], "take_profit")
        self.assertAlmostEqual(exits[0]["exit_price"], 3099.38, places=4)
        self.assertAlmostEqual(exits[0]["pnl"], 984.70062, places=4)

    def test_no_exit_inside_range(self):
        self._open_long()
        self.assertEqual(self.broker.check_exits({"RB": 3000.0}), [])
        self.assertEqual(len(self.broker.open_positions()), 1)

    def test_short_stop_and_target(self):
        plan = self._plan(
            direction="short", entry=3000.0, stop=3045.0, target=2900.0
        )
        decision = self.broker.execute_plan(
            task_id="T1", symbol="RB", plan=plan, risk_verdict="approve"
        )
        self.assertEqual(decision["status"], "executed")
        self.assertAlmostEqual(decision["fill_price"], 2999.4, places=4)

        exits = self.broker.check_exits({"RB": 3050.0})
        self.assertEqual(exits[0]["reason"], "stop_loss")
        self.assertAlmostEqual(exits[0]["exit_price"], 3045.609, places=4)
        self.assertAlmostEqual(exits[0]["pnl"], -465.135609, places=4)

        self.db.close()
        self.db = Database(":memory:")
        broker = PaperBroker(self.db, RiskLimits(), initial_capital=30000.0, clock=self.clock)
        broker.execute_plan(task_id="T1", symbol="RB", plan=plan, risk_verdict="approve")
        exits2 = broker.check_exits({"RB": 2895.0})
        self.assertEqual(exits2[0]["reason"], "take_profit")
        self.assertAlmostEqual(exits2[0]["exit_price"], 2900.58, places=4)
        self.assertAlmostEqual(exits2[0]["pnl"], 985.29942, places=4)

    def test_persistence_across_broker_instances(self):
        decision = self._open_long()
        reopened_db = self.db
        other = PaperBroker(reopened_db, RiskLimits(), initial_capital=99999.0, clock=self.clock)
        self.assertEqual(len(other.open_positions()), 1)
        self.assertEqual(other.account_snapshot()["initial_capital"], 30000.0)
        closed = other.close_position(decision["position_id"], 3100.0, reason="manual")
        self.assertAlmostEqual(closed["pnl"], 984.70062, places=4)

    def test_mark_to_market_unrealized(self):
        self._open_long()
        snapshot = self.broker.account_snapshot({"RB": 3050.0})
        self.assertAlmostEqual(snapshot["unrealized_pnl"], 494.0, places=4)
        self.assertAlmostEqual(snapshot["equity"], 30490.9994, places=4)
        self.assertEqual(snapshot["last_prices"], {"RB": 3050.0})


if __name__ == "__main__":
    unittest.main()
