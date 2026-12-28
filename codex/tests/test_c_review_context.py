"""Scenario C: auto daily review, file layout, next-day context, restart recovery."""
import json

from futures_ai import common as U
from futures_ai import config as C
from futures_ai import daily_context as CTX
from futures_ai import daily_review as DR
from futures_ai import db as D
from futures_ai import hermes_gateway as HG
from futures_ai import market_data as MD
from futures_ai import scheduler as SCH
from futures_ai import trade_advisor as ADVISOR


def _seed_next_day_bars(adv):
    rows = []
    for r in adv["recommendations"]:
        root = r["root"]
        sym = U.main_symbol(root)
        entry = r["entry"] or r["price"] or 0.0
        if r["verdict"] == "APPROVED" and r["direction"] == "LONG":
            low = entry - 0.001
            high = (r["target"] or entry) + 1.0
            close = r["target"] or entry
        elif r["verdict"] == "APPROVED" and r["direction"] == "SHORT":
            high = entry + 0.001
            low = (r["target"] or entry) - 1.0
            close = r["target"] or entry
        else:
            low, high, close = entry * 0.999, entry * 1.001, entry
        rows.append({
            "symbol": sym, "period": "daily", "datetime": "2026-12-28",
            "open": entry, "high": high, "low": low, "close": close,
            "volume": 180000.0, "open_interest": 200000.0, "source": "test-fixture",
        })
    with D.connect() as conn:
        MD.upsert_bars(conn, rows)


def _setup_day(env):
    env.set_now("2026-12-28T09:30:00+08:00")
    env.seed_bars("2026-12-25")
    env.seed_intel("2026-12-28T08:30:00+08:00")
    adv = ADVISOR.generate_trade_recommendations()
    assert adv["ready"] and adv["recommendations"]
    _seed_next_day_bars(adv)
    env.set_now("2026-12-28T10:30:00+08:00")
    msgs = [
        "我在 3500 价格开了 2 手 RB 多单，帮我记账。",
        "我刚才又加仓了1手，价格3520",
        "2手里面平掉1手，价格3550",
        "我的 RB 多单止损已经调整到 3480",
        "我在 70000 价格开了 1 手 CU 多单，帮我记账。",
        "把 CU 的多单全部平掉，价格71000",
    ]
    for m in msgs:
        res = HG.handle_message("s-day", m)
        assert res["data"]["result"]["ok"], (m, res["data"]["result"])
    return adv


def test_c01_c02_c03_review_files_and_consistency(env):
    _setup_day(env)
    out = DR.run_daily_review(date="2026-12-28")
    assert out["ok"] is True
    # C02: files at data/reviews/YYYY/MM/YYYY-MM-DD.{md,json}
    md_path = C.reviews_dir() / "2026" / "12" / "2026-12-28.md"
    json_path = C.reviews_dir() / "2026" / "12" / "2026-12-28.json"
    assert md_path.exists() and json_path.exists()
    assert str(md_path) in out["md_path"]
    doc = json.loads(json_path.read_text(encoding="utf-8"))
    md = md_path.read_text(encoding="utf-8")
    for section in ("市场总结", "机会总结", "信号表现", "成交情况", "盈亏分析", "策略表现", "风险分析", "错误分析", "改进建议"):
        assert section in md

    # C03: manual accounting matches ledger records exactly
    with D.connect() as conn:
        events = [dict(r) for r in conn.execute(
            "SELECT * FROM trade_events WHERE trade_date='2026-12-28' AND book='manual' ORDER BY id"
        ).fetchall()]
    closes = [e for e in events if e["event_type"] == "CLOSE"]
    expected_gross = round(sum(float(e["realized_pnl"] or 0.0) for e in closes), 2)
    expected_fees = round(sum(float(e["fee"] or 0.0) for e in events), 2)
    man = doc["manual_trading"]
    assert man["realized_pnl_gross"] == expected_gross
    assert man["fees"] == expected_fees
    assert man["realized_pnl_net"] == round(expected_gross - expected_fees, 2)
    # open manual positions: only RB (2 lots), no AL/un-traded symbols counted
    open_roots = {p["root"] for p in man["open_positions"]}
    assert open_roots == {"RB"}
    assert man["open_positions"][0]["lots"] == 2
    traded_roots = {e["root"] for e in events}
    assert traded_roots == {"RB", "CU"}
    # paper simulation separated from manual book
    assert doc["signal_performance"]["total_pnl"] > 0
    assert doc["account"]["books"]["manual"]["realized_pnl_net"] >= 0
    assert doc["account"]["books"]["paper"]["realized_pnl_net"] == doc["signal_performance"]["total_pnl"]
    # persisted review row
    reviews = DR.list_reviews()
    assert any(r["trade_date"] == "2026-12-28" for r in reviews)


