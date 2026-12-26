"""Model gateway: per-tier routing, multi-provider support, cost ledger and hard budget guard."""
from __future__ import annotations

import json
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx

from .config import CNY_PER_MTOK, Settings
from .db import Database
from .models import GatewayResponse


class GatewayError(RuntimeError):
    pass


class BudgetExceeded(RuntimeError):
    pass


def estimate_text_tokens(text: str) -> int:
    return max(1, (len(text) + 1) // 2)


def estimate_messages_tokens(messages: List[Dict[str, str]]) -> int:
    return sum(estimate_text_tokens(str(m.get("content", ""))) + 8 for m in messages) + 16


def price_for(model: str, prices: Dict[str, Tuple[float, float]]) -> Tuple[float, float]:
    key = model.strip()
    if key in prices:
        return prices[key]
    if key.startswith("local:") or key.startswith("local") or key.startswith("mock"):
        return (0.0, 0.0)
    for name, price in prices.items():
        if key.startswith(name):
            return price
    return prices.get("deepseek-chat", (2.0, 3.0))


def compute_cost(model: str, prompt_tokens: int, completion_tokens: int,
                 prices: Optional[Dict[str, Tuple[float, float]]] = None) -> float:
    price_in, price_out = price_for(model, prices or CNY_PER_MTOK)
    return round(
        prompt_tokens * price_in / 1_000_000.0 + completion_tokens * price_out / 1_000_000.0, 6
    )


UNIVERSAL_MOCK_KEYS: Dict[str, Any] = {
    "summary": "mock 报告",
    "items": [{"title": "mock 信息项", "source": "mock", "published_at": "mock"}],
    "anomalies": [],
    "affected_symbols": [],
    "high_priority_events": [],
    "checks": [],
    "quality_issues": [],
    "usable": True,
    "market_state": "mock 市场状态",
    "stance": "中性",
    "evidence": [{"claim": "mock 证据", "source": "mock", "as_of": "mock"}],
    "bull_case": ["mock 多头理由"],
    "bear_case": ["mock 空头理由"],
    "scenarios": [{"name": "基准", "probability": 1.0, "condition": "mock"}],
    "invalidates_if": ["mock 失效条件"],
    "data_gaps": ["mock 数据缺失（无真实数据源接入）"],
    "next_checks": ["mock 后续验证"],
    "confidence": 0.5,
    "recommendation": "mock 建议：继续观察",
    "plan": {"symbol": "MOCK", "direction": "wait", "entry": None, "stop": None, "target": None},
    "conditions": [],
    "risk_notes": ["mock 风险提示"],
    "verdict": "approve",
    "risks": [],
    "stats": {},
    "issues": [],
    "consensus": ["mock 共识"],
    "disagreements": [],
    "open_questions": ["mock 待确认事项"],
    "pending_approvals": [],
    "prediction_vs_actual": [{"symbol": "mock", "result": "mock 预测与实际对比"}],
    "lessons": ["mock 经验：需持续跟踪验证"],
    "adjustments": ["mock 建议：需人工验证后再落地"],
}


def _detect_role(user_text: str) -> str:
    try:
        parsed = json.loads(user_text)
        if isinstance(parsed, dict):
            role = parsed.get("ROLE") or parsed.get("role")
            if role:
                return str(role)
    except (ValueError, TypeError):
        pass
    if "ROLE:" in user_text:
        return user_text.split("ROLE:", 1)[1].split()[0].strip('"', ",")
    return "unknown"


def mock_report_for(messages: List[Dict[str, str]]) -> Dict[str, Any]:
    user_text = "\n".join(str(m.get("content", "")) for m in messages if m.get("role") == "user")
    role = _detect_role(user_text)
    payload = dict(UNIVERSAL_MOCK_KEYS)
    payload["summary"] = "mock 报告（role=%s）" % role
    payload["role"] = role
    return payload


class MockProvider:
    """Deterministic provider for tests and dry runs. Zero cost."""

    def __init__(self, responder: Optional[Callable[[List[Dict[str, str]]], Dict[str, Any]]] = None):
        self.responder = responder

    def complete(self, model: str, messages: List[Dict[str, str]], max_tokens: int = 1024):
        payload = self.responder(messages) if self.responder else mock_report_for(messages)
        content = json.dumps(payload, ensure_ascii=False)
        return content, estimate_messages_tokens(messages), estimate_text_tokens(content)


class OpenAICompatProvider:
    """OpenAI-compatible chat completions provider (DeepSeek, local Ollama, etc.)."""

    def __init__(self, base_url: str, api_key: str, timeout: float = 90.0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def complete(self, model: str, messages: List[Dict[str, str]], max_tokens: int = 1024):
        if not self.api_key:
            raise GatewayError("未配置模型 API Key")
        url = self.base_url + "/chat/completions"
        body = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.2,
            "stream": False,
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    url, headers={"Authorization": "Bearer %s" % self.api_key}, json=body
                )
        except httpx.HTTPError as exc:
            raise GatewayError("模型请求失败: %s" % exc) from exc
        if resp.status_code >= 400:
            raise GatewayError("模型接口返回 HTTP %s: %s" % (resp.status_code, resp.text[:200]))
        try:
            data = resp.json()
            content = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError) as exc:
            raise GatewayError("模型响应格式异常: %s" % exc) from exc
        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or estimate_messages_tokens(messages))
        completion_tokens = int(usage.get("completion_tokens") or estimate_text_tokens(content))
        return content, prompt_tokens, completion_tokens


