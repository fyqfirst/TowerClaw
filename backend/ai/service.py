"""DeepSeek LLM layer + research report generation (V1.5).

- Calls DeepSeek only when DEEPSEEK_API_KEY is configured.
- Budget guard (daily / monthly) persisted in SQLite.
- Falls back to a deterministic rule-based report when unavailable / over budget / error.
- Reports are research-assist only and never investment advice.
"""
from __future__ import annotations

import os
import time
from typing import Optional

DAILY_LIMIT = 5.0
MONTHLY_LIMIT = 100.0
PRICE_IN_PER_CHAR = 0.000002
PRICE_OUT_PER_CHAR = 0.000008
DEFAULT_MODEL = "deepseek-reasoner"
DEFAULT_BASE_URL = "https://api.deepseek.com"


class LLMError(Exception):
    pass


class DeepSeekClient:
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None,
                 model: str = DEFAULT_MODEL, timeout: float = 30.0):
        self.api_key = api_key if api_key is not None else os.environ.get("DEEPSEEK_API_KEY", "")
        self.base_url = (base_url or os.environ.get("DEEPSEEK_BASE_URL", DEFAULT_BASE_URL)).rstrip("/")
        self.model = model
        self.timeout = timeout

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def chat(self, system: str, prompt: str) -> dict:
        if not self.api_key:
            raise LLMError("未配置 DEEPSEEK_API_KEY")
        try:
            import httpx
            payload = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
                "stream": False,
            }
            r = httpx.post(
                self.base_url + "/chat/completions",
                headers={"Authorization": "Bearer " + self.api_key, "Content-Type": "application/json"},
                json=payload, timeout=self.timeout,
            )
            r.raise_for_status()
            data = r.json()
            text = data["choices"][0]["message"]["content"]
            usage = data.get("usage") or {}
            return {"text": text, "tokens": int(usage.get("total_tokens") or 0),
                    "model": data.get("model") or self.model}
        except LLMError:
            raise
        except Exception as e:  # network / auth / parse
            raise LLMError("DeepSeek 调用失败: %s" % e)


def estimate_cost(prompt: str, completion: str) -> float:
    return round(len(prompt) * PRICE_IN_PER_CHAR + len(completion) * PRICE_OUT_PER_CHAR, 6)


def _rule_report(inst, an: dict, pr: dict) -> str:
    lines = [
        "# %s（%s）研究简报（模拟）" % (inst.name, inst.code),
        "",
        "> 本报告基于模拟数据与规则引擎生成，仅用于研究与流程演示，不构成投资建议。",
        "",
        "## 结论",
        "- 综合评分：多头 %s / 空头 %s" % (an["long_score"], an["short_score"]),
        "- 方向：%s ｜ 结论：%s ｜ 置信度：%s ｜ 数据充分性：%s" % (
            an["direction"], an["conclusion"], an["confidence"], an["sufficiency"]),
        "- 说明：%s" % an["conclusion_note"],
        "",
        "## 六维依据",
    ]
    for k, v in an["rationale"].items():
        lines.append("- **%s**：%s" % (k, v))
    lines += ["", "## 正反论证"]
    for pos, neg in an["pairs"]:
        lines.append("- 支持：%s" % pos)
        lines.append("  反向：%s" % neg)
    lines += ["", "## 判断失效条件"]
    for x in an["invalidations"]:
        lines.append("- %s" % x)
    plan = pr["plan"]
    lines += [
        "",
        "## 统一交易计划（%s）" % plan["version"],
        "- 方向：%s ｜ 入场：%s ｜ 止损：%s ｜ 目标1：%s ｜ 目标2：%s" % (
            plan["dir"], plan["entry"], plan["stop"], plan["target1"], plan["target2"]),
        "- 预估盈亏比：%.2f ｜ 最长持仓：%s 天" % (plan["rr"], plan["max_hold_days"]),
        "- 建议手数：%s（瓶颈：%s）；总保证金 ¥%.0f；总风险 ¥%.0f" % (
            pr["final_lots"], pr["binding"], pr["total_margin"], pr["total_risk"]),
        "- 风控结果：%s" % ("通过" if pr["passed"] else "拦截（仅观察）"),
        "",
        "## 风险提示",
        "- 止损不能保证在极端行情下按预期价格成交；信号需充分验证。",
        "- 宏观 / 事件 / 数据源异常均可能使结论失效，需持续跟踪。",
    ]
    return "\n".join(lines)


SYSTEM_PROMPT = (
    "你是期货研究助理助手，仅提供研究辅助，不构成投资建议。"
    "只能依据给定证据与数据总结，禁止编造数据或新增未提供的结论。"
    "用中文 Markdown 输出，必须包含：结论与置信度、六维依据、正反论证、失效条件、统一交易计划、风险提示。"
)


def _prompt(inst, an: dict, pr: dict) -> str:
    import json
    payload = {
        "instrument": {"code": inst.code, "name": inst.name, "sector": inst.sector, "contract": inst.contract},
        "analysis": {
            "long_score": an["long_score"], "short_score": an["short_score"],
            "direction": an["direction"], "conclusion": an["conclusion"],
            "confidence": an["confidence"], "sufficiency": an["sufficiency"],
            "rationale": an["rationale"], "pairs": an["pairs"],
            "invalidations": an["invalidations"], "evidence": an["evidence"],
        },
        "plan": {
            "version": pr["plan"]["version"], "dir": pr["plan"]["dir"],
            "entry": pr["plan"]["entry"], "stop": pr["plan"]["stop"],
            "target1": pr["plan"]["target1"], "target2": pr["plan"]["target2"],
            "rr": pr["plan"]["rr"], "final_lots": pr["final_lots"],
            "binding": pr["binding"], "passed": pr["passed"],
        },
        "note": "以上数据均为模拟数据（analysis-v1.5 / plan-v1）",
    }
    return "请基于以下结构化研究数据生成研究简报（不要编造数据）：\n" + json.dumps(payload, ensure_ascii=False)


