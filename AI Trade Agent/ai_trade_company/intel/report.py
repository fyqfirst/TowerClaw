"""Render the daily market intelligence report as Markdown."""
from __future__ import annotations

from typing import Any, Dict, List

from .models import Anomaly, IntelSnapshot, NewsItem, Quote

SEVERITY_LABELS = {"high": "高", "medium": "中", "low": "低"}
KIND_LABELS = {
    "intraday_move": "日内大幅波动",
    "gap_move": "开盘跳空",
    "daily_move": "日线大幅波动",
    "volume_surge": "成交量放大",
    "oi_build_up": "持仓量增加",
    "oi_reduction": "持仓量减少",
    "breakout_up_20d": "突破20日区间上沿",
    "breakout_down_20d": "跌破20日区间下沿",
}
MARKET_LABELS = {"domestic": "国内", "intl": "海外"}


def _num(value: Any, digits: int = 2) -> str:
    if value is None:
        return "—"
    try:
        return ("%." + str(digits) + "f") % float(value)
    except (TypeError, ValueError):
        return "—"


def _pct(value: Any) -> str:
    if value is None:
        return "—"
    try:
        return "%+.2f%%" % float(value)
    except (TypeError, ValueError):
        return "—"


def _int(value: Any) -> str:
    if value is None:
        return "—"
    try:
        return "{:,.0f}".format(float(value))
    except (TypeError, ValueError):
        return "—"


def _quote_table(quotes: List[Quote]) -> List[str]:
    lines = [
        "| 品种 | 最新价 | 涨跌% | 成交量 | 持仓量 | 行情时间 |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for q in quotes:
        lines.append(
            "| %s %s | %s | %s | %s | %s | %s |"
            % (
                q.symbol, q.name, _num(q.last), _pct(q.change_pct),
                _int(q.volume), _int(q.open_interest), q.quote_time or "—",
            )
        )
    return lines


def render_daily_report(snapshot: IntelSnapshot) -> str:
    lines: List[str] = []
    lines.append("# 每日市场情报报告 · %s" % snapshot.date)
    lines.append("")
    lines.append(
        "生成时间: %s | 数据源: 新浪财经公开行情/日线 + 新浪财经7x24快讯 | "
        "说明: 免费公开源，非交易所授权实时行情" % snapshot.generated_at
    )
    lines.append("")

    lines.append("## 1. 数据质量摘要")
    lines.append("")
    domestic = [q for q in snapshot.quotes if q.market == "domestic"]
    intl = [q for q in snapshot.quotes if q.market == "intl"]
    lines.append(
        "- 行情: 共 %d 条（国内 %d / 海外 %d）；异常: %d 条；资讯: %d 条（本次新增 %d）"
        % (len(snapshot.quotes), len(domestic), len(intl), len(snapshot.anomalies),
           len(snapshot.news), snapshot.news_new_count)
    )
    for source in snapshot.source_status:
        if source.get("ok"):
            lines.append(
                "- 数据源 %s: 正常（%s 条）"
                % (source.get("source"), source.get("count", 0))
            )
        else:
            lines.append(
                "- 数据源 %s: 失败（%s）"
                % (source.get("source"), source.get("error", "unknown"))
            )
    if snapshot.quality_issues:
        lines.append("- 质量问题 %d 项:" % len(snapshot.quality_issues))
        for issue in snapshot.quality_issues[:10]:
            lines.append(
                "  - [%s] %s %s: %s"
                % (
                    issue.get("level", "info"), issue.get("symbol", "-"),
                    issue.get("issue", ""), issue.get("detail", ""),
                )
            )
    else:
        lines.append("- 未发现数据质量问题")
    lines.append("")

    lines.append("## 2. 市场异常（共 %d 条）" % len(snapshot.anomalies))
    lines.append("")
    if snapshot.anomalies:
        lines.append("| 严重度 | 市场 | 品种 | 类型 | 说明 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for anomaly in snapshot.anomalies:
            lines.append(
                "| %s | %s | %s %s | %s | %s |"
                % (
                    SEVERITY_LABELS.get(anomaly.severity, anomaly.severity),
                    MARKET_LABELS.get(anomaly.market, anomaly.market),
                    anomaly.symbol, anomaly.name,
                    KIND_LABELS.get(anomaly.kind, anomaly.kind),
                    anomaly.summary,
                )
            )
    else:
        lines.append("未发现达到阈值的异常。")
    lines.append("")

    major = snapshot.major_news(limit=10)
    lines.append("## 3. 重大资讯预警（%d 条）" % len(major))
    lines.append("")
    if major:
        for item in major:
            lines.append(
                "- **[%s]** %s（关联: %s；影响初判: %s；周期: %s；可信度: %s/%s；来源: %s）"
                % (
                    item.published_at or "时间未知", item.title,
                    "/".join(item.symbols) or "待识别", item.direction_hint,
                    item.period_hint, item.credibility_label, _num(item.credibility),
                    item.source,
                )
            )
    else:
        lines.append("未发现触发关键词的重大事件（重大事件判定为规则初判，需人工与 AI 复核）。")
    lines.append("")

    lines.append("## 4. 资讯扫描（去重后 %d 条，展示前 20）" % len(snapshot.news))
    lines.append("")
    if snapshot.news:
        lines.append("| 时间 | 标题 | 关联品种 | 影响初判 | 可信度 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for item in snapshot.news[:20]:
            lines.append(
                "| %s | %s | %s | %s | %s %s |"
                % (
                    item.published_at or "—", item.title.replace("|", "｜"),
                    "/".join(item.symbols) or "待识别", item.direction_hint,
                    item.credibility_label, _num(item.credibility),
                )
            )
    else:
        lines.append("本次未获取到资讯。")
    lines.append("")

    lines.append("## 5. 国内期货行情概览（按涨跌幅绝对值前 20）")
    lines.append("")
    domestic_sorted = sorted(
        [q for q in domestic if q.change_pct is not None],
        key=lambda q: abs(q.change_pct or 0.0), reverse=True,
    )
    if domestic_sorted:
        lines.extend(_quote_table(domestic_sorted[:20]))
    else:
        lines.append("无国内行情数据。")
    lines.append("")

    lines.append("## 6. 海外主要商品概览")
    lines.append("")
    intl_sorted = sorted(
        [q for q in intl if q.change_pct is not None],
        key=lambda q: abs(q.change_pct or 0.0), reverse=True,
    )
    if intl_sorted:
        lines.extend(_quote_table(intl_sorted))
    else:
        lines.append("无海外行情数据。")
    lines.append("")

    lines.append("## 7. 数据缺失与局限说明")
    lines.append("")
    lines.append("- 行情与快讯来自新浪财经公开接口，可能延迟、限流或中断，非交易所授权实时行情。")
    lines.append("- 海外品种仅含价格与区间数据，暂无海外成交量/持仓量口径。")
    lines.append("- 国内库存、仓单、基差、跨期价差尚未接入（后续阶段）。")
    lines.append("- 资讯的关联品种、影响方向、周期与重大事件为关键词规则初判，"
                 "仅供 AI 进一步研究，不构成交易依据。")
    lines.append("- 市场异常由确定性规则检测（阈值固定），不直接决定交易方向。")
    lines.append("- 主连/连续合约在换月时可能跳空，系统会标记“疑似换月”并跳过日线历史规则。")
    lines.append("")
    return "\n".join(lines)