def test_c04_next_day_reads_previous_review_and_positions(env):
    _setup_day(env)
    DR.run_daily_review(date="2026-12-28")
    env.set_now("2026-12-29T09:30:00+08:00")
    env.seed_intel("2026-12-28T15:30:00+08:00")
    res = HG.handle_message("s-next", "今天行情怎么样？给我下单建议。")
    adv = res["data"]
    assert adv["ready"] is True
    assert adv["for_date"] == "2026-12-29"
    ctx = adv["context"]
    assert ctx is not None
    assert ctx["previous_review_date"] == "2026-12-28"
    assert ctx["current_positions"]["count"] == 1
    assert ctx["current_positions"]["positions"][0]["root"] == "RB"
    assert "昨日复盘与次日上下文" in res["reply"]
    assert "2026-12-28" in res["reply"]
    # context file persisted
    ctx_file = C.context_dir() / "2026-12-29.json"
    assert ctx_file.exists()


def test_c05_restart_and_idempotent_recovery(env):
    _setup_day(env)
    # capture state
    with D.connect() as conn:
        pos_before = conn.execute("SELECT COUNT(*) AS c, COALESCE(SUM(lots),0) AS l FROM positions WHERE status='OPEN'").fetchone()
    # postclose job twice -> idempotent
    job1 = SCH.run_job("postclose", date="2026-12-28")
    assert job1["ok"] is True
    with D.connect() as conn:
        paper_n1 = conn.execute("SELECT COUNT(*) AS c FROM equity_events WHERE book='paper' AND date='2026-12-28'").fetchone()["c"]
        trade_n1 = conn.execute("SELECT COUNT(*) AS c FROM trade_events").fetchone()["c"]
    job2 = SCH.run_job("postclose", date="2026-12-28")
    assert job2["ok"] is True
    with D.connect() as conn:
        paper_n2 = conn.execute("SELECT COUNT(*) AS c FROM equity_events WHERE book='paper' AND date='2026-12-28'").fetchone()["c"]
        trade_n2 = conn.execute("SELECT COUNT(*) AS c FROM trade_events").fetchone()["c"]
        reviews_n = conn.execute("SELECT COUNT(*) AS c FROM reviews WHERE trade_date='2026-12-28'").fetchone()["c"]
    assert paper_n1 == paper_n2
    assert trade_n1 == trade_n2
    assert reviews_n == 1

    # simulated crash: interrupted job left running -> recovered after restart
    with D.connect() as conn:
        cur = conn.execute(
            "INSERT INTO jobs (job_id, run_key, started_at, ok) VALUES ('postclose','postclose:2026-12-28:interrupted','2026-12-28T00:00:00+08:00', NULL)"
        )
        interrupted_id = cur.lastrowid
    env.set_now("2026-12-29T09:30:00+08:00")
    recovered = SCH.recover_interrupted_jobs(older_than_minutes=30)
    assert recovered >= 1
    with D.connect() as conn:
        row = dict(conn.execute("SELECT * FROM jobs WHERE id = ?", (interrupted_id,)).fetchone())
        assert row["finished_at"] is not None
        assert row["ok"] == 0
        assert "interrupted" in (row["error"] or "")
        # persisted state visible from brand new connection
        pos_after = conn.execute("SELECT COUNT(*) AS c, COALESCE(SUM(lots),0) AS l FROM positions WHERE status='OPEN'").fetchone()
        assert pos_after["c"] == pos_before["c"]
        assert pos_after["l"] == pos_before["l"]
    # rerun succeeds after recovery
    job3 = SCH.run_job("postclose", date="2026-12-28")
    assert job3["ok"] is True


def test_c05_repeat_manual_message_after_restart(env):
    _setup_day(env)
    text = "我在 70000 价格开了 1 手 CU 多单，帮我记账。"
    # repeat same message in a brand new session -> must be detected as duplicate
    r = HG.handle_message("new-session", text)
    assert r["data"]["result"]["duplicate"] is True
    with D.connect() as conn:
        events = [dict(x) for x in conn.execute(
            "SELECT * FROM trade_events WHERE root='CU' AND event_type='OPEN'"
        ).fetchall()]
        assert len(events) == 1
