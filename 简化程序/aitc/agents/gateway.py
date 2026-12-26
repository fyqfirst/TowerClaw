"""Model gateway: DeepSeek live mode or deterministic stub mode."""
from __future__ import annotations

import os
import sqlite3
import time
from typing import Any, Dict, List

import httpx

from ..budget import BudgetExceeded, enforce_budget, record_spend
from ..config import model_mode


class GatewayError(RuntimeError):
    pass


class Gateway:
    def __init__(self, conn: sqlite3.Connection, runtime: Dict[str, Any]):
        self.conn = conn
        self.runtime = runtime
        self.mode = model_mode(runtime)

    def model_for(self, tier: str) -> str:
        cfg = self.runtime["model"]
        return cfg["model_high"] if tier == "high" else cfg["model_low"]

    def complete(self, agent_id: str, tier: str, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        if self.mode == "stub":
            raise GatewayError("stub mode does not call a live model")
        enforce_budget(self.conn, self.runtime)
        cfg = self.runtime["model"]
        key = os.environ.get("DEEPSEEK_API_KEY")
        if not key:
            raise GatewayError("DEEPSEEK_API_KEY is not configured")
        model = self.model_for(tier)
        url = cfg["base_url"].rstrip("/") + "/chat/completions"
        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        started = time.time()
        last_err: Exception | None = None
        for attempt in range(2):
            try:
                resp = httpx.post(
                    url,
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json=payload,
                    timeout=float(cfg.get("timeout_s", 60)),
                )
                if resp.status_code >= 400:
                    raise GatewayError(f"model http {resp.status_code}: {resp.text[:300]}")
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                usage = data.get("usage", {})
                tin = int(usage.get("prompt_tokens", 0))
                tout = int(usage.get("completion_tokens", 0))
                cost = (tin / 1000.0) * float(cfg["price_in_cny_per_1k"]) + (tout / 1000.0) * float(cfg["price_out_cny_per_1k"])
                record_spend(self.conn, scope="agent", scope_key=agent_id, tokens_in=tin, tokens_out=tout,
                             cost_cny=cost, category="model")
                return {"content": content, "model": model, "tokens_in": tin, "tokens_out": tout,
                        "cost_cny": round(cost, 6), "mode": "live", "duration_ms": int((time.time() - started) * 1000)}
            except (httpx.HTTPError, GatewayError, KeyError, ValueError) as exc:
                last_err = exc
                time.sleep(1.0 + attempt)
        raise GatewayError(str(last_err) if last_err else "model call failed")
