from __future__ import annotations

import os
import tempfile
import unittest

from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.core.models import Position


class FakeQuoteProvider:
    name = "eastmoney"

    def __init__(self, fail=False):
        self.fail = fail

    def fetch_quotes(self):
        if self.fail:
            raise RuntimeError("network down")
        return {
            "RB": {"price": 3000.0, "chg_pct": 1.23, "name": "螺纹钢主连"},
            "CU": {"price": 90000.0, "chg_pct": -0.5, "name": "沪铜主连"},
        }


class TestApi(unittest.TestCase):
    def setUp(self):
        self._old_key = os.environ.get("DEEPSEEK_API_KEY")
        os.environ["DEEPSEEK_API_KEY"] = ""  # keep tests hermetic (no real network / key)
        self.tmpdir = tempfile.mkdtemp(prefix="towerclaw-test-")
        self.db = os.path.join(self.tmpdir, "test.db")
        self.app = create_app(self.db)
        self.client = TestClient(self.app)
        self.state = self.app.state.tower

    def tearDown(self):
        if self._old_key is None:
            os.environ.pop("DEEPSEEK_API_KEY", None)
        else:
            os.environ["DEEPSEEK_API_KEY"] = self._old_key
        self.state.conn.close()
        for f in os.listdir(self.tmpdir):
            try:
                os.remove(os.path.join(self.tmpdir, f))
            except OSError:
                pass
        os.rmdir(self.tmpdir)

    def test_health_and_meta(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")
        self.assertEqual(r.json()["data"], "mock")

        r = self.client.get("/api/meta")
        body = r.json()
        self.assertEqual(body["data_status"], "模拟")
        self.assertEqual(len(body["instruments"]), 26)
        self.assertEqual(body["contract_map"]["RB"], "RB2705")

    def test_plan_endpoints(self):
        rb = self.client.get("/api/plan/RB").json()
        self.assertTrue(rb["passed"])
        self.assertEqual(rb["final_lots"], 1)
        self.assertEqual(rb["binding"], "单笔风险")
        self.assertEqual(rb["margin_lots"], 2)  # deducts existing margin
        self.assertAlmostEqual(rb["avail_margin"], 13023.3, places=1)

        cu = self.client.get("/api/plan/CU").json()
        self.assertFalse(cu["passed"])
        self.assertEqual(cu["final_lots"], 0)

        r = self.client.get("/api/plan/NOPE")
        self.assertEqual(r.status_code, 404)

    def test_analysis_endpoint(self):
        a = self.client.get("/api/analysis/CU").json()
        self.assertEqual(a["direction"], "long")
        self.assertGreater(a["long_score"], a["short_score"])
        self.assertEqual(a["plan"]["stop"], 72890.0)
        self.assertIn("日线跌破 72,890", a["invalidations"][0])
        self.assertIn("未接入", a["meta"]["model"])
        ids = [e["id"] for e in a["evidence"]]
        self.assertEqual(ids, ["E1", "E2", "E3", "E4", "E5", "E6"])

    def test_config_validation_and_persist(self):
        r = self.client.put("/api/config", json={"key": "max_margin_pct", "value": 120})
        self.assertEqual(r.status_code, 400)
        self.assertIn("参数无效", r.json()["detail"])

        r = self.client.put("/api/config", json={"key": "riskBudgetPct", "value": 1.0})
        self.assertEqual(r.status_code, 200)
        self.assertAlmostEqual(r.json()["config"]["risk_budget_pct"], 1.0)

        r = self.client.put("/api/config", json={"key": "max_contracts", "value": 1.5})
        self.assertEqual(r.status_code, 400)

        audit = self.client.get("/api/audit").json()["items"]
        self.assertTrue(any(x["action"] == "修改参数" for x in audit))

        # persisted: new AppState on same db keeps config
        cfg_row = self.state._get_setting("config")
        self.assertIn("risk_budget_pct", cfg_row)
        self.assertAlmostEqual(self.client.get("/api/config").json()["risk_budget_pct"], 1.0)

    def test_emergency_persisted_and_blocks_actions(self):
        r = self.client.post("/api/risk/emergency", json={"stop": True})
        self.assertTrue(r.json()["emergency"])
        self.assertTrue(self.client.get("/api/risk").json()["emergency"])

        r = self.client.post("/api/watchlist", json={"code": "RB"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("紧急停止", r.json()["detail"])

        r = self.client.post("/api/risk/emergency", json={"stop": False})
        self.assertFalse(r.json()["emergency"])
        r = self.client.post("/api/watchlist", json={"code": "RB"})
        self.assertEqual(r.status_code, 200)

    def test_watchlist_order_cancel_and_sim_flow(self):
        # add RB (plan passes & AI direction matches)
        r = self.client.post("/api/watchlist", json={"code": "RB"})
        self.assertEqual(r.status_code, 200, r.text)
        items = self.client.get("/api/watchlist").json()["items"]
        self.assertEqual([w["code"] for w in items], ["RB"])

        # CU should be rejected (intercepted / direction)
        r = self.client.post("/api/watchlist", json={"code": "CU"})
        self.assertEqual(r.status_code, 400)

        # generate pending order
        r = self.client.post("/api/watchlist/RB/order")
        self.assertEqual(r.status_code, 200, r.text)
        order = r.json()["order"]
        self.assertEqual(order["status"], "待撮合")
        self.assertEqual(self.client.get("/api/watchlist").json()["items"], [])

        # cancel flow with HC
        self.client.post("/api/watchlist", json={"code": "HC"})
        o2 = self.client.post("/api/watchlist/HC/order").json()["order"]
        c = self.client.post("/api/orders/%s/cancel" % o2["id"])
        self.assertEqual(c.status_code, 200)
        self.assertEqual(c.json()["order"]["status"], "已撤单")

        # run sim -> RB fills, position added, fee charged
        before_pos = len(self.state.positions)
        res = self.client.post("/api/sim/run").json()
        self.assertGreaterEqual(res["filled"], 1)
        paper = self.client.get("/api/paper").json()
        self.assertEqual(len(paper["positions"]), before_pos + 1)
        filled = [o for o in paper["orders"] if o["status"] == "已成交"]
        self.assertTrue(any(o["code"] == "RB" and o["fee"] > 0 for o in filled))
        self.assertTrue(any("演示撮合成交" in o["note"] for o in filled))

        audit = self.client.get("/api/audit").json()["items"]
        actions = [x["action"] for x in audit]
        self.assertIn("加入观察池", actions)
        self.assertIn("生成演示委托", actions)
        self.assertIn("演示撮合", actions)
        self.assertIn("撤单", actions)

    def test_check_stops_closes_position(self):
        self.state.positions.append(
            Position("RB", "RB2705", "螺纹钢", "long", 1, 3600, 3400, 10, 3500)
        )
        self.state._write_positions()
        trades_before = len(self.state.trades)
        res = self.client.post("/api/sim/check-stops").json()
        self.assertGreaterEqual(res["closed"], 1)
        self.assertLess(len(self.state.positions), 4 + 1)
        self.assertGreater(len(self.state.trades), trades_before)

    def test_news_predictions_backtest_admin(self):
        news = self.client.get("/api/news", params={"code": "CU"}).json()
        self.assertTrue(all("CU" in n["codes"] for n in news["items"]))
        self.assertEqual(news["data_status"], "模拟")

        pred = self.client.get("/api/predictions").json()
        self.assertGreater(len(pred["items"]), 0)

        bt = self.client.get("/api/backtest").json()
        self.assertIn("metrics", bt)
        self.assertEqual(bt["data_status"], "模拟回测（合成行情）")

        admin = self.client.get("/api/admin").json()
        self.assertTrue(any(m["status"].startswith("未接入") for m in admin["models"]))
        self.assertIn("tasks", admin)
        self.assertIn("cost", admin)

        dq = self.client.get("/api/data-quality").json()
        self.assertTrue(all(s["status"] in ("模拟", "未接入") for s in dq["sources"]))

    def test_contracts_and_calendar_endpoints(self):
        r = self.client.get("/api/contracts/RB")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["main"]["code"], "RB2705")
        self.assertEqual(body["ref_date"], "2026-12-25")
        self.assertGreaterEqual(len(body["chain"]), 3)

        r = self.client.get("/api/contracts/NOPE")
        self.assertEqual(r.status_code, 404)

        r = self.client.get("/api/calendar/status",
                            params={"product": "CU", "time": "2026-12-25T14:32:00+08:00"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["market"], "day")
        self.assertEqual(r.json()["trading_day"], "2026-12-25")

        r = self.client.get("/api/calendar/status",
                            params={"product": "CU", "time": "2026-12-25T21:30:00+08:00"})
        self.assertEqual(r.json()["market"], "night")
        self.assertEqual(r.json()["trading_day"], "2026-12-28")

    def test_ai_report_and_providers_endpoints(self):
        st = self.client.get("/api/ai/status").json()
        self.assertEqual(st["provider"], "deepseek")
        self.assertIn("budget", st)

        r = self.client.post("/api/report/CU")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn(body["source"], ("deepseek", "rule-fallback"))
        self.assertIn("研究简报", body["content"])
        self.assertEqual(body["data_status"], "模拟")

        reps = self.client.get("/api/reports/CU").json()
        self.assertGreaterEqual(len(reps["items"]), 1)
        self.assertEqual(reps["items"][0]["code"], "CU")

        prov = self.client.get("/api/providers").json()
        names = [p["name"] for p in prov["providers"]]
        self.assertEqual(names, ["mock", "eastmoney", "ctp"])
        self.assertTrue(any(p["status"] == "未接入" for p in prov["providers"]))

    def test_market_refresh_updates_prices_and_positions(self):
        self.state.market_provider = FakeQuoteProvider()
        r = self.client.post("/api/market/refresh")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["count"], 2)
        self.assertEqual(body["status"], "部分缺失")
        self.assertIn("SC", body["missing"])

        inst = self.client.get("/api/instruments/RB").json()["instrument"]
        self.assertEqual(inst["price"], 3000.0)
        self.assertEqual(inst["chg_pct"], 1.23)

        paper = self.client.get("/api/paper").json()
        rbpos = [p for p in paper["positions"] if p["code"] == "RB"][0]
        self.assertEqual(rbpos["price"], 3000.0)

        st = self.client.get("/api/market/status").json()
        self.assertEqual(st["meta"]["provider"], "eastmoney")
        self.assertEqual(st["data_status"], "真实行情（公开接口）")
        audit = self.client.get("/api/audit").json()["items"]
        self.assertTrue(any(x["action"] == "刷新行情" for x in audit))

    def test_market_refresh_failure_keeps_prices(self):
        before = self.state.instruments["RB"].price
        self.state.market_provider = FakeQuoteProvider(fail=True)
        r = self.client.post("/api/market/refresh")
        self.assertEqual(r.status_code, 502)
        self.assertIn("真实行情刷新失败", r.json()["detail"])
        self.assertEqual(self.state.instruments["RB"].price, before)
        st = self.client.get("/api/market/status").json()
        self.assertEqual(st["meta"]["status"], "异常")

    def test_websocket_skeleton(self):
        with self.client.websocket_connect("/ws") as ws:
            msg = ws.receive_json()
            self.assertEqual(msg["type"], "hello")
            self.assertEqual(msg["data"], "模拟")


if __name__ == "__main__":
    unittest.main()
