"""FastAPI workbench: exposes the AI company state, reports, paper account and approvals."""
from __future__ import annotations

import dataclasses
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from .. import __version__
from ..backtest.service import BacktestService
from ..config import Settings, load_settings
from ..db import Database
from ..models import APPROVAL_KIND_LABELS, Status
from ..ops.metrics import PerformanceService
from ..ops.versions import VersionRegistry, collect_versions
from ..review.service import ReviewService
from ..task_center import TaskCenter

STATIC_DIR = Path(__file__).resolve().parent / "static"
PERIOD_TYPES = ("daily", "weekly", "monthly")


class ResolveBody(BaseModel):
    approved: bool
    note: str = ""


def _loads(raw: Any) -> Any:
    if raw is None or raw == "":
        return None
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return raw


def _table_exists(db: Database, name: str) -> bool:
    row = db.query_one(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    )
    return row is not None


def _rows(db: Database, table: str, clause: str = "", params: tuple = (),
          limit: Optional[int] = None) -> List[Any]:
    if not _table_exists(db, table):
        return []
    sql = "SELECT * FROM %s" % table
    if clause:
        sql += " " + clause
    if limit is not None:
        sql += " LIMIT %d" % int(limit)
    return db.query_all(sql, params)


def _task_dict(row: Any) -> Dict[str, Any]:
    entry = dict(row)
    entry["depends_on"] = _loads(entry.get("depends_on")) or []
    entry["input"] = _loads(entry.get("input")) or {}
    entry["output"] = _loads(entry.get("output"))
    return entry


def _report_entry(row: Any) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "task_id": row["task_id"],
        "agent": row["agent"],
        "created_at": row["created_at"],
        "payload": _loads(row["payload"]),
    }


def _paper_overview(db: Database) -> Dict[str, Any]:
    if not _table_exists(db, "paper_accounts"):
        return {"account": None, "positions": [], "trades": [], "decisions": []}
    account_row = db.query_one(
        "SELECT * FROM paper_accounts WHERE id = 'default'"
    )
    if account_row is None:
        return {"account": None, "positions": [], "trades": [], "decisions": []}
    account = dict(account_row)
    positions = [dict(r) for r in _rows(
        db, "paper_positions", "WHERE status = 'open' ORDER BY opened_at, id"
    )]
    for position in positions:
        position["research"] = _loads(position.pop("research_json", None))
    unrealized = 0.0
    if _table_exists(db, "quotes"):
        for position in positions:
            quote = db.query_one(
                """
                SELECT last FROM quotes WHERE market = 'domestic' AND symbol = ?
                ORDER BY trade_date DESC, fetched_at DESC LIMIT 1
                """,
                (position["symbol"],),
            )
            mark = float(quote["last"]) if quote and quote["last"] else position["entry_price"]
            sign = 1.0 if position["direction"] == "long" else -1.0
            unrealized += (
                (mark - position["entry_price"]) * position["multiplier"]
                * position["lots"] * sign
            )
    initial = float(account.get("initial_capital") or 0.0)
    realized = float(account.get("realized_pnl") or 0.0)
    margin_used = float(account.get("margin_used") or 0.0)
    account = {
        "id": account.get("id"),
        "name": account.get("name"),
        "initial_capital": round(initial, 4),
        "realized_pnl": round(realized, 4),
        "unrealized_pnl": round(unrealized, 4),
        "margin_used": round(margin_used, 4),
        "cash": round(initial + realized - margin_used, 4),
        "equity": round(initial + realized + unrealized, 4),
        "updated_at": account.get("updated_at"),
    }
    trades = []
    for row in _rows(db, "paper_trades", "ORDER BY rowid DESC", limit=20) if _table_exists(db, "paper_trades") else []:
        entry = dict(row)
        entry["research"] = _loads(entry.pop("research_json", None))
        trades.append(entry)
    decisions = []
    for row in _rows(db, "paper_decisions", "ORDER BY id DESC", limit=20):
        entry = dict(row)
        entry["detail"] = _loads(entry.get("detail"))
        decisions.append(entry)
    return {"account": account, "positions": positions, "trades": trades,
            "decisions": decisions}


