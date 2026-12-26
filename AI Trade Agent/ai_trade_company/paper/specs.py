"""Contract multiplier / margin rate specs for deterministic paper trading."""
from __future__ import annotations

from typing import Any, Dict

from ..intel.universe import DOMESTIC_NAMES, SYMBOL_SECTOR

CONTRACT_SPECS: Dict[str, Dict[str, float]] = {
    "RB": {"multiplier": 10.0, "margin_rate": 0.10},
    "HC": {"multiplier": 10.0, "margin_rate": 0.10},
    "I": {"multiplier": 100.0, "margin_rate": 0.12},
    "J": {"multiplier": 100.0, "margin_rate": 0.12},
    "JM": {"multiplier": 60.0, "margin_rate": 0.12},
    "SS": {"multiplier": 5.0, "margin_rate": 0.10},
    "CU": {"multiplier": 5.0, "margin_rate": 0.10},
    "AL": {"multiplier": 5.0, "margin_rate": 0.10},
    "ZN": {"multiplier": 5.0, "margin_rate": 0.10},
    "PB": {"multiplier": 5.0, "margin_rate": 0.10},
    "NI": {"multiplier": 1.0, "margin_rate": 0.12},
    "SN": {"multiplier": 1.0, "margin_rate": 0.12},
    "AO": {"multiplier": 20.0, "margin_rate": 0.12},
    "BC": {"multiplier": 5.0, "margin_rate": 0.10},
    "SI": {"multiplier": 5.0, "margin_rate": 0.12},
    "LC": {"multiplier": 1.0, "margin_rate": 0.12},
    "PS": {"multiplier": 3.0, "margin_rate": 0.12},
    "AU": {"multiplier": 1000.0, "margin_rate": 0.10},
    "AG": {"multiplier": 15.0, "margin_rate": 0.12},
    "SC": {"multiplier": 1000.0, "margin_rate": 0.12},
    "FU": {"multiplier": 10.0, "margin_rate": 0.12},
    "BU": {"multiplier": 10.0, "margin_rate": 0.12},
    "RU": {"multiplier": 10.0, "margin_rate": 0.12},
    "SP": {"multiplier": 10.0, "margin_rate": 0.12},
    "BR": {"multiplier": 5.0, "margin_rate": 0.12},
    "L": {"multiplier": 5.0, "margin_rate": 0.10},
    "PP": {"multiplier": 5.0, "margin_rate": 0.10},
    "V": {"multiplier": 5.0, "margin_rate": 0.10},
    "EG": {"multiplier": 10.0, "margin_rate": 0.12},
    "EB": {"multiplier": 5.0, "margin_rate": 0.12},
    "PG": {"multiplier": 20.0, "margin_rate": 0.12},
    "TA": {"multiplier": 5.0, "margin_rate": 0.10},
    "MA": {"multiplier": 10.0, "margin_rate": 0.10},
    "FG": {"multiplier": 20.0, "margin_rate": 0.12},
    "SA": {"multiplier": 20.0, "margin_rate": 0.12},
    "UR": {"multiplier": 20.0, "margin_rate": 0.10},
    "PX": {"multiplier": 5.0, "margin_rate": 0.12},
    "SH": {"multiplier": 30.0, "margin_rate": 0.12},
    "LU": {"multiplier": 10.0, "margin_rate": 0.12},
    "NR": {"multiplier": 10.0, "margin_rate": 0.12},
    "A": {"multiplier": 10.0, "margin_rate": 0.10},
    "B": {"multiplier": 10.0, "margin_rate": 0.10},
    "M": {"multiplier": 10.0, "margin_rate": 0.10},
    "Y": {"multiplier": 10.0, "margin_rate": 0.10},
    "P": {"multiplier": 10.0, "margin_rate": 0.10},
    "C": {"multiplier": 10.0, "margin_rate": 0.10},
    "CS": {"multiplier": 10.0, "margin_rate": 0.10},
    "JD": {"multiplier": 10.0, "margin_rate": 0.10},
    "LH": {"multiplier": 16.0, "margin_rate": 0.12},
    "CF": {"multiplier": 5.0, "margin_rate": 0.10},
    "SR": {"multiplier": 10.0, "margin_rate": 0.10},
    "OI": {"multiplier": 10.0, "margin_rate": 0.10},
    "RM": {"multiplier": 10.0, "margin_rate": 0.10},
    "AP": {"multiplier": 10.0, "margin_rate": 0.10},
    "CJ": {"multiplier": 5.0, "margin_rate": 0.12},
    "PK": {"multiplier": 5.0, "margin_rate": 0.10},
    "EC": {"multiplier": 50.0, "margin_rate": 0.12},
}

DEFAULT_SPEC: Dict[str, float] = {"multiplier": 10.0, "margin_rate": 0.12}


def symbol_spec(symbol: str) -> Dict[str, float]:
    spec = CONTRACT_SPECS.get(symbol)
    return dict(spec) if spec else dict(DEFAULT_SPEC)


def symbol_name(symbol: str) -> str:
    return DOMESTIC_NAMES.get(symbol, symbol)


def symbol_sector(symbol: str) -> str:
    return SYMBOL_SECTOR.get(symbol, "其他")


def lookup_symbol(symbol: str) -> Dict[str, Any]:
    spec = symbol_spec(symbol)
    return {
        "symbol": symbol,
        "name": symbol_name(symbol),
        "sector": symbol_sector(symbol),
        "multiplier": spec["multiplier"],
        "margin_rate": spec["margin_rate"],
    }
