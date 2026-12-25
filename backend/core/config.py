"""Config + validation. Mirrors prototype V1.5 DEFAULT_CONFIG / CFG_RULES."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple


@dataclass
class Config:
    equity: float = 50000.0
    risk_budget_pct: float = 1.6
    stop_pct: float = 1.8
    max_margin_pct: float = 60.0
    max_contracts: int = 6
    max_total_lots: int = 8
    max_single_lots: int = 3
    sector_cap_pct: float = 40.0
    broker_buffer: float = 0.03
    fee_rate: float = 0.0001
    slippage_rate: float = 0.0001


# key: (min, max, message)
CFG_RULES = {
    "equity": (1000.0, 10_000_000.0, "账户权益必须大于 0（建议 1–5 万）"),
    "risk_budget_pct": (0.1, 5.0, "单笔风险预算需在 0.1%–5%"),
    "stop_pct": (0.2, 10.0, "止损距离需在 0.2%–10%"),
    "max_margin_pct": (5.0, 100.0, "最大保证金占用需在 5%–100%"),
    "max_contracts": (1.0, 20.0, "最大持仓合约数需为 1–20 的整数"),
    "max_total_lots": (1.0, 40.0, "最大总持仓手数需为 1–40 的整数"),
    "max_single_lots": (1.0, 20.0, "单品种最大手数需为 1–20 的整数"),
    "sector_cap_pct": (5.0, 100.0, "板块集中度需在 5%–100%"),
    "broker_buffer": (0.0, 0.5, "券商保证金缓冲需在 0–50%"),
    "fee_rate": (0.0, 0.01, "手续费率需在 0–1%"),
    "slippage_rate": (0.0, 0.01, "滑点率需在 0–1%"),
}
INT_KEYS = {"max_contracts", "max_total_lots", "max_single_lots"}


def validate_config_value(key: str, value) -> Tuple[bool, str]:
    """Return (ok, message). Invalid values must be rejected by caller."""
    if key not in CFG_RULES:
        return True, ""
    lo, hi, msg = CFG_RULES[key]
    if value is None:
        return False, "请输入有效数字"
    try:
        num = float(value)
    except (TypeError, ValueError):
        return False, "请输入有效数字"
    if key in INT_KEYS and not float(num).is_integer():
        return False, msg
    if num < lo or num > hi:
        return False, msg
    return True, ""
