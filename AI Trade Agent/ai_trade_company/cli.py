"""Command-line entry point for the AI trading company."""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List, Optional

from .agents import build_agents
from .backtest.service import BacktestService
from .commander import Commander
from .config import CONFIRMED_DECISIONS, DEFAULT_SYMBOLS, Settings, load_settings
from .db import Database
from .gateway import Gateway
from .intel.pipeline import IntelPipeline
from .intel.report import SEVERITY_LABELS
from .intel.sources import SinaIntelSource
from .intel.store import IntelStore
from .models import APPROVAL_KIND_LABELS
from .ops.metrics import PerformanceService
from .ops.reports import ReportService, week_key
from .ops.runtime import AutonomousRuntime
from .ops.versions import VersionRegistry
from .paper.broker import PaperBroker
from .paper.risk_engine import RiskLimits
from .review.service import ReviewService
from .scheduler import parse_times, run_forever
from .task_center import TaskCenter


def _parse_csv(value: Optional[str]) -> Optional[List[str]]:
    if not value:
        return None
    items = [part.strip().upper() for part in value.split(",") if part.strip()]
    return items or None


def _print_intel_summary(snapshot) -> None:
    print(
        "情报采集: 行情 %d 条 | 异常 %d 条 | 资讯 %d 条(新增 %d) | 质量问题 %d 项"
        % (
            len(snapshot.quotes), len(snapshot.anomalies), len(snapshot.news),
            snapshot.news_new_count, len(snapshot.quality_issues),
        )
    )
    for anomaly in snapshot.anomalies[:15]:
        print("  [%s] %s" % (SEVERITY_LABELS.get(anomaly.severity, anomaly.severity),
                             anomaly.summary))
    if snapshot.report_path:
        print("情报报告: %s" % snapshot.report_path)


def _build_paper(db: Database, settings: Settings) -> PaperBroker:
    limits = RiskLimits.from_settings(settings)
    return PaperBroker(
        db, limits, initial_capital=settings.paper_initial_capital
    )


def _wire(settings: Optional[Settings] = None):
    settings = settings or load_settings()
    db = Database(settings.db_path)
    tc = TaskCenter(db, default_task_cost=settings.task_max_cost_cny)
    gateway = Gateway(db, settings)
    agents = build_agents(tc, gateway)
    paper = _build_paper(db, settings)
    commander = Commander(tc, agents, paper=paper)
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
    cycle_symbols = symbols or list(DEFAULT_SYMBOLS)
    snapshot = None
    if args.intel:
        pipeline = IntelPipeline(db, settings)
        snapshot = pipeline.run(symbols=cycle_symbols, history=True, news_limit=50)
        _print_intel_summary(snapshot)
    result = commander.run_daily_cycle(
        symbols=cycle_symbols, date=args.date, intel_snapshot=snapshot
    )
    for line in commander.summary_lines(result):
        print(line)
    cross_validation = result.get("cross_validation") or []
    if cross_validation:
        conflicts = [
            (item["symbol"], conflict["type"])
            for item in cross_validation
            for conflict in item.get("conflicts", [])
        ]
        statuses = ", ".join(
            "%s=%s" % (item["symbol"], item.get("status")) for item in cross_validation
        )
        print("交叉验证: %s（冲突 %d 项）" % (statuses, len(conflicts)))
        for symbol, conflict_type in conflicts[:10]:
            print("  冲突 %s: %s" % (symbol, conflict_type))
    paper_trading = result.get("paper_trading")
    if paper_trading:
        for decision in paper_trading.get("decisions", []):
            detail = decision.get("reason") or "%s %s 手" % (
                decision.get("action"), decision.get("lots", 0)
            )
            print("模拟交易 %s: %s (%s)" % (
                decision.get("symbol"), decision.get("status"), detail,
            ))
        for exit_item in paper_trading.get("exits", []):
            print("模拟平仓 %s: %s @ %.2f 盈亏 %.2f" % (
                exit_item["symbol"], exit_item["reason"],
                exit_item["exit_price"], exit_item["pnl"],
            ))
        account = paper_trading.get("account") or {}
        print("模拟账户: 权益 %.2f | 已实现 %.2f | 未实现 %.2f | 保证金占用 %.2f" % (
            account.get("equity", 0.0), account.get("realized_pnl", 0.0),
            account.get("unrealized_pnl", 0.0), account.get("margin_used", 0.0),
        ))
    review_stage = result.get("review") or {}
    if review_stage:
        print("复盘: 新增预测 %d 条 | 到期评估 %d 条 | 复盘任务 %s | 知识库 +%d" % (
            review_stage.get("predictions_recorded", 0),
            len(review_stage.get("evaluations", [])),
            review_stage.get("review_task_id") or "-",
            len(review_stage.get("knowledge_ids", [])),
        ))
    print("综合研判: %s" % commander.report_summary(result))
    budget = gateway.budget_status()
    print("预算: %s" % _dump(budget))
    db.close()
    return 0


