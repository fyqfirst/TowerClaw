"""API smoke tests: workbench endpoints + Hermes chat + static page."""
from fastapi.testclient import TestClient

from futures_ai.api import app

client = TestClient(app)


def test_api_workbench_smoke(env):
    env.seed_bars("2026-12-25")
    env.seed_intel("2026-12-28T08:30:00+08:00")

    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["ok"] is True

    r = client.get("/api/meta")
    assert r.status_code == 200
    assert r.json()["pages"][0]["key"] == "assistant"
    assert len(r.json()["pages"]) == 10

    r = client.post("/api/hermes/chat", json={"session_id": "api-test", "message": "今天行情怎么样？给我下单建议。"})
    assert r.status_code == 200
    body = r.json()
    assert body["intent"] == "market_advice"
    assert body["data"]["ready"] is True
    assert "今日市场分析报告" in body["reply"]

    r = client.get("/api/hermes/history?session_id=api-test")
    assert len(r.json()["items"]) >= 2

    for path in ("/api/dashboard", "/api/market/overview", "/api/scan", "/api/advice",
                 "/api/risk", "/api/portfolio", "/api/ledger", "/api/reviews", "/api/system"):
        rr = client.get(path)
        assert rr.status_code == 200, (path, rr.status_code, rr.text[:200])

    r = client.get("/api/research/RB")
    assert r.status_code == 200
    assert r.json()["ok"] is True

    r = client.post("/api/hermes/chat", json={"session_id": "api-test", "message": "我在 3500 价格开了 2 手 RB 多单，帮我记账。"})
    assert r.status_code == 200
    assert r.json()["data"]["result"]["recorded"] is True

    # duplicate via explicit client_msg_id
    r = client.post("/api/ledger/manual", json={"message": "我在 3500 价格开了 2 手 RB 多单，帮我记账。", "client_msg_id": "api-dup"})
    assert r.status_code == 200
    r2 = client.post("/api/ledger/manual", json={"message": "我在 3500 价格开了 2 手 RB 多单，帮我记账。", "client_msg_id": "api-dup"})
    assert r2.json()["duplicate"] is True

    r = client.post("/api/reviews/run", json={"date": "2026-12-28"})
    assert r.status_code == 200
    assert r.json()["ok"] is True
    r = client.get("/api/reviews/2026-12-28")
    assert r.status_code == 200
    assert r.json()["date"] == "2026-12-28"

    r = client.get("/")
    assert r.status_code == 200
    assert "TOWERCLAW" in r.text