class AiService:
    def __init__(self, state, client=None):
        self.state = state
        self.client = client or DeepSeekClient()
        self._init()

    def _init(self):
        with self.state.lock:
            self.state.conn.executescript(
                "CREATE TABLE IF NOT EXISTS ai_usage (day TEXT PRIMARY KEY, cost REAL);"
                "CREATE TABLE IF NOT EXISTS reports ("
                " id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT, code TEXT, source TEXT,"
                " model TEXT, snapshot TEXT, content TEXT);"
            )
            self.state.conn.commit()

    def _today(self) -> str:
        return time.strftime("%Y-%m-%d")

    def _month(self) -> str:
        return time.strftime("%Y-%m")

    def spend(self) -> dict:
        today, month = self._today(), self._month()
        trow = self.state.conn.execute("SELECT cost FROM ai_usage WHERE day=?", (today,)).fetchone()
        today_spend = float(trow["cost"]) if trow else 0.0
        mrow = self.state.conn.execute(
            "SELECT COALESCE(SUM(cost),0) AS s FROM ai_usage WHERE day>=? AND day<=?",
            (month + "-01", month + "-31")).fetchone()
        month_spend = float(mrow["s"]) if mrow else 0.0
        return {"today": round(today_spend, 4), "month": round(month_spend, 4),
                "day_limit": DAILY_LIMIT, "month_limit": MONTHLY_LIMIT,
                "remaining_today": round(max(0.0, DAILY_LIMIT - today_spend), 4)}

    def _record_cost(self, cost: float) -> None:
        today = self._today()
        with self.state.lock:
            row = self.state.conn.execute("SELECT cost FROM ai_usage WHERE day=?", (today,)).fetchone()
            new = (float(row["cost"]) if row else 0.0) + cost
            self.state.conn.execute(
                "INSERT INTO ai_usage(day,cost) VALUES(?,?) ON CONFLICT(day) DO UPDATE SET cost=excluded.cost",
                (today, new))
            self.state.conn.commit()

    def status(self) -> dict:
        return {
            "provider": "deepseek",
            "model": self.client.model,
            "available": self.client.available,
            "base_url_configured": bool(self.client.base_url),
            "budget": self.spend(),
            "fallback": "rule-based report",
            "note": "未配置 DEEPSEEK_API_KEY 时自动使用规则兜底报告（不调用外部模型）",
        }

    def generate_report(self, code: str) -> dict:
        inst = self.state.instrument(code)
        an = self.state.analysis(code)
        pr = self.state.plan(code)
        system, prompt = SYSTEM_PROMPT, _prompt(inst, an, pr)

        budget = self.spend()
        budget_ok = budget["today"] < DAILY_LIMIT and budget["month"] < MONTHLY_LIMIT
        source, model, tokens, cost, error = "rule-fallback", "rule-engine", 0, 0.0, ""
        content = ""
        if self.client.available and budget_ok:
            try:
                resp = self.client.chat(system, prompt)
                content = str(resp.get("text") or "")
                if not content.strip():
                    raise LLMError("模型返回空内容")
                source, model = "deepseek", str(resp.get("model") or self.client.model)
                tokens = int(resp.get("tokens") or 0)
                cost = estimate_cost(prompt, content)
                self._record_cost(cost)
                self.state._audit("AI 报告", "%s %s · deepseek · 估算成本 ¥%.4f" % (inst.name, inst.code, cost))
            except LLMError as e:
                error = str(e)
                content = _rule_report(inst, an, pr)
        else:
            if not self.client.available:
                error = "未配置 DEEPSEEK_API_KEY，使用规则兜底报告"
            else:
                error = "超出 AI 预算上限，降级为规则兜底报告"
            content = _rule_report(inst, an, pr)

        snapshot = (an.get("meta") or {}).get("snapshot", "")
        with self.state.lock:
            cur = self.state.conn.execute(
                "INSERT INTO reports(time,code,source,model,snapshot,content) VALUES(?,?,?,?,?,?)",
                (time.strftime("%H:%M:%S"), inst.code, source, model, snapshot, content))
            rid = cur.lastrowid
            self.state.conn.commit()
        return {
            "id": rid, "code": inst.code, "name": inst.name,
            "source": source, "model": model, "tokens": tokens, "cost": cost,
            "snapshot": snapshot, "error": error, "content": content,
            "budget": self.spend(), "data_status": "模拟",
            "disclaimer": "研究辅助，不构成投资建议；数据为模拟数据。",
        }

    def latest_reports(self, code: str, limit: int = 5) -> list:
        rows = self.state.conn.execute(
            "SELECT id,time,code,source,model,snapshot,content FROM reports WHERE code=? ORDER BY id DESC LIMIT ?",
            (code.upper(), limit)).fetchall()
        return [dict(r) for r in rows]
