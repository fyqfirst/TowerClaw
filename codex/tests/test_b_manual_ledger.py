"""Scenario B: natural-language manual trade bookkeeping."""
import pytest

from futures_ai import hermes_gateway as HG
from futures_ai import ledger as LEDGER
from futures_ai import risk as RISK
from futures_ai import trade_advisor as ADVISOR
from futures_ai import db as D


def _prepare(env):
    env.seed_bars("2026-12-25")
    env.seed_intel("2026-12-28T08:30:00+08:00")
    return ADVISOR.generate_trade_recommendations()


def test_b01_record_manual_trade_with_signal_link(env):
    _prepare(env)
    res = HG.handle_message("s1", "我在 3500 价格开了 2 手 RB 多单，帮我记账。")
    assert res["intent"] == "record_trade"
    result = res["data"]["result"]
    assert result["ok"] and result["recorded"] and not result["duplicate"]
    assert result["source"] == "manual_declared"
    assert result["root"] == "RB"
    assert result["direction"] == "LONG"
    assert result["lots"] == 2
    assert result["price"] == 3500.0
    assert result["signal_id"] and result["signal_id"].startswith("SIG-20261228-RB")
    assert result["position"]["lots"] == 2
    assert "记录成功" in res["reply"]
    assert "人工申报成交" in res["reply"]
    assert result["signal_id"] in res["reply"]
    ps = LEDGER.positions_summary()
    assert ps["count"] == 1
    assert ps["positions"][0]["root"] == "RB"


def test_b02_duplicate_message_not_double_booked(env):
    _prepare(env)
    text = "我在 3500 价格开了 2 手 RB 多单，帮我记账。"
    first = HG.handle_message("s1", text)
    assert first["data"]["result"]["recorded"] is True
    second = HG.handle_message("s1", text)
    result2 = second["data"]["result"]
    assert result2["duplicate"] is True
    assert "重复" in second["reply"]
    ps = LEDGER.positions_summary()
    assert ps["count"] == 1
    assert ps["positions"][0]["lots"] == 2
    with D.connect() as conn:
        n = conn.execute("SELECT COUNT(*) AS c FROM trade_events").fetchone()["c"]
        assert n == 1


def test_b02_explicit_client_msg_id_idempotent(env):
    _prepare(env)
    text = "我在 3500 价格开了 2 手 RB 多单，帮我记账。"
    r1 = HG.handle_message("s1", text, client_msg_id="msg-001")
    assert r1["data"]["result"]["recorded"] is True
    r2 = HG.handle_message("s1", text, client_msg_id="msg-001")
    assert r2["data"]["result"]["duplicate"] is True
    ps = LEDGER.positions_summary()
    assert ps["positions"][0]["lots"] == 2


def test_b03_add_partial_close_full_close_adjust_stop(env):
    _prepare(env)
    # open 2
    r = HG.handle_message("s1", "我在 3500 价格开了 2 手 RB 多单，帮我记账。")["data"]["result"]
    assert r["position"]["lots"] == 2

    # adjust stop
    r = HG.handle_message("s1", "我的 RB 多单止损已经调整到 3480")["data"]["result"]
    assert r["ok"] and r["event_type"] == "ADJUST_STOP"
    assert r["stop_loss"] == 3480.0
    assert r["position"]["stop_loss"] == 3480.0

    # add 1 lot, symbol inferred from single open position
    r = HG.handle_message("s1", "我刚才又加仓了1手，价格3520")["data"]["result"]
    assert r["ok"] and r["event_type"] == "ADD"
    assert r["lots"] == 1
    assert r["position"]["lots"] == 3
    expected_avg = (2 * 3500 + 1 * 3520) / 3.0
    assert abs(r["position"]["entry_price"] - expected_avg) < 1e-3

    # partial close 1 of 3
    r = HG.handle_message("s1", "2手里面平掉1手，价格3550")["data"]["result"]
    assert r["ok"] and r["event_type"] == "CLOSE"
    assert r["closed_lots"] == 1
    assert r["remaining_lots"] == 2
    expected_pnl = (3550 - expected_avg) * 1 * 10
    assert abs(r["realized_pnl"] - expected_pnl) < 0.05
    assert r["position"]["lots"] == 2

    # full close remaining 2
    r = HG.handle_message("s1", "把 RB 的多单全部平掉，价格3600")["data"]["result"]
    assert r["ok"] and r["event_type"] == "CLOSE"
    assert r["closed_lots"] == 2
    assert r["remaining_lots"] == 0
    ps = LEDGER.positions_summary()
    assert ps["count"] == 0
    acct = ps["account"]
    gross = (3550 - expected_avg) * 10 + (3600 - expected_avg) * 2 * 10
    assert abs(acct["realized_pnl_gross"] - gross) < 0.1
    assert acct["realized_pnl_net"] == round(acct["realized_pnl_gross"] - acct["fees"], 2) or abs(
        acct["realized_pnl_net"] - (acct["realized_pnl_gross"] - acct["fees"])) < 0.02
    assert acct["fees"] > 0
    # audit chain intact
    from futures_ai import audit as AUDIT
    with D.connect() as conn:
        assert AUDIT.verify_audit_chain(conn)["ok"] is True


def test_b03_query_positions_and_equity(env):
    _prepare(env)
    HG.handle_message("s1", "我在 3500 价格开了 2 手 RB 多单，帮我记账。")
    r = HG.handle_message("s1", "帮我查看现在持仓情况。")
    assert r["intent"] == "query_positions"
    assert "当前持仓" in r["reply"]
    assert "RB" in r["reply"]
    r2 = HG.handle_message("s1", "我的账户权益和盈亏怎么样？")
    assert r2["intent"] == "query_equity"
    assert "账户权益" in r2["reply"]


def test_b04_missing_fields_only_asks_no_write(env):
    _prepare(env)
    r = HG.handle_message("s1", "我在 3500 价格开了 2 手多单，帮我记账。")
    assert r["intent"] == "record_trade"
    assert r["data"]["parsed"]["ok"] is False
    assert "品种" in r["reply"]
    assert "未写入" in r["reply"]
    assert LEDGER.positions_summary()["count"] == 0
    with D.connect() as conn:
        assert conn.execute("SELECT COUNT(*) AS c FROM trade_events").fetchone()["c"] == 0

    r2 = HG.handle_message("s1", "我在 3500 价格开了 RB 多单，帮我记账。")
    assert r2["data"]["parsed"]["ok"] is False
    assert "手数" in r2["reply"]

    r3 = HG.handle_message("s1", "把 RB 的多单平掉，价格 3600")
    assert r3["data"]["parsed"]["ok"] is False
    assert "未找到" in r3["reply"] or "持仓" in r3["reply"]
    with D.connect() as conn:
        assert conn.execute("SELECT COUNT(*) AS c FROM trade_events").fetchone()["c"] == 0
