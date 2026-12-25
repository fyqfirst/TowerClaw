from __future__ import annotations

import unittest

from backend.core.config import Config, validate_config_value


class TestConfigValidation(unittest.TestCase):
    def test_valid_values(self):
        cases = [
            ("equity", 50000), ("risk_budget_pct", 1.6), ("stop_pct", 1.8),
            ("max_margin_pct", 60), ("max_contracts", 6), ("max_total_lots", 8),
            ("max_single_lots", 3), ("sector_cap_pct", 40), ("broker_buffer", 0.03),
            ("fee_rate", 0.0001), ("slippage_rate", 0.0001),
        ]
        for k, v in cases:
            ok, msg = validate_config_value(k, v)
            self.assertTrue(ok, f"{k}={v}: {msg}")

    def test_invalid_values_rejected(self):
        cases = [
            ("equity", 0), ("equity", -100), ("risk_budget_pct", -1),
            ("risk_budget_pct", 10), ("stop_pct", 0), ("stop_pct", 50),
            ("max_margin_pct", 120), ("max_margin_pct", 0),
            ("max_contracts", 1.5), ("max_contracts", 0), ("max_total_lots", 100),
            ("max_single_lots", 2.2), ("sector_cap_pct", 1), ("broker_buffer", 1),
            ("fee_rate", -0.01), ("slippage_rate", 0.5), ("equity", "abc"),
        ]
        for k, v in cases:
            ok, msg = validate_config_value(k, v)
            self.assertFalse(ok, f"{k}={v} should be invalid")
            self.assertTrue(msg, "should return a message")

    def test_unknown_key_passes(self):
        ok, msg = validate_config_value("unknown", 123)
        self.assertTrue(ok)
        self.assertEqual(msg, "")

    def test_default_config_values(self):
        c = Config()
        self.assertEqual(c.equity, 50000.0)
        self.assertEqual(c.max_contracts, 6)
        self.assertEqual(c.max_total_lots, 8)
        self.assertEqual(c.max_single_lots, 3)
        self.assertAlmostEqual(c.risk_budget_pct, 1.6)


if __name__ == "__main__":
    unittest.main()
