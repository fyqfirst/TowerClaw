"""Daily, weekly and monthly company operation reports."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..config import Settings
from ..db import Database
from .metrics import PerformanceService
from .versions import collect_versions

SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS company_reports (
      period_type TEXT NOT NULL, period_key TEXT NOT NULL, created_at TEXT NOT NULL,
      report_path TEXT, summary_json TEXT,
      PRIMARY KEY (period_type, period_key)
    )
    """,
)

PERIOD_LABELS = {"daily": "每日经营报告", "weekly": "每周经营报告", "monthly": "月度经营报告"}
PERIOD_FILES = {"daily": "company_daily", "weekly": "company_weekly",
                "monthly": "company_monthly"}


def period_bounds(period_type: str, key: str) -> Tuple[str, str]:
    if period_type == "daily":
        start = datetime.strptime(key, "%Y-%m-%d")
        end = start + timedelta(days=1)
    elif period_type == "weekly":
        start = datetime.strptime(key + "-1", "%G-W%V-%u")
        end = start + timedelta(days=7)
    elif period_type == "monthly":
        start = datetime.strptime(key, "%Y-%m")
        end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    else:
        raise ValueError("未知报告周期: %s" % period_type)
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


def week_key(when: datetime) -> str:
    iso = when.isocalendar()
    return "%04d-W%02d" % (iso[0], iso[1])


