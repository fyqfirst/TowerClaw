"""Command-line entry point for the AI trading company."""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List, Optional

from .agents import build_agents
from .commander import Commander
from .config import CONFIRMED_DECISIONS, DEFAULT_SYMBOLS, Settings, load_settings
from .db import Database
from .gateway import Gateway
from .models import APPROVAL_KIND_LABELS
from .scheduler import parse_times, run_forever
from .task_center import TaskCenter


def _wire(settings: Optional[Settings] = None):
    settings = settings or load_settings()
    db = Database(settings.db_path)
    tc = TaskCenter(db, default_task_cost=settings.task_max_cost_cny)
    gateway = Gateway(db, settings)
    agents = build_agents(tc, gateway)
    commander = Commander(tc, agents)
    return settings, db, tc, gateway, commander


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)


def cmd_decisions(args) -> int:
    print(_dump(CONFIRMED_DECISIONS))
    return 0


def cmd_init(args) -> int:
    settings, db, *_ = _wire()
    print("数据库已初始化: %s" % settings.db_path)
    db.close()
    return 0


def cmd_budget(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    status = gateway.budget_status()
    status["recent_calls"] = gateway.recent_calls(10)
    print(_dump(status))
    db.close()
    return 0


def cmd_tasks(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    tasks = tc.list_tasks(status=args.status, limit=args.limit)
    if not tasks:
        print("没有任务")
    for t in tasks:
        print("%s %-10s %-13s %-13s %-28s cost=%.4f" % (
            t.id, t.status, t.priority, t.assignee, t.title, t.cost_cny,
        ))
    db.close()
    return 0


def cmd_show(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    task = tc.get(args.task_id)
    if task is None:
        print("任务不存在: %s" % args.task_id, file=sys.stderr)
        db.close()
        return 1
    report = tc.report_for_task(task.id)
    print(_dump({
        "task": task.__dict__,
        "events": tc.events(task.id),
        "report": report,
    }))
    db.close()
    return 0


def cmd_cycle(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    result = commander.run_daily_cycle(symbols=symbols or DEFAULT_SYMBOLS, date=args.date)
    for line in commander.summary_lines(result):
        print(line)
    print("综合研判: %s" % commander.report_summary(result))
    budget = gateway.budget_status()
    print("预算: %s" % _dump(budget))
    db.close()
    return 0


def cmd_event(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    payload = {"title": args.title, "symbol": args.symbol, "kind": args.kind}
    result = commander.handle_event(args.kind, payload)
    outcome = result.get("outcome") or {}
    print("事件任务 %s -> %s" % (result["task_id"], outcome.get("status")))
    db.close()
    return 0


def cmd_approvals(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    approvals = tc.list_approvals(status=args.status)
    if not approvals:
        print("没有审批事项")
    for a in approvals:
        label = APPROVAL_KIND_LABELS.get(a.kind, a.kind)
        print("%s [%s] %-12s %-22s requested_by=%s payload=%s" % (
            a.id, a.status, a.kind, label, a.requested_by,
            json.dumps(a.payload, ensure_ascii=False),
        ))
    db.close()
    return 0


def cmd_resolve(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    try:
        approval = tc.resolve_approval(args.approval_id, approved=args.yes,
                                       actor="human", note=args.note or "")
    except Exception as exc:
        print("审批失败: %s" % exc, file=sys.stderr)
        db.close()
        return 1
    print("审批 %s 已处理: %s" % (approval.id, approval.status))
    db.close()
    return 0


def cmd_schedule(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    times = parse_times(args.times)
    db.close()

    def run_once() -> None:
        _, local_db, local_tc, local_gateway, local_commander = _wire(settings)
        result = local_commander.run_daily_cycle(symbols=symbols or DEFAULT_SYMBOLS)
        for line in local_commander.summary_lines(result):
            print(line, flush=True)
        print("综合研判: %s" % local_commander.report_summary(result), flush=True)
        local_db.close()

    print("定时研究已启动，运行时间: %s (Ctrl-C 退出)" % args.times, flush=True)
    try:
        run_forever(run_once, times)
    except KeyboardInterrupt:
        return 0
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ai-trade-company", description="AI 交易智能体公司调度工具")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("decisions", help="查看已确认的建设决策")
    p.set_defaults(func=cmd_decisions)

    p = sub.add_parser("init", help="初始化本地数据库")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("budget", help="查看模型预算与调用记录")
    p.set_defaults(func=cmd_budget)

    p = sub.add_parser("tasks", help="列出任务")
    p.add_argument("--status", default=None)
    p.add_argument("--limit", type=int, default=50)
    p.set_defaults(func=cmd_tasks)

    p = sub.add_parser("show", help="查看任务详情与报告")
    p.add_argument("task_id")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("cycle", help="运行一次每日研究闭环")
    p.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    p.add_argument("--date", default=None)
    p.set_defaults(func=cmd_cycle)

    p = sub.add_parser("event", help="触发一次事件驱动研究")
    p.add_argument("--kind", default="event")
    p.add_argument("--title", required=True)
    p.add_argument("--symbol", default=None)
    p.set_defaults(func=cmd_event)

    p = sub.add_parser("approvals", help="列出审批事项")
    p.add_argument("--status", default=None)
    p.set_defaults(func=cmd_approvals)

    p = sub.add_parser("resolve", help="人工处理审批事项")
    p.add_argument("approval_id")
    p.add_argument("--yes", action="store_true", help="批准")
    p.add_argument("--no", dest="yes", action="store_false", help="拒绝")
    p.add_argument("--note", default="")
    p.set_defaults(func=cmd_resolve, yes=False)

    p = sub.add_parser("schedule", help="按时间表持续运行每日研究")
    p.add_argument("--times", default="08:30,20:30")
    p.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    p.set_defaults(func=cmd_schedule)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