def _intel_overview(db: Database) -> Dict[str, Any]:
    if not _table_exists(db, "intel_reports"):
        return {"available": False, "anomalies": [], "major_news": [], "recent_news": []}
    row = db.query_one("SELECT * FROM intel_reports ORDER BY run_date DESC LIMIT 1")
    if row is None:
        return {"available": False, "anomalies": [], "major_news": [], "recent_news": []}
    run_date = row["run_date"]
    markdown = ""
    path = row["report_path"]
    if path and Path(path).exists():
        markdown = Path(path).read_text(encoding="utf-8")
    anomalies = []
    for anomaly in _rows(db, "anomalies", "WHERE run_date = ? ORDER BY id", (run_date,)):
        entry = dict(anomaly)
        entry["metrics"] = _loads(entry.get("metrics")) or {}
        anomalies.append(entry)
    news_rows = _rows(
        db, "news_items", "ORDER BY published_at DESC", limit=80
    )
    major_news = []
    recent_news = []
    for news in news_rows:
        entry = dict(news)
        entry["symbols"] = _loads(entry.get("symbols")) or []
        entry["is_major"] = bool(entry.get("is_major"))
        if len(recent_news) < 20:
            recent_news.append(entry)
        if entry["is_major"] and len(major_news) < 15:
            major_news.append(entry)
    return {
        "available": True,
        "run_date": run_date,
        "created_at": row["created_at"],
        "report_path": path,
        "markdown": markdown,
        "summary": _loads(row["summary"]) or {},
        "anomalies": anomalies,
        "major_news": major_news,
        "recent_news": recent_news,
    }


def _budget_overview(db: Database, settings: Settings) -> Dict[str, Any]:
    month = datetime.now().strftime("%Y-%m")
    day = datetime.now().strftime("%Y-%m-%d")
    month_spent = 0.0
    day_spent = 0.0
    calls = 0
    ok_calls = 0
    if _table_exists(db, "llm_calls"):
        row = db.query_one(
            "SELECT COALESCE(SUM(cost_cny), 0) AS spent, COUNT(*) AS n FROM llm_calls WHERE month = ?",
            (month,),
        )
        if row:
            month_spent = float(row["spent"] or 0.0)
            calls = int(row["n"] or 0)
        row = db.query_one(
            "SELECT COALESCE(SUM(cost_cny), 0) AS spent FROM llm_calls WHERE ts LIKE ?",
            (day + "%",),
        )
        day_spent = float(row["spent"] or 0.0) if row else 0.0
        row = db.query_one("SELECT COUNT(*) AS n FROM llm_calls WHERE month = ? AND ok = 1", (month,))
        ok_calls = int(row["n"] or 0) if row else 0
    return {
        "month": month,
        "monthly_budget_cny": float(settings.monthly_budget_cny),
        "month_spent_cny": round(month_spent, 4),
        "day": day,
        "day_budget_cny": float(settings.daily_budget_cny),
        "day_spent_cny": round(day_spent, 4),
        "calls": calls,
        "ok_calls": ok_calls,
        "provider": settings.provider,
    }