class ReportService:
    def __init__(
        self,
        db: Database,
        settings: Settings,
        clock: Optional[Callable[[], datetime]] = None,
    ):
        self.db = db
        self.settings = settings
        self.clock = clock or datetime.now
        self.perf = PerformanceService(db)
        for statement in SCHEMA:
            self.db.execute(statement)

    def now_iso(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    def _table_exists(self, name: str) -> bool:
        row = self.db.query_one(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
        )
        return row is not None

    def _rows(self, table: str, where: Optional[str] = None,
              params: Tuple[Any, ...] = ()) -> List[Any]:
        if not self._table_exists(table):
            return []
        sql = "SELECT * FROM %s" % table
        if where:
            sql += " WHERE " + where
        return self.db.query_all(sql, params)

    def _collect(self, period_type: str, key: str) -> Dict[str, Any]:
        start, end = period_bounds(period_type, key)
        tasks = self._rows("tasks", "created_at >= ? AND created_at < ?", (start, end))
        task_status: Dict[str, int] = {}
        task_by_kind: Dict[str, int] = {}
        task_cost = 0.0
        for row in tasks:
            status = row["status"]
            task_status[status] = task_status.get(status, 0) + 1
            task_by_kind[row["kind"]] = task_by_kind.get(row["kind"], 0) + 1
            task_cost += float(row["cost_cny"] or 0.0)

        predictions = self.perf.prediction_accuracy(start, end)

        trades = self._rows(
            "paper_trades", "executed_at >= ? AND executed_at < ?", (start, end)
        )
        trade_realized = round(sum(float(row["pnl"] or 0.0) for row in trades), 4)
        trade_fees = round(sum(float(row["fee"] or 0.0) for row in trades), 4)
        open_positions_rows = self._rows("paper_positions", "status = 'open'")

        anomalies = self._rows(
            "anomalies", "run_date >= ? AND run_date < ?", (start, end)
        )
        intel_reports = self._rows(
            "intel_reports", "run_date >= ? AND run_date < ?", (start, end)
        )
        knowledge = self._rows(
            "knowledge_entries", "created_at >= ? AND created_at < ?", (start, end)
        )
        knowledge_kinds: Dict[str, int] = {}
        verified_count = 0
        for row in knowledge:
            knowledge_kinds[row["kind"]] = knowledge_kinds.get(row["kind"], 0) + 1
            verified_count += 1 if row["verified"] else 0

        backtests = self._rows(
            "backtest_runs", "created_at >= ? AND created_at < ?", (start, end)
        )
        approvals = self._rows("approvals", "status = 'pending'")

        return {
            "period_type": period_type,
            "period_key": key,
            "period_start": start,
            "period_end": end,
            "generated_at": self.now_iso(),
            "tasks": {
                "total": len(tasks),
                "by_status": task_status,
                "by_kind": task_by_kind,
                "cost_cny": round(task_cost, 4),
            },
            "predictions": predictions,
            "paper": {
                "trades": len(trades),
                "realized_pnl": trade_realized,
                "fees": trade_fees,
                "open_positions": len(open_positions_rows),
            },
            "intel": {
                "anomalies": len(anomalies),
                "reports": len(intel_reports),
            },
            "knowledge": {
                "total": len(knowledge),
                "by_kind": knowledge_kinds,
                "verified": verified_count,
            },
            "backtests": {
                "runs": len(backtests),
                "recent": [
                    {
                        "run_id": row["run_id"], "symbol": row["symbol"],
                        "version": row["version"], "result_hash": row["result_hash"],
                    }
                    for row in backtests[-10:]
                ],
            },
            "agents": self.perf.agent_performance(start, end),
            "llm": self.perf.llm_usage(since=start, until=end),
            "approvals_pending": len(approvals),
            "versions": collect_versions(self.settings),
        }

    def _render(self, summary: Dict[str, Any]) -> str:
        period_type = summary["period_type"]
        key = summary["period_key"]
        lines: List[str] = []
        lines.append("# %s · %s" % (PERIOD_LABELS[period_type], key))
        lines.append("")
        lines.append(
            "期间: %s ~ %s | 生成时间: %s | 模拟交易，不构成实盘依据"
            % (summary["period_start"], summary["period_end"], summary["generated_at"])
        )
        lines.append("")
        tasks = summary["tasks"]
        predictions = summary["predictions"]
        paper = summary["paper"]
        intel = summary["intel"]
        knowledge = summary["knowledge"]
        backtests = summary["backtests"]
        llm = summary["llm"]

        lines.append("## 摘要")
        lines.append("")
        lines.append(
            "- 任务 %d 个（完成 %d / 失败 %d / 取消 %d / 等待审批 %d），成本 %.4f 元"
            % (
                tasks["total"], tasks["by_status"].get("done", 0),
                tasks["by_status"].get("failed", 0),
                tasks["by_status"].get("cancelled", 0),
                tasks["by_status"].get("awaiting_approval", 0), tasks["cost_cny"],
            )
        )
        lines.append(
            "- 预测 %d 条（已评估 %d，正确 %d，准确率 %s）"
            % (
                predictions["predictions"], predictions["evaluated"],
                predictions["correct"],
                "—" if predictions["accuracy"] is None else "%.2f%%" % (predictions["accuracy"] * 100),
            )
        )
        lines.append(
            "- 模拟成交 %d 笔（已实现盈亏 %.2f 元），当前持仓 %d 个，当前观察在途任务 %d 个"
            % (
                paper["trades"], paper["realized_pnl"], paper["open_positions"],
                tasks["by_status"].get("in_progress", 0) + tasks["by_status"].get("pending", 0),
            )
        )
        lines.append(
            "- 情报: 异常 %d 条，情报报告 %d 份；知识库新增 %d 条；回测记录 %d 条；待审批 %d 项"
            % (
                intel["anomalies"], intel["reports"], knowledge["total"],
                backtests["runs"], summary["approvals_pending"],
            )
        )
        lines.append("")

        lines.append("## 智能体绩效")
        lines.append("")
        if summary["agents"]:
            lines.append(
                "| 岗位 | 任务 | 成功率 | 平均尝试 | 稳定性 | 平均校验分 | 成本(元) |"
            )
            lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
            for agent in summary["agents"]:
                lines.append(
                    "| %s | %d | %.1f%% | %s | %.1f%% | %s | %.4f |"
                    % (
                        agent["agent"], agent["tasks_total"], agent["success_rate"] * 100,
                        agent["avg_attempts"], agent["stability"] * 100,
                        "—" if agent["avg_validation_score"] is None
                        else "%.2f" % agent["avg_validation_score"],
                        agent["total_cost_cny"],
                    )
                )
        else:
            lines.append("本期间无智能体任务记录。")
        lines.append("")

        lines.append("## 预测验证")
        lines.append("")
        if predictions["by_stance"]:
            for stance, value in sorted(predictions["by_stance"].items()):
                lines.append(
                    "- %s: %d 条，正确 %d，准确率 %.2f%%"
                    % (stance, value["total"], value["correct"], value["accuracy"] * 100)
                )
        else:
            lines.append("- 本期间暂无已评估预测（评估需等待持仓周期/观察周期到期）。")
        lines.append("")

        lines.append("## 模拟交易")
        lines.append("")
        lines.append(
            "- 成交 %d 笔，手续费 %.2f 元，已实现盈亏 %.2f 元，当前持仓 %d 个"
            % (paper["trades"], paper["fees"], paper["realized_pnl"], paper["open_positions"])
        )
        lines.append("")

        lines.append("## 回测记录")
        lines.append("")
        if backtests["recent"]:
            for run in backtests["recent"]:
                lines.append(
                    "- %s %s v%s（结果校验 %s）"
                    % (run["run_id"], run["symbol"], run["version"], run["result_hash"])
                )
        else:
            lines.append("- 本期间无回测记录。")
        lines.append("")

        lines.append("## 知识库")
        lines.append("")
        if knowledge["total"]:
            lines.append(
                "- 新增 %d 条（%s），其中已验证 %d 条（优化建议需人工/回测验证后才可落地）"
                % (
                    knowledge["total"],
                    ", ".join("%s=%d" % item for item in sorted(knowledge["by_kind"].items())),
                    knowledge["verified"],
                )
            )
        else:
            lines.append("- 本期间无新增知识条目。")
        lines.append("")

        lines.append("## 成本与预算")
        lines.append("")
        lines.append(
            "- 本期间模型调用 %d 次（失败 %d），tokens 输入 %d / 输出 %d，成本 %.4f 元"
            % (
                llm["calls"], llm["failed_calls"], llm["prompt_tokens"],
                llm["completion_tokens"], llm["cost_cny"],
            )
        )
        versions = summary["versions"]
        lines.append(
            "- 版本: 程序 %s | 回测引擎 %s | 提示词 %s | 模型提供方 %s"
            % (
                versions["program_version"], versions["backtest_engine_version"],
                versions["prompt_checksum"], versions.get("model_provider", "—"),
            )
        )
        lines.append("")
        return "\n".join(lines)

    def _generate(self, period_type: str, key: str) -> Dict[str, Any]:
        summary = self._collect(period_type, key)
        markdown = self._render(summary)
        reports_dir = Path(self.settings.reports_dir)
        reports_dir.mkdir(parents=True, exist_ok=True)
        path = reports_dir / ("%s_%s.md" % (PERIOD_FILES[period_type], key))
        path.write_text(markdown, encoding="utf-8")
        self.db.execute(
            """
            INSERT OR REPLACE INTO company_reports (
              period_type, period_key, created_at, report_path, summary_json
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                period_type, key, self.now_iso(), str(path),
                json.dumps(summary, ensure_ascii=False, default=str),
            ),
        )
        return {"period_type": period_type, "period_key": key, "path": str(path),
                "summary": summary}

    def daily_report(self, date: Optional[str] = None) -> str:
        key = date or self.clock().strftime("%Y-%m-%d")
        return self._generate("daily", key)["path"]

    def weekly_report(self, period_key: Optional[str] = None) -> str:
        key = period_key or week_key(self.clock())
        return self._generate("weekly", key)["path"]

    def monthly_report(self, period_key: Optional[str] = None) -> str:
        key = period_key or self.clock().strftime("%Y-%m")
        return self._generate("monthly", key)["path"]

    def get_report(self, period_type: str, period_key: str) -> Optional[Dict[str, Any]]:
        row = self.db.query_one(
            "SELECT * FROM company_reports WHERE period_type = ? AND period_key = ?",
            (period_type, period_key),
        )
        if row is None:
            return None
        return {
            "period_type": row["period_type"],
            "period_key": row["period_key"],
            "created_at": row["created_at"],
            "report_path": row["report_path"],
            "summary": json.loads(row["summary_json"] or "{}"),
        }

    def list_reports(self, limit: int = 20) -> List[Dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT period_type, period_key, created_at, report_path "
            "FROM company_reports ORDER BY created_at DESC LIMIT ?",
            (limit,),
        )
        return [dict(row) for row in rows]
