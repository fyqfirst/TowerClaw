"""Unified task center: deterministic state machine, approvals, reports and audit trail."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Iterable, List, Optional

from .db import Database
from .models import (
    APPROVAL_REQUIRED_KINDS,
    BAD_STATUSES,
    HUMAN_ACTORS,
    KIND_TO_ROLE,
    PRIORITY_RANK,
    SENDER_COMMANDER,
    SENDER_HUMAN,
    Approval,
    Priority,
    Status,
    Task,
    TaskPermissionError,
    TaskStateError,
)
from .registry import REGISTRY

DEFAULT_MAX_ATTEMPTS = 2


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


class TaskCenter:
    def __init__(
        self,
        db: Database,
        clock: Optional[Callable[[], datetime]] = None,
        default_task_cost: float = 2.0,
    ):
        self.db = db
        self.clock = clock or datetime.now
        self.default_task_cost = default_task_cost
        self._id_lock = threading.Lock()

    def now_iso(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    def _next_id(self, table: str, prefix: str) -> str:
        rows = self.db.query_all(
            "SELECT id FROM %s WHERE id LIKE ?" % table, (prefix + "%",)
        )
        max_n = 0
        for row in rows:
            suffix = row["id"][len(prefix):]
            if suffix.isdigit():
                max_n = max(max_n, int(suffix))
        return "%s%03d" % (prefix, max_n + 1)

    def _day_prefix(self, stem: str) -> str:
        return "%s-%s-" % (stem, self.clock().strftime("%Y%m%d"))

    def create_task(
        self,
        *,
        assignee: str,
        kind: str,
        title: str,
        input: Optional[Dict[str, Any]] = None,
        sender: str = SENDER_COMMANDER,
        parent_id: Optional[str] = None,
        symbol: Optional[str] = None,
        priority: str = Priority.NORMAL,
        depends_on: Iterable[str] = (),
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        max_cost_cny: Optional[float] = None,
        approval_id: Optional[str] = None,
    ) -> Task:
        if kind not in KIND_TO_ROLE:
            raise ValueError("未知任务类型: %s" % kind)
        expected = KIND_TO_ROLE[kind]
        if assignee != expected:
            raise TaskPermissionError(
                "任务类型 %s 只能由岗位 %s 执行，不能分配给 %s" % (kind, expected, assignee)
            )
        if assignee not in REGISTRY:
            raise ValueError("未知岗位: %s" % assignee)
        if kind == "risk_review" and sender not in {SENDER_COMMANDER, SENDER_HUMAN}:
            raise TaskPermissionError("风控审查任务只能由总指挥或人工发起，保证独立审查")
        if priority not in PRIORITY_RANK:
            raise ValueError("未知优先级: %s" % priority)

        resolved_deps = list(dict.fromkeys(depends_on))
        for dep in resolved_deps:
            if self.get(dep) is None:
                raise ValueError("依赖任务不存在: %s" % dep)

        if kind in APPROVAL_REQUIRED_KINDS:
            approval = self.get_approval(approval_id) if approval_id else None
            if approval is None or approval.status != "approved" or approval.kind != kind:
                raise TaskPermissionError(
                    "任务类型 %s 需要人工审批通过后才能创建（kind=%s）" % (kind, approval_id)
                )

        now = self.now_iso()
        with self._id_lock:
            task_id = self._next_id("tasks", self._day_prefix("TASK"))
            cost_cap = self.default_task_cost if max_cost_cny is None else float(max_cost_cny)
            self.db.execute(
                """
                INSERT INTO tasks (
                  id, parent_id, sender, assignee, kind, title, symbol, priority, status,
                  depends_on, input, attempts, max_attempts, max_cost_cny, approval_id,
                  created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
                """,
                (
                    task_id, parent_id, sender, assignee, kind, title, symbol, priority,
                    Status.PENDING, _dumps(resolved_deps), _dumps(input or {}),
                    max_attempts, cost_cap, approval_id, now, now,
                ),
            )
        self.add_event(task_id, "created", sender, {
            "assignee": assignee, "kind": kind, "depends_on": resolved_deps,
        })
        return self.require(task_id)

    def require(self, task_id: str) -> Task:
        task = self.get(task_id)
        if task is None:
            raise TaskStateError("任务不存在: %s" % task_id)
        return task

    def get(self, task_id: str) -> Optional[Task]:
        row = self.db.query_one("SELECT * FROM tasks WHERE id = ?", (task_id,))
        return Task.from_row(row) if row else None

    def list_tasks(
        self,
        status: Optional[str] = None,
        assignee: Optional[str] = None,
        parent_id: Optional[str] = None,
        limit: int = 100,
    ) -> List[Task]:
        clauses = []
        params: List[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if assignee:
            clauses.append("assignee = ?")
            params.append(assignee)
        if parent_id:
            clauses.append("parent_id = ?")
            params.append(parent_id)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self.db.query_all(
            "SELECT * FROM tasks%s ORDER BY created_at, id LIMIT ?" % where,
            params + [limit],
        )
        return [Task.from_row(r) for r in rows]

    def deps_done(self, task: Task) -> bool:
        for dep_id in task.depends_on:
            dep = self.get(dep_id)
            if dep is None or dep.status != Status.DONE:
                return False
        return True

    def deps_bad(self, task: Task) -> List[str]:
        bad = []
        for dep_id in task.depends_on:
            dep = self.get(dep_id)
            if dep is not None and dep.status in BAD_STATUSES:
                bad.append(dep_id)
        return bad

    def ready_tasks(self) -> List[Task]:
        rows = self.db.query_all(
            "SELECT * FROM tasks WHERE status = ? ORDER BY created_at, id", (Status.PENDING,)
        )
        ready = []
        for row in rows:
            task = Task.from_row(row)
            if self.deps_done(task):
                ready.append(task)
        ready.sort(key=lambda t: (PRIORITY_RANK.get(t.priority, 9), t.created_at, t.id))
        return ready

    def claim(self, task_id: str, agent_id: str) -> Task:
        task = self.require(task_id)
        if task.status != Status.PENDING:
            raise TaskStateError("任务 %s 状态为 %s，无法领取" % (task_id, task.status))
        if task.assignee != agent_id:
            raise TaskPermissionError("任务 %s 指派给 %s，%s 无权执行" % (task_id, task.assignee, agent_id))
        if not self.deps_done(task):
            raise TaskStateError("任务 %s 的依赖尚未完成" % task_id)
        now = self.now_iso()
        self.db.execute(
            """
            UPDATE tasks SET status = ?, attempts = attempts + 1, started_at = ?,
              updated_at = ?, error = NULL
            WHERE id = ?
            """,
            (Status.IN_PROGRESS, now, now, task_id),
        )
        self.add_event(task_id, "claimed", agent_id, {"attempt": task.attempts + 1})
        return self.require(task_id)

    def complete(
        self,
        task_id: str,
        output: Dict[str, Any],
        cost_cny: float = 0.0,
        tokens_in: int = 0,
        tokens_out: int = 0,
    ) -> Task:
        task = self.require(task_id)
        if task.status != Status.IN_PROGRESS:
            raise TaskStateError("任务 %s 状态为 %s，无法完成" % (task_id, task.status))
        now = self.now_iso()
        self.db.execute(
            """
            UPDATE tasks SET status = ?, output = ?, error = NULL, updated_at = ?,
              finished_at = ?, cost_cny = cost_cny + ?, tokens_in = tokens_in + ?,
              tokens_out = tokens_out + ?
            WHERE id = ?
            """,
            (
                Status.DONE, _dumps(output), now, now,
                float(cost_cny), int(tokens_in), int(tokens_out), task_id,
            ),
        )
        self.add_event(task_id, "completed", task.assignee, {
            "cost_cny": round(cost_cny, 6), "tokens_in": tokens_in, "tokens_out": tokens_out,
        })
        return self.require(task_id)

    def fail(self, task_id: str, error: str, retry: bool = True) -> str:
        task = self.require(task_id)
        if task.status != Status.IN_PROGRESS:
            raise TaskStateError("任务 %s 状态为 %s，无法标记失败" % (task_id, task.status))
        now = self.now_iso()
        next_status = Status.FAILED
        if retry and task.attempts < task.max_attempts:
            next_status = Status.PENDING
        self.db.execute(
            """
            UPDATE tasks SET status = ?, error = ?, updated_at = ?,
              finished_at = CASE WHEN ? = 'failed' THEN ? ELSE finished_at END
            WHERE id = ?
            """,
            (next_status, error, now, next_status, now, task_id),
        )
        self.add_event(task_id, "failed" if next_status == Status.FAILED else "retry_scheduled",
                       task.assignee, {"error": error, "attempts": task.attempts})
        return next_status

    def cancel(self, task_id: str, reason: str, actor: str = SENDER_COMMANDER) -> Task:
        task = self.require(task_id)
        if task.status in {Status.DONE, Status.FAILED, Status.CANCELLED}:
            raise TaskStateError("任务 %s 已处于终态 %s，无法取消" % (task_id, task.status))
        now = self.now_iso()
        self.db.execute(
            "UPDATE tasks SET status = ?, error = ?, updated_at = ?, finished_at = ? WHERE id = ?",
            (Status.CANCELLED, reason, now, now, task_id),
        )
        self.add_event(task_id, "cancelled", actor, {"reason": reason})
        return self.require(task_id)

    def update_input(self, task_id: str, extra: Dict[str, Any]) -> Task:
        task = self.require(task_id)
        if task.status not in {Status.PENDING, Status.AWAITING_APPROVAL}:
            raise TaskStateError("任务 %s 状态为 %s，无法更新输入" % (task_id, task.status))
        merged = dict(task.input)
        merged.update(extra)
        self.db.execute(
            "UPDATE tasks SET input = ?, updated_at = ? WHERE id = ?",
            (_dumps(merged), self.now_iso(), task_id),
        )
        self.add_event(task_id, "input_updated", SENDER_COMMANDER,
                       {"keys": sorted(extra.keys())})
        return self.require(task_id)

    def recover_stale(
        self,
        timeout_minutes: int = 30,
        now: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        now = now or self.clock()
        cutoff = now - timedelta(minutes=timeout_minutes)
        rows = self.db.query_all(
            "SELECT * FROM tasks WHERE status = ?", (Status.IN_PROGRESS,)
        )
        recovered: List[Dict[str, Any]] = []
        now_iso = self.now_iso()
        for row in rows:
            task = Task.from_row(row)
            started_raw = task.started_at or task.updated_at
            try:
                started_dt = datetime.fromisoformat(started_raw)
            except (TypeError, ValueError):
                continue
            if started_dt > cutoff:
                continue
            if task.attempts < task.max_attempts:
                new_status = Status.PENDING
                error = "任务超时，已重新排队（原开始时间 %s）" % started_raw
                self.db.execute(
                    """
                    UPDATE tasks SET status = ?, error = ?, updated_at = ?,
                      started_at = NULL WHERE id = ?
                    """,
                    (new_status, error, now_iso, task.id),
                )
            else:
                new_status = Status.FAILED
                error = "任务超时且达到最大重试次数"
                self.db.execute(
                    """
                    UPDATE tasks SET status = ?, error = ?, updated_at = ?, finished_at = ?
                    WHERE id = ?
                    """,
                    (new_status, error, now_iso, now_iso, task.id),
                )
            self.add_event(task.id, "recovered", SENDER_COMMANDER, {
                "new_status": new_status, "started_at": started_raw,
            })
            recovered.append({
                "task_id": task.id, "new_status": new_status, "started_at": started_raw,
            })
        return recovered

    def add_event(self, task_id: str, event_type: str, actor: Optional[str], payload: Dict[str, Any]) -> None:
        self.db.execute(
            "INSERT INTO task_events (task_id, ts, type, actor, payload) VALUES (?, ?, ?, ?, ?)",
            (task_id, self.now_iso(), event_type, actor, _dumps(payload)),
        )

    def events(self, task_id: str) -> List[Dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM task_events WHERE task_id = ? ORDER BY id", (task_id,)
        )
        return [
            {
                "id": r["id"], "task_id": r["task_id"], "ts": r["ts"], "type": r["type"],
                "actor": r["actor"], "payload": json.loads(r["payload"]),
            }
            for r in rows
        ]

    def save_report(self, task_id: str, agent: str, payload: Dict[str, Any]) -> str:
        with self._id_lock:
            report_id = self._next_id("reports", self._day_prefix("RPT"))
            self.db.execute(
                "INSERT INTO reports (id, task_id, agent, created_at, payload) VALUES (?, ?, ?, ?, ?)",
                (report_id, task_id, agent, self.now_iso(), _dumps(payload)),
            )
        return report_id

    def report_for_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        row = self.db.query_one(
            "SELECT * FROM reports WHERE task_id = ? ORDER BY created_at DESC, id DESC LIMIT 1",
            (task_id,),
        )
        if row is None:
            return None
        return {
            "id": row["id"],
            "task_id": row["task_id"],
            "agent": row["agent"],
            "created_at": row["created_at"],
            "payload": json.loads(row["payload"]),
        }

    def reports_for_task(self, task_id: str) -> List[Dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM reports WHERE task_id = ? ORDER BY created_at, id", (task_id,)
        )
        return [
            {
                "id": r["id"], "task_id": r["task_id"], "agent": r["agent"],
                "created_at": r["created_at"], "payload": json.loads(r["payload"]),
            }
            for r in rows
        ]

    def _context_entry(self, task: Task) -> Dict[str, Any]:
        report = self.report_for_task(task.id)
        return {
            "task_id": task.id,
            "kind": task.kind,
            "assignee": task.assignee,
            "title": task.title,
            "symbol": task.symbol,
            "status": task.status,
            "report": report["payload"] if report else None,
        }

    def dependency_context(self, task: Task) -> List[Dict[str, Any]]:
        entries = []
        for dep_id in task.depends_on:
            dep = self.get(dep_id)
            if dep is not None:
                entries.append(self._context_entry(dep))
        return entries

    def children_context(self, parent_id: str) -> List[Dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM tasks WHERE parent_id = ? ORDER BY created_at, id", (parent_id,)
        )
        return [self._context_entry(Task.from_row(r)) for r in rows]

    def create_approval(
        self,
        kind: str,
        payload: Dict[str, Any],
        requested_by: str = SENDER_COMMANDER,
    ) -> Approval:
        if kind not in APPROVAL_REQUIRED_KINDS:
            raise ValueError("未知审批类型: %s" % kind)
        with self._id_lock:
            approval_id = self._next_id("approvals", self._day_prefix("APR"))
            self.db.execute(
                """
                INSERT INTO approvals (id, kind, requested_by, payload, status, created_at)
                VALUES (?, ?, ?, ?, 'pending', ?)
                """,
                (approval_id, kind, requested_by, _dumps(payload), self.now_iso()),
            )
        return self.get_approval(approval_id)

    def get_approval(self, approval_id: Optional[str]) -> Optional[Approval]:
        if not approval_id:
            return None
        row = self.db.query_one("SELECT * FROM approvals WHERE id = ?", (approval_id,))
        return Approval.from_row(row) if row else None

    def list_approvals(self, status: Optional[str] = None) -> List[Approval]:
        if status:
            rows = self.db.query_all(
                "SELECT * FROM approvals WHERE status = ? ORDER BY created_at, id", (status,)
            )
        else:
            rows = self.db.query_all("SELECT * FROM approvals ORDER BY created_at, id")
        return [Approval.from_row(r) for r in rows]

    def require_approval(
        self,
        task_id: str,
        kind: str,
        payload: Dict[str, Any],
        requested_by: str = SENDER_COMMANDER,
    ) -> Approval:
        task = self.require(task_id)
        if task.status not in {Status.PENDING, Status.IN_PROGRESS}:
            raise TaskStateError("任务 %s 状态为 %s，无法提交审批" % (task_id, task.status))
        approval = self.create_approval(kind, payload, requested_by)
        now = self.now_iso()
        self.db.execute(
            "UPDATE tasks SET status = ?, approval_id = ?, updated_at = ? WHERE id = ?",
            (Status.AWAITING_APPROVAL, approval.id, now, task_id),
        )
        self.add_event(task_id, "approval_requested", requested_by, {
            "approval_id": approval.id, "kind": kind,
        })
        return approval

    def resolve_approval(
        self,
        approval_id: str,
        approved: bool,
        actor: str = SENDER_HUMAN,
        note: str = "",
    ) -> Approval:
        if actor not in HUMAN_ACTORS:
            raise TaskPermissionError("审批只能由人类负责人完成，%s 无权审批" % actor)
        approval = self.get_approval(approval_id)
        if approval is None:
            raise TaskStateError("审批不存在: %s" % approval_id)
        if approval.status != "pending":
            raise TaskStateError("审批 %s 已处理为 %s" % (approval_id, approval.status))
        now = self.now_iso()
        new_status = "approved" if approved else "rejected"
        self.db.execute(
            """
            UPDATE approvals SET status = ?, resolved_at = ?, resolved_by = ?, note = ?
            WHERE id = ?
            """,
            (new_status, now, actor, note, approval_id),
        )
        linked = self.db.query_all(
            "SELECT id, status FROM tasks WHERE approval_id = ?", (approval_id,)
        )
        for row in linked:
            if row["status"] == Status.AWAITING_APPROVAL:
                if approved:
                    self.db.execute(
                        "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
                        (Status.PENDING, now, row["id"]),
                    )
                    self.add_event(row["id"], "approval_granted", actor, {"approval_id": approval_id})
                else:
                    self.db.execute(
                        """
                        UPDATE tasks SET status = ?, error = ?, updated_at = ?, finished_at = ?
                        WHERE id = ?
                        """,
                        (Status.CANCELLED, "审批被拒绝: %s" % note, now, now, row["id"]),
                    )
                    self.add_event(row["id"], "approval_rejected", actor, {
                        "approval_id": approval_id, "note": note,
                    })
        return self.get_approval(approval_id)
