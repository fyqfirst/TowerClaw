import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from aitc import marketdata
from aitc.agents.runtime import AgentRuntime
from aitc.audit import append_audit, verify_audit_chain
from aitc.budget import budget_status
from aitc.config import load_runtime
from aitc.db import connect_initialized
from aitc.ledger.predictions import append_prediction, mark_prediction
from aitc.market.scanner import save_regime_and_opportunities, scan_market
from aitc.paper.broker import compute_account_state, ensure_account, reconcile, submit_order
from aitc.pipeline.orchestrator import run_daily_cycle
from aitc.review.service import generate_review
from aitc.risk.engine import check_order_intent
from aitc.strategy.validation import run_comparison

DATE = "2026-12-26"


class AITCTestBase(unittest.TestCase):
    def setUp(self):
        os.environ["AITC_DATA_PROVIDER"] = "synthetic"
        self.tmp = tempfile.TemporaryDirectory()
        self.db_file = Path(self.tmp.name) / "test.db"
        self.conn = connect_initialized(self.db_file)
        marketdata.seed_reference(self.conn)
        marketdata.generate_bars(self.conn, DATE)
        ensure_account(self.conn)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()
        os.environ.pop("AITC_DATA_PROVIDER", None)


class TestMarketAndValidation(AITCTestBase):
    def test_scan_universe(self):
        scan = scan_market(self.conn)
        self.assertEqual(len(scan), 7)
        ids = {s["instrument_id"] for s in scan}
        self.assertIn("CU", ids)
        self.assertIn("J", ids)
        for s in scan:
            self.assertGreaterEqual(s["score"], 0)
            self.assertLessEqual(s["score"], 99)
            self.assertIn(s["regime"], ("trend_up", "trend_down", "range", "high_vol", "event"))
        cands = save_regime_and_opportunities(self.conn, scan, DATE)
        self.assertTrue(any(c["instrument_id"] == "CU" for c in cands))

    def test_four_group_comparison(self):
        res = run_comparison(self.conn, "CU", store=False)
        self.assertEqual(set(res["comparison"].keys()), {"A_dual_ma", "B_donchian", "C_ai_filter", "D_ai_composite"})
        self.assertGreater(len(res["param_sensitivity"]), 3)
        for sid, v in res["comparison"].items():
            self.assertIn("total_return", v["full"])
            self.assertIn("max_drawdown", v["full"])
            self.assertIn("total_return", v["out_of_sample"])
            self.assertIn("total_return", v["cost_stress_2x"])


class TestLedgerAndAudit(AITCTestBase):
    def test_prediction_append_only_and_hash(self):
        p = append_prediction(self.conn, {
            "id": "PRED-TEST-1", "instrument_id": "CU", "contract_id": "CU2702",
            "predicted_at": DATE + "T15:00:00", "direction": "long", "horizon_days": 5,
            "entry_condition": "回撤", "stop_loss": "64000", "target": "68000", "evidence": [{"claim": "x"}],
        })
        self.assertEqual(len(p["record_hash"]), 64)
        again = append_prediction(self.conn, {"id": "PRED-TEST-1", "instrument_id": "CU", "direction": "long"})
        self.assertEqual(again["record_hash"], p["record_hash"])
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("UPDATE predictions SET direction='short' WHERE id=?", ("PRED-TEST-1",))
        mark_prediction(self.conn, "PRED-TEST-1", is_traded=True, outcome="hit")
        row = self.conn.execute("SELECT direction, outcome, is_traded FROM predictions WHERE id=?", ("PRED-TEST-1",)).fetchone()
        self.assertEqual(row["direction"], "long")
        self.assertEqual(row["outcome"], "hit")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("DELETE FROM predictions WHERE id=?", ("PRED-TEST-1",))

    def test_audit_hash_chain(self):
        append_audit(self.conn, "user", "测试", "t1", {"a": 1})
        append_audit(self.conn, "program", "测试2", "t2", {"b": 2})
        self.assertTrue(verify_audit_chain(self.conn))
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("UPDATE audit_log SET action='篡改' WHERE seq=1")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("DELETE FROM audit_log WHERE seq=1")
        self.assertTrue(verify_audit_chain(self.conn))


