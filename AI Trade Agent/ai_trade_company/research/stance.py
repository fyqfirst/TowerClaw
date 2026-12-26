"""Stance normalization shared by validation and cross-validation."""
from __future__ import annotations

from typing import Any, Optional

VALID_STANCES = ("看多", "看空", "中性", "待定")

_BEARISH_TOKENS = ("看空", "偏空", "做空", "看跌", "空头")
_BULLISH_TOKENS = ("看多", "偏多", "做多", "看涨", "多头")
_NEUTRAL_TOKENS = ("中性", "观望", "震荡", "横盘")
_UNKNOWN_TOKENS = ("待定", "不确定", "无法判断")


def normalize_stance(raw: Any) -> Optional[str]:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text in VALID_STANCES:
        return text
    for token in _BEARISH_TOKENS:
        if token in text:
            return "看空"
    for token in _BULLISH_TOKENS:
        if token in text:
            return "看多"
    for token in _NEUTRAL_TOKENS:
        if token in text:
            return "中性"
    for token in _UNKNOWN_TOKENS:
        if token in text:
            return "待定"
    return None


def extract_stance(payload: Any) -> str:
    if not isinstance(payload, dict):
        return "待定"
    stance = normalize_stance(payload.get("stance"))
    if stance is not None:
        return stance
    text = " ".join(
        str(payload.get(key) or "")
        for key in ("summary", "recommendation", "market_state")
    )
    inferred = normalize_stance(text)
    return inferred if inferred is not None else "待定"
