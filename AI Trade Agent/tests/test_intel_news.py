from __future__ import annotations

import unittest

from ai_trade_company.intel.news_processor import (
    extract_title_content,
    hint_direction,
    normalize_title,
    process_raw_item,
    process_raw_items,
    score_credibility,
    tag_symbols,
    title_hash,
)


class TestNewsProcessor(unittest.TestCase):
    def test_extract_title_and_content(self):
        title, content = extract_title_content("【某矿山宣布停产】据外媒报道，该矿山年产铜精矿10万吨。")
        self.assertEqual(title, "某矿山宣布停产")
        self.assertIn("年产铜精矿", content)

        title2, content2 = extract_title_content("国家统计局发布最新数据。详细内容如下。")
        self.assertEqual(title2, "国家统计局发布最新数据")
        self.assertEqual(content2, "国家统计局发布最新数据。详细内容如下。")

    def test_title_hash_normalized(self):
        self.assertEqual(
            normalize_title("【螺纹钢】价格上涨！"),
            normalize_title("螺纹钢 价格上涨"),
        )
        self.assertEqual(
            title_hash("螺纹钢 价格上涨"),
            title_hash("螺纹钢价格上涨！"),
        )

    def test_credibility_official_vs_rumor(self):
        official, label = score_credibility("【国家发改委发布通知】关于做好煤炭保供工作的通知")
        rumor, label2 = score_credibility("网传某钢厂或将停产，消息人士称尚未证实")
        self.assertGreater(official, rumor)
        self.assertEqual(label, "高")
        self.assertEqual(label2, "低")
        self.assertGreaterEqual(official, 0.75)
        self.assertLessEqual(rumor, 0.5)
        plain, label3 = score_credibility("某公司发布季度报告")
        self.assertEqual(label3, "中")

    def test_direction_and_period_hints(self):
        direction, period = hint_direction("海外某矿山突发事故宣布停产")
        self.assertIn("偏多", direction)
        self.assertIn("短期", period)

        direction2, period2 = hint_direction("钢厂复产，库存增加")
        self.assertIn("偏空", direction2)

        direction3, _ = hint_direction("某矿山停产同时另一矿山复产")
        self.assertIn("并存", direction3)

        direction4, period4 = hint_direction("今日市场平稳运行")
        self.assertEqual(direction4, "待判断")
        self.assertEqual(period4, "待判断")

        _, period5 = hint_direction("关税政策落地影响贸易")
        self.assertIn("中期", period5)

    def test_process_raw_item(self):
        item = process_raw_item({
            "source": "sina_live",
            "source_id": "123",
            "text": "【OPEC宣布原油减产】受此影响国际油价上涨。",
            "published_at": "2026-12-26 08:00:00",
            "url": "https://example.test/123",
        })
        self.assertEqual(item.title, "OPEC宣布原油减产")
        self.assertIn("SC", item.symbols)
        self.assertIn("intl:CL", item.symbols)
        self.assertTrue(item.is_major)
        self.assertEqual(item.credibility_label, "高")
        self.assertIsNone(item.event_time)
        self.assertEqual(len(item.id), 16)
        self.assertEqual(len(item.title_hash), 16)

    def test_macro_event_is_major(self):
        item = process_raw_item({
            "source": "sina_live",
            "source_id": "77",
            "text": "【央行宣布降准】释放长期流动性。",
            "published_at": "2026-12-26 09:00:00",
        })
        self.assertIn("MACRO", item.symbols)
        self.assertTrue(item.is_major)

    def test_plain_rumor_not_major(self):
        item = process_raw_item({
            "source": "sina_live",
            "source_id": "78",
            "text": "网传某地拟建公园，消息人士称尚未确定",
            "published_at": "2026-12-26 09:10:00",
        })
        self.assertFalse(item.is_major)
        self.assertEqual(item.symbols, [])

    def test_batch_dedupe_by_id_and_title(self):
        raw = [
            {"source": "sina_live", "source_id": "1", "text": "【原油产量下降】详情A",
             "published_at": "2026-12-26 08:00:00"},
            {"source": "sina_live", "source_id": "1", "text": "【原油产量下降】详情A",
             "published_at": "2026-12-26 08:00:00"},
            {"source": "sina_live", "source_id": "2", "text": "【原油产量下降】详情B",
             "published_at": "2026-12-26 08:01:00"},
            {"source": "sina_live", "source_id": "3", "text": "【铜矿罢工】详情C",
             "published_at": "2026-12-26 08:02:00"},
        ]
        items = process_raw_items(raw)
        self.assertEqual(len(items), 2)
        self.assertEqual({i.source_id for i in items}, {"1", "3"})

    def test_tag_symbols_helper(self):
        self.assertIn("AU", tag_symbols("黄金价格创历史新高"))


if __name__ == "__main__":
    unittest.main()
