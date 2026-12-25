from __future__ import annotations

import unittest
from datetime import date, datetime, timezone

from backend.data import calendar as cal


class TestTradingCalendar(unittest.TestCase):
    def test_trading_days_weekend_and_holiday(self):
        self.assertTrue(cal.is_trading_day(date(2026, 12, 25)))   # Friday
        self.assertFalse(cal.is_trading_day(date(2026, 12, 26)))  # Saturday
        self.assertFalse(cal.is_trading_day(date(2026, 12, 27)))  # Sunday
        self.assertFalse(cal.is_trading_day(date(2027, 1, 1)))    # example holiday
        self.assertTrue(cal.is_trading_day(date(2027, 1, 4)))     # Monday

    def test_next_trading_day(self):
        self.assertEqual(cal.next_trading_day(date(2026, 12, 25)), date(2026, 12, 28))
        self.assertEqual(cal.next_trading_day(date(2026, 12, 31)), date(2027, 1, 4))

    def test_night_session_belongs_to_next_trading_day(self):
        # Friday night session belongs to next trading day (Monday)
        self.assertEqual(cal.trading_day_of(datetime(2026, 12, 25, 21, 30)), date(2026, 12, 28))
        self.assertEqual(cal.trading_day_of(datetime(2026, 12, 25, 14, 32)), date(2026, 12, 25))
        # Saturday 00:30 still belongs to Friday night session -> Monday
        self.assertEqual(cal.trading_day_of(datetime(2026, 12, 26, 0, 30)), date(2026, 12, 28))

    def test_session_status_day_and_night(self):
        s = cal.session_status(datetime(2026, 12, 25, 14, 32), "CU")
        self.assertEqual(s["market"], "day")
        self.assertEqual(s["label"], "日盘交易中")
        self.assertEqual(s["trading_day"], "2026-12-25")

        s = cal.session_status(datetime(2026, 12, 25, 22, 0), "CU")
        self.assertEqual(s["market"], "night")
        self.assertEqual(s["trading_day"], "2026-12-28")

        s = cal.session_status(datetime(2026, 12, 25, 22, 0), "RB")
        self.assertEqual(s["market"], "night")

    def test_night_end_differs_by_product(self):
        # RB night ends 23:00
        self.assertEqual(cal.session_status(datetime(2026, 12, 25, 23, 30), "RB")["market"], "closed")
        # CU night ends 01:00
        self.assertEqual(cal.session_status(datetime(2026, 12, 25, 23, 30), "CU")["market"], "night")
        self.assertEqual(cal.session_status(datetime(2026, 12, 26, 0, 30), "CU")["market"], "night")
        # SC night ends 02:30
        self.assertEqual(cal.session_status(datetime(2026, 12, 26, 2, 0), "SC")["market"], "night")
        self.assertEqual(cal.session_status(datetime(2026, 12, 26, 2, 45), "SC")["market"], "closed")
        # CFFEX no night session
        self.assertEqual(cal.session_status(datetime(2026, 12, 25, 22, 0), "IF")["market"], "closed")

    def test_weekend_and_holiday_closed(self):
        self.assertEqual(cal.session_status(datetime(2026, 12, 26, 10, 0), "CU")["market"], "closed")
        self.assertEqual(cal.session_status(datetime(2027, 1, 1, 10, 0), "CU")["market"], "closed")

    def test_timezone_conversion(self):
        # 06:32 UTC = 14:32 Asia/Shanghai -> day session
        dt = datetime(2026, 12, 25, 6, 32, tzinfo=timezone.utc)
        s = cal.session_status(dt, "CU")
        self.assertEqual(s["market"], "day")
        self.assertEqual(s["timezone"], "Asia/Shanghai")
        self.assertTrue(s["time"].endswith("+08:00"))


if __name__ == "__main__":
    unittest.main()
