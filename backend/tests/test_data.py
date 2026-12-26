from __future__ import annotations

import unittest

from backend.data.linkage import compute_linkage, correlation, prices_from_returns
from backend.data.providers import (
    CtpProvider, EastmoneyProvider, build_secids, parse_ulist,
)
from backend.data.quality import STATUS_VOCAB, connection_status, evaluate_source


class TestDataQuality(unittest.TestCase):
    def test_vocab(self):
        self.assertIn("模拟", STATUS_VOCAB)
        self.assertIn("断开", STATUS_VOCAB)
        self.assertEqual(len(STATUS_VOCAB), 8)

    def test_simulated(self):
        r = evaluate_source(simulated=True, connected=False)
        self.assertEqual(r["status"], "模拟")

    def test_not_configured_and_disconnected(self):
        self.assertEqual(evaluate_source(configured=False, connected=False)["status"], "未接入")
        self.assertEqual(evaluate_source(configured=True, connected=False)["status"], "断开")

    def test_error_and_missing(self):
        self.assertEqual(evaluate_source(error=True)["status"], "异常")
        self.assertEqual(evaluate_source(missing_ratio=0.6)["status"], "异常")
        r = evaluate_source(missing_ratio=0.2)
        self.assertEqual(r["status"], "部分缺失")
        self.assertTrue(r["reasons"])

    def test_latency_and_age(self):
        self.assertEqual(evaluate_source(latency_ms=5000, latency_limit_ms=3000)["status"], "延迟")
        self.assertEqual(evaluate_source(age_sec=120, max_age_sec=60)["status"], "延迟")
        self.assertEqual(evaluate_source(latency_ms=100, age_sec=5)["status"], "正常")

    def test_connection_status_separate_from_data(self):
        self.assertEqual(connection_status(configured=True, connected=True), "已连接")
        self.assertEqual(connection_status(configured=True, connected=False), "断开")
        self.assertEqual(connection_status(configured=False, connected=False), "未接入")


class TestLinkage(unittest.TestCase):
    def test_correlation(self):
        self.assertAlmostEqual(correlation([1, 2, 3, 4], [2, 4, 6, 8]), 1.0, places=4)
        self.assertAlmostEqual(correlation([1, 2, 3, 4], [4, 3, 2, 1]), -1.0, places=4)
        self.assertEqual(correlation([1], [1]), 0.0)

    def test_foreign_leads_by_one(self):
        fr = [0.01, -0.008, 0.012, 0.004, -0.006, 0.009, 0.002, -0.004, 0.007, -0.003, 0.005, -0.002, 0.008, -0.005, 0.003]
        dr = [0.0] + fr[:-1]  # domestic replicates yesterday's foreign return
        f = prices_from_returns(100.0, fr)
        d = prices_from_returns(200.0, dr)
        r = compute_linkage(d, f, fx=2.0, max_lag=4)
        self.assertEqual(r["best_lag"], 1)
        self.assertIn("外盘领先", r["lead"])
        self.assertGreater(r["best_corr"], 0.95)
        self.assertLess(abs(r["correlation"]), r["best_corr"])  # lag-0 correlation is weaker than lag-1

    def test_synchronous_series(self):
        fr = [0.006, -0.004, 0.008, 0.002, -0.005, 0.007, -0.001, 0.003]
        f = prices_from_returns(100.0, fr)
        d = prices_from_returns(200.0, fr)
        r = compute_linkage(d, f, fx=2.0, max_lag=4)
        self.assertEqual(r["best_lag"], 0)
        self.assertEqual(r["lead"], "基本同步")
        self.assertAlmostEqual(r["correlation"], 1.0, places=3)

    def test_domestic_leads(self):
        fr = [0.01, -0.008, 0.012, 0.004, -0.006, 0.009, 0.002, -0.004, 0.007, -0.003]
        dr = fr[1:] + [0.001]  # domestic leads foreign by 1
        f = prices_from_returns(100.0, fr)
        d = prices_from_returns(200.0, dr)
        r = compute_linkage(d, f, max_lag=3)
        self.assertEqual(r["best_lag"], -1)
        self.assertIn("内盘领先", r["lead"])

    def test_ratio_and_spread(self):
        d = [100.0, 101.0, 102.0]
        f = [50.0, 50.5, 51.0]
        r = compute_linkage(d, f, fx=2.0, max_lag=1)
        self.assertAlmostEqual(r["ratio"], 102.0 / (51.0 * 2.0), places=4)
        self.assertAlmostEqual(r["spread_pct"], 0.0, places=2)

    def test_insufficient_data(self):
        r = compute_linkage([1.0, 2.0], [1.0, 2.0])
        self.assertEqual(r["aligned_points"], 2)
        self.assertIn("数据不足", r["lead"])


class TestCtpConfig(unittest.TestCase):
    def test_validate_config_missing_and_secret_safe(self):
        p = CtpProvider({})
        v = p.validate_config()
        self.assertFalse(v["ok"])
        self.assertEqual(len(v["missing"]), 5)
        self.assertEqual(set(v.keys()), {"ok", "missing"})
        self.assertNotIn("password", v)

        p2 = CtpProvider({"broker_id": "b", "user_id": "u", "password": "secret",
                          "md_address": "tcp://x", "td_address": "tcp://y"})
        self.assertTrue(p2.validate_config()["ok"])
        self.assertTrue(p2.status()["configured"])
        self.assertEqual(p2.status()["status"], "未接入")


class TestEastmoneyParse(unittest.TestCase):
    def test_build_secids(self):
        m = build_secids()
        self.assertEqual(len(m), 26)
        self.assertEqual(m["RB"], "113.rbm")
        self.assertEqual(m["CU"], "113.cum")
        self.assertEqual(m["I"], "114.im")
        self.assertEqual(m["M"], "114.mm")
        self.assertEqual(m["SA"], "115.sam")
        self.assertEqual(m["SC"], "142.scm")
        self.assertEqual(m["IF"], "220.ifm")
        self.assertEqual(m["T"], "220.tm")
        p = EastmoneyProvider()
        self.assertIn("113.rbm", p.build_url())
        self.assertEqual(p.name, "eastmoney")
        self.assertTrue(p.status()["connected"])

    def test_parse_ulist(self):
        secids = build_secids()
        payload = {"data": {"diff": [
            {"f2": 2978.0, "f3": 0.44, "f12": "rbm", "f14": "螺纹钢主连"},
            {"f2": 91500, "f3": 1.6, "f12": "CUM", "f14": "沪铜主连"},
            {"f2": 0, "f3": 0, "f12": "aum"},
            {"f2": 573.1, "f3": 1.06, "f12": "scm"},
            {"f2": 100, "f3": 1, "f12": "unknown"},
        ]}}
        q = parse_ulist(payload, secids)
        self.assertEqual(set(q.keys()), {"RB", "CU", "SC"})
        self.assertEqual(q["RB"]["price"], 2978.0)
        self.assertEqual(q["CU"]["chg_pct"], 1.6)
        self.assertEqual(q["SC"]["price"], 573.1)


if __name__ == "__main__":
    unittest.main()
