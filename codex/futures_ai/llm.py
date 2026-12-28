"""OpenAI-compatible LLM client (internal Qwen gateway).

Hermes uses the model only for narrative/summarisation. All prices, lots,
risk amounts, PnL and review statistics MUST come from Python services; the
model receives evidence and must not compute numbers.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import httpx

from . import config as C


def status() -> Dict[str, Any]:
    s = C.llm_settings()
    mode = s.get("mode") or "auto"
    configured = bool(s.get("api_key")) and mode != "off"
    return {
        "configured": configured,
        "mode": mode,
        "base_url": s.get("base_url"),
        "model": s.get("model"),
        "heavy_model": s.get("heavy_model"),
        "degraded": not configured,
    }


def _endpoint(base_url: str) -> str:
    b = (base_url or "").rstrip("/")
    if b.endswith("/v1"):
        return b + "/chat/completions"
    return b + "/v1/chat/completions"


def chat(
    messages: List[Dict[str, str]],
    model: Optional[str] = None,
    max_tokens: int = 800,
    temperature: float = 0.2,
    timeout: float = 25.0,
) -> Dict[str, Any]:
    """Return {ok, text, model, error, degraded}."""
    s = C.llm_settings()
    if (s.get("mode") or "auto") == "off" or not s.get("api_key"):
        return {"ok": False, "text": None, "model": model or s.get("model"), "error": "LLM 未配置或已关闭", "degraded": True}
    use_model = model or s.get("model")
    try:
        r = httpx.post(
            _endpoint(s.get("base_url") or ""),
            headers={"Authorization": "Bearer %s" % s.get("api_key"), "Content-Type": "application/json"},
            json={"model": use_model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens},
            timeout=timeout,
        )
        r.raise_for_status()
        data = r.json()
        text = data["choices"][0]["message"]["content"]
        return {"ok": True, "text": text, "model": data.get("model") or use_model, "error": None, "degraded": False}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "text": None, "model": use_model, "error": "%s: %s" % (type(e).__name__, e), "degraded": True}
