"""AI commander: plans the daily research cycle, dispatches agents, cancels blocked work, collects results."""
from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from .agents import Agent
from .config import DEFAULT_SYMBOLS
from .models import Priority, SENDER_COMMANDER, SENDER_HUMAN, Status, Task
from .review.service import ReviewService
from .task_center import TaskCenter


class Commander:
    def __init__(self, tc: TaskCenter, agents: Dict[str, Agent], paper: Any = None):
        self.tc = tc
        self.agents = agents
        self.paper = paper
        self.review = ReviewService(tc.db, clock=tc.clock)

    def run_daily_cycle(
        self,
        symbols: Iterable[str] = DEFAULT_SYMBOLS,
        date: Optional[str] = None,
        intel_snapshot: Any = None,
    ) -> Dict[str, Any]:
        symbols = list(symbols) or list(DEFAULT_SYMBOLS)
        cycle_date = date or self.tc.clock().strftime("%Y-%m-%d")
        root = self.tc.create_task(
            assignee="commander",
            kind="cycle_synthesis",
            title="每日综合研判 %s" % cycle_date,
            sender=SENDER_HUMAN,
            input={"date": cycle_date, "symbols": symbols},
        )
        child_ids = self._plan_children(root, symbols, cycle_date, intel_snapshot)
        results = self._dispatch(exclude={root.id})
        cross_validation = self._cross_validate(root, symbols)
        paper_trading = None
        if self.paper is not None:
            paper_trading = self._paper_trading_stage(
                root, symbols, cross_validation, intel_snapshot
            )
        review_stage = self._review_stage(
            root, cycle_date, symbols, cross_validation, intel_snapshot, paper_trading
        )
        synthesis = self._run_to_completion(root.id)
        report = self.tc.report_for_task(root.id)
        if report is not None:
            synthesis["report"] = report
        tasks = [self.tc.get(tid) for tid in child_ids]
        return {
            "root_task_id": root.id,
            "date": cycle_date,
            "symbols": symbols,
            "tasks": [t for t in tasks if t is not None],
            "results": results,
            "cross_validation": cross_validation,
            "paper_trading": paper_trading,
            "review": review_stage,
            "synthesis": synthesis,
        }

    def _plan_children(
        self,
        root: Task,
        symbols: List[str],
        cycle_date: str,
        intel_snapshot: Any = None,
    ) -> List[str]:
        ids: List[str] = []
        common = {"date": cycle_date}
        intel_context = None
        if intel_snapshot is not None:
            if hasattr(intel_snapshot, "agent_context"):
                intel_context = intel_snapshot.agent_context()
            elif isinstance(intel_snapshot, dict):
                intel_context = intel_snapshot

        news_input = dict(common, scope=[
            "宏观经济", "国内政策", "国际事件", "能源化工",
            "农产品", "黑色产业", "有色金属", "运输物流",
        ])
        if intel_context is not None:
            news_input["intel_context"] = {
                "date": intel_context.get("date"),
                "news": intel_context.get("news"),
                "quality": intel_context.get("quality"),
            }
        news = self.tc.create_task(
            assignee="news_scanner",
            kind="news_scan",
            title="全球资讯扫描 %s" % cycle_date,
            parent_id=root.id,
            priority=Priority.HIGH,
            input=news_input,
        )
        ids.append(news.id)

        market_input = dict(
            common,
            symbols=symbols,
            layers=[
                "国内期货全品种", "海外主要商品期货", "相关现货",
                "股指/汇率/利率", "库存/仓单/基差/跨期价差",
                "成交量与持仓量变化", "产业链上下游关联品种",
            ],
            mode="发现异常，不直接决定交易方向",
        )
        if intel_context is not None:
            market_input["intel_context"] = {
                "date": intel_context.get("date"),
                "anomalies": intel_context.get("anomalies"),
                "quotes": intel_context.get("quotes"),
                "quality": intel_context.get("quality"),
            }
        market = self.tc.create_task(
            assignee="market_scanner",
            kind="market_scan",
            title="全球行情扫描 %s" % cycle_date,
            parent_id=root.id,
            priority=Priority.HIGH,
            input=market_input,
        )
        ids.append(market.id)

        quality = self.tc.create_task(
            assignee="data_quality",
            kind="data_quality",
            title="数据质量校验 %s" % cycle_date,
            parent_id=root.id,
            depends_on=[news.id, market.id],
            input=dict(common, checks=[
                "时间戳一致性", "来源可追溯性", "去重与冲突", "异常值",
                "合约与换月处理", "单位与口径一致性",
            ]),
        )
        ids.append(quality.id)

        macro_input = dict(common, focus="利率、汇率、货币政策、全球经济与地缘政策")
        if intel_snapshot is not None and hasattr(intel_snapshot, "macro_context"):
            macro_input["intel_context"] = intel_snapshot.macro_context()
        macro = self.tc.create_task(
            assignee="macro_analyst",
            kind="macro_analysis",
            title="宏观研究 %s" % cycle_date,
            parent_id=root.id,
            depends_on=[quality.id],
            input=macro_input,
        )
        ids.append(macro.id)

        for symbol in symbols:
            symbol_context = None
            if intel_snapshot is not None and hasattr(intel_snapshot, "symbol_context"):
                symbol_context = intel_snapshot.symbol_context(symbol)

            tech_input = {"timeframe": "趋势波段，持仓数天", "independent": True}
            if symbol_context is not None:
                tech_input["intel_context"] = symbol_context
            tech = self.tc.create_task(
                assignee="tech_analyst",
                kind="tech_analysis",
                title="%s 技术面分析" % symbol,
                symbol=symbol,
                parent_id=root.id,
                depends_on=[quality.id],
                input=tech_input,
            )
            ids.append(tech.id)

            fundamental_input = {"timeframe": "趋势波段，持仓数天", "independent": True}
            if symbol_context is not None:
                fundamental_input["intel_context"] = symbol_context
            fundamental = self.tc.create_task(
                assignee="fundamental_analyst",
                kind="fundamental_analysis",
                title="%s 基本面研究" % symbol,
                symbol=symbol,
                parent_id=root.id,
                depends_on=[quality.id],
                input=fundamental_input,
            )
            ids.append(fundamental.id)

            strategy_input = {"style": "趋势波段，持仓数天", "require_scenarios": True}
            if symbol_context is not None:
                strategy_input["intel_context"] = symbol_context
            strategy = self.tc.create_task(
                assignee="strategy_analyst",
                kind="strategy_research",
                title="%s 策略研究" % symbol,
                symbol=symbol,
                parent_id=root.id,
                depends_on=[tech.id, fundamental.id, macro.id],
                input=strategy_input,
            )
            ids.append(strategy.id)

            risk = self.tc.create_task(
                assignee="risk_officer",
                kind="risk_review",
                title="%s 独立风控审查" % symbol,
                symbol=symbol,
                parent_id=root.id,
                sender=SENDER_COMMANDER,
                depends_on=[strategy.id],
                input={
                    "subject": "strategy_research",
                    "require": "独立审查研究结论与交易假设，给出 verdict、证据与风险",
                },
            )
            ids.append(risk.id)

        return ids

    def _dispatch(
        self,
        exclude: Optional[Set[str]] = None,
        max_steps: int = 200,
    ) -> Dict[str, Dict[str, Any]]:
        excluded = set(exclude or set())
        results: Dict[str, Dict[str, Any]] = {}
        steps = 0
        while steps < max_steps:
            ready = [t for t in self.tc.ready_tasks() if t.id not in excluded]
            if not ready:
                if self._cancel_blocked(excluded):
                    continue
                break
            task = ready[0]
            agent = self.agents.get(task.assignee)
            if agent is None:
                self.tc.cancel(task.id, "未注册岗位: %s" % task.assignee)
                continue
            results[task.id] = agent.run(task.id)
            steps += 1
        return results

    def _run_to_completion(self, task_id: str, max_runs: int = 10) -> Dict[str, Any]:
        outcome: Dict[str, Any] = {"task_id": task_id, "status": Status.PENDING}
        for _ in range(max_runs):
            task = self.tc.require(task_id)
            if task.status != Status.PENDING:
                return {"task_id": task_id, "status": task.status, "error": task.error}
            agent = self.agents.get(task.assignee)
            if agent is None:
                self.tc.cancel(task_id, "未注册岗位: %s" % task.assignee)
                return {"task_id": task_id, "status": Status.CANCELLED}
            outcome = agent.run(task_id)
        return outcome

    def _cancel_blocked(self, excluded: Set[str]) -> bool:
        cancelled_any = False
        for task in self.tc.list_tasks(status=Status.PENDING, limit=500):
            if task.id in excluded:
                continue
            bad = self.tc.deps_bad(task)
            if bad:
                self.tc.cancel(task.id, "依赖任务失败或取消: %s" % ",".join(bad))
                cancelled_any = True
        return cancelled_any

    def _cross_validate(self, root: Task, symbols: List[str]) -> List[Dict[str, Any]]:
        from .research.cross_check import cross_check_symbol

        relevant_kinds = {
            "tech_analysis", "fundamental_analysis", "macro_analysis",
            "strategy_research", "risk_review",
        }
        by_symbol: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for task in self.tc.list_tasks(parent_id=root.id, limit=500):
            if task.kind not in relevant_kinds or not task.symbol:
                continue
            report = self.tc.report_for_task(task.id)
            if report is None:
                continue
            payload = (report.get("payload") or {}).get("data") or {}
            by_symbol.setdefault(task.symbol, {})[task.kind] = payload
        results = [
            cross_check_symbol(symbol, by_symbol.get(symbol, {})) for symbol in symbols
        ]
        if results:
            self.tc.save_report(root.id, "cross_check", {"symbols": results})
            self.tc.update_input(root.id, {"cross_validation": results})
        return results

    def _paper_trading_stage(
        self,
        root: Task,
        symbols: List[str],
        cross_validation: List[Dict[str, Any]],
        intel_snapshot: Any = None,
    ) -> Dict[str, Any]:
        prices: Dict[str, float] = {}
        if intel_snapshot is not None and hasattr(intel_snapshot, "quotes"):
            for quote in intel_snapshot.quotes:
                if quote.market == "domestic" and quote.last and quote.last > 0:
                    prices[quote.symbol] = quote.last
        exits = self.paper.check_exits(prices) if prices else []

        cv_by_symbol = {item.get("symbol"): item for item in cross_validation}
        children = self.tc.list_tasks(parent_id=root.id, limit=500)
        by_symbol: Dict[str, Dict[str, Task]] = {}
        for task in children:
            if task.symbol:
                by_symbol.setdefault(task.symbol, {})[task.kind] = task

        decisions: List[Dict[str, Any]] = []
        for symbol in symbols:
            tasks = by_symbol.get(symbol, {})
            strategy_task = tasks.get("strategy_research")
            risk_task = tasks.get("risk_review")
            if strategy_task is None or risk_task is None:
                continue
            risk_report = self.tc.report_for_task(risk_task.id) or {}
            risk_payload = (risk_report.get("payload") or {}).get("data") or {}
            verdict = risk_payload.get("verdict")
            cv = cv_by_symbol.get(symbol, {})
            strategy_stance = cv.get("strategy_stance")

            blocked_reason = None
            if verdict != "approve" or cv.get("status") == "risk_rejected":
                blocked_reason = "独立风控结论: %s" % verdict
            elif strategy_stance not in ("看多", "看空"):
                blocked_reason = "策略立场为 %s，不满足自动模拟交易条件" % strategy_stance
            if blocked_reason:
                decision = {
                    "allowed": False, "action": "no_trade",
                    "status": "blocked_by_risk_officer"
                    if verdict != "approve" else "no_trade",
                    "symbol": symbol, "reason": blocked_reason, "lots": 0,
                    "violations": [], "checks": [], "metrics": {},
                    "plan_task_id": None, "strategy_task_id": strategy_task.id,
                    "risk_task_id": risk_task.id,
                }
                self.paper.record_decision(None, symbol, decision)
                decisions.append(decision)
                continue

            plan_input = {
                "style": "趋势波段，持仓数天",
                "max_hold_days": 10,
                "require": (
                    "基于已通过独立风控审核的策略结论制定模拟交易计划；"
                    "若执行条件不满足，plan.direction 填 wait"
                ),
            }
            if intel_snapshot is not None and hasattr(intel_snapshot, "symbol_context"):
                plan_input["intel_context"] = intel_snapshot.symbol_context(symbol)
            plan_task = self.tc.create_task(
                assignee="paper_trader",
                kind="trade_plan",
                title="%s 模拟交易计划" % symbol,
                symbol=symbol,
                parent_id=root.id,
                depends_on=[strategy_task.id, risk_task.id],
                input=plan_input,
            )
            self._run_to_completion(plan_task.id)
            plan_task = self.tc.require(plan_task.id)
            if plan_task.status != Status.DONE:
                decisions.append({
                    "allowed": False, "action": "no_trade", "status": "plan_failed",
                    "symbol": symbol, "plan_task_id": plan_task.id,
                    "strategy_task_id": strategy_task.id,
                    "risk_task_id": risk_task.id,
                    "reason": plan_task.error or "交易计划任务失败",
                    "lots": 0, "violations": [], "checks": [], "metrics": {},
                })
                continue
            plan_report = self.tc.report_for_task(plan_task.id) or {}
            plan_payload = (plan_report.get("payload") or {}).get("data") or {}
            decision = self.paper.execute_plan(
                task_id=plan_task.id,
                symbol=symbol,
                plan=plan_payload.get("plan") or {},
                risk_verdict=verdict,
                strategy_task_id=strategy_task.id,
                risk_task_id=risk_task.id,
                prices=prices,
            )
            decision.update({
                "symbol": symbol,
                "plan_task_id": plan_task.id,
                "strategy_task_id": strategy_task.id,
                "risk_task_id": risk_task.id,
            })
            decisions.append(decision)

        stage = {
            "decisions": decisions,
            "exits": exits,
            "account": self.paper.account_snapshot(prices),
        }
        self.tc.update_input(root.id, {"paper_trading": stage})
        return stage

    def _review_stage(
        self,
        root: Task,
        cycle_date: str,
        symbols: List[str],
        cross_validation: List[Dict[str, Any]],
        intel_snapshot: Any = None,
        paper_trading: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        prices: Dict[str, float] = {}
        if intel_snapshot is not None and hasattr(intel_snapshot, "quotes"):
            for quote in intel_snapshot.quotes:
                if quote.market == "domestic" and quote.last and quote.last > 0:
                    prices[quote.symbol] = quote.last

        strategy_info: Dict[str, Dict[str, Any]] = {}
        for task in self.tc.list_tasks(parent_id=root.id, limit=500):
            if task.kind == "strategy_research" and task.symbol:
                report = self.tc.report_for_task(task.id) or {}
                data = (report.get("payload") or {}).get("data") or {}
                strategy_info[task.symbol] = {
                    "task_id": task.id,
                    "summary": data.get("summary") or "",
                    "invalidates_if": data.get("invalidates_if") or [],
                }

        recorded = self.review.record_cycle_predictions(
            cycle_date, symbols, cross_validation, strategy_info, prices
        )
        evaluations = self.review.evaluate_due(cycle_date)
        review_task_id: Optional[str] = None
        knowledge_ids: List[str] = []
        if evaluations:
            paper_brief = None
            if paper_trading is not None:
                paper_brief = {
                    "decisions": paper_trading.get("decisions", []),
                    "exits": paper_trading.get("exits", []),
                }
            review_task = self.tc.create_task(
                assignee="reviewer",
                kind="review",
                title="每日复盘与预测验证 %s" % cycle_date,
                sender=SENDER_COMMANDER,
                priority=Priority.HIGH,
                input={
                    "date": cycle_date,
                    "evaluations": evaluations,
                    "paper_trading": paper_brief,
                },
            )
            self._run_to_completion(review_task.id)
            review_task = self.tc.require(review_task.id)
            review_task_id = review_task.id
            if review_task.status == Status.DONE:
                report = self.tc.report_for_task(review_task.id) or {}
                data = (report.get("payload") or {}).get("data") or {}
                knowledge_ids = self.review.save_review_knowledge(review_task.id, data)

        stage = {
            "predictions_recorded": recorded,
            "evaluations": evaluations,
            "review_task_id": review_task_id,
            "knowledge_ids": knowledge_ids,
        }
        self.tc.update_input(root.id, {"review": stage})
        return stage

    def handle_event(self, event_kind: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        title = payload.get("title") or event_kind
        symbol = payload.get("symbol")
        today = self.tc.clock().strftime("%Y-%m-%d")
        for existing in self.tc.list_tasks(limit=500):
            if existing.kind != "event_research":
                continue
            if existing.created_at[:10] != today:
                continue
            event = (existing.input or {}).get("event") or {}
            if (
                (existing.input or {}).get("event_kind") == event_kind
                and event.get("title") == title
                and event.get("symbol") == symbol
            ):
                return {
                    "task_id": existing.id,
                    "deduplicated": True,
                    "outcome": {"task_id": existing.id, "status": existing.status},
                    "report": self.tc.report_for_task(existing.id),
                }
        task = self.tc.create_task(
            assignee="strategy_analyst",
            kind="event_research",
            title="事件研究: %s" % title,
            symbol=symbol,
            sender=SENDER_COMMANDER,
            priority=Priority.HIGH,
            input={"event_kind": event_kind, "event": payload},
        )
        outcome = self._run_to_completion(task.id)
        return {
            "task_id": task.id,
            "deduplicated": False,
            "outcome": outcome,
            "report": self.tc.report_for_task(task.id),
        }

    def summary_lines(self, cycle_result: Dict[str, Any]) -> List[str]:
        lines = []
        root_id = cycle_result["root_task_id"]
        lines.append("周期 %s 总指挥任务 %s" % (cycle_result.get("date", ""), root_id))
        for task in cycle_result.get("tasks", []):
            lines.append(
                "  %s [%s] %-22s %-28s -> %s"
                % (task.id, task.priority, task.kind, task.title, task.status)
            )
        return lines

    @staticmethod
    def report_summary(cycle_result: Dict[str, Any]) -> str:
        synthesis = cycle_result.get("synthesis") or {}
        report = synthesis.get("report") or {}
        payload = report.get("payload") or report
        data = payload.get("data") or {}
        return json.dumps(
            {
                "root_task_id": cycle_result.get("root_task_id"),
                "summary": data.get("summary"),
                "consensus": data.get("consensus"),
                "disagreements": data.get("disagreements"),
                "recommendation": data.get("recommendation"),
            },
            ensure_ascii=False,
        )
