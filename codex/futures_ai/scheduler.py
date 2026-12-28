"""Automated job scheduler. Deterministic job chains, persisted run log, crash recovery.

Usage:
    python -m futures_ai.scheduler run premarket|postclose|night
    python -m futures_ai.scheduler status
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import timedelta
from typing import Any, Callable, Dict, List, Optional

from . import common as U
from . import config as C
from . import daily_context as CTX
from . import daily_review as DR
from . import db as D
from . import market_data as MD
from . import intel as INTEL
from . import maintenance as MAINT
from . import screener as SCREEN
from . import trade_advisor as ADVISOR


def _step_intel(ctx: Dict[str, Any]) -> Dict[str, Any]:
    return INTEL.refresh_intel(news_limit=20, events_limit=15, db_path=ctx.get("db_path"))


def _step_market(ctx: Dict[str, Any]) -> Dict[str, Any]:
    return MD.refresh_market(periods=("daily", "60m", "15m"), daily_limit=160, minute_limit=120,
                             get_main=True, db_path=ctx.get("db_path"))


def _step_screen(ctx: Dict[str, Any]) -> Dict[str, Any]:
    with D.connect(ctx.get("db_path")) as conn:
        return SCREEN.screen_universe(conn, db_path=ctx.get("db_path"))


def _step_review(ctx: Dict[str, Any]) -> Dict[str, Any]:
    return DR.run_daily_review(date=ctx.get("date"), db_path=ctx.get("db_path"))


def _step_context(ctx: Dict[str, Any]) -> Dict[str, Any]:
    review_date = ctx.get("review_date") or ctx.get("date") or C.today_str()
    ctx_date = U.next_trading_day(review_date)
    return CTX.build_next_day_context(for_date=ctx_date, db_path=ctx.get("db_path"), persist=True)


def _step_backup(ctx: Dict[str, Any]) -> Dict[str, Any]:
    return MAINT.backup_db(ctx.get("db_path"))


JOBS: Dict[str, List[tuple]] = {
    "premarket": [("fetch_intel", _step_intel), ("fetch_market", _step_market), ("screen_universe", _step_screen)],
    "postclose": [("daily_review", _step_review), ("build_next_day_context", _step_context), ("backup_db", _step_backup)],
    "night": [("fetch_intel", _step_intel), ("fetch_market", _step_market), ("screen_universe", _step_screen)],
}

SCHEDULES: Dict[str, Dict[str, Any]] = {
    "premarket": {"label": "盘前准备", "time": "08:30", "hour": 8, "minute": 30,
                  "steps": ["fetch_intel", "fetch_market", "screen_universe"]},
    "postclose": {"label": "收盘复盘", "time": "15:15", "hour": 15, "minute": 15,
                  "steps": ["daily_review", "build_next_day_context", "backup_db"]},
    "night": {"label": "夜盘前", "time": "20:30", "hour": 20, "minute": 30,
              "steps": ["fetch_intel", "fetch_market", "screen_universe"]},
}


def next_run(job_id: str, now: Optional[Any] = None) -> Optional[str]:
    meta = SCHEDULES.get(job_id)
    if not meta:
        return None
    now = now or C.now()
    cand = now.replace(hour=int(meta["hour"]), minute=int(meta["minute"]), second=0, microsecond=0)
    if cand <= now:
        cand = cand + timedelta(days=1)
    while cand.weekday() >= 5:
        cand = cand + timedelta(days=1)
    return cand.strftime("%Y-%m-%dT%H:%M:%S+08:00")


def schedule_overview(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    last_jobs = job_status(db_path, limit=60)
    out = []
    for jid, meta in SCHEDULES.items():
        last = next((j for j in last_jobs if j["job_id"] == jid and j.get("finished_at")), None)
        out.append({
            "job_id": jid, "label": meta["label"], "time": meta["time"], "steps": meta["steps"],
            "next_run": next_run(jid),
            "last_run": None if not last else {
                "run_key": last.get("run_key"), "started_at": last.get("started_at"),
                "finished_at": last.get("finished_at"), "ok": last.get("ok"), "error": last.get("error"),
            },
        })
    return out

RUN_KEY_TEMPLATE = "{job_id}:{date}"


def recover_interrupted_jobs(db_path: Optional[str] = None, older_than_minutes: int = 30) -> int:
    cutoff = (C.now() - timedelta(minutes=older_than_minutes)).strftime("%Y-%m-%dT%H:%M:%S+08:00")
    with D.connect(db_path) as conn:
        cur = conn.execute(
            "UPDATE jobs SET finished_at=?, ok=0, error=COALESCE(error, 'interrupted/recovered after restart') "
            "WHERE finished_at IS NULL AND started_at < ?",
            (C.now_iso(), cutoff),
        )
        return cur.rowcount


def run_job(job_id: str, date: Optional[str] = None, db_path: Optional[str] = None, steps: Optional[List[tuple]] = None) -> Dict[str, Any]:
    if job_id not in JOBS and steps is None:
        raise ValueError("unknown job: %s" % job_id)
    steps = steps or JOBS[job_id]
    C.ensure_dirs()
    started = C.now_iso()
    t0 = time.time()
    job_date = date or C.today_str()
    run_key = RUN_KEY_TEMPLATE.format(job_id=job_id, date=job_date)
    with D.connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO jobs (job_id, run_key, started_at, ok) VALUES (?, ?, ?, NULL)",
            (job_id, run_key, started),
        )
        job_row_id = cur.lastrowid

    ctx: Dict[str, Any] = {"db_path": db_path, "date": date}
    step_results: List[Dict[str, Any]] = []
    overall_ok = True
    errors: List[str] = []
    for name, fn in steps:
        st0 = time.time()
        try:
            res = fn(ctx)
            ok = bool(res.get("ok", True))
            if name == "daily_review":
                ctx["review_date"] = res.get("date")
            step_results.append({"step": name, "ok": ok, "elapsed_sec": round(time.time() - st0, 2), "summary": _summary(name, res)})
            if not ok:
                overall_ok = False
        except Exception as e:  # noqa: BLE001
            overall_ok = False
            errors.append("%s: %s: %s" % (name, type(e).__name__, e))
            step_results.append({"step": name, "ok": False, "elapsed_sec": round(time.time() - st0, 2), "error": str(e)})

    finished = C.now_iso()
    out = {
        "ok": overall_ok, "script": "scheduler.run_job", "job_id": job_id, "date": date,
        "run_key": run_key, "started_at": started, "finished_at": finished,
        "elapsed_sec": round(time.time() - t0, 2), "steps": step_results, "errors": errors,
    }
    with D.connect(db_path) as conn:
        conn.execute(
            "UPDATE jobs SET finished_at=?, ok=?, summary_json=?, error=? WHERE id=?",
            (finished, 1 if overall_ok else 0, json.dumps(U.to_jsonable(out), ensure_ascii=False), "; ".join(errors) or None, job_row_id),
        )
    return out


def _summary(name: str, res: Dict[str, Any]) -> Dict[str, Any]:
    keys = ("ok", "date", "md_path", "json_path", "symbols_ok", "symbols_failed", "latest_daily_date",
            "candidates", "summary", "for_date", "previous_review_date", "unfinished_plans")
    out = {k: res.get(k) for k in keys if k in res}
    if name == "screen_universe":
        out["candidates"] = len(res.get("candidates") or [])
    if name == "daily_review":
        out["signal_performance"] = res.get("signal_performance")
        out["manual_trading"] = res.get("manual_trading")
    if name == "build_next_day_context":
        out["unfinished_plans"] = len(res.get("unfinished_plans") or [])
    return out


def job_status(db_path: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
    with D.connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["summary"] = json.loads(d.get("summary_json") or "{}")
            except Exception:
                d["summary"] = {}
            out.append(d)
        return out


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="TowerClaw V2.0 scheduler")
    sub = parser.add_subparsers(dest="command", required=True)
    p_run = sub.add_parser("run")
    p_run.add_argument("job", choices=sorted(JOBS.keys()))
    p_run.add_argument("--date", default="")
    p_st = sub.add_parser("status")
    p_rec = sub.add_parser("recover")
    args = parser.parse_args(argv)
    if args.command == "run":
        res = run_job(args.job, date=args.date or None)
        print(json.dumps(U.to_jsonable(res), ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1
    if args.command == "status":
        print(json.dumps(U.to_jsonable(job_status()), ensure_ascii=False, indent=2))
        return 0
    if args.command == "recover":
        n = recover_interrupted_jobs()
        print(json.dumps({"ok": True, "recovered": n}, ensure_ascii=False))
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
