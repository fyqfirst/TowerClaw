"""P1/P2 feature tests: scan fields, correlation, signal lifecycle, LLM fallback,
analogs, maintenance, failure & concurrency."""
import concurrent.futures

from fastapi.testclient import TestClient

from futures_ai import audit as AUDIT
from futures_ai import common as U
from futures_ai import config as C
from futures_ai import daily_context as CTX
from futures_ai import daily_review as DR
from futures_ai import db as D
from futures_ai import ledger as LEDGER
from futures_ai import maintenance as MAINT
from futures_ai import market_data as MD
from futures_ai import risk as RISK
from futures_ai import scheduler as SCH
from futures_ai import signal_manager as SM
from futures_ai import trade_advisor as ADVISOR
from futures_ai.api import app

client = TestClient(app)


def _add_next_day_bars(env, date_str):
    with D.connect() as conn:
        rows = []
        for root in ("RB", "CU", "AL", "I", "M", "TA", "AU", "SA"):
            rows.append({
                "symbol": U.main_symbol(root), "period": "daily", "datetime": date_str,
                "open": 1000.0, "high": 1010.0, "low": 990.0, "close": 1005.0,
                "volume": 180000.0, "open_interest": 200000.0, "source": "test-fixture",
            })
        MD.upsert_bars(conn, rows)


def test_scan_fields_and_correlation(env):
    env.seed_bars("2026-12-25")
    env.seed_intel("2026-12-28T08:30:00+08:00")
    r = client.get("/api/scan")
    assert r.status_code == 200
    cands = r.json()["candidates"]
    assert cands
    for c in cands:
        assert "change_pct" in c and "volume" in c and "open_interest" in c
        assert c["volume"] is not None and c["open_interest"] is not None
    with D.connect() as conn:
        corr = RISK.sector_correlation(conn)
    assert len(corr["sectors"]) >= 3
    for i, row in enumerate(corr["matrix"]):
        assert row[i] == 1.0
    r = client.get("/api/risk")
    assert r.status_code == 200
    assert r.json()["sector_correlation"]["sectors"]


def test_signal_cancel_and_auto_expire(env):
    env.seed_bars("2026-12-25")
    env.seed_intel("2026-12-28T08:30:00+08:00")
    adv = ADVISOR.generate_trade_recommendations()
    recs = adv["recommendations"]
    target = next(r for r in recs if r["status"] == "ACTIVE")
    r = client.post("/api/signals/%s/cancel" % target["signal_id"])
    assert r.status_code == 200
    assert r.json()["signal"]["status"] == "CANCELLED"
    with D.connect() as conn:
        assert any(a["action"] == "cancel_signal" for a in AUDIT.list_audit(conn, limit=10))

    # next day -> remaining ACTIVE signals from previous trade_date are auto-expired
    _add_next_day_bars(env, "2026-12-28")
    env.set_now("2026-12-29T09:30:00+08:00")
    env.seed_intel("2026-12-28T15:30:00+08:00")
    adv2 = ADVISOR.generate_trade_recommendations()
    assert adv2["ready"] is True
    assert adv2["for_date"] == "2026-12-29"
    assert adv2["expired_previous_signals"] >= 1
    with D.connect() as conn:
        old = SM.list_signals(conn, trade_date="2026-12-28")
    assert any(s["status"] == "EXPIRED" for s in old)
    assert any(s["signal_id"] == target["signal_id"] and s["status"] == "CANCELLED" for s in old)


def test_review_llm_degraded_note(env):
    env.seed_bars("2026-12-25")
    env.seed_intel("2026-12-28T08:30:00+08:00")
    ADVISOR.generate_trade_recommendations()
    out = DR.run_daily_review(date="2026-12-28")
    assert out["ok"]
    md = (C.reviews_dir() / "2026" / "12" / "2026-12-28.md").read_text(encoding="utf-8")
    assert "AI 复盘解读" in md
    assert "确定性摘要" in md
    import json
    doc = json.loads((C.reviews_dir() / "2026" / "12" / "2026-12-28.json").read_text(encoding="utf-8"))
    assert doc["ai_narrative"] is None
    assert doc["llm_status"]["configured"] is False


def test_historical_analogs_in_context(env):
    env.seed_bars("2026-12-25")
    env.seed_intel("2026-12-28T08:30:00+08:00")
    ADVISOR.generate_trade_recommendations()
    ctx = CTX.build_next_day_context("2026-12-29", persist=True)
    analogs = ctx.get("historical_analogs") or {}
    assert analogs, "expected analog stats for previous signals"
    assert any(a.get("ok") for a in analogs.values())
    txt = CTX.context_summary_text(ctx)
    assert "历史相似行情" in txt


def test_backup_record_retention_and_info(env):
    env.seed_bars("2026-12-25")
    r1 = MAINT.backup_db(keep=2)
    assert r1["ok"] and r1["path"].endswith(".db")
    r2 = MAINT.backup_db(keep=2)
    r3 = MAINT.backup_db(keep=2)
    assert r2["ok"] and r3["ok"]
    backups = list(MAINT.backup_dir().glob("trading_*.db"))
    assert 1 <= len(backups) <= 2
    info = MAINT.db_info()
    assert info["tables"]["bars"] >= 1
    assert len(info["backups"]) <= 2


def test_market_fetch_failure_reported_no_mock(env, monkeypatch):
    def boom(_root, _meta, periods, _d, _m, _g):
        raise RuntimeError("network down")
    monkeypatch.setattr(MD, "_fetch_product", boom)
    s = MD.refresh_market(roots=["RB"], periods=("daily",), max_workers=1)
    assert s["ok"] is False
    assert s["symbols_failed"] == 1
    assert s["failed_roots"] == ["RB"]
    assert s["rows_written"] == 0
    with D.connect() as conn:
        assert conn.execute("SELECT COUNT(*) c FROM bars").fetchone()["c"] == 0


def test_concurrent_duplicate_manual_trade(env):
    parsed = {
        "ok": True, "action": "OPEN", "root": "RB", "symbol": "RB", "contract": None,
        "direction": "LONG", "lots": 2, "price": 3500.0, "stop_loss": None, "take_profit": None,
        "trade_time": "2026-12-28T10:00:00+08:00", "trade_date": "2026-12-28", "raw_text": "race",
    }

    def call(_):
        return LEDGER.record_manual_trade(parsed, client_msg_id="race-msg-1")

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        results = list(ex.map(call, [0, 1]))
    recorded = [r for r in results if r.get("recorded")]
    duplicates = [r for r in results if r.get("duplicate")]
    assert len(recorded) == 1
    assert len(duplicates) == 1
    ps = LEDGER.positions_summary()
    assert ps["count"] == 1 and ps["positions"][0]["lots"] == 2
    with D.connect() as conn:
        assert conn.execute("SELECT COUNT(*) c FROM trade_events").fetchone()["c"] == 1


def test_system_api_services_schedule_backup(env):
    env.seed_bars("2026-12-25")
    env.seed_intel("2026-12-28T08:30:00+08:00")
    r = client.get("/api/system")
    assert r.status_code == 200
    d = r.json()
    assert d["services"]["api"] == "running"
    assert len(d["services"]["services"]) >= 5
    assert len(d["schedule"]) == 3
    assert all(s["next_run"] for s in d["schedule"])
    assert d["health"]["config_check"]["products"] > 0
    r = client.post("/api/system/backup")
    assert r.status_code == 200
    assert r.json()["ok"] is True
    r = client.get("/api/system/maintenance")
    assert r.status_code == 200
    assert r.json()["exists"] is True
