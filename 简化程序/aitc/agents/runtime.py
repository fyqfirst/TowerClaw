"""Agent runtime: deterministic stub or live model execution with audit + budget logging."""
from __future__ import annotations

import hashlib
import sqlite3
import time
import uuid
from typing import Any, Dict, List

from ..audit import append_audit
from ..config import load_agents
from ..util import canonical_json, now_iso, parse_json
from .gateway import BudgetExceeded, Gateway, GatewayError
from .prompts import PROMPTS, PROMPT_VERSION


def parse_json_content(content: str) -> Dict[str, Any]:
    text = (content or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        parsed = parse_json(text, None)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        parsed = parse_json(text[start:end + 1], None)
        if isinstance(parsed, dict):
            return parsed
    return {"summary": text[:2000]}


def round_to_tick(price: float, tick: float) -> float:
    if not tick:
        return round(price, 4)
    return round(round(price / tick) * tick, 4)


def derive_levels(snapshot: Dict[str, Any], direction: str, tick: float = 0.0) -> Dict[str, float]:
    close = float(snapshot["close"])
    atr_abs = float(snapshot.get("atr_pct") or 0.015) * close
    if direction == "short":
        entry = close
        stop = close + 1.5 * atr_abs
        target = close - 2.5 * atr_abs
    else:
        entry = close
        stop = close - 1.5 * atr_abs
        target = close + 2.5 * atr_abs
    if tick:
        entry, stop, target = round_to_tick(entry, tick), round_to_tick(stop, tick), round_to_tick(target, tick)
    return {"entry": entry, "stop": stop, "target": target}


# ---------------- deterministic stub builders ----------------
def _stub_intel(ctx: Dict[str, Any]) -> Dict[str, Any]:
    snap = ctx["snapshot"]
    return {
        "summary": (
            f"{snap['name']} {snap['contract_id']} 最新收盘 {snap['close']}，"
            f"5日变动 {(snap['roc5'] or 0) * 100:.2f}%，20日变动 {(snap['roc20'] or 0) * 100:.2f}%，"
            f"成交量变化 {snap['volume_change'] * 100:.1f}%，持仓变化 {snap['oi_change'] * 100:.1f}%，"
            f"市场状态 {snap['regime']}。"
        ),
        "evidence": ctx.get("evidence", []),
        "data_gaps": ["现货基差与库存数据未接入（离线合成行情）", "海外对应品种联动数据未接入"],
        "next_checks": ["核验现货升贴水与库存变化", "核验海外相关品种与汇率"],
        "confidence": 0.55,
    }


def _stub_market(ctx: Dict[str, Any]) -> Dict[str, Any]:
    snap = ctx["snapshot"]
    score = float(snap["score"])
    stance = "看多" if snap["bias"] == "偏多" else "看空"
    if score < 55:
        stance = "待定"
    conf = max(0.30, min(0.85, 0.45 + (score - 50) / 200.0 + (0.05 if snap["regime"].startswith("trend") else 0.0)))
    sign = 1 if snap["bias"] == "偏多" else -1
    atr_abs = snap["atr_pct"] * snap["close"]
    return {
        "summary": f"{snap['name']} 市场状态 {snap['regime']}，多周期结构 {snap['bias']}，评分 {score}。",
        "market_state": snap["regime"],
        "stance": stance,
        "evidence": ctx.get("evidence", []),
        "bull_case": [f"趋势与动量同向，价格相对均线结构偏{'强' if sign > 0 else '弱'}"],
        "bear_case": [f"波动率 {snap['atr_pct'] * 100:.2f}%，若跌破 {round(snap['close'] - sign * 1.5 * atr_abs, 2)} 结构失效"],
        "scenarios": [
            {"name": "趋势延续", "probability": round(conf, 2), "condition": f"收盘维持{'强势' if sign > 0 else '弱势'}结构"},
            {"name": "震荡/反转", "probability": round(1 - conf, 2), "condition": "反向突破关键均线或波动率显著放大"},
        ],
        "invalidates_if": [f"收盘穿越 {round(snap['close'] - sign * 1.5 * atr_abs, 2)} 或市场状态转为高波动"],
        "data_gaps": ["缺少现货基差验证"],
        "next_checks": ["跟踪量价仓是否持续同向"],
        "confidence": round(conf, 2),
    }


def _stub_strategy(ctx: Dict[str, Any]) -> Dict[str, Any]:
    snap = ctx["snapshot"]
    comp = (ctx.get("validation") or {}).get("comparison", {})
    d = comp.get("D_ai_composite", {}).get("full", {})
    d_oos = comp.get("D_ai_composite", {}).get("out_of_sample", {})
    a_oos = comp.get("A_dual_ma", {}).get("out_of_sample", {})
    diff = float(d_oos.get("total_return", 0.0)) - float(a_oos.get("total_return", 0.0))
    conf = max(0.30, min(0.85, 0.55 + diff * 5.0))
    return {
        "summary": (
            f"D AI 独立复合信号历史收益 {d.get('total_return', 0) * 100:.2f}%，"
            f"样本外 {d_oos.get('total_return', 0) * 100:.2f}%（基准 A 样本外 {a_oos.get('total_return', 0) * 100:.2f}%），"
            f"最大回撤 {d.get('max_drawdown', 0) * 100:.2f}%，交易 {d.get('trades', 0)} 次。"
        ),
        "logic": "趋势(20/60均线) + 动量(5日ROC) + 量仓确认；高波动过滤",
        "params": {"trend": "sma20/60", "momentum": "roc5", "confirm": "volume+oi"},
        "entry": f"当前价 {snap['close']} 附近，避免追单",
        "exit": "止损或目标位触发 / 结构失效",
        "invalidates_if": ["样本外优势消失", "波动率超过 3% 过滤阈值", "成本翻倍后收益为负"],
        "validation_summary": {
            "D_full_return": d.get("total_return"), "D_oos_return": d_oos.get("total_return"),
            "A_oos_return": a_oos.get("total_return"), "D_max_drawdown": d.get("max_drawdown"),
        },
        "risks": ["历史回测不作为唯一依据", "需前向模拟持续验证"],
        "confidence": round(conf, 2),
    }


def _stub_redteam(ctx: Dict[str, Any]) -> Dict[str, Any]:
    snap = ctx["snapshot"]
    score = float(snap["score"])
    atr_pct = float(snap["atr_pct"])
    if snap["regime"] == "high_vol" or atr_pct > 0.03:
        verdict = "否决"
    elif score >= 75 and atr_pct <= 0.03:
        verdict = "有条件放行"
    elif score >= 58 and atr_pct <= 0.03:
        verdict = "暂缓"
    else:
        verdict = "否决"
    sign = 1 if snap["bias"] == "偏多" else -1
    atr_abs = atr_pct * snap["close"]
    counter = [
        {"claim": f"ATR 波动率 {atr_pct * 100:.2f}%，放大后止损易被扫", "source": "行情数据 " + str(snap.get("data_version")), "as_of": snap.get("ts")},
        {"claim": "当前为离线合成行情，缺少现货/库存与海外联动验证", "source": "数据引擎", "as_of": snap.get("ts")},
    ]
    if snap["regime"] == "range":
        counter.append({"claim": "市场状态为震荡，趋势延续性待确认", "source": "市场状态识别", "as_of": snap.get("ts")})
    return {
        "verdict": verdict,
        "summary": f"反方结论：{verdict}",
        "counter_evidence": counter,
        "logic_gaps": ["海外宏观与产业传导未完全验证"],
        "data_quality_issues": ["合成行情仅用于流程验证，不代表真实市场"],
        "invalidates_if": [f"收盘穿越 {round(snap['close'] - sign * 1.5 * atr_abs, 2)}"],
        "required_conditions": ["不追涨杀跌，回撤至区间内入场", "严格执行止损", "数据缺口补齐前控制仓位"],
        "confidence": 0.55,
    }


def _stub_ceo(ctx: Dict[str, Any]) -> Dict[str, Any]:
    snap = ctx["snapshot"]
    reports = ctx.get("reports", {})
    red = (reports.get("redteam") or {}).get("verdict", "暂缓")
    mconf = float((reports.get("market") or {}).get("confidence", 0.5))
    sconf = float((reports.get("strategy") or {}).get("confidence", 0.5))
    rconf = float((reports.get("redteam") or {}).get("confidence", 0.5))
    conf = round((mconf + sconf + rconf) / 3.0, 2)
    allow = red in ("放行", "有条件放行") and conf >= 0.55 and float(snap["score"]) >= 58
    if allow:
        decision = "long" if snap["bias"] == "偏多" else "short"
        reason = (
            f"评分 {snap['score']}，市场状态 {snap['regime']}，方向 {snap['bias']}；"
            f"策略样本外验证与反方条件（{red}）均已满足，登记预测后进入模拟交易。"
        )
        return {"decision": decision, "confidence": conf, "reason": reason,
                "invalidate_condition": "收盘穿越止损位或市场状态转为高波动", "no_trade_reason": ""}
    no_trade_reason = f"反方结论 {red}，综合置信度 {conf}，证据不足以支持新开仓，选择观望/不交易。"
    return {"decision": "wait" if float(snap["score"]) >= 55 else "no_trade", "confidence": conf,
            "reason": "证据不足或反方要求暂缓，保留观察。", "invalidate_condition": "",
            "no_trade_reason": no_trade_reason}


def _stub_ops(ctx: Dict[str, Any]) -> Dict[str, Any]:
    inner = ctx.get("context") if isinstance(ctx.get("context"), dict) else {}
    state = ctx.get("account_state") or inner.get("account") or {}
    pred = ctx.get("predictions") or inner.get("predictions") or {}
    return {
        "summary": f"模拟权益 {state.get('equity')}，可用 {state.get('available')}，保证金占用 {state.get('margin_used')}；当日预测 {pred.get('total', 0)} 条。",
        "attribution": {"by_strategy": {}, "by_instrument": {}, "by_market_state": {}},
        "prediction_accuracy": pred,
        "lessons": ["样本量不足，暂不做策略失效判断", "继续观察预测账本前向表现"],
        "strategy_health_notes": ["D 策略样本外优势不稳定，需持续前向验证"],
        "improvement_proposals": ["接入真实行情与现货/库存数据源", "扩充前向观察样本后评估策略降级阈值"],
        "confidence": 0.5,
    }


STUB_BUILDERS = {
    "intel": _stub_intel, "market": _stub_market, "strategy": _stub_strategy,
    "redteam": _stub_redteam, "ceo": _stub_ceo, "ops": _stub_ops,
}


class AgentRuntime:
    def __init__(self, conn: sqlite3.Connection, runtime: Dict[str, Any], mode: str | None = None):
        self.conn = conn
        self.runtime = runtime
        self.gateway = Gateway(conn, runtime)
        if mode in ("live", "stub"):
            self.gateway.mode = mode
        self.agents = load_agents()

    @property
    def mode(self) -> str:
        return self.gateway.mode

    def run(self, agent_id: str, context: Dict[str, Any], task_id: str | None = None) -> Dict[str, Any]:
        started = time.time()
        spec = self.agents.get(agent_id, {"tier": "low", "version": "3.2.0"})
        report: Dict[str, Any]
        meta = {"mode": self.mode, "model": "stub-deterministic", "tokens_in": 0, "tokens_out": 0,
                "cost_cny": 0.0, "fallback": None}
        if self.gateway.mode == "live":
            messages = [
                {"role": "system", "content": PROMPTS[agent_id]},
                {"role": "user", "content": "任务上下文(JSON)：\n" + canonical_json(context)},
            ]
            try:
                resp = self.gateway.complete(agent_id, spec["tier"], messages)
                report = parse_json_content(resp["content"])
                meta.update({"mode": "live", "model": resp["model"], "tokens_in": resp["tokens_in"],
                             "tokens_out": resp["tokens_out"], "cost_cny": resp["cost_cny"]})
            except (GatewayError, BudgetExceeded) as exc:
                report = STUB_BUILDERS[agent_id](context)
                meta["fallback"] = str(exc)
        else:
            report = STUB_BUILDERS[agent_id](context)

        duration_ms = int((time.time() - started) * 1000)
        run_id = "RUN-" + uuid.uuid4().hex[:10].upper()
        digest = hashlib.sha256(canonical_json(context).encode()).hexdigest()[:16]
        self.conn.execute(
            "INSERT INTO agent_runs (id, task_id, agent_id, model, prompt_version, agent_version, input_digest, output_json, "
            "tokens_in, tokens_out, cost_cny, duration_ms, status, started_at, ended_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, task_id, agent_id, meta["model"], PROMPT_VERSION, spec.get("version", "3.2.0"), digest,
             canonical_json(report), meta["tokens_in"], meta["tokens_out"], meta["cost_cny"], duration_ms,
             "succeeded", now_iso(), now_iso()),
        )
        self.conn.commit()
        append_audit(self.conn, "agent", f"{agent_id} 运行完成", run_id,
                     {"model": meta["model"], "mode": meta["mode"], "cost_cny": meta["cost_cny"], "fallback": meta["fallback"]})
        return {"report": report, "meta": meta, "run_id": run_id}
