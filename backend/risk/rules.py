"""Risk rules computed from live positions, trades, equity curve and config."""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional

from backend.core.config import Config
from backend.core.models import Instrument, Position, Rule, Trade
from backend.risk.exposure import account_summary, current_exposure, pos_risk


def _money(x: float) -> str:
    return "¥{:,.0f}".format(x)


def compute_rules(
    positions: Iterable[Position],
    trades: Iterable[Trade],
    instruments: Dict[str, Instrument],
    config: Config,
    equity_curve: Optional[List[float]] = None,
    emergency: bool = False,
    today: str = "12-25",
) -> List[Rule]:
    positions = list(positions)
    expo = current_exposure(positions, instruments, config)
    acc = account_summary(positions, trades, equity_curve, today=today)

    margin_pct = (expo.total_margin / config.equity * 100.0) if config.equity else 0.0
    max_trade_risk = max((pos_risk(p) for p in positions), default=0.0)
    single_max = max(expo.by_code_lot.values(), default=0)

    max_sector = 0.0
    max_sector_name = "—"
    for name, val in expo.by_sector.items():
        pct = (val / config.equity * 100.0) if config.equity else 0.0
        if pct > max_sector:
            max_sector = pct
            max_sector_name = name

    risk_budget = config.equity * config.risk_budget_pct / 100.0
    day_limit = config.equity * 0.02

    def ok(cond: bool) -> str:
        return "ok" if cond else "warn"

    return [
        Rule("单笔最大亏损", _money(max_trade_risk), "≤ " + _money(risk_budget),
             ok(max_trade_risk <= risk_budget)),
        Rule("当日最大亏损",
             ("+" if acc.today_pnl >= 0 else "−") + _money(abs(acc.today_pnl)),
             "≥ −" + _money(day_limit),
             ok(acc.today_pnl >= -day_limit)),
        Rule("累计最大回撤", "−{:.1f}%".format(acc.mdd), "≥ −8%", ok(acc.mdd <= 8.0)),
        Rule("持仓合约数", "%d 个" % expo.contracts, "≤ %d" % config.max_contracts,
             ok(expo.contracts <= config.max_contracts)),
        Rule("持仓总手数", "%d 手" % expo.total_lots, "≤ %d 手" % config.max_total_lots,
             ok(expo.total_lots <= config.max_total_lots)),
        Rule("单品种最大手数", "%d 手" % single_max, "≤ %d 手" % config.max_single_lots,
             ok(single_max <= config.max_single_lots)),
        Rule("保证金占用", "{:.1f}%".format(margin_pct), "≤ %s%%" % config.max_margin_pct,
             ok(margin_pct <= config.max_margin_pct)),
        Rule("板块同向集中度", "%s %.1f%%" % (max_sector_name, max_sector),
             "≤ %s%%" % config.sector_cap_pct,
             ok(max_sector <= config.sector_cap_pct)),
        Rule("连续亏损暂停", "%d 次" % acc.consec_loss, "3 次暂停",
             ok(acc.consec_loss < 3)),
        Rule("最小一手风险校验", "已启用", "超限则排除", "ok"),
        Rule("行情异常禁开仓", "数据正常（模拟）", "异常即禁新开", "ok"),
        Rule("人工紧急停止", "已触发" if emergency else "待命", "随时可用",
             "warn" if emergency else "ok"),
    ]
