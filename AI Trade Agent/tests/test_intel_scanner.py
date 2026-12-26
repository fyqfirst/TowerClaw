from __future__ import annotations

import unittest
from datetime import datetime, timedelta

from ai_trade_company.intel.models import DailyBar, Quote
from ai_trade_company.intel.scanner import check_quality, detect_anomalies


def make_bars(market, symbol, days=25, base=100.0, vol=100.0, oi=1000.0,
              last_close=None, last_volume=None, last_oi=None,
              start=None):
    bars = []
    start = start or datetime(2026, 11, 1)
    for i in range(days):
        day = (start + timedelta(days=i)).strftime("%Y-%m-%d")
        bars.append(DailyBar(
            market=market, symbol=symbol, trade_date=day,
            open=base, high=base + 1.0, low=base - 1.0, close=base,
            settle=base, volume=vol, open_interest=oi,
        ))
    bars[-1].close = last_close if last_close is not None else base
    bars[-1].high = max(bars[-1].high, bars[-1].close + 1.0)
    bars[-1].low = min(bars[-1].low, bars[-1].close - 1.0)
    if last_volume is not None:
        bars[-1].volume = last_volume
    if last_oi is not None:
        bars[-1].open_interest = last_oi
    return bars


def make_quote(symbol="RB", market="domestic", last=110.0, prev=108.0, open_=106.0,
               high=111.0, low=105.0, volume=350.0, oi=1100.0,
               trade_date="2026-12-25"):
    change = (last - prev) / prev * 100 if prev > 0 and last > 0 else None
    return Quote(
        market=market, symbol=symbol, name=symbol + "主连", last=last, open=open_,
        high=high, low=low, prev_settle=prev, volume=volume, open_interest=oi,
        quote_time=trade_date + " 09:00:00", trade_date=trade_date,
        source="test", change_pct=round(change, 2) if change is not None else None,
    )


