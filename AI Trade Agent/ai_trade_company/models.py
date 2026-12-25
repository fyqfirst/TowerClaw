"""Domain constants and dataclasses shared across the AI trading company."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


class Status:
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    AWAITING_APPROVAL = "awaiting_approval"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


TERMINAL_STATUSES = {Status.DONE, Status.FAILED, Status.CANCELLED}

BAD_STATUSES = {Status.FAILED, Status.CANCELLED}


class Priority:
    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"


PRIORITY_RANK = {Priority.HIGH: 0, Priority.NORMAL: 1, Priority.LOW: 2}


KIND_TO_ROLE = {
    "news_scan": "news_scanner",
    "market_scan": "market_scanner",
    "data_quality": "data_quality",
    "tech_analysis": "tech_analyst",
    "fundamental_analysis": "fundamental_analyst",
    "macro_analysis": "macro_analyst",
    "strategy_research": "strategy_analyst",
    "trade_plan": "paper_trader",
    "risk_review": "risk_officer",
    "backtest": "backtester",
    "review": "reviewer",
    "cycle_synthesis": "commander",
    "event_research": "strategy_analyst",
    "live_trade": "paper_trader",
    "real_account_link": "paper_trader",
    "risk_limit_change": "risk_officer",
    "strategy_rule_change": "strategy_analyst",
    "paid_data_add": "commander",
    "budget_change": "commander",
}

APPROVAL_REQUIRED_KINDS = {
    "live_trade",
    "real_account_link",
    "risk_limit_change",
    "strategy_rule_change",
    "paid_data_add",
    "budget_change",
}

APPROVAL_KIND_LABELS = {
    "live_trade": "接入实盘自动下单",
    "real_account_link": "接入真实交易账户",
    "risk_limit_change": "修改风险限制",
    "strategy_rule_change": "修改策略核心规则",
    "paid_data_add": "增加付费数据接口",
    "budget_change": "修改模型/数据预算上限",
}

HUMAN_ACTORS = {"human", "owner"}

SENDER_COMMANDER = "commander"
SENDER_HUMAN = "human"


class TaskStateError(RuntimeError):
    pass


class TaskPermissionError(PermissionError):
    pass


@dataclass
class Task:
    id: str
    parent_id: Optional[str]
    sender: str
    assignee: str
    kind: str
    title: str
    symbol: Optional[str]
    priority: str
    status: str
    depends_on: List[str]
    input: Dict[str, Any]
    output: Optional[Dict[str, Any]]
    error: Optional[str]
    attempts: int
    max_attempts: int
    cost_cny: float
    tokens_in: int
    tokens_out: int
    max_cost_cny: float
    approval_id: Optional[str]
    created_at: str
    updated_at: str
    started_at: Optional[str]
    finished_at: Optional[str]

    @classmethod
    def from_row(cls, row) -> "Task":
        def _load(raw):
            if raw is None:
                return None
            return json.loads(raw)

        return cls(
            id=row["id"],
            parent_id=row["parent_id"],
            sender=row["sender"],
            assignee=row["assignee"],
            kind=row["kind"],
            title=row["title"],
            symbol=row["symbol"],
            priority=row["priority"],
            status=row["status"],
            depends_on=json.loads(row["depends_on"]),
            input=json.loads(row["input"]),
            output=_load(row["output"]),
            error=row["error"],
            attempts=row["attempts"],
            max_attempts=row["max_attempts"],
            cost_cny=row["cost_cny"],
            tokens_in=row["tokens_in"],
            tokens_out=row["tokens_out"],
            max_cost_cny=row["max_cost_cny"],
            approval_id=row["approval_id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
        )


@dataclass
class Approval:
    id: str
    kind: str
    requested_by: str
    payload: Dict[str, Any]
    status: str
    created_at: str
    resolved_at: Optional[str] = None
    resolved_by: Optional[str] = None
    note: Optional[str] = None

    @classmethod
    def from_row(cls, row) -> "Approval":
        return cls(
            id=row["id"],
            kind=row["kind"],
            requested_by=row["requested_by"],
            payload=json.loads(row["payload"]),
            status=row["status"],
            created_at=row["created_at"],
            resolved_at=row["resolved_at"],
            resolved_by=row["resolved_by"],
            note=row["note"],
        )


@dataclass
class GatewayResponse:
    content: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost_cny: float
    latency_ms: int = 0