class TestRiskAndPaper(AITCTestBase):
    def _intent(self, qty=7, stop=64290.0):
        return {"decision_id": "", "contract_id": "CU2702", "side": "buy", "offset": "open",
                "qty": qty, "price": 65700.0, "stop_loss": stop, "sector": "有色"}

    def test_risk_rules(self):
        ok = check_order_intent(self.conn, self._intent(qty=7))
        self.assertTrue(ok["passed"], ok["rule_results"])
        bad = check_order_intent(self.conn, self._intent(qty=50))
        self.assertFalse(bad["passed"])
        failed = [r["rule"] for r in bad["rule_results"] if not r["passed"]]
        self.assertIn("single_trade_risk", failed)
        no_stop = dict(self._intent())
        no_stop["stop_loss"] = None
        res = check_order_intent(self.conn, no_stop)
        self.assertFalse(res["passed"])
        self.assertIn("stop_required", [r["rule"] for r in res["rule_results"] if not r["passed"]])

    def test_paper_order_state_machine_and_idempotency(self):
        res = submit_order(self.conn, contract_id="CU2702", side="buy", offset="open", qty=7,
                           price=65700.0, idempotency_key="test-order-1", stop_loss=64290.0, take_profit=68050.0)
        self.assertTrue(res["filled"])
        self.assertEqual(res["order"]["status"], "filled")
        self.assertEqual(res["order"]["filled_qty"], 7)
        self.assertEqual(len(self.conn.execute("SELECT * FROM fills").fetchall()), 1)
        pos = self.conn.execute("SELECT * FROM positions WHERE qty > 0").fetchall()
        self.assertEqual(len(pos), 1)
        self.assertEqual(pos[0]["direction"], "long")
        # idempotency
        again = submit_order(self.conn, contract_id="CU2702", side="buy", offset="open", qty=7,
                             price=65700.0, idempotency_key="test-order-1", stop_loss=64290.0)
        self.assertTrue(again["idempotent"])
        self.assertEqual(len(self.conn.execute("SELECT * FROM orders").fetchall()), 1)
        self.assertEqual(len(self.conn.execute("SELECT * FROM fills").fetchall()), 1)
        # reconcile
        rec = reconcile(self.conn)
        self.assertTrue(rec["passed"], rec["issues"])
        state = compute_account_state(self.conn)
        self.assertGreater(state["equity"], 0)
        self.assertGreater(state["margin_used"], 0)
        # close and realize pnl
        close = submit_order(self.conn, contract_id="CU2702", side="sell", offset="close", qty=7,
                             price=67000.0, idempotency_key="test-order-close")
        self.assertTrue(close["filled"])
        self.assertEqual(len(self.conn.execute("SELECT * FROM positions WHERE qty > 0").fetchall()), 0)
        state2 = compute_account_state(self.conn)
        self.assertGreater(state2["realized"], 0)
        self.assertTrue(reconcile(self.conn)["passed"])


class TestAgentsAndCycle(AITCTestBase):
    def test_agent_runtime_stub(self):
        rt = AgentRuntime(self.conn, load_runtime(), mode="stub")
        out = rt.run("intel", {"snapshot": scan_market(self.conn)[0], "evidence": []})
        self.assertIn("summary", out["report"])
        row = self.conn.execute("SELECT * FROM agent_runs").fetchone()
        self.assertEqual(row["agent_id"], "intel")
        self.assertEqual(row["model"], "stub-deterministic")

    def test_daily_cycle_end_to_end_idempotent(self):
        res = run_daily_cycle(self.conn, DATE, mode="stub")
        self.assertFalse(res.get("skipped"))
        self.assertTrue(res["reconciliation"]["passed"], res["reconciliation"])
        self.assertGreaterEqual(len(res["orders"]), 1)
        self.assertGreaterEqual(conn_count(self.conn, "predictions"), 2)
        self.assertGreaterEqual(conn_count(self.conn, "decisions"), 2)
        self.assertTrue(verify_audit_chain(self.conn))
        # order created through risk check
        rc = self.conn.execute("SELECT passed FROM risk_checks").fetchall()
        self.assertTrue(any(r["passed"] == 1 for r in rc))
        # idempotent rerun
        res2 = run_daily_cycle(self.conn, DATE, mode="stub")
        self.assertTrue(res2.get("skipped"))
        self.assertEqual(len(res["orders"]), conn_count(self.conn, "orders"))

    def test_review(self):
        run_daily_cycle(self.conn, DATE, mode="stub")
        rep = generate_review(self.conn, "weekly", DATE, mode="stub")
        self.assertIn("evaluated", rep)
        self.assertTrue(Path(rep["path"]).exists())
        self.assertIn("summary", rep["report"])

    def test_budget_status(self):
        bs = budget_status(self.conn, load_runtime())
        self.assertEqual(bs["total_cap"], 1000)
        self.assertEqual(bs["model_cap"], 600)
        self.assertEqual(bs["state"], "normal")


def conn_count(conn, table):
    return conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]


class TestAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_file = Path(cls.tmp.name) / "api.db"
        os.environ["AITC_DB"] = str(cls.db_file)
        os.environ["AITC_MODEL_MODE"] = "stub"
        os.environ["AITC_DATA_PROVIDER"] = "synthetic"
        conn = connect_initialized(cls.db_file)
        marketdata.seed_reference(conn)
        marketdata.generate_bars(conn, DATE)
        ensure_account(conn)
        run_daily_cycle(conn, DATE, mode="stub")
        conn.close()
        from fastapi.testclient import TestClient
        from aitc.api.app import app
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
        os.environ.pop("AITC_DB", None)
        os.environ.pop("AITC_MODEL_MODE", None)
        os.environ.pop("AITC_DATA_PROVIDER", None)

    def test_health(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["status"], "ok")
        self.assertFalse(data["live_trading_enabled"])
        self.assertTrue(data["audit_chain_ok"])

    def test_dashboard(self):
        r = self.client.get("/api/dashboard")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        for key in ("account", "opportunities", "agents", "orders", "positions", "riskGauges", "audit", "isolation"):
            self.assertIn(key, d)
        self.assertGreater(len(d["opportunities"]), 0)
        self.assertEqual(len(d["agents"]), 6)
        opp = d["opportunities"][0]
        self.assertIn("fields", opp)
        self.assertIn("opinions", opp)

    def test_command_scan(self):
        r = self.client.post("/api/command", json={"action": "scan", "date": DATE})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()["scan"]), 7)


if __name__ == "__main__":
    unittest.main()
