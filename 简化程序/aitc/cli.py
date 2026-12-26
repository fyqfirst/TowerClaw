"""Command line interface for AITC."""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict

from .audit import verify_audit_chain
from .budget import budget_status
from .config import load_runtime, model_mode
from .db import connect_initialized
from .market.scanner import scan_market, save_regime_and_opportunities
from .marketdata import ensure_bars, generate_bars, seed_reference, sync_bars
from .paper.broker import compute_account_state, ensure_account, reconcile
from .pipeline.orchestrator import run_daily_cycle
from .review.service import generate_review
from .safety import safety_check
from .scheduler.worker import enqueue_job, recover_stale, work_once
from .strategy.validation import ensure_versions, run_comparison
from .util import today_str


def _print(obj: Any) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def cmd_init(args: argparse.Namespace) -> None:
    conn = connect_initialized()
    seed_reference(conn)
    ensure_account(conn)
    ensure_versions(conn)
    _print({"initialized": True, "mode": model_mode(load_runtime())})
    conn.close()


def cmd_seed(args: argparse.Namespace) -> None:
    conn = connect_initialized()
    seed_reference(conn)
    n = generate_bars(conn, args.date)
    ensure_account(conn)
    _print({"date": args.date, "bars_inserted": n})
    conn.close()


def cmd_sync(args: argparse.Namespace) -> None:
    conn = connect_initialized()
    ids = [args.instrument] if args.instrument else None
    res = sync_bars(conn, args.date, provider=args.provider, instrument_ids=ids)
    _print(res)
    conn.close()


def cmd_scan(args: argparse.Namespace) -> None:
    conn = connect_initialized()
    seed_reference(conn)
    ensure_bars(conn, args.date)
    scan = scan_market(conn)
    cands = save_regime_and_opportunities(conn, scan, args.date)
    _print({"scan": [{k: s[k] for k in ("instrument_id", "name", "contract_id", "regime", "bias", "score", "close", "atr_pct")} for s in scan],
            "candidates": [c["instrument_id"] for c in cands]})
    conn.close()


def cmd_validate(args: argparse.Namespace) -> None:
    conn = connect_initialized()
    seed_reference(conn)
    ensure_bars(conn, args.date)
    ensure_versions(conn)
    res = run_comparison(conn, args.instrument, store=True)
    _print({"instrument": res["instrument"], "comparison": {
        k: {"full_return": v["full"]["total_return"], "oos_return": v["out_of_sample"]["total_return"],
            "max_drawdown": v["full"]["max_drawdown"], "trades": v["full"]["trades"]}
        for k, v in res["comparison"].items()
    }, "sensitivity_points": len(res["param_sensitivity"])})
    conn.close()


def cmd_cycle(args: argparse.Namespace) -> None:
    conn = connect_initialized()
    res = run_daily_cycle(conn, args.date, mode=args.mode)
    _print(res)
    conn.close()


def cmd_review(args: argparse.Namespace) -> None:
    conn = connect_initialized()
    res = generate_review(conn, args.kind, args.date, mode=args.mode)
    _print({"kind": res["kind"], "end_date": res["end_date"], "evaluated": res["evaluated"],
            "report": res["path"], "summary": res["report"].get("summary")})
    conn.close()


def cmd_status(args: argparse.Namespace) -> None:
    conn = connect_initialized()
    runtime = load_runtime()
    _print({
        "mode": model_mode(runtime),
        "account": compute_account_state(conn),
        "budget": budget_status(conn, runtime),
        "predictions": conn.execute("SELECT COUNT(*) AS n FROM predictions").fetchone()["n"],
        "orders": conn.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"],
        "audit_chain_ok": verify_audit_chain(conn),
        "reconcile": reconcile(conn),
    })
    conn.close()


def cmd_safety(args: argparse.Namespace) -> None:
    conn = connect_initialized()
    _print(safety_check(conn))
    conn.close()


def cmd_serve(args: argparse.Namespace) -> None:
    import uvicorn
    uvicorn.run("aitc.api.app:app", host=args.host, port=args.port, log_level="info")


def cmd_enqueue(args: argparse.Namespace) -> None:
    conn = connect_initialized()
    payload = {"date": args.date} if args.date else {}
    if args.kind == "review":
        payload["kind"] = "weekly"
    tid = enqueue_job(conn, args.kind, payload)
    _print({"task_id": tid, "kind": args.kind})
    conn.close()


def cmd_work(args: argparse.Namespace) -> None:
    conn = connect_initialized()
    recovered = recover_stale(conn)
    results = []
    if args.once:
        r = work_once(conn, mode=args.mode)
        if r:
            results.append(r)
    else:
        while True:
            r = work_once(conn, mode=args.mode)
            if not r:
                break
            results.append(r)
    _print({"recovered": recovered, "processed": len(results), "results": results})
    conn.close()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="aitc", description="AITC V3.2 — AI 期货研究与模拟交易组织")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("init", help="初始化数据库与基础数据"); sp.set_defaults(func=cmd_init)

    sp = sub.add_parser("seed", help="生成离线行情数据")
    sp.add_argument("--date", default=today_str()); sp.set_defaults(func=cmd_seed)

    sp = sub.add_parser("sync", help="拉取真实行情（免费源，默认新浪期货日线）")
    sp.add_argument("--date", default=today_str())
    sp.add_argument("--provider", default=None)
    sp.add_argument("--instrument", default=None)
    sp.set_defaults(func=cmd_sync)

    sp = sub.add_parser("scan", help="全品种扫描")
    sp.add_argument("--date", default=today_str()); sp.set_defaults(func=cmd_scan)

    sp = sub.add_parser("validate", help="4 组策略对照验证")
    sp.add_argument("--instrument", default="CU"); sp.add_argument("--date", default=today_str())
    sp.set_defaults(func=cmd_validate)

    sp = sub.add_parser("cycle", help="运行每日研究→决策→模拟交易流程")
    sp.add_argument("--date", default=today_str())
    sp.add_argument("--mode", choices=["stub", "live"], default=None)
    sp.set_defaults(func=cmd_cycle)

    sp = sub.add_parser("review", help="生成复盘报告并评价预测账本")
    sp.add_argument("--kind", choices=["daily", "weekly", "monthly"], default="weekly")
    sp.add_argument("--date", default=today_str())
    sp.add_argument("--mode", choices=["stub", "live"], default=None)
    sp.set_defaults(func=cmd_review)

    sp = sub.add_parser("status", help="查看账户/预算/审计/对账状态"); sp.set_defaults(func=cmd_status)

    sp = sub.add_parser("safety", help="安全隔离自检（仅模拟交易）")
    sp.set_defaults(func=cmd_safety)

    sp = sub.add_parser("serve", help="启动 Web 管理台与 API")
    sp.add_argument("--host", default="127.0.0.1"); sp.add_argument("--port", type=int, default=8000)
    sp.set_defaults(func=cmd_serve)

    sp = sub.add_parser("enqueue", help="任务入队（cycle/review）")
    sp.add_argument("--kind", choices=["cycle", "review"], default="cycle")
    sp.add_argument("--date", default=None)
    sp.set_defaults(func=cmd_enqueue)

    sp = sub.add_parser("work", help="执行队列任务")
    sp.add_argument("--once", action="store_true")
    sp.add_argument("--mode", choices=["stub", "live"], default=None)
    sp.set_defaults(func=cmd_work)
    return p


def main(argv: Any = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
