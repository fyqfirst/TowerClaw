from __future__ import annotations

import unittest
from datetime import date

from backend.data import contracts, mock


class TestContracts(unittest.TestCase):
    REF = date(2026, 12, 25)

    def test_main_contract_rules(self):
        rb = contracts.main_contract("RB", self.REF)
        self.assertEqual(rb.code, "RB2705")
        self.assertEqual(rb.delivery_month, "2027-05")
        self.assertEqual(rb.exchange, "SHFE")
        self.assertTrue(rb.last_trading_day.startswith("2027-05-15"))
        self.assertTrue(rb.is_main)

        cu = contracts.main_contract("CU", self.REF)
        self.assertEqual(cu.code, "CU2702")
        self.assertEqual(cu.delivery_month, "2027-02")

    def test_chain_is_unique_and_future(self):
        chain = contracts.contract_chain("RB", self.REF, limit=6)
        self.assertGreaterEqual(len(chain), 3)
        codes = [c.code for c in chain]
        self.assertEqual(len(codes), len(set(codes)))
        self.assertTrue(chain[0].is_main)
        self.assertTrue(all(not c.is_main for c in chain[1:]))
        for c in chain:
            ltd = date.fromisoformat(c.last_trading_day.replace("（示例）", ""))
            self.assertGreater(ltd, self.REF)

    def test_all_products_have_future_main_contract(self):
        for product in contracts.EXCHANGE_OF:
            main = contracts.main_contract(product, self.REF)
            ltd = date.fromisoformat(main.last_trading_day.replace("（示例）", ""))
            self.assertGreater(ltd, self.REF, product)
            self.assertTrue(main.code.startswith(product), product)

    def test_unknown_product_raises(self):
        with self.assertRaises(KeyError):
            contracts.main_contract("NOPE", self.REF)

    def test_mock_instruments_and_positions_use_master_contracts(self):
        inst = mock.instruments()
        for code, v in inst.items():
            self.assertEqual(v.contract, contracts.main_contract_code(code, self.REF), code)
        for p in mock.positions():
            self.assertEqual(p.contract, contracts.main_contract_code(p.code, self.REF), p.code)


if __name__ == "__main__":
    unittest.main()