def create_app(
    db_path: Optional[str] = None,
    settings: Optional[Settings] = None,
) -> FastAPI:
    settings = settings or load_settings()
    if db_path is not None:
        settings = dataclasses.replace(settings, db_path=Path(db_path))
    app = FastAPI(
        title="AI 交易智能体公司 · 交易工作台",
        version=__version__,
        description="人机交互层：展示总指挥与智能体状态、研究报告、模拟账户、情报与审批",
    )
    app.add_middleware(
        CORSMiddleware, allow_origins=["*"], allow_credentials=True,
        allow_methods=["*"], allow_headers=["*"],
    )
    db = Database(settings.db_path)
    app.state.db = db
    app.state.settings = settings

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        index_path = STATIC_DIR / "index.html"
        return HTMLResponse(index_path.read_text(encoding="utf-8"))

    @app.get("/api/health")
    def health() -> Dict[str, Any]:
        return {"ok": True, "version": __version__, "db": str(settings.db_path)}

    @app.get("/api/overview")
    def overview() -> Dict[str, Any]:
        tasks_desc = _rows(db, "tasks", "ORDER BY created_at DESC, id DESC", limit=500)
        latest_root = next(
            (row for row in tasks_desc if row["kind"] == "cycle_synthesis"), None
        )
        commander: Dict[str, Any] = {"root": None, "children": [], "report": None,
                                     "cross_validation": None}
        if latest_root is not None:
            root = _task_dict(latest_root)
            children = [
                _task_dict(row) for row in _rows(
                    db, "tasks", "WHERE parent_id = ? ORDER BY created_at, id", (root["id"],)
                )
            ]
            report = db.query_one(
                """
                SELECT * FROM reports WHERE task_id = ? AND agent = 'commander'
                ORDER BY created_at DESC, id DESC LIMIT 1
                """,
                (root["id"],),
            )
            cross = db.query_one(
                """
                SELECT * FROM reports WHERE task_id = ? AND agent = 'cross_check'
                ORDER BY created_at DESC, id DESC LIMIT 1
                """,
                (root["id"],),
            )
            commander = {
                "root": root,
                "children": children,
                "report": _report_entry(report) if report else None,
                "cross_validation": _loads(cross["payload"]) if cross else None,
            }
        recent_events = [
            _task_dict(row) for row in _rows(
                db, "tasks",
                "WHERE kind = 'event_research' ORDER BY created_at DESC, id DESC",
                limit=10,
            )
        ]
        counts: Dict[str, int] = {}
        by_status: Dict[str, int] = {}
        for row in _rows(db, "tasks"):
            counts["tasks"] = counts.get("tasks", 0) + 1
            by_status[row["status"]] = by_status.get(row["status"], 0) + 1
        perf = PerformanceService(db)
        approvals = []
        if _table_exists(db, "approvals"):
            for row in _rows(db, "approvals", "ORDER BY created_at, id"):
                entry = dict(row)
                entry["payload"] = _loads(entry.get("payload")) or {}
                entry["label"] = APPROVAL_KIND_LABELS.get(entry["kind"], entry["kind"])
                approvals.append(entry)
        reports = []
        if _table_exists(db, "company_reports"):
            for row in _rows(db, "company_reports", "ORDER BY created_at DESC", limit=12):
                reports.append(dict(row))
        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "version": __version__,
            "commander": commander,
            "events": recent_events,
            "counts": {"total": counts.get("tasks", 0), "by_status": by_status},
            "agents": perf.agent_performance(),
            "predictions": perf.prediction_accuracy(),
            "llm": perf.llm_usage(),
            "budget": _budget_overview(db, settings),
            "paper": _paper_overview(db),
            "intel": _intel_overview(db),
            "approvals": approvals,
            "reports": reports,
            "pending_approvals": sum(1 for a in approvals if a["status"] == "pending"),
        }

    @app.get("/api/tasks")
    def list_tasks(status: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        limit = max(1, min(500, int(limit)))
        if status:
            rows = _rows(db, "tasks", "WHERE status = ? ORDER BY created_at DESC, id DESC",
                         (status,), limit)
        else:
            rows = _rows(db, "tasks", "ORDER BY created_at DESC, id DESC", limit=limit)
        return [_task_dict(row) for row in rows]

    @app.get("/api/tasks/{task_id}")
    def task_detail(task_id: str) -> Dict[str, Any]:
        if not _table_exists(db, "tasks"):
            raise HTTPException(404, "任务不存在")
        row = db.query_one("SELECT * FROM tasks WHERE id = ?", (task_id,))
        if row is None:
            raise HTTPException(404, "任务不存在")
        events = []
        if _table_exists(db, "task_events"):
            for event in _rows(db, "task_events", "WHERE task_id = ? ORDER BY id", (task_id,)):
                entry = dict(event)
                entry["payload"] = _loads(entry.get("payload")) or {}
                events.append(entry)
        reports = []
        if _table_exists(db, "reports"):
            for report in _rows(db, "reports", "WHERE task_id = ? ORDER BY created_at, id", (task_id,)):
                reports.append(_report_entry(report))
        return {"task": _task_dict(row), "events": events, "reports": reports}

    @app.get("/api/paper")
    def paper() -> Dict[str, Any]:
        return _paper_overview(db)

    @app.get("/api/performance")
    def performance() -> Dict[str, Any]:
        return PerformanceService(db).overall()

    @app.get("/api/predictions")
    def predictions(limit: int = 50) -> List[Dict[str, Any]]:
        return ReviewService(db).list_predictions(limit=max(1, min(500, limit)))

    @app.get("/api/knowledge")
    def knowledge(limit: int = 50, kind: Optional[str] = None) -> List[Dict[str, Any]]:
        return ReviewService(db).list_knowledge(limit=max(1, min(500, limit)), kind=kind)

    @app.get("/api/intel/latest")
    def intel_latest() -> Dict[str, Any]:
        return _intel_overview(db)

    @app.get("/api/strategies")
    def strategies() -> Dict[str, Any]:
        service = BacktestService(db)
        items = []
        for strategy in service.list_strategies():
            items.append({
                "strategy": strategy,
                "versions": service.list_versions(strategy["id"]),
                "runs": [
                    {
                        "run_id": run["run_id"], "symbol": run["symbol"],
                        "version": run["version"], "metrics": run["metrics"],
                        "oos_metrics": run["oos_metrics"], "flags": run["flags"],
                        "result_hash": run["result_hash"], "created_at": run["created_at"],
                    }
                    for run in service.list_runs(strategy["id"], limit=5)
                ],
            })
        return {"strategies": items}

    @app.get("/api/versions")
    def versions() -> Dict[str, Any]:
        registry = VersionRegistry(db)
        return {
            "current": collect_versions(settings),
            "snapshots": registry.list(limit=10),
        }

    @app.get("/api/approvals")
    def approvals(status: Optional[str] = None) -> List[Dict[str, Any]]:
        if not _table_exists(db, "approvals"):
            return []
        rows = _rows(db, "approvals", "ORDER BY created_at, id")
        result = []
        for row in rows:
            if status and row["status"] != status:
                continue
            entry = dict(row)
            entry["payload"] = _loads(entry.get("payload")) or {}
            entry["label"] = APPROVAL_KIND_LABELS.get(entry["kind"], entry["kind"])
            result.append(entry)
        return result

    @app.post("/api/approvals/{approval_id}/resolve")
    def resolve_approval(approval_id: str, body: ResolveBody) -> Dict[str, Any]:
        tc = TaskCenter(db)
        try:
            approval = tc.resolve_approval(
                approval_id, approved=body.approved, actor="human", note=body.note
            )
        except Exception as exc:
            raise HTTPException(400, str(exc))
        result = dataclasses.asdict(approval)
        result["label"] = APPROVAL_KIND_LABELS.get(result["kind"], result["kind"])
        return result

    @app.get("/api/reports")
    def reports(limit: int = 30) -> List[Dict[str, Any]]:
        if not _table_exists(db, "company_reports"):
            return []
        return [dict(row) for row in _rows(
            db, "company_reports", "ORDER BY created_at DESC", limit=max(1, min(200, limit))
        )]

    @app.get("/api/reports/{period_type}/{period_key}")
    def report_detail(period_type: str, period_key: str) -> Dict[str, Any]:
        if period_type not in PERIOD_TYPES or not re.match(r"^[A-Za-z0-9\-]+$", period_key):
            raise HTTPException(400, "报告参数非法")
        if not _table_exists(db, "company_reports"):
            raise HTTPException(404, "报告不存在")
        row = db.query_one(
            "SELECT * FROM company_reports WHERE period_type = ? AND period_key = ?",
            (period_type, period_key),
        )
        if row is None:
            raise HTTPException(404, "报告不存在")
        path = row["report_path"]
        markdown = ""
        if path and Path(path).exists():
            markdown = Path(path).read_text(encoding="utf-8")
        return {
            "period_type": period_type,
            "period_key": period_key,
            "created_at": row["created_at"],
            "summary": _loads(row["summary_json"]) or {},
            "markdown": markdown,
        }

    return app
