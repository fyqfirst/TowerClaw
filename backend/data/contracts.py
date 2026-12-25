"""Contract master data (V1.5, example rules).

Main-contract rule: first active delivery month whose example last trading day
(15th of delivery month) is at least 45 days after the reference date. This is
an example rule; production must use the exchange contract calendar and real
listing / last-trading-day data.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Dict, List

EXCHANGE_OF: Dict[str, str] = {
    "RB": "SHFE", "CU": "SHFE", "AU": "SHFE", "AG": "SHFE", "HC": "SHFE",
    "AL": "SHFE", "ZN": "SHFE", "NI": "SHFE", "RU": "SHFE",
    "I": "DCE", "JM": "DCE", "J": "DCE", "M": "DCE", "P": "DCE", "Y": "DCE", "LH": "DCE",
    "SA": "CZCE", "MA": "CZCE", "TA": "CZCE", "SR": "CZCE", "FG": "CZCE", "CF": "CZCE", "AP": "CZCE",
    "SC": "INE",
    "IF": "CFFEX", "T": "CFFEX",
}

_ALL = list(range(1, 13))
PRODUCT_MONTHS: Dict[str, List[int]] = {
    "RB": [1, 5, 10], "CU": _ALL, "I": [1, 5, 9], "SC": _ALL, "JM": [1, 5, 9],
    "SA": [1, 5, 9], "MA": [1, 5, 9], "M": [1, 3, 5, 7, 8, 9, 11, 12],
    "AU": [2, 4, 6, 8, 10, 12], "AG": [2, 4, 6, 8, 10, 12], "J": [1, 5, 9],
    "TA": [1, 5, 9], "P": [1, 5, 9], "HC": [1, 5, 10], "SR": [1, 5, 9],
    "AL": _ALL, "FG": [1, 5, 9], "Y": [1, 5, 9], "ZN": _ALL, "CF": [1, 5, 9],
    "RU": [1, 5, 9], "NI": _ALL, "IF": _ALL, "AP": [1, 5, 10],
    "LH": [1, 3, 5, 7, 9, 11], "T": [3, 6, 9, 12],
}

MIN_DAYS_AHEAD = 45
RULE_NOTE = "最后交易日为示例规则（交割月 15 日）；正式版接入交易所日历与合约主数据"


@dataclass
class Contract:
    code: str
    product: str
    exchange: str
    delivery_month: str  # YYYY-MM
    list_date: str       # YYYY-MM-DD（示例）
    last_trading_day: str
    roll_date: str
    is_main: bool
    note: str = RULE_NOTE


def _add_months(year: int, month: int, delta: int):
    total = year * 12 + (month - 1) + delta
    return total // 12, total % 12 + 1


def _month_iter(ref_date: date, months_ahead: int = 24):
    y, m = ref_date.year, ref_date.month
    for k in range(months_ahead):
        yy, mm = _add_months(y, m, k)
        yield yy, mm


def _last_trading_day(year: int, month: int) -> date:
    return date(year, month, 15)


def contract_chain(product: str, ref_date: date, limit: int = 6, months_ahead: int = 24) -> List[Contract]:
    product = product.upper()
    if product not in EXCHANGE_OF:
        raise KeyError("未知品种: %s" % product)
    active = sorted(PRODUCT_MONTHS[product])
    cutoff = date.fromordinal(ref_date.toordinal() + MIN_DAYS_AHEAD)
    out: List[Contract] = []
    for yy, mm in _month_iter(ref_date, months_ahead):
        if mm not in active:
            continue
        ltd = _last_trading_day(yy, mm)
        if ltd < cutoff:
            continue
        ly, lm = _add_months(yy, mm, -12)
        ry, rm = _add_months(yy, mm, -1)
        out.append(Contract(
            code="%s%02d%02d" % (product, yy % 100, mm),
            product=product,
            exchange=EXCHANGE_OF[product],
            delivery_month="%04d-%02d" % (yy, mm),
            list_date="%04d-%02d-01（示例）" % (ly, lm),
            last_trading_day=ltd.isoformat() + "（示例）",
            roll_date="%04d-%02d-01" % (ry, rm),
            is_main=(len(out) == 0),
        ))
        if len(out) >= limit:
            break
    return out


def main_contract(product: str, ref_date: date) -> Contract:
    chain = contract_chain(product, ref_date, limit=1)
    if not chain:
        raise ValueError("无法确定主力合约: %s" % product)
    return chain[0]


def main_contract_code(product: str, ref_date: date) -> str:
    return main_contract(product, ref_date).code
