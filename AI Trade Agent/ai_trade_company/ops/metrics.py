"""Agent performance evaluation, prediction accuracy and LLM usage metrics."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from ..db import Database


class PerformanceService:
    def __init__(self, db: Database):
        self.db = db

    def _table_exists(self, name: str) -> bool:
        row = self.db.query_one(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
        )
        return row is not None

    def _rows(
        self,
        table: str,
        since: Optional[str] = None,
        until: Optional[str] = None,
        column: str = "created_at",
    ) -> List[Any]:
        if not self._table_exists(table):
            return []
        clauses: List[str] = []
        params: List[Any] = []
        if since and column:
            clauses.append("%s >= ?" % column)
            params.append(since)
        if until and column:
            clauses.append("%s < ?" % column)
            params.append(until)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self.db.query_all("SELECT * FROM %s%s" % (table, where), params)

    def agent_performance(
        self,
        since: Optional[str] = None,
        until: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        tasks = self._rows("tasks", since, until)
        stats: Dict[str, Dict[str, Any]] = {}
        for row in tasks:
            agent = row["assignee"]
            entry = stats.setdefault(agent, {
                "agent": agent, "tasks_total": 0, "done": 0, "failed": 0,
                "cancelled": 0, "in_flight": 0, "attempts_sum": 0,
                "cost_cny": 0.0, "tokens_in": 0, "tokens_out": 0,
            })
            entry["tasks_total"] += 1
            status = row["status"]
            if status == "done":
                entry["done"] += 1
                entry["attempts_sum"] += int(row["attempts"] or 0)
            elif status == "failed":
                entry["failed"] += 1
            elif status == "cancelled":
                entry["cancelled"] += 1
            else:
                entry["in_flight"] += 1
            entry["cost_cny"] += float(row["cost_cny"] or 0.0)
            entry["tokens_in"] += int(row["tokens_in"] or 0)
            entry["tokens_out"] += int(row["tokens_out"] or 0)

        scores: Dict[str, List[float]] = {}
        completeness: Dict[str, List[float]] = {}
        for row in self._rows("reports", since, until):
            try:
                payload = json.loads(row["payload"])
            except (ValueError, TypeError):
                continue
            if not isinstance(payload, dict):
                continue
            agent = row["agent"]
            validation = payload.get("validation") or {}
            score = validation.get("score") if isinstance(validation, dict) else None
            if isinstance(score, (int, float)) and not isinstance(score, bool):
                scores.setdefault(agent, []).append(float(score))
            comp = payload.get("completeness")
            if isinstance(comp, (int, float)) and not isinstance(comp, bool):
                completeness.setdefault(agent, []).append(float(comp))

        result: List[Dict[str, Any]] = []
        for agent, entry in sorted(stats.items()):
            terminal = entry["done"] + entry["failed"] + entry["cancelled"]
            score_list = scores.get(agent) or []
            comp_list = completeness.get(agent) or []
            result.append({
                "agent": agent,
                "tasks_total": entry["tasks_total"],
                "done": entry["done"],
                "failed": entry["failed"],
                "cancelled": entry["cancelled"],
                "in_flight": entry["in_flight"],
                "success_rate": round(entry["done"] / terminal, 4) if terminal else 0.0,
                "avg_attempts": round(entry["attempts_sum"] / entry["done"], 2)
                if entry["done"] else 0.0,
                "total_cost_cny": round(entry["cost_cny"], 4),
                "avg_cost_cny": round(entry["cost_cny"] / terminal, 4) if terminal else 0.0,
                "tokens_in": entry["tokens_in"],
                "tokens_out": entry["tokens_out"],
                "avg_validation_score": round(sum(score_list) / len(score_list), 4)
                if score_list else None,
                "avg_completeness": round(sum(comp_list) / len(comp_list), 4)
                if comp_list else None,
                "stability": round(1.0 - entry["failed"] / terminal, 4) if terminal else 0.0,
            })
        return result

    def prediction_accuracy(
        self,
        since_date: Optional[str] = None,
        until_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        rows = self._rows("predictions", since_date, until_date, column="prediction_date")
        total = 0
        correct = 0
        pending = 0
        skipped = 0
        by_stance: Dict[str, Dict[str, int]] = {}
        for row in rows:
            status = row["status"]
            stance = row["stance"]
            if status == "evaluated" and row["correct"] is not None:
                total += 1
                ok = bool(row["correct"])
                correct += 1 if ok else 0
                entry = by_stance.setdefault(stance, {"total": 0, "correct": 0})
                entry["total"] += 1
                entry["correct"] += 1 if ok else 0
            elif status == "pending":
                pending += 1
            else:
                skipped += 1
        return {
            "predictions": len(rows),
            "evaluated": total,
            "correct": correct,
            "accuracy": round(correct / total, 4) if total else None,
            "pending": pending,
            "skipped": skipped,
            "by_stance": {
                stance: {
                    "total": value["total"],
                    "correct": value["correct"],
                    "accuracy": round(value["correct"] / value["total"], 4),
                }
                for stance, value in by_stance.items()
            },
        }

    def llm_usage(
        self,
        month: Optional[str] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
    ) -> Dict[str, Any]:
        rows = self._rows("llm_calls", since, until, column="ts")
        if month:
            rows = [row for row in rows if row["month"] == month]
        calls = len(rows)
        ok_calls = sum(1 for row in rows if row["ok"])
        prompt_tokens = sum(int(row["prompt_tokens"] or 0) for row in rows)
        completion_tokens = sum(int(row["completion_tokens"] or 0) for row in rows)
        cost = sum(float(row["cost_cny"] or 0.0) for row in rows)
        latency = [int(row["latency_ms"] or 0) for row in rows]
        by_model: Dict[str, Dict[str, Any]] = {}
        for row in rows:
            entry = by_model.setdefault(row["model"], {
                "calls": 0, "failed": 0, "cost_cny": 0.0,
            })
            entry["calls"] += 1
            entry["failed"] += 0 if row["ok"] else 1
            entry["cost_cny"] += float(row["cost_cny"] or 0.0)
        return {
            "calls": calls,
            "ok_calls": ok_calls,
            "failed_calls": calls - ok_calls,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "cost_cny": round(cost, 4),
            "avg_latency_ms": round(sum(latency) / len(latency), 1) if latency else 0.0,
            "by_model": {
                model: {
                    "calls": value["calls"],
                    "failed": value["failed"],
                    "cost_cny": round(value["cost_cny"], 4),
                }
                for model, value in by_model.items()
            },
        }

    def overall(
        self,
        since: Optional[str] = None,
        until: Optional[str] = None,
    ) -> Dict[str, Any]:
        return {
            "agents": self.agent_performance(since, until),
            "predictions": self.prediction_accuracy(since, until),
            "llm": self.llm_usage(since=since, until=until),
        }
