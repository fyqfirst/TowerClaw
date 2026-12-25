"""Domain models. All data used in V1.5 is mock / simulation only."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class Instrument:
    code: str
    name: str
    exchange: str
    sector: str
    price: float
    chg_pct: float
    score: int
    signal_dir: str  # quant screening direction ('long'/'short'); NOT used to derive AI direction
    mult: int
    margin_rate: float
    contract: str
    tick: float = 1.0
    trend: int = 50
    volume: float = 0.0
    tags: List[str] = field(default_factory=list)
    is_main: bool = True


@dataclass
class Position:
    code: str
    contract: str
    name: str
    dir: str  # 'long' / 'short'
    lots: int
    open: float
    price: float
    mult: int
    stop: float


@dataclass
class Trade:
    date: str
    code: str
    name: str
    dir: str
    lots: int
    open: float
    close: float
    pnl: float


@dataclass
class Fundamental:
    inv: float
    inv_unit: str
    inv_trend: str
    trend_sign: int  # +1 destocking / -1 building
    basis: str
    basis_val: str
    op_rate: str
    supply: str  # '偏紧' / '中性' / '偏松'


@dataclass
class NewsItem:
    codes: List[str]
    direction: str  # 'up' / 'down' / 'flat'
    impact: str  # '高' / '中' / '低'


@dataclass
class GlobalQuote:
    code: str
    group: str  # '国际期货' / '外汇' / ...
    chg_pct: float
    link: str = ""


@dataclass
class Exposure:
    total_margin: float
    by_sector: Dict[str, float]
    by_code_lot: Dict[str, int]
    contracts: int
    total_lots: int


@dataclass
class AccountSummary:
    realized: float
    floating: float
    initial: float
    equity: float
    win_rate: float
    pl_ratio: float
    mdd: float
    consec_loss: int
    today_pnl: float
    trade_count: int
    wins: int
    losses: int


@dataclass
class Plan:
    dir: str
    entry: float
    stop: float
    target1: float
    target2: float
    stop_method: str
    rr: float
    max_hold_days: int
    version: str
    tick: float
    stop_pct: float


@dataclass
class PlanResult:
    plan: Plan
    contract_value: float
    stop_dist: float
    risk_per_lot_price: float
    cost_per_lot: float
    risk_per_lot: float
    margin_per_lot: float
    risk_budget: float
    max_margin_amt: float
    avail_margin: float
    sector_cap: float
    sector_used: float
    sector_remain: float
    risk_lots: int
    margin_lots: int
    conc_lots: int
    pos_lots: int
    contracts_left: int
    lots_left: int
    single_left: int
    final_lots: int
    binding: str
    total_margin: float
    total_risk: float
    margin_ratio: float
    risk_ratio: float
    passed: bool


@dataclass
class Rule:
    name: str
    current: str
    limit: str
    status: str  # 'ok' / 'warn'


@dataclass
class AnalysisResult:
    signed: Dict[str, float]
    dims: Dict[str, Optional[int]]
    net: float
    long_score: int
    short_score: int
    direction: str  # 'long' / 'short' / 'neutral'
    conclusion: str
    conclusion_note: str
    confidence: str
    sufficiency: str
    rationale: Dict[str, str]
    analysts: List[Dict[str, object]]
    pairs: List[List[str]]
    evidence: List[Dict[str, str]]
    invalidations: List[str]
    plan: Plan
    mismatch: bool
    meta: Dict[str, str]
