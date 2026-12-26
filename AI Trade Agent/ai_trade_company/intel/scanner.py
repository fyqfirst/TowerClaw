"""Deterministic anomaly detection and data quality checks over quotes and daily bars."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from .models import Anomaly, DailyBar, Quote

PRICE_MOVE_PCT = 2.5
INTRADAY_MOVE_PCT = 2.0
INTRADAY_HIGH_PCT = 4.0
GAP_PCT = 1.5
VOLUME_SURGE_RATIO = 2.0
VOLUME_HIGH_RATIO = 3.0
OI_CHANGE_PCT = 3.0
BREAKOUT_LOOKBACK = 20
MIN_BARS_FOR_BREAKOUT = BREAKOUT_LOOKBACK + 1
ROLL_GAP_PCT = 15.0


def _mean(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _sorted_bars(bars: Optional[List[DailyBar]]) -> List[DailyBar]:
    if not bars:
        return []
    return sorted([b for b in bars if b.close > 0], key=lambda b: b.trade_date)


def roll_gap_pct(bars: List[DailyBar]) -> Optional[float]:
    if len(bars) < 2:
        return None
    prev, last = bars[-2], bars[-1]
    if prev.close <= 0 or last.open <= 0:
        return None
    return (last.open - prev.close) / prev.close * 100.0


def detect_roll(bars: List[DailyBar]) -> bool:
    gap = roll_gap_pct(bars)
    return gap is not None and abs(gap) >= ROLL_GAP_PCT


def detect_anomalies(
    quotes: List[Quote],
    bars_by_key: Dict[Tuple[str, str], List[DailyBar]],
    observed_at: str,
) -> List[Anomaly]:
    anomalies: List[Anomaly] = []
    seen = set()

    def add(quote: Quote, kind: str, severity: str, summary: str,
            metrics: Dict[str, Any]) -> None:
        key = (quote.market, quote.symbol, kind)
        if key in seen:
            return
        seen.add(key)
        anomalies.append(Anomaly(
            market=quote.market,
            symbol=quote.symbol,
            name=quote.name,
            kind=kind,
            severity=severity,
            summary=summary,
            metrics=metrics,
            observed_at=observed_at,
        ))

    for quote in quotes:
        if quote.prev_settle and quote.prev_settle > 0 and quote.last > 0:
            move = (quote.last - quote.prev_settle) / quote.prev_settle * 100.0
            if abs(move) >= INTRADAY_MOVE_PCT:
                severity = "high" if abs(move) >= INTRADAY_HIGH_PCT else "medium"
                verb = "上涨" if move > 0 else "下跌"
                add(
                    quote, "intraday_move", severity,
                    "%s %s 日内%s %.2f%%（最新 %.2f / 昨结 %.2f）"
                    % (quote.symbol, quote.name, verb, abs(move), quote.last, quote.prev_settle),
                    {"change_pct": round(move, 2), "last": quote.last,
                     "prev_settle": quote.prev_settle},
                )
            if quote.open > 0:
                gap = (quote.open - quote.prev_settle) / quote.prev_settle * 100.0
                if abs(gap) >= GAP_PCT:
                    add(
                        quote, "gap_move", "medium",
                        "%s %s 开盘跳空 %.2f%%（开盘 %.2f / 昨结 %.2f）"
                        % (quote.symbol, quote.name, gap, quote.open, quote.prev_settle),
                        {"gap_pct": round(gap, 2), "open": quote.open,
                         "prev_settle": quote.prev_settle},
                    )

        bars = _sorted_bars(bars_by_key.get((quote.market, quote.symbol)))
        if len(bars) < MIN_BARS_FOR_BREAKOUT:
            continue
        if detect_roll(bars):
            continue
        last = bars[-1]
        prev = bars[-2]

        daily_move = (last.close / prev.close - 1.0) * 100.0 if prev.close > 0 else 0.0
        if abs(daily_move) >= PRICE_MOVE_PCT:
            severity = "high" if abs(daily_move) >= 4.0 else "medium"
            verb = "上涨" if daily_move > 0 else "下跌"
            add(
                quote, "daily_move", severity,
                "%s %s 日线%s %.2f%%（%s 收盘 %.2f）"
                % (quote.symbol, quote.name, verb, abs(daily_move), last.trade_date, last.close),
                {"change_pct": round(daily_move, 2), "trade_date": last.trade_date,
                 "close": last.close},
            )

        volume_ratio = None
        volume_surge = False
        prev_five = bars[-6:-1]
        avg_volume = _mean([b.volume for b in prev_five])
        if avg_volume > 0 and last.volume > 0:
            volume_ratio = round(last.volume / avg_volume, 2)
            volume_surge = volume_ratio >= VOLUME_SURGE_RATIO
            if volume_surge:
                severity = "high" if volume_ratio >= VOLUME_HIGH_RATIO else "medium"
                add(
                    quote, "volume_surge", severity,
                    "%s %s 成交量放大至5日均量的 %.2f 倍（%s，%.0f 手）"
                    % (quote.symbol, quote.name, volume_ratio, last.trade_date, last.volume),
                    {"volume_ratio": volume_ratio, "trade_date": last.trade_date,
                     "volume": last.volume, "avg5_volume": round(avg_volume, 1)},
                )

        oi_change = None
        if prev.open_interest > 0 and last.open_interest > 0:
            oi_change = (last.open_interest / prev.open_interest - 1.0) * 100.0
            if oi_change >= OI_CHANGE_PCT:
                add(
                    quote, "oi_build_up", "medium",
                    "%s %s 持仓量增加 %.2f%%（%s，%.0f 手）"
                    % (quote.symbol, quote.name, oi_change, last.trade_date,
                       last.open_interest),
                    {"oi_change_pct": round(oi_change, 2), "trade_date": last.trade_date,
                     "open_interest": last.open_interest},
                )
            elif oi_change <= -OI_CHANGE_PCT:
                add(
                    quote, "oi_reduction", "medium",
                    "%s %s 持仓量减少 %.2f%%（%s，%.0f 手）"
                    % (quote.symbol, quote.name, abs(oi_change), last.trade_date,
                       last.open_interest),
                    {"oi_change_pct": round(oi_change, 2), "trade_date": last.trade_date,
                     "open_interest": last.open_interest},
                )

        history = bars[-(BREAKOUT_LOOKBACK + 1):-1]
        range_high = max(b.high for b in history)
        range_low = min(b.low for b in history)
        metrics: Dict[str, Any] = {
            "trade_date": last.trade_date,
            "close": last.close,
            "range_high_20d": range_high,
            "range_low_20d": range_low,
        }
        if volume_ratio is not None:
            metrics["volume_ratio"] = volume_ratio
        if oi_change is not None:
            metrics["oi_change_pct"] = round(oi_change, 2)
        if last.close > range_high:
            severity = "high" if volume_surge else "medium"
            extra = "，量能放大" if volume_surge else ""
            add(
                quote, "breakout_up_20d", severity,
                "%s %s 收盘突破近20日区间上沿 %.2f（收盘 %.2f%s）"
                % (quote.symbol, quote.name, range_high, last.close, extra),
                metrics,
            )
        elif last.close < range_low:
            severity = "high" if volume_surge else "medium"
            extra = "，量能放大" if volume_surge else ""
            add(
                quote, "breakout_down_20d", severity,
                "%s %s 收盘跌破近20日区间下沿 %.2f（收盘 %.2f%s）"
                % (quote.symbol, quote.name, range_low, last.close, extra),
                metrics,
            )

    anomalies.sort(key=lambda a: (
        {"high": 0, "medium": 1, "low": 2}.get(a.severity, 9), a.market, a.symbol, a.kind,
    ))
    return anomalies


def check_quality(
    quotes: List[Quote],
    bars_by_key: Dict[Tuple[str, str], List[DailyBar]],
    now: datetime,
) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []

    def add(level: str, symbol: str, issue: str, detail: str) -> None:
        issues.append({"level": level, "symbol": symbol, "issue": issue, "detail": detail})

    for quote in quotes:
        tag = "%s:%s" % (quote.market, quote.symbol)
        if quote.last <= 0:
            add("error", tag, "最新价异常", "last=%s" % quote.last)
        if quote.high < quote.low:
            add("error", tag, "最高价低于最低价", "high=%s low=%s" % (quote.high, quote.low))
        if quote.prev_settle <= 0:
            add("warn", tag, "缺少昨结/昨收", "prev_settle=%s" % quote.prev_settle)
        if quote.market == "domestic" and (quote.open_interest is None or quote.open_interest <= 0):
            add("warn", tag, "持仓量缺失", "open_interest=%s" % quote.open_interest)

        bars = _sorted_bars(bars_by_key.get((quote.market, quote.symbol)))
        if not bars:
            add("info", tag, "缺少历史日线", "仅可执行实时规则")
        else:
            latest = bars[-1]
            if quote.trade_date and latest.trade_date and quote.trade_date < latest.trade_date:
                add("warn", tag, "行情日期早于日线日期",
                    "quote=%s bar=%s" % (quote.trade_date, latest.trade_date))
            if len(bars) < MIN_BARS_FOR_BREAKOUT:
                add("info", tag, "历史日线不足21日",
                    "bars=%d，突破类规则不可用" % len(bars))
            gap = roll_gap_pct(bars)
            if detect_roll(bars):
                add("info", tag, "疑似换月（连续合约切换）",
                    "前收 %.2f -> 开盘 %.2f（%.2f%%），已跳过日线历史规则"
                    % (bars[-2].close, bars[-1].open, gap))

        try:
            quote_day = datetime.strptime(quote.trade_date[:10], "%Y-%m-%d")
            if (now - quote_day).days > 5:
                add("warn", tag, "行情时间陈旧",
                    "quote_date=%s（超过5天）" % quote.trade_date)
        except (ValueError, TypeError):
            add("warn", tag, "行情日期格式异常", "trade_date=%s" % quote.trade_date)

    return issues
