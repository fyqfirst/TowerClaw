from __future__ import annotations

import unittest
from datetime import datetime, timedelta

from ai_trade_company.backtest.engine import run_backtest_engine

PARAMS = {
    "lookback_entry": 5,
    "lookback_exit": 3,
    "stop_pct": 2.0,
    "target_rr": 2.0,
    "max_hold_days": 10,
    "allow_short": False,
}


def make_bars(rows, start="2026-11-01"):
    bars = []
    base = datetime.strptime(start, "%Y-%m-%d")
    for index, row in enumerate(rows):
        open_, high, low, close = row[:4]
        volume = row[4] if len(row) > 4 else 1000.0
        bars.append({
            "trade_date": (base + timedelta(days=index)).strftime("%Y-%m-%d"),
            "open": open_, "high": high, "low": low, "close": close, "volume": volume,
        })
    return bars


FLAT6 = [(100, 101, 99, 100)] * 6
BREAKOUT = (100, 106, 100, 105)
ENTRY_HOLD = (105, 106, 104, 105.5)


class TestBacktestEngine(unittest.TestCase):
    def test_long_breakout_take_profit(self):
        bars = make_bars(FLAT6 + [
            BREAKOUT,
            ENTRY_HOLD,
            (105.5, 110, 106, 109),
        ])
        result = run_backtest_engine(bars, PARAMS)
        trades = result["trades"]
        self.assertEqual(len(trades), 1)
        trade = trades[0]
        self.assertEqual(trade["direction"], "long")
        self.assertEqual(trade["reason"], "take_profit")
        self.assertAlmostEqual(trade["entry_price"], 105.0, places=4)
        self.assertAlmostEqual(trade["stop"], 102.9, places=4)
        self.assertAlmostEqual(trade["target"], 109.2, places=4)
        self.assertAlmostEqual(trade["exit_price"], 109.2, places=4)
        self.assertAlmostEqual(trade["net_pnl"], 4.2, places=4)
        self.assertEqual(trade["bars_held"], 2)
        metrics = result["metrics"]
        self.assertEqual(metrics["trades"], 1)
        self.assertEqual(metrics["win_rate"], 1.0)
        self.assertAlmostEqual(metrics["total_net_pnl"], 4.2, places=4)
        self.assertEqual(metrics["max_drawdown"], 0.0)

    def test_stop_loss_and_stop_first_when_both_touched(self):
        bars = make_bars(FLAT6 + [
            BREAKOUT,
            ENTRY_HOLD,
            (105.5, 120, 100, 108),
        ])
        result = run_backtest_engine(bars, PARAMS)
        trades = result["trades"]
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["reason"], "stop_loss")
        self.assertAlmostEqual(trades[0]["exit_price"], 102.9, places=4)
        self.assertAlmostEqual(trades[0]["net_pnl"], -2.1, places=4)
        metrics = result["metrics"]
        self.assertEqual(metrics["win_rate"], 0.0)
        self.assertAlmostEqual(metrics["max_drawdown"], 2.1, places=4)

    def test_signal_exit_executes_next_open(self):
        bars = make_bars(FLAT6 + [
            BREAKOUT,
            ENTRY_HOLD,
            (105, 106, 104, 105),
            (105, 106, 104, 105),
            (105, 106, 103, 101),
            (100, 101, 99, 100),
        ])
        result = run_backtest_engine(bars, PARAMS)
        self.assertEqual(len(result["trades"]), 1)
        trade = result["trades"][0]
        self.assertEqual(trade["reason"], "signal_exit")
        self.assertAlmostEqual(trade["exit_price"], 100.0, places=4)
        self.assertAlmostEqual(trade["net_pnl"], -5.0, places=4)

    def test_max_hold_days(self):
        params = dict(PARAMS, max_hold_days=2)
        bars = make_bars(FLAT6 + [
            BREAKOUT,
            ENTRY_HOLD,
            (105.5, 106, 104, 106),
        ])
        result = run_backtest_engine(bars, params)
        self.assertEqual(len(result["trades"]), 1)
        trade = result["trades"][0]
        self.assertEqual(trade["reason"], "max_hold")
        self.assertAlmostEqual(trade["exit_price"], 106.0, places=4)
        self.assertEqual(trade["bars_held"], 2)
        self.assertAlmostEqual(trade["net_pnl"], 1.0, places=4)

    def test_roll_gap_force_closes_and_skips_day(self):
        bars = make_bars(FLAT6 + [
            BREAKOUT,
            ENTRY_HOLD,
            (130, 131, 129, 130),
            (130, 131, 129, 130),
            (130, 131, 129, 130),
            (130, 131, 129, 130),
        ])
        result = run_backtest_engine(bars, PARAMS)
        diagnostics = result["diagnostics"]
        self.assertEqual(diagnostics["roll_days"], 1)
        self.assertIsNotNone(result["trades"])
        self.assertEqual(len(result["trades"]), 1)
        trade = result["trades"][0]
        self.assertEqual(trade["reason"], "roll")
        self.assertAlmostEqual(trade["exit_price"], 105.5, places=4)
        self.assertAlmostEqual(trade["net_pnl"], 0.5, places=4)

    def test_limit_locked_open_skips_entry(self):
        bars = make_bars(FLAT6 + [
            BREAKOUT,
            (115.5, 116, 115, 115.5),
            (115.5, 116, 114, 115),
        ])
        result = run_backtest_engine(bars, PARAMS)
        self.assertEqual(result["trades"], [])
        self.assertEqual(result["diagnostics"]["limit_lock_skips"], 1)

    def test_zero_volume_skips_entry(self):
        bars = make_bars(FLAT6 + [
            BREAKOUT,
            (105, 106, 104, 105.5, 0.0),
            (105.5, 107, 105, 106),
        ])
        result = run_backtest_engine(bars, PARAMS)
        self.assertEqual(result["trades"], [])
        self.assertEqual(result["diagnostics"]["liquidity_skips"], 1)

    def test_short_breakdown_take_profit(self):
        params = dict(PARAMS, allow_short=True)
        bars = make_bars(FLAT6 + [
            (100, 100, 94, 95),
            (95, 96, 93, 94),
            (94, 94.5, 90, 91),
        ])
        result = run_backtest_engine(bars, params)
        self.assertEqual(len(result["trades"]), 1)
        trade = result["trades"][0]
        self.assertEqual(trade["direction"], "short")
        self.assertEqual(trade["reason"], "take_profit")
        self.assertAlmostEqual(trade["entry_price"], 95.0, places=4)
        self.assertAlmostEqual(trade["target"], 91.2, places=4)
        self.assertAlmostEqual(trade["net_pnl"], 3.8, places=4)

    def test_costs_reduce_net_pnl(self):
        costs = {"fee_rate": 0.001, "slippage_rate": 0.001}
        bars = make_bars(FLAT6 + [
            BREAKOUT,
            ENTRY_HOLD,
            (105.5, 112, 106, 111),
        ])
        result = run_backtest_engine(bars, PARAMS, costs)
        trade = result["trades"][0]
        self.assertAlmostEqual(trade["entry_price"], 105.0 * 1.001, places=4)
        self.assertGreater(trade["fee"], 0.0)
        self.assertGreater(trade["slippage_cost"], 0.0)
        self.assertLess(trade["net_pnl"], trade["gross_pnl"])
        self.assertGreater(result["metrics"]["total_fees"], 0.0)

    def test_end_of_data_closes_open_position(self):
        bars = make_bars(FLAT6 + [
            BREAKOUT,
            ENTRY_HOLD,
        ])
        result = run_backtest_engine(bars, PARAMS)
        self.assertEqual(len(result["trades"]), 1)
        self.assertEqual(result["trades"][0]["reason"], "end_of_data")

    def test_empty_and_short_bars(self):
        empty = run_backtest_engine([], PARAMS)
        self.assertEqual(empty["metrics"]["trades"], 0)
        short = run_backtest_engine(make_bars(FLAT6), PARAMS)
        self.assertEqual(short["trades"], [])
        self.assertEqual(short["metrics"]["bars"], 6)

    def test_no_lookahead_entry_after_signal_bar(self):
        bars = make_bars(FLAT6 + [
            BREAKOUT,
            ENTRY_HOLD,
            (105.5, 110, 106, 109),
        ])
        result = run_backtest_engine(bars, PARAMS)
        trade = result["trades"][0]
        self.assertEqual(trade["signal_date"], bars[6]["trade_date"])
        self.assertEqual(trade["entry_date"], bars[7]["trade_date"])
        self.assertEqual(trade["entry_price"], bars[7]["open"])


if __name__ == "__main__":
    unittest.main()
