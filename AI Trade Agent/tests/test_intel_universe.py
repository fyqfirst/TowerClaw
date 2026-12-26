from __future__ import annotations

import unittest

from ai_trade_company.intel.universe import (
    DOMESTIC_KEYS,
    DOMESTIC_SYMBOLS,
    INTL_KEYS,
    INTL_SYMBOLS,
    MACRO_TAG,
    SECTOR_MEMBERS,
    SYMBOL_SECTOR,
    canonical_symbol,
)
from ai_trade_company.intel.news_processor import tag_symbols


class TestUniverse(unittest.TestCase):
    def test_domestic_universe_complete_and_unique(self):
        self.assertEqual(len(DOMESTIC_KEYS), 59)
        self.assertEqual(len(set(DOMESTIC_KEYS)), len(DOMESTIC_KEYS))
        covered = set()
        for members in SECTOR_MEMBERS.values():
            covered.update(members)
        self.assertEqual(covered, set(DOMESTIC_KEYS))
        for sym, name, sector in DOMESTIC_SYMBOLS:
            self.assertEqual(SYMBOL_SECTOR[sym], sector)
            self.assertTrue(name.strip())

    def test_intl_universe_unique(self):
        self.assertEqual(len(INTL_KEYS), len(set(INTL_KEYS)))
        for sym, _, _ in INTL_SYMBOLS:
            self.assertIn("intl:" + sym, SYMBOL_SECTOR)

    def test_canonical_symbol(self):
        self.assertEqual(canonical_symbol("domestic", "RB"), "RB")
        self.assertEqual(canonical_symbol("intl", "CL"), "intl:CL")

    def test_news_keyword_tagging(self):
        self.assertTrue({"SC", "intl:CL", "intl:OIL"} <= set(tag_symbols("OPEC 宣布原油减产")))
        self.assertTrue({"RB", "HC"} <= set(tag_symbols("螺纹钢库存下降，钢材价格走强")))
        self.assertTrue({"MACRO", "AU", "intl:GC"} <= set(tag_symbols("美联储宣布降息")))
        self.assertIn("CU", tag_symbols("铜矿供应扰动"))
        self.assertIn("I", tag_symbols("铁矿石到港量下降"))
        self.assertIn("intl:W", tag_symbols("美国小麦出口数据"))
        self.assertIn("MACRO", tag_symbols("央行货币政策例会"))
        self.assertEqual(tag_symbols("今日天气晴朗"), [])

    def test_macro_tag_exists(self):
        self.assertEqual(MACRO_TAG, "MACRO")


if __name__ == "__main__":
    unittest.main()
