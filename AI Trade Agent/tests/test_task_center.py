from __future__ import annotations

import unittest
from datetime import datetime

from ai_trade_company.models import Priority, Status, TaskPermissionError, TaskStateError
from tests.helpers import FixedClock, build_env


class TestTaskCenter(unittest.TestCase):
    def setUp(self):
        self.clock = FixedClock(datetime(2026, 12, 25, 8, 0))
        self.env = build_env(clock=self.clock)
        self.tc = self.env["tc"]

    def _news_task(self, **kwargs):
        defaults = dict(assignee="news_scanner", kind="news_scan", title="资讯扫描")
        defaults.update(kwargs)
        return self.tc.create_task(**defaults)

    def test_lifecycle_ids_and_events(self):
        task = self._news_task()
        self.assertEqual(task.id, "TASK-20261225-001")
        self.assertEqual(task.status, Status.PENDING)

        self.tc.claim(task.id, "news_scanner")
        self.assertEqual(self.tc.require(task.id).status, Status.IN_PROGRESS)

        self.tc.complete(task.id, {"summary": "ok"})
        done = self.tc.require(task.id)
        self.assertEqual(done.status, Status.DONE)
        self.assertEqual(done.attempts, 1)
        self.assertEqual(done.output, {"summary": "ok"})

        types = [e["type"] for e in self.tc.events(task.id)]
        self.assertEqual(types, ["created", "claimed", "completed"])

        report_id = self.tc.save_report(task.id, "news_scanner", {"data": {"summary": "ok"}})
        self.assertEqual(report_id, "RPT-20261225-001")
        self.assertEqual(self.tc.report_for_task(task.id)["agent"], "news_scanner")

    def test_wrong_assignee_rejected(self):
        with self.assertRaises(TaskPermissionError):
            self.tc.create_task(assignee="market_scanner", kind="news_scan", title="错配")
        task = self._news_task()
        with self.assertRaises(TaskPermissionError):
            self.tc.claim(task.id, "market_scanner")

    def test_dependencies_are_enforced(self):
        news = self._news_task()
        quality = self.tc.create_task(
            assignee="data_quality",
            kind="data_quality",
            title="数据质量",
            depends_on=[news.id],
        )
        self.assertEqual([t.id for t in self.tc.ready_tasks()], [news.id])
        with self.assertRaises(TaskStateError):
            self.tc.claim(quality.id, "data_quality")

        self.tc.claim(news.id, "news_scanner")
        self.tc.complete(news.id, {"summary": "news done"})
        self.assertEqual([t.id for t in self.tc.ready_tasks()], [quality.id])

        self.tc.claim(quality.id, "data_quality")
        ctx = self.tc.dependency_context(self.tc.require(quality.id))
        self.assertEqual(len(ctx), 1)
        self.assertEqual(ctx[0]["task_id"], news.id)
        self.assertEqual(ctx[0]["status"], Status.DONE)

    def test_retry_then_final_failure(self):
        task = self._news_task(max_attempts=2)
        self.tc.claim(task.id, "news_scanner")
        status = self.tc.fail(task.id, "timeout", retry=True)
        self.assertEqual(status, Status.PENDING)

        self.tc.claim(task.id, "news_scanner")
        status = self.tc.fail(task.id, "timeout", retry=True)
        self.assertEqual(status, Status.FAILED)
        final = self.tc.require(task.id)
        self.assertEqual(final.status, Status.FAILED)
        self.assertEqual(final.attempts, 2)
        self.assertEqual(final.error, "timeout")

    def test_risk_review_sender_must_be_commander_or_human(self):
        for bad_sender in ("paper_trader", "strategy_analyst", "risk_officer"):
            with self.assertRaises(TaskPermissionError):
                self.tc.create_task(
                    assignee="risk_officer",
                    kind="risk_review",
                    title="越权风控",
                    sender=bad_sender,
                )
        task = self.tc.create_task(
            assignee="risk_officer",
            kind="risk_review",
            title="独立风控",
            sender="commander",
        )
        self.assertEqual(task.assignee, "risk_officer")

    def test_sensitive_kinds_need_human_approval(self):
        with self.assertRaises(TaskPermissionError):
            self.tc.create_task(assignee="risk_officer", kind="risk_limit_change", title="改风控")

        approval = self.tc.create_approval(
            "risk_limit_change", {"from": "2%", "to": "5%"}, requested_by="commander"
        )
        with self.assertRaises(TaskPermissionError):
            self.tc.resolve_approval(approval.id, approved=True, actor="commander")
        self.assertEqual(self.tc.get_approval(approval.id).status, "pending")

        self.tc.resolve_approval(approval.id, approved=True, actor="human", note="同意")
        task = self.tc.create_task(
            assignee="risk_officer",
            kind="risk_limit_change",
            title="改风控",
            approval_id=approval.id,
        )
        self.assertEqual(task.approval_id, approval.id)

        rejected = self.tc.create_approval("budget_change", {"to": 2000})
        self.tc.resolve_approval(rejected.id, approved=False, actor="human", note="不批")
        with self.assertRaises(TaskPermissionError):
            self.tc.create_task(
                assignee="commander",
                kind="budget_change",
                title="加预算",
                approval_id=rejected.id,
            )

    def test_task_level_approval_flow(self):
        task = self._news_task()
        approval = self.tc.require_approval(task.id, "paid_data_add", {"vendor": "x"})
        self.assertEqual(self.tc.require(task.id).status, Status.AWAITING_APPROVAL)
        with self.assertRaises(TaskStateError):
            self.tc.claim(task.id, "news_scanner")

        self.tc.resolve_approval(approval.id, approved=True, actor="owner")
        self.assertEqual(self.tc.require(task.id).status, Status.PENDING)
        self.tc.claim(task.id, "news_scanner")

        second = self._news_task(priority=Priority.HIGH)
        approval2 = self.tc.require_approval(second.id, "paid_data_add", {"vendor": "y"})
        self.tc.resolve_approval(approval2.id, approved=False, actor="human", note="不需要")
        rejected_task = self.tc.require(second.id)
        self.assertEqual(rejected_task.status, Status.CANCELLED)
        self.assertIn("审批被拒绝", rejected_task.error)

    def test_ai_cannot_approve(self):
        approval = self.tc.create_approval("live_trade", {"account": "华联期货模拟"})
        with self.assertRaises(TaskPermissionError):
            self.tc.resolve_approval(approval.id, approved=True, actor="commander")


if __name__ == "__main__":
    unittest.main()
