from __future__ import annotations

import os
import tempfile
import unittest

from backend.ai.service import AiService, DeepSeekClient, LLMError, estimate_cost
from backend.data.providers import CtpProvider, MockProvider, provider_status
from backend.services.state import AppState


class FakeClient:
    def __init__(self, available=True, text="# 研究报告\n结论：方向初步成立", tokens=120, fail=False):
        self.api_key = "test-key" if available else ""
        self.model = "deepseek-reasoner"
        self.base_url = "https://api.deepseek.com"
        self.available = available
        self.text = text
        self.tokens = tokens
        self.fail = fail
        self.calls = 0

    def chat(self, system, prompt):
        self.calls += 1
        if self.fail:
            raise LLMError("DeepSeek 调用失败: simulated network error")
        return {"text": self.text, "tokens": self.tokens, "model": self.model}


class TestAiService(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="towerclaw-ai-")
        self.state = AppState(os.path.join(self.tmpdir, "ai.db"))

    def tearDown(self):
        self.state.conn.close()
        for f in os.listdir(self.tmpdir):
            try:
                os.remove(os.path.join(self.tmpdir, f))
            except OSError:
                pass
        os.rmdir(self.tmpdir)

    def test_status_without_key_reports_unavailable(self):
        svc = AiService(self.state, DeepSeekClient(api_key=""))
        st = svc.status()
        self.assertFalse(st["available"])
        self.assertEqual(st["provider"], "deepseek")
        self.assertEqual(st["budget"]["day_limit"], 5.0)

    def test_fallback_without_key(self):
        svc = AiService(self.state, FakeClient(available=False))
        res = svc.generate_report("CU")
        self.assertEqual(res["source"], "rule-fallback")
        self.assertEqual(res["cost"], 0.0)
        self.assertIn("研究简报", res["content"])
        self.assertIn("结论", res["content"])
        self.assertIn("未配置", res["error"])
        self.assertEqual(res["data_status"], "模拟")
        self.assertTrue(svc.latest_reports("CU"))

    def test_deepseek_success_records_cost_and_audit(self):
        client = FakeClient(available=True, text="# AI 报告\n这是模型生成内容")
        svc = AiService(self.state, client)
        res = svc.generate_report("CU")
        self.assertEqual(client.calls, 1)
        self.assertEqual(res["source"], "deepseek")
        self.assertEqual(res["tokens"], 120)
        self.assertIn("这是模型生成内容", res["content"])
        self.assertGreater(res["cost"], 0)
        self.assertGreater(res["budget"]["today"], 0)
        self.assertTrue(any(a["action"] == "AI 报告" for a in self.state.audit_log))
        latest = svc.latest_reports("CU")
        self.assertEqual(latest[0]["source"], "deepseek")

    def test_llm_error_falls_back_and_keeps_no_cost(self):
        client = FakeClient(available=True, fail=True)
        svc = AiService(self.state, client)
        res = svc.generate_report("RB")
        self.assertEqual(client.calls, 1)
        self.assertEqual(res["source"], "rule-fallback")
        self.assertEqual(res["cost"], 0.0)
        self.assertIn("DeepSeek 调用失败", res["error"])
        self.assertIn("研究简报", res["content"])

    def test_budget_exceeded_does_not_call_model(self):
        client = FakeClient(available=True)
        svc = AiService(self.state, client)
        today = svc._today()
        with self.state.lock:
            self.state.conn.execute("INSERT INTO ai_usage(day,cost) VALUES(?,?)", (today, 6.0))
            self.state.conn.commit()
        res = svc.generate_report("CU")
        self.assertEqual(client.calls, 0)
        self.assertEqual(res["source"], "rule-fallback")
        self.assertIn("超出 AI 预算", res["error"])
        self.assertGreaterEqual(res["budget"]["today"], 6.0)

    def test_estimate_cost(self):
        self.assertGreater(estimate_cost("a" * 100, "b" * 100), 0)
        self.assertEqual(estimate_cost("", ""), 0)


class TestProviders(unittest.TestCase):
    def test_mock_provider(self):
        p = MockProvider()
        self.assertEqual(len(p.instruments()), 26)
        st = p.status()
        self.assertEqual(st["status"], "模拟")
        self.assertFalse(st["connected"])

    def test_ctp_stub_not_connected(self):
        p = CtpProvider()
        self.assertEqual(p.status()["status"], "未接入")
        with self.assertRaises(NotImplementedError):
            p.connect()

    def test_provider_status_list(self):
        rows = provider_status()
        self.assertEqual([r["name"] for r in rows], ["mock", "eastmoney", "ctp"])
        self.assertEqual(rows[1]["status"], "已连接（公开接口）")


if __name__ == "__main__":
    unittest.main()
