"""Deterministic cross-validation across research reports of one symbol."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .stance import extract_stance

UPSTREAM_KINDS = ("tech_analysis", "fundamental_analysis", "macro_analysis")


def _non_empty_list(value: Any) -> bool:
    return isinstance(value, list) and any(bool(item) for item in value)


def cross_check_symbol(symbol: str, reports_by_kind: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    reports = {k: v for k, v in (reports_by_kind or {}).items() if isinstance(v, dict)}
    upstream: Dict[str, str] = {}
    for kind in UPSTREAM_KINDS:
        if kind in reports:
            upstream[kind] = extract_stance(reports[kind])

    strategy_payload = reports.get("strategy_research")
    strategy_stance: Optional[str] = None
    if strategy_payload is not None:
        strategy_stance = extract_stance(strategy_payload)

    risk_payload = reports.get("risk_review")
    risk_verdict: Optional[str] = None
    if isinstance(risk_payload, dict):
        verdict = risk_payload.get("verdict")
        risk_verdict = str(verdict) if verdict is not None else None

    conflicts: List[Dict[str, Any]] = []
    checks: List[Dict[str, Any]] = []

    non_neutral = {k: v for k, v in upstream.items() if v in ("看多", "看空")}
    distinct = set(non_neutral.values())
    upstream_disagreement = len(distinct) > 1

    if upstream_disagreement:
        conflicts.append({
            "type": "upstream_disagreement",
            "detail": "上游研究员观点分歧: "
                      + ", ".join("%s=%s" % item for item in upstream.items()),
        })
        declared = strategy_payload.get("disagreements") if strategy_payload else None
        if strategy_payload is not None and not _non_empty_list(declared):
            conflicts.append({
                "type": "disagreement_not_declared",
                "detail": "上游存在多空分歧，但策略研究未在 disagreements 中披露",
            })

    if strategy_stance in ("看多", "看空") and non_neutral:
        bullish = sum(1 for v in non_neutral.values() if v == "看多")
        bearish = sum(1 for v in non_neutral.values() if v == "看空")
        majority = "看多" if bullish > bearish else ("看空" if bearish > bullish else None)
        if majority and strategy_stance != majority:
            conflicts.append({
                "type": "strategy_against_majority",
                "detail": "策略观点 %s 与上游多数派 %s 不一致" % (strategy_stance, majority),
            })

    if strategy_payload is not None:
        has_invalidates = _non_empty_list(strategy_payload.get("invalidates_if"))
        checks.append({
            "name": "invalidates_if",
            "ok": has_invalidates,
            "detail": "策略研究已给出失效条件" if has_invalidates else "策略研究缺少失效条件",
        })
        if not has_invalidates:
            conflicts.append({
                "type": "missing_invalidation",
                "detail": "策略研究未给出可验证的失效条件",
            })

    if risk_verdict == "reject":
        conflicts.append({"type": "risk_rejected", "detail": "独立风控审查结论为拒绝"})
    elif risk_verdict == "needs_more_evidence":
        conflicts.append({"type": "risk_needs_evidence", "detail": "独立风控要求补充证据"})

    if risk_verdict == "reject":
        status = "risk_rejected"
    elif risk_verdict == "needs_more_evidence":
        status = "needs_evidence"
    elif conflicts:
        status = "conflict"
    else:
        status = "consistent"

    return {
        "symbol": symbol,
        "upstream_stances": upstream,
        "strategy_stance": strategy_stance,
        "risk_verdict": risk_verdict,
        "conflicts": conflicts,
        "checks": checks,
        "status": status,
    }