def cmd_intel(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    pipeline = IntelPipeline(db, settings)
    snapshot = pipeline.run(
        symbols=_parse_csv(args.symbols),
        intl_symbols=_parse_csv(args.intl),
        history=not args.no_history,
        news_limit=args.news_limit,
    )
    _print_intel_summary(snapshot)
    for source in snapshot.source_status:
        if source.get("ok"):
            print("数据源 %s: 正常 (%s)" % (source.get("source"), source.get("count", 0)))
        else:
            reason = source.get("error") or ("%s 个品种失败" % source.get("failed", 0))
            print("数据源 %s: 失败 (%s)" % (source.get("source"), reason))
    db.close()
    return 0


def cmd_paper(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    paper = commander.paper
    summary = paper.account_snapshot()
    summary["positions"] = paper.open_positions()
    summary["recent_trades"] = paper.trades(limit=args.limit)
    summary["recent_decisions"] = paper.decisions(limit=args.limit)
    print(_dump(summary))
    db.close()
    return 0


def cmd_paper_close(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    try:
        result = commander.paper.close_position(
            args.position_id, args.price, reason=args.reason
        )
    except Exception as exc:
        print("平仓失败: %s" % exc, file=sys.stderr)
        db.close()
        return 1
    print(_dump({
        "position_id": args.position_id,
        "exit_price": result["trade"]["price"],
        "pnl": round(result["pnl"], 4),
        "reason": args.reason,
    }))
    db.close()
    return 0


def cmd_backtest(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    store = IntelStore(db)
    service = BacktestService(db, clock=tc.clock)
    params = json.loads(args.params) if args.params else None
    if args.fetch:
        row = db.query_one(
            "SELECT COUNT(*) AS n FROM daily_bars WHERE market = 'domestic' AND symbol = ?",
            (args.symbol,),
        )
        if not row or row["n"] < 60:
            try:
                bars = SinaIntelSource().fetch_daily("domestic", args.symbol, limit=300)
                if bars:
                    store.upsert_bars(bars)
                    print("已获取 %s 日线 %d 条" % (args.symbol, len(bars)))
            except Exception as exc:
                print("获取日线失败: %s" % exc, file=sys.stderr)
    costs = {
        "fee_rate": settings.paper_fee_rate,
        "slippage_rate": settings.paper_slippage_rate,
    }
    try:
        record = service.run_backtest(
            symbol=args.symbol, strategy_id=args.strategy, params=params,
            oos_ratio=args.oos_ratio, costs=costs,
        )
    except Exception as exc:
        print("回测失败: %s" % exc, file=sys.stderr)
        db.close()
        return 1
    print(_dump({
        "run_id": record["run_id"],
        "strategy": "%s v%s" % (record["strategy_name"], record["version"]),
        "strategy_id": record["strategy_id"],
        "symbol": record["symbol"],
        "bars_count": record["bars_count"],
        "data": "%s ~ %s" % (record["data_start"], record["data_end"]),
        "is_metrics": record["is_metrics"],
        "oos_metrics": record["oos_metrics"],
        "sensitivity": record["sensitivity"],
        "regime": record["regime"],
        "flags": record["flags"],
        "checksum": record["checksum"],
        "result_hash": record["result_hash"],
    }))
    print("可复现校验: %s" % ("通过" if service.rerun_matches(record["run_id"]) else "失败"))
    if args.ai:
        task = tc.create_task(
            assignee="backtester",
            kind="backtest",
            title="回测解读: %s %s" % (record["symbol"], record["run_id"]),
            sender="human",
            input={"run": record},
        )
        commander._run_to_completion(task.id)
        task = tc.require(task.id)
        report = tc.report_for_task(task.id) or {}
        data = (report.get("payload") or {}).get("data") or {}
        print("AI 回测解读(%s): %s" % (task.status, data.get("summary")))
    db.close()
    return 0


def cmd_strategies(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    service = BacktestService(db, clock=tc.clock)
    strategies = service.list_strategies()
    payload = []
    for strategy in strategies:
        payload.append({
            "strategy": strategy,
            "versions": service.list_versions(strategy["id"]),
            "recent_runs": [
                {
                    "run_id": run["run_id"], "symbol": run["symbol"],
                    "version": run["version"], "trades": run["metrics"]["trades"],
                    "net_pnl": run["metrics"]["total_net_pnl"],
                    "oos_net_pnl": (run["oos_metrics"] or {}).get("total_net_pnl"),
                    "flags": run["flags"], "result_hash": run["result_hash"],
                }
                for run in service.list_runs(strategy["id"], limit=5)
            ],
        })
    print(_dump(payload))
    db.close()
    return 0


def cmd_predictions(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    review = ReviewService(db, clock=tc.clock)
    print(_dump(review.list_predictions(limit=args.limit)))
    db.close()
    return 0


def cmd_knowledge(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    review = ReviewService(db, clock=tc.clock)
    print(_dump(review.list_knowledge(limit=args.limit, kind=args.kind)))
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
    settings = load_settings()
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    times = parse_times(args.times)

    def run_once() -> None:
        db = Database(settings.db_path)
        runtime = AutonomousRuntime(db, settings)
        result = runtime.run_once(
            symbols=symbols or None,
            intel=not args.no_intel,
            events=not args.no_events,
            generate_reports=True,
        )
        for line in runtime.commander.summary_lines(result["cycle"]):
            print(line, flush=True)
        for event in result.get("events", []):
            print("事件研究 %s: %s (task %s)" % (
                "已去重" if event["deduplicated"] else "新增",
                event["title"], event["task_id"],
            ), flush=True)
        print("综合研判: %s" % runtime.commander.report_summary(result["cycle"]), flush=True)
        if result.get("report_path"):
            print("每日经营报告: %s" % result["report_path"], flush=True)
        if result.get("weekly_report"):
            print("每周经营报告: %s" % result["weekly_report"], flush=True)
        if result.get("monthly_report"):
            print("月度经营报告: %s" % result["monthly_report"], flush=True)
        db.close()

    if args.once:
        run_once()
        return 0
    print("自治运行已启动，运行时间: %s (Ctrl-C 退出)" % args.times, flush=True)
    try:
        run_forever(run_once, times)
    except KeyboardInterrupt:
        return 0
    return 0


def cmd_performance(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    service = PerformanceService(db)
    print(_dump(service.overall(args.since, args.until)))
    db.close()
    return 0


def cmd_versions(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    registry = VersionRegistry(db, clock=tc.clock)
    if args.list_only:
        print(_dump(registry.list(limit=args.limit)))
    else:
        current = registry.record(settings)
        print(_dump({"current": current, "snapshots": registry.list(limit=args.limit)}))
    db.close()
    return 0


def cmd_report(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    service = ReportService(db, settings, clock=tc.clock)
    if args.type == "daily":
        key = args.key or tc.clock().strftime("%Y-%m-%d")
        path = service.daily_report(key)
    elif args.type == "weekly":
        key = args.key or week_key(tc.clock())
        path = service.weekly_report(key)
    else:
        key = args.key or tc.clock().strftime("%Y-%m")
        path = service.monthly_report(key)
    record = service.get_report(args.type, key) or {}
    summary = record.get("summary") or {}
    print("报告已生成: %s" % path)
    print(_dump({
        "period_type": args.type, "period_key": key,
        "tasks": summary.get("tasks"),
        "predictions": summary.get("predictions"),
        "paper": summary.get("paper"),
        "knowledge": summary.get("knowledge"),
        "backtests": summary.get("backtests"),
        "approvals_pending": summary.get("approvals_pending"),
    }))
    db.close()
    return 0


def cmd_workbench(args) -> int:
    import uvicorn
    from .workbench.api import create_app
    app = create_app(db_path=args.db)
    print("交易工作台: http://%s:%d" % (args.host, args.port), flush=True)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def cmd_recover(args) -> int:
    settings, db, tc, gateway, commander = _wire()
    timeout = args.timeout if args.timeout is not None else settings.task_timeout_minutes
    recovered = tc.recover_stale(timeout_minutes=timeout)
    print(_dump(recovered))
    db.close()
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
    p.add_argument("--intel", action="store_true", help="先采集实时情报并注入扫描任务")
    p.set_defaults(func=cmd_cycle)

    p = sub.add_parser("intel", help="采集行情/资讯、检测异常并生成每日情报报告")
    p.add_argument("--symbols", default=None, help="国内品种，逗号分隔；默认全部")
    p.add_argument("--intl", default=None, help="海外品种，逗号分隔；默认全部")
    p.add_argument("--no-history", action="store_true", help="不重新拉取日线，使用本地已有数据")
    p.add_argument("--news-limit", type=int, default=50)
    p.set_defaults(func=cmd_intel)

    p = sub.add_parser("backtest", help="运行历史回测并生成可复现验证记录")
    p.add_argument("--symbol", default="RB")
    p.add_argument("--strategy", default=None, help="策略 ID；默认策略")
    p.add_argument("--params", default=None, help="JSON 参数；与当前版本不同会创建新版本")
    p.add_argument("--oos-ratio", type=float, default=0.3)
    p.add_argument("--fetch", action="store_true", help="本地日线不足时自动抓取约300日")
    p.add_argument("--ai", action="store_true", help="创建回测员任务解读结果")
    p.set_defaults(func=cmd_backtest)

    p = sub.add_parser("strategies", help="查看策略、版本与历史回测记录")
    p.set_defaults(func=cmd_strategies)

    p = sub.add_parser("predictions", help="查看预测记录与评估结果")
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_predictions)

    p = sub.add_parser("knowledge", help="查看长期知识库条目")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--kind", default=None)
    p.set_defaults(func=cmd_knowledge)

    p = sub.add_parser("paper", help="查看模拟账户、持仓、成交与决策记录")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(func=cmd_paper)

    p = sub.add_parser("paper-close", help="手动平掉一笔模拟持仓")
    p.add_argument("position_id")
    p.add_argument("--price", type=float, required=True)
    p.add_argument("--reason", default="manual")
    p.set_defaults(func=cmd_paper_close)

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

    p = sub.add_parser("schedule", help="自治运行时：定时研究 + 事件触发 + 报告")
    p.add_argument("--times", default="08:30,20:30")
    p.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    p.add_argument("--once", action="store_true", help="只运行一次后退出（可配合 cron/launchd）")
    p.add_argument("--no-intel", action="store_true", help="跳过情报采集")
    p.add_argument("--no-events", action="store_true", help="关闭重大事件自动研究")
    p.set_defaults(func=cmd_schedule)

    p = sub.add_parser("performance", help="查看智能体绩效、预测准确率与模型用量")
    p.add_argument("--since", default=None)
    p.add_argument("--until", default=None)
    p.set_defaults(func=cmd_performance)

    p = sub.add_parser("versions", help="记录并查看版本快照")
    p.add_argument("--list-only", action="store_true")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(func=cmd_versions)

    p = sub.add_parser("report", help="生成每日/每周/月度经营报告")
    p.add_argument("--type", choices=["daily", "weekly", "monthly"], default="daily")
    p.add_argument("--key", default=None, help="日期/周键(YYYY-Www)/月份(YYYY-MM)")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("workbench", help="启动交易工作台（浏览器查看总指挥/智能体/持仓/审批）")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--db", default=None, help="数据库路径；默认使用 ATC_DB_PATH")
    p.set_defaults(func=cmd_workbench)

    p = sub.add_parser("recover", help="恢复超时的执行中任务")
    p.add_argument("--timeout", type=int, default=None)
    p.set_defaults(func=cmd_recover)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