class Gateway:
    def __init__(
        self,
        db: Database,
        settings: Settings,
        providers: Optional[Dict[str, Any]] = None,
        prices: Optional[Dict[str, Tuple[float, float]]] = None,
        clock: Optional[Callable[[], datetime]] = None,
    ):
        self.db = db
        self.settings = settings
        self.prices = prices or CNY_PER_MTOK
        self.clock = clock or datetime.now
        self.providers = providers if providers is not None else self._build_providers()

    def _build_providers(self) -> Dict[str, Any]:
        s = self.settings
        return {
            "mock": MockProvider(),
            "deepseek": OpenAICompatProvider(s.deepseek_base_url, s.deepseek_api_key),
            "local": OpenAICompatProvider(s.local_base_url, s.local_api_key),
        }

    def route_for(self, tier: str) -> Tuple[str, str]:
        s = self.settings
        if s.provider == "mock":
            return "mock", "mock"
        if s.provider == "local":
            return "local", s.local_model
        model = {
            "light": s.model_light,
            "standard": s.model_standard,
            "deep": s.model_deep,
        }.get(tier, s.model_standard)
        if model.startswith("local:"):
            return "local", model.split(":", 1)[1]
        if model.startswith("mock"):
            return "mock", model
        return "deepseek", model

    def month_key(self, when: Optional[datetime] = None) -> str:
        return (when or self.clock()).strftime("%Y-%m")

    def month_spend(self, month: str) -> float:
        row = self.db.query_one(
            "SELECT COALESCE(SUM(cost_cny), 0) AS spent FROM llm_calls WHERE month = ?", (month,)
        )
        return float(row["spent"]) if row else 0.0

    def day_key(self, when: Optional[datetime] = None) -> str:
        return (when or self.clock()).strftime("%Y-%m-%d")

    def day_spend(self, day: str) -> float:
        row = self.db.query_one(
            "SELECT COALESCE(SUM(cost_cny), 0) AS spent FROM llm_calls WHERE ts LIKE ?",
            (day + "%",),
        )
        return float(row["spent"]) if row else 0.0

    def budget_status(self) -> Dict[str, Any]:
        month = self.month_key()
        budget = float(self.settings.monthly_budget_cny)
        spent = round(self.month_spend(month), 4)
        calls_row = self.db.query_one(
            "SELECT COUNT(*) AS n FROM llm_calls WHERE month = ?", (month,)
        )
        ratio = (spent / budget) if budget > 0 else 1.0
        day = self.day_key()
        daily_budget = float(getattr(self.settings, "daily_budget_cny", 0.0) or 0.0)
        return {
            "month": month,
            "budget_cny": budget,
            "spent_cny": spent,
            "remaining_cny": round(max(0.0, budget - spent), 4),
            "calls": int(calls_row["n"]) if calls_row else 0,
            "ratio": round(ratio, 4),
            "warn": ratio >= self.settings.warn_ratio,
            "day": day,
            "day_budget_cny": daily_budget,
            "day_spent_cny": round(self.day_spend(day), 4),
        }

    def complete(
        self,
        messages: List[Dict[str, str]],
        *,
        tier: str = "standard",
        task_id: Optional[str] = None,
        max_tokens: Optional[int] = None,
        max_cost_cny: Optional[float] = None,
    ) -> GatewayResponse:
        provider_name, model = self.route_for(tier)
        provider = self.providers.get(provider_name)
        if provider is None:
            raise GatewayError("未注册模型提供方: %s" % provider_name)
        max_tokens = max_tokens or self.settings.max_tokens_default
        est_prompt = estimate_messages_tokens(messages)
        est_cost = compute_cost(model, est_prompt, max_tokens, self.prices)
        month = self.month_key()
        spent = self.month_spend(month)
        budget = float(self.settings.monthly_budget_cny)
        if spent + est_cost > budget:
            raise BudgetExceeded(
                "月预算不足: 已用 %.2f / 上限 %.2f 元（本次预计 %.4f 元）"
                % (spent, budget, est_cost)
            )
        daily_budget = float(getattr(self.settings, "daily_budget_cny", 0.0) or 0.0)
        if daily_budget > 0:
            day_spent = self.day_spend(self.day_key())
            if day_spent + est_cost > daily_budget:
                raise BudgetExceeded(
                    "日预算不足: 今日已用 %.2f / 上限 %.2f 元（本次预计 %.4f 元）"
                    % (day_spent, daily_budget, est_cost)
                )
        if max_cost_cny is not None and est_cost > max_cost_cny:
            raise BudgetExceeded(
                "任务预算不足: 预计 %.4f 元 > 任务剩余上限 %.4f 元" % (est_cost, max_cost_cny)
            )

        started = time.time()
        try:
            content, prompt_tokens, completion_tokens = provider.complete(
                model, messages, max_tokens=max_tokens
            )
        except Exception as exc:
            latency = int((time.time() - started) * 1000)
            self._record(month, task_id, provider_name, model, 0, 0, 0.0, latency, False, str(exc))
            if isinstance(exc, GatewayError):
                raise
            raise GatewayError("模型调用异常: %s" % exc) from exc

        latency = int((time.time() - started) * 1000)
        cost = compute_cost(model, prompt_tokens, completion_tokens, self.prices)
        self._record(month, task_id, provider_name, model, prompt_tokens, completion_tokens,
                     cost, latency, True, None)
        return GatewayResponse(
            content=content,
            provider=provider_name,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_cny=cost,
            latency_ms=latency,
        )

    def _record(
        self,
        month: str,
        task_id: Optional[str],
        provider: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_cny: float,
        latency_ms: int,
        ok: bool,
        error: Optional[str],
    ) -> None:
        self.db.execute(
            """
            INSERT INTO llm_calls (
              ts, month, task_id, provider, model, prompt_tokens, completion_tokens,
              cost_cny, latency_ms, ok, error
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                self.now_iso(), month, task_id, provider, model, prompt_tokens,
                completion_tokens, cost_cny, latency_ms, 1 if ok else 0, error,
            ),
        )

    def now_iso(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    def recent_calls(self, limit: int = 20) -> List[Dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM llm_calls ORDER BY id DESC LIMIT ?", (limit,)
        )
        return [dict(r) for r in rows]
