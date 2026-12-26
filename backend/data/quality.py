"""Data quality evaluation with a uniform status vocabulary (V1.5).

Vocab: 模拟 / 已连接 / 正常 / 延迟 / 部分缺失 / 异常 / 未接入 / 断开.
Distinguishes "interface connected" from "data itself is valid".
"""
from __future__ import annotations

STATUS_VOCAB = ["模拟", "已连接", "正常", "延迟", "部分缺失", "异常", "未接入", "断开"]


def evaluate_source(
    *,
    configured: bool = True,
    connected: bool = True,
    simulated: bool = False,
    error: bool = False,
    latency_ms: float = 0.0,
    latency_limit_ms: float = 3000.0,
    missing_ratio: float = 0.0,
    age_sec: float = 0.0,
    max_age_sec: float = 60.0,
) -> dict:
    """Evaluate a data source and return {status, reasons}."""
    if simulated:
        return {"status": "模拟", "reasons": ["模拟数据源（非真实行情 / 资讯）"]}
    if not configured:
        return {"status": "未接入", "reasons": ["未配置数据源"]}
    if not connected:
        return {"status": "断开", "reasons": ["接口连接中断"]}
    if error:
        return {"status": "异常", "reasons": ["数据校验失败"]}
    if missing_ratio >= 0.5:
        return {"status": "异常", "reasons": ["缺失比例过高（>=50%）"]}

    reasons = []
    if missing_ratio > 0:
        reasons.append("部分品种 / 字段缺失")
    if latency_ms > latency_limit_ms:
        reasons.append("延迟超阈值")
    if age_sec > max_age_sec:
        reasons.append("数据更新超时")
    if reasons:
        status = "部分缺失" if missing_ratio > 0 else "延迟"
        return {"status": status, "reasons": reasons}
    return {"status": "正常", "reasons": ["连接正常且数据有效"]}


def connection_status(*, configured: bool, connected: bool) -> str:
    """Interface-only status: is the connection up (does not judge data validity)."""
    if not configured:
        return "未接入"
    return "已连接" if connected else "断开"
