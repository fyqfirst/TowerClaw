"""Deterministic delivery-standard validation for structured agent reports."""
from __future__ import annotations

from typing import Any, Dict, List

from .stance import normalize_stance

RISK_VERDICTS = ("approve", "reject", "needs_more_evidence")
TRADE_DIRECTIONS = ("long", "short", "wait")


def _non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _non_empty_list(value: Any) -> bool:
    return isinstance(value, list) and any(bool(item) for item in value)


class _Collector:
    def __init__(self) -> None:
        self.issues: List[Dict[str, str]] = []

    def crit(self, message: str) -> None:
        self.issues.append({"level": "critical", "message": message})

    def warn(self, message: str) -> None:
        self.issues.append({"level": "warning", "message": message})

    def require_str(self, payload: Dict[str, Any], key: str) -> None:
        if not _non_empty_str(payload.get(key)):
            self.crit("缺少或为空: %s" % key)

    def require_list(self, payload: Dict[str, Any], key: str) -> None:
        if not isinstance(payload.get(key), list):
            self.crit("%s 必须是列表" % key)

    def result(self) -> Dict[str, Any]:
        critical = sum(1 for i in self.issues if i["level"] == "critical")
        warning = len(self.issues) - critical
        score = max(0.0, round(1.0 - 0.25 * critical - 0.05 * warning, 4))
        return {"ok": critical == 0, "score": score, "issues": list(self.issues),
                "critical_count": critical, "warning_count": warning}


def _check_evidence(c: _Collector, payload: Dict[str, Any]) -> None:
    evidence = payload.get("evidence")
    if not isinstance(evidence, list) or not evidence:
        c.crit("evidence 必须是非空列表")
        return
    for index, item in enumerate(evidence):
        if not isinstance(item, dict):
            c.crit("evidence[%d] 必须是对象（含 claim/source/as_of）" % index)
            continue
        for key in ("claim", "source", "as_of"):
            if not _non_empty_str(item.get(key)):
                c.crit("evidence[%d] 缺少 %s" % (index, key))


def _check_scenarios(c: _Collector, payload: Dict[str, Any]) -> None:
    scenarios = payload.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        c.crit("scenarios 必须是非空列表")
        return
    probabilities: List[float] = []
    for index, scenario in enumerate(scenarios):
        if not isinstance(scenario, dict):
            c.crit("scenarios[%d] 必须是对象" % index)
            continue
        if not _non_empty_str(scenario.get("name")):
            c.crit("scenarios[%d] 缺少 name" % index)
        if not _non_empty_str(scenario.get("condition")):
            c.crit("scenarios[%d] 缺少 condition" % index)
        probability = scenario.get("probability")
        if (
            not isinstance(probability, (int, float))
            or isinstance(probability, bool)
            or not (0.0 <= float(probability) <= 1.0)
        ):
            c.crit("scenarios[%d].probability 必须是 0-1 的数字" % index)
        else:
            probabilities.append(float(probability))
    if probabilities and abs(sum(probabilities) - 1.0) > 0.25:
        c.warn("scenarios 概率之和为 %.2f，偏离1较大" % sum(probabilities))


def _validate_research(
    c: _Collector,
    payload: Dict[str, Any],
    require_recommendation: bool = False,
    require_disagreements: bool = False,
) -> None:
    c.require_str(payload, "summary")
    c.require_str(payload, "market_state")
    _check_evidence(c, payload)
    for key in ("bull_case", "bear_case", "invalidates_if"):
        if not _non_empty_list(payload.get(key)):
            c.crit("%s 必须是非空列表" % key)
    _check_scenarios(c, payload)
    if not isinstance(payload.get("data_gaps"), list):
        c.warn("data_gaps 应为列表")
    if not isinstance(payload.get("next_checks"), list):
        c.warn("next_checks 应为列表")
    confidence = payload.get("confidence")
    if (
        not isinstance(confidence, (int, float))
        or isinstance(confidence, bool)
        or not (0.0 <= float(confidence) <= 1.0)
    ):
        c.crit("confidence 必须是 0-1 的数字")
    if normalize_stance(payload.get("stance")) is None:
        c.crit("stance 必须是 看多/看空/中性/待定 之一")
    if require_recommendation and not _non_empty_str(payload.get("recommendation")):
        c.crit("缺少 recommendation")
    if require_disagreements and not isinstance(payload.get("disagreements"), list):
        c.crit("disagreements 必须是列表（可为空数组）")


def validate_report(kind: str, payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        return {
            "ok": False,
            "score": 0.0,
            "issues": [{"level": "critical", "message": "报告不是 JSON 对象"}],
            "critical_count": 1,
            "warning_count": 0,
        }
    c = _Collector()

    if kind in ("tech_analysis", "fundamental_analysis", "macro_analysis"):
        _validate_research(c, payload)
    elif kind in ("strategy_research", "event_research"):
        _validate_research(c, payload, require_recommendation=True,
                           require_disagreements=True)
    elif kind == "market_scan":
        c.require_str(payload, "summary")
        c.require_list(payload, "anomalies")
        c.require_list(payload, "items")
    elif kind == "news_scan":
        c.require_str(payload, "summary")
        c.require_list(payload, "items")
        c.require_list(payload, "anomalies")
        c.require_list(payload, "high_priority_events")
    elif kind == "data_quality":
        c.require_str(payload, "summary")
        c.require_list(payload, "checks")
        c.require_list(payload, "quality_issues")
        if not isinstance(payload.get("usable"), bool):
            c.crit("usable 必须是布尔值")
    elif kind == "risk_review":
        c.require_str(payload, "summary")
        if payload.get("verdict") not in RISK_VERDICTS:
            c.crit("verdict 必须是 approve/reject/needs_more_evidence 之一")
        _check_evidence(c, payload)
        c.require_list(payload, "risks")
    elif kind == "cycle_synthesis":
        c.require_str(payload, "summary")
        c.require_list(payload, "consensus")
        c.require_list(payload, "disagreements")
        _check_evidence(c, payload)
        _check_scenarios(c, payload)
        c.require_list(payload, "risks")
        c.require_list(payload, "open_questions")
        c.require_str(payload, "recommendation")
    elif kind == "trade_plan":
        c.require_str(payload, "summary")
        plan = payload.get("plan")
        if not isinstance(plan, dict):
            c.crit("plan 必须是对象")
        elif plan.get("direction") not in TRADE_DIRECTIONS:
            c.crit("plan.direction 必须是 long/short/wait 之一")
        c.require_list(payload, "conditions")
        c.require_list(payload, "risk_notes")
        c.require_list(payload, "data_gaps")
    elif kind == "backtest":
        c.require_str(payload, "summary")
        c.require_list(payload, "checks")
        c.require_list(payload, "evidence")
        c.require_list(payload, "issues")
        c.require_list(payload, "next_checks")
        if not isinstance(payload.get("stats"), dict):
            c.crit("stats 必须是对象")
    elif kind == "review":
        c.require_str(payload, "summary")
        c.require_list(payload, "prediction_vs_actual")
        c.require_list(payload, "lessons")
        c.require_list(payload, "adjustments")
        c.require_list(payload, "evidence")
    else:
        c.warn("未定义校验规则的报告类型: %s" % kind)

    return c.result()