class TestAnomalyDetection(unittest.TestCase):
    def test_calm_market_has_no_anomalies(self):
        bars = make_bars("domestic", "RB")
        quote = make_quote(last=100.0, prev=100.0, open_=100.0, high=101.0, low=99.0,
                           volume=100.0, oi=1000.0)
        anomalies = detect_anomalies([quote], {("domestic", "RB"): bars}, "2026-12-26T09:00:00")
        self.assertEqual(anomalies, [])

    def test_breakout_with_volume_and_oi(self):
        bars = make_bars("domestic", "RB", last_close=108.0, last_volume=350.0, last_oi=1100.0)
        quote = make_quote(last=111.0, prev=108.0, open_=106.0, high=112.0, low=105.0)
        anomalies = detect_anomalies([quote], {("domestic", "RB"): bars}, "2026-12-26T09:00:00")
        by_kind = {a.kind: a for a in anomalies}
        self.assertIn("intraday_move", by_kind)
        self.assertIn("gap_move", by_kind)
        self.assertIn("daily_move", by_kind)
        self.assertIn("volume_surge", by_kind)
        self.assertIn("oi_build_up", by_kind)
        self.assertIn("breakout_up_20d", by_kind)
        self.assertEqual(by_kind["breakout_up_20d"].severity, "high")
        self.assertEqual(by_kind["daily_move"].severity, "high")
        self.assertEqual(by_kind["volume_surge"].severity, "high")
        severities = [a.severity for a in anomalies]
        self.assertEqual(severities[0], "high")

    def test_breakout_without_volume_is_medium(self):
        bars = make_bars("domestic", "RB", last_close=108.0, last_volume=100.0, last_oi=1000.0)
        quote = make_quote(last=108.0, prev=108.0, open_=108.0, high=109.0, low=107.0)
        anomalies = detect_anomalies([quote], {("domestic", "RB"): bars}, "now")
        by_kind = {a.kind: a for a in anomalies}
        self.assertEqual(by_kind["breakout_up_20d"].severity, "medium")
        self.assertNotIn("volume_surge", by_kind)

    def test_breakout_down_and_oi_reduction(self):
        bars = make_bars("domestic", "I", last_close=92.0, last_volume=100.0, last_oi=950.0)
        quote = make_quote(symbol="I", last=92.0, prev=92.0, open_=92.0,
                           high=93.0, low=91.0)
        anomalies = detect_anomalies([quote], {("domestic", "I"): bars}, "now")
        by_kind = {a.kind: a for a in anomalies}
        self.assertIn("breakout_down_20d", by_kind)
        self.assertIn("oi_reduction", by_kind)

    def test_intl_without_volume_skips_volume_rules(self):
        bars = make_bars("intl", "CL", base=80.0, vol=0.0, oi=0.0, last_close=86.0)
        quote = make_quote(symbol="CL", market="intl", last=86.0, prev=86.0, open_=86.0,
                           high=87.0, low=85.0, volume=None, oi=None)
        anomalies = detect_anomalies([quote], {("intl", "CL"): bars}, "now")
        kinds = {a.kind for a in anomalies}
        self.assertIn("daily_move", kinds)
        self.assertIn("breakout_up_20d", kinds)
        self.assertNotIn("volume_surge", kinds)
        self.assertNotIn("oi_build_up", kinds)

    def test_contract_roll_skips_daily_rules_and_is_flagged(self):
        bars = make_bars("domestic", "EC", last_close=85.0, last_volume=350.0)
        bars[-1].open = 80.0
        quote = make_quote(symbol="EC", last=87.0, prev=85.0, open_=85.0,
                           high=88.0, low=84.0)
        anomalies = detect_anomalies([quote], {("domestic", "EC"): bars}, "now")
        kinds = {a.kind for a in anomalies}
        self.assertIn("intraday_move", kinds)
        self.assertNotIn("daily_move", kinds)
        self.assertNotIn("breakout_up_20d", kinds)
        self.assertNotIn("volume_surge", kinds)
        self.assertNotIn("oi_build_up", kinds)

        issues = check_quality([quote], {("domestic", "EC"): bars},
                               datetime(2026, 11, 30, 9, 0))
        self.assertIn("疑似换月（连续合约切换）", [i["issue"] for i in issues])

    def test_normal_gap_is_not_roll(self):
        bars = make_bars("domestic", "RB")
        bars[-1].open = 100.0
        quote = make_quote(last=100.0, prev=100.0, open_=100.0, high=101.0, low=99.0,
                           volume=100.0, oi=1000.0)
        issues = check_quality([quote], {("domestic", "RB"): bars},
                               datetime(2026, 11, 30, 9, 0))
        self.assertNotIn("疑似换月（连续合约切换）", [i["issue"] for i in issues])

    def test_insufficient_history_only_realtime_rules(self):
        bars = make_bars("domestic", "RB", days=10, last_close=108.0, last_volume=350.0)
        quote = make_quote(last=111.0, prev=108.0, open_=108.0)
        anomalies = detect_anomalies([quote], {("domestic", "RB"): bars}, "now")
        kinds = {a.kind for a in anomalies}
        self.assertIn("intraday_move", kinds)
        self.assertNotIn("breakout_up_20d", kinds)
        self.assertNotIn("daily_move", kinds)


class TestQualityChecks(unittest.TestCase):
    def test_quality_issues_detected(self):
        now = datetime(2026, 12, 26, 9, 0)
        stale = make_quote(trade_date="2026-12-10", last=0.0, prev=0.0, high=90.0, low=95.0,
                           oi=0.0)
        anomalies = []
        issues = check_quality([stale], {("domestic", "RB"): anomalies}, now)
        messages = [issue["issue"] for issue in issues]
        self.assertIn("最新价异常", messages)
        self.assertIn("最高价低于最低价", messages)
        self.assertIn("缺少昨结/昨收", messages)
        self.assertIn("持仓量缺失", messages)
        self.assertIn("行情时间陈旧", messages)
        self.assertIn("缺少历史日线", messages)

    def test_history_date_mismatch_and_short_history(self):
        now = datetime(2026, 12, 26, 9, 0)
        bars = make_bars("domestic", "RB", days=10, start=datetime(2026, 12, 15))
        quote = make_quote(trade_date="2026-12-20")
        issues = check_quality([quote], {("domestic", "RB"): bars}, now)
        messages = [issue["issue"] for issue in issues]
        self.assertIn("行情日期早于日线日期", messages)
        self.assertIn("历史日线不足21日", messages)

    def test_clean_data_has_no_issues(self):
        now = datetime(2026, 12, 26, 9, 0)
        bars = make_bars("domestic", "RB", days=25)
        quote = make_quote(trade_date="2026-12-25")
        issues = check_quality([quote], {("domestic", "RB"): bars}, now)
        self.assertEqual(issues, [])


if __name__ == "__main__":
    unittest.main()
