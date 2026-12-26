"""Autonomous runtime: timed cycles, event-triggered research, recovery and reports."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Sequence

from ..agents import build_agents
from ..commander import Commander
from ..config import DEFAULT_SYMBOLS, Settings, load_settings
from ..db import Database
from ..gateway import Gateway
from ..intel.pipeline import IntelPipeline
from ..paper.broker import PaperBroker
from ..paper.risk_engine import RiskLimits
from ..task_center import TaskCenter
from .reports import ReportService, week_key


class AutonomousRuntime:
    def __init__(
        self,
        db: Database,
        settings: Optional[Settings] = None,
        source: Any = None,
        gateway: Optional[Gateway] = None,
        commander: Optional[Commander] = None,
        pipeline: Optional[IntelPipeline] = None,
        clock: Optional[Callable[[], datetime]] = None,
    ):
        self.db = db
        self.settings = settings or load_settings()
        self.clock = clock or datetime.now
        self.gateway = gateway or Gateway(db, self.settings, clock=self.clock)
        if commander is not None:
            self.commander = commander
            self.tc = commander.tc
        else:
            self.tc = TaskCenter(
                db, clock=self.clock,
                default_task_cost=self.settings.task_max_cost_cny,
            )
            agents = build_agents(self.tc, self.gateway)
            paper = PaperBroker(
                db, RiskLimits.from_settings(self.settings),
                initial_capital=self.settings.paper_initial_capital,
                clock=self.clock,
            )
            self.commander = Commander(self.tc, agents, paper=paper)
        self.pipeline = pipeline or IntelPipeline(
            db, self.settings, source=source, clock=self.clock
        )
        self.reports = ReportService(db, self.settings, clock=self.clock)

    def run_once(
        self,
        symbols: Optional[Sequence[str]] = None,
        date: Optional[str] = None,
        intel: bool = True,
        events: bool = True,
        generate_reports: bool = True,
    ) -> Dict[str, Any]:
        now = self.clock()
        cycle_symbols = list(symbols) if symbols else list(DEFAULT_SYMBOLS)
        recovered = self.tc.recover_stale(
            timeout_minutes=self.settings.task_timeout_minutes, now=now
        )

        snapshot = None
        intel_summary: Optional[Dict[str, Any]] = None
        intel_error: Optional[str] = None
        if intel:
            try:
                snapshot = self.pipeline.run(
                    symbols=cycle_symbols, history=True, news_limit=50
                )
                intel_summary = snapshot.summary_dict()
                intel_summary["report_path"] = snapshot.report_path
            except Exception as exc:
                intel_error = str(exc)

        cycle = self.commander.run_daily_cycle(
            symbols=cycle_symbols, date=date, intel_snapshot=snapshot
        )

        events_done: List[Dict[str, Any]] = []
        if events and snapshot is not None:
            candidates = snapshot.major_news(limit=self.settings.event_max_per_run)
            for item in candidates:
                non_macro = [s for s in item.symbols if s != "MACRO"]
                symbol = next((s for s in non_macro if not s.startswith("intl:")), None)
                payload = {
                    "title": item.title,
                    "symbol": symbol,
                    "symbols": item.symbols,
                    "direction_hint": item.direction_hint,
                    "published_at": item.published_at,
                    "source": item.source,
                }
                outcome = self.commander.handle_event("major_news", payload)
                events_done.append({
                    "title": item.title,
                    "task_id": outcome.get("task_id"),
                    "deduplicated": bool(outcome.get("deduplicated")),
                })

        report_path = None
        weekly_path = None
        monthly_path = None
        if generate_reports:
            report_path = self.reports.daily_report(date or cycle["date"])
            if now.weekday() == 0:
                previous_week = now - timedelta(days=7)
                weekly_path = self.reports.weekly_report(week_key(previous_week))
            if now.day == 1:
                previous_month = now.replace(day=1) - timedelta(days=1)
                monthly_path = self.reports.monthly_report(
                    previous_month.strftime("%Y-%m")
                )

        return {
            "date": cycle["date"],
            "recovered": recovered,
            "intel": intel_summary,
            "intel_error": intel_error,
            "cycle": cycle,
            "events": events_done,
            "report_path": report_path,
            "weekly_report": weekly_path,
            "monthly_report": monthly_path,
        }
