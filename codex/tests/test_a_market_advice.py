"""Scenario A: market overview -> scan -> research -> risk -> recommendation cards."""
import json

from futures_ai import config as C
from futures_ai import hermes_gateway as HG
from futures_ai import risk as RISK
from futures_ai import signal_manager as SM
from futures_ai import trade_advisor as ADVISOR
from futures_ai import db as D


def test_a01_a02_a03_a04_full_advice(env):
    env.seed_bars("2026-12-25")
    env.seed_intel("2026-12-28T08:30:00+08:00")

    res = HG.handle_message("s1", "今天行情怎么样？给我下单建议。")
    assert res["intent"] == "market_advice"
    adv = res["data"]
    assert adv["ready"] is True
    assert adv["for_date"] == "2026-12-28"
    assert adv["data_status"] == "ok"

    recs = adv["recommendations"]
    assert 5 <= len(recs) <= 8, "A02: top 5-8 candidates expected, got %d" % len(recs)
    # A03: sources and timestamps present
    ov = adv["overview"]
    assert ov["latest_daily_date"] == "2026-12-25"
    assert ov["data_source_label"]
    assert ov["sources"]
    assert ov["global"]["items"]
    assert ov["news"]
    # A04: required fields on each card
    required = ("signal_id", "symbol", "contract", "direction", "entry", "entry_low", "entry_high",
                "hard_stop", "target", "lots", "risk_amount", "strategy", "logic", "invalidations",
                "verdict", "price", "price_time", "price_source")
    for r in recs:
        for k in required:
            assert k in r, "missing %s" % k
        assert r["signal_id"].startswith("SIG-20261228-")
        assert r["contract"]
    approved = [r for r in recs if r["verdict"] == "APPROVED"]
    assert approved, "expected at least one approved candidate"
    for r in approved:
        assert r["lots"] >= 1
        assert r["risk_amount"] > 0
        assert r["hard_stop"] is not None and r["target"] is not None
        assert r["logic"] and r["invalidations"]
    assert adv["summary"]["top_pick"] is not None
    # report structure
    reply = res["reply"]
    for section in ("今日市场分析报告", "一、整体市场情况", "二、全市场扫描结果", "三、重点交易建议", "四、最终建议", "Signal ID"):
        assert section in reply
    # signals persisted with unique ids
    with D.connect() as conn:
        saved = SM.list_signals(conn, trade_date="2026-12-28")
        assert len(saved) == len(recs)
        assert len({s["signal_id"] for s in saved}) == len(saved)


def test_a05_risk_fail_blocks_advice(env):
    env.seed_bars("2026-12-25")
    env.seed_intel("2026-12-28T08:30:00+08:00")
    # 5% single-day drawdown -> circuit breaker (threshold 3%)
    with D.connect() as conn:
        conn.execute(
            "INSERT INTO equity_events (date, book, source, ref, pnl, fee, note, created_at) VALUES (?,?,?,?,?,?,?,?)",
            ("2026-12-28", "paper", "test", "test-loss", -50000.0, 0.0, "force drawdown", C.now_iso()),
        )
    adv = ADVISOR.generate_trade_recommendations()
    recs = adv["recommendations"]
    assert recs
    assert all(r["verdict"] == "REJECTED" for r in recs), "A05: risk gate must reject all"
    assert any("熔断" in " ".join(r.get("reasons") or []) for r in recs)
    res = HG.handle_message("s1", "今天行情怎么样？给我下单建议。")
    assert "观望" in res["reply"] or "拒绝" in res["reply"]


def test_a05_rules_integrity_mismatch_blocks(env, monkeypatch):
    env.seed_bars("2026-12-25")
    env.seed_intel("2026-12-28T08:30:00+08:00")
    bad = env.tmp / "bad_rules.yaml"
    bad.write_text(open("config/risk_rules.yaml").read() + "\n# tampered\n", encoding="utf-8")
    monkeypatch.setenv("RISK_RULES_PATH", str(bad))
    integrity = RISK.rules_integrity()
    assert integrity["status"] == "MISMATCH"
    adv = ADVISOR.generate_trade_recommendations()
    assert all(r["verdict"] == "REJECTED" for r in adv["recommendations"])


def test_a06_data_interruption_stops_new_signals(env):
    # latest bar is 2 days stale relative to reference trading day
    env.seed_bars("2026-12-24")
    env.seed_intel("2026-12-28T08:30:00+08:00")
    res = HG.handle_message("s1", "今天行情怎么样？给我下单建议。")
    adv = res["data"]
    assert adv["ready"] is False
    assert adv["data_status"] == "stale"
    assert adv["recommendations"] == []
    assert "观望" in res["reply"]
    with D.connect() as conn:
        assert SM.list_signals(conn) == []


def test_a06_missing_intel_blocks(env):
    env.seed_bars("2026-12-25")
    adv = ADVISOR.generate_trade_recommendations()
    assert adv["ready"] is False
    assert adv["recommendations"] == []
    assert any("情报" in r for r in adv["not_ready_reasons"])
