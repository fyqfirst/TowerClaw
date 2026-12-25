from __future__ import annotations

import unittest

from backend.core.config import Config
from backend.core.models import Trade
from backend.risk.rules import compute_rules
from backend.tests import fixtures as fx


def by_name(rules):
    return {r.name: r for r in rules}


class TestRiskRules(unittest.TestCase):
    def setUp(self):
        self.inst = fx.instruments()
        self.pos = fx.positions()
        self.trades = fx.trades()
        self.cfg = Config()

    def test_default_all_ok(self):
        rules = compute_rules(self.pos, self.trades, self.inst, self.cfg, fx.equity_curve())
        for r in rules:
            self.assertEqual(r.status, "ok", f"{r.name}: {r.current} vs {r.limit}")

    def test_rule_values_are_dynamic(self):
        m = by_name(compute_rules(self.pos, self.trades, self.inst, self.cfg, fx.equity_curve()))
        self.assertEqual(m["持仓合约数"].current, "4 个")
        self.assertEqual(m["持仓总手数"].current, "4 手")
        self.assertEqual(m["单品种最大手数"].current, "1 手")
        self.assertIn("34.0%", m["保证金占用"].current)
        self.assertIn("黑色 18.8%", m["板块同向集中度"].current)
        self.assertEqual(m["连续亏损暂停"].current, "2 次")
        self.assertIn("+¥1,050", m["当日最大亏损"].current)
        self.assertEqual(m["单笔最大亏损"].current, "¥660")

    def test_margin_warn(self):
        cfg = Config(max_margin_pct=20.0)
        m = by_name(compute_rules(self.pos, self.trades, self.inst, cfg))
        self.assertEqual(m["保证金占用"].status, "warn")

    def test_day_loss_warn(self):
        trades = self.trades + [Trade("12-25", "CU", "沪铜", "long", 1, 74230, 74000, -3000)]
        m = by_name(compute_rules(self.pos, trades, self.inst, self.cfg, fx.equity_curve()))
        self.assertEqual(m["当日最大亏损"].status, "warn")

    def test_consecutive_loss_pause_warn(self):
        trades = [
            Trade("12-20", "A", "a", "long", 1, 10, 9, -10),
            Trade("12-21", "A", "a", "long", 1, 10, 9, -10),
            Trade("12-22", "A", "a", "long", 1, 10, 9, -10),
        ]
        m = by_name(compute_rules([], trades, self.inst, self.cfg))
        self.assertEqual(m["连续亏损暂停"].status, "warn")

    def test_drawdown_warn(self):
        curve = [50000, 60000, 40000]  # 33% drawdown
        m = by_name(compute_rules(self.pos, self.trades, self.inst, self.cfg, curve))
        self.assertEqual(m["累计最大回撤"].status, "warn")

    def test_emergency_rule(self):
        m = by_name(compute_rules(self.pos, self.trades, self.inst, self.cfg, emergency=True))
        self.assertEqual(m["人工紧急停止"].current, "已触发")
        self.assertEqual(m["人工紧急停止"].status, "warn")

    def test_contract_and_single_lot_rules(self):
        cfg = Config(max_contracts=3, max_total_lots=3, max_single_lots=0)
        m = by_name(compute_rules(self.pos, self.trades, self.inst, cfg))
        self.assertEqual(m["持仓合约数"].status, "warn")
        self.assertEqual(m["持仓总手数"].status, "warn")
        self.assertEqual(m["单品种最大手数"].status, "warn")


if __name__ == "__main__":
    unittest.main()
