"""Agent runtime: turns a claimed task into a structured report through the model gateway."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from .gateway import BudgetExceeded, Gateway, GatewayError
from .models import GatewayResponse, Status, Task
from .registry import REGISTRY, AgentSpec
from .research.validator import validate_report
from .task_center import TaskCenter

OUTPUT_RULES = (
    "\n\n输出要求：只输出一个 JSON 对象，不要使用 Markdown 代码块或任何额外解释。"
    "必须包含以下字段：%s。"
    "所有重要结论都必须给出证据或来源；没有数据时写入 data_gaps，禁止编造行情、资讯或统计数据；"
    "预测必须写成带条件的情景，不得写成确定事实。"
)


def parse_json_report(content: str) -> Dict[str, Any]:
    text = (content or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except (ValueError, TypeError):
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(text[start:end + 1])
            if isinstance(parsed, dict):
                return parsed
        except (ValueError, TypeError):
            pass
    return {"summary": text[:4000]}


class Agent:
    def __init__(self, spec: AgentSpec, tc: TaskCenter, gateway: Gateway):
        self.spec = spec
        self.tc = tc
        self.gateway = gateway

    def build_messages(self, task: Task) -> List[Dict[str, str]]:
        if task.kind == "cycle_synthesis":
            upstream = self.tc.children_context(task.id)
        else:
            upstream = self.tc.dependency_context(task)
        user_payload = {
            "ROLE": self.spec.id,
            "task_id": task.id,
            "kind": task.kind,
            "title": task.title,
            "symbol": task.symbol,
            "instructions": task.input,
            "upstream_reports": upstream,
        }
        system = self.spec.prompt + (OUTPUT_RULES % ", ".join(self.spec.outputs))
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False, default=str)},
        ]

    def run(self, task_id: str) -> Dict[str, Any]:
        task = self.tc.claim(task_id, self.spec.id)
        remaining = task.max_cost_cny - task.cost_cny
        if remaining <= 1e-9:
            status = self.tc.fail(task.id, "任务预算已耗尽", retry=False)
            return {"task_id": task.id, "agent": self.spec.id, "status": status,
                    "error": "任务预算已耗尽"}

        try:
            response = self.gateway.complete(
                self.build_messages(task),
                tier=self.spec.tier,
                task_id=task.id,
                max_cost_cny=remaining,
            )
        except BudgetExceeded as exc:
            status = self.tc.fail(task.id, str(exc), retry=False)
            return {"task_id": task.id, "agent": self.spec.id, "status": status, "error": str(exc)}
        except GatewayError as exc:
            status = self.tc.fail(task.id, str(exc), retry=True)
            return {"task_id": task.id, "agent": self.spec.id, "status": status, "error": str(exc)}
        except Exception as exc:
            status = self.tc.fail(task.id, str(exc), retry=True)
            return {"task_id": task.id, "agent": self.spec.id, "status": status, "error": str(exc)}

        data = parse_json_report(response.content)
        validation = validate_report(task.kind, data)
        if not validation["ok"]:
            critical = [
                issue["message"] for issue in validation["issues"]
                if issue["level"] == "critical"
            ]
            error = "研究报告未通过交付标准校验: " + "; ".join(critical[:5])
            status = self.tc.fail(task.id, error, retry=True)
            return {
                "task_id": task.id, "agent": self.spec.id, "status": status,
                "error": error, "validation": validation,
            }
        missing = [key for key in self.spec.outputs if key not in data]
        completeness = round(
            (len(self.spec.outputs) - len(missing)) / len(self.spec.outputs), 4
        ) if self.spec.outputs else 1.0
        report = {
            "agent": self.spec.id,
            "role": self.spec.title,
            "task_id": task.id,
            "kind": task.kind,
            "symbol": task.symbol,
            "provider": response.provider,
            "model": response.model,
            "completeness": completeness,
            "missing_keys": missing,
            "validation": validation,
            "data": data,
        }
        try:
            report_id = self.tc.save_report(task.id, self.spec.id, report)
            self.tc.complete(
                task.id,
                {"report_id": report_id, "data": data, "completeness": completeness,
                 "model": response.model,
                 "validation": {"ok": validation["ok"], "score": validation["score"]}},
                cost_cny=response.cost_cny,
                tokens_in=response.prompt_tokens,
                tokens_out=response.completion_tokens,
            )
        except Exception as exc:
            status = self.tc.fail(task.id, str(exc), retry=False)
            return {"task_id": task.id, "agent": self.spec.id, "status": status, "error": str(exc)}

        return {
            "task_id": task.id,
            "agent": self.spec.id,
            "status": Status.DONE,
            "report_id": report_id,
            "report": report,
            "cost_cny": response.cost_cny,
            "tokens_in": response.prompt_tokens,
            "tokens_out": response.completion_tokens,
        }


def build_agents(tc: TaskCenter, gateway: Gateway) -> Dict[str, Agent]:
    return {role_id: Agent(spec, tc, gateway) for role_id, spec in REGISTRY.items()}
