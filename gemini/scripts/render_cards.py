#!/usr/bin/env python3
"""将风控后的信号渲染为人工下单建议卡片（markdown）。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    get_conn,
    get_equity,
    get_open_positions,
    latest_market,
    load_settings,
    log,
    now_cn,
    read_snapshot,
    write_text_snapshot,
)
from ledger import _mark_unrealized  # noqa: E402


def _fmt(v, nd=2):
    if v is None:
        return "N/A"
    return f"{float(v):.{nd}f}"


def render(slot: str = "", session: str = "") -> str:
    settings = load_settings()
    risk = read_snapshot("risk")
    if not risk:
        raise RuntimeError("未找到风控结果快照，请先运行 risk_check.py")
    intel = read_snapshot("intel") or {}
    sig_snap = read_snapshot("signals") or {}
    session = session or risk.get("session") or "day"
    session_label = settings["screening"]["sessions"].get(session, {}).get("label", session)
    ts = now_cn().strftime("%Y-%m-%d %H:%M:%S")
    decisions = risk.get("decisions", [])
    approved = [d for d in decisions if d["risk_status"] == "approved"]
    vetoed = [d for d in decisions if d["risk_status"] != "approved"]

    lines: list[str] = []
    lines.append(f"# 期货 AI 建议卡片 | {risk.get('trade_date')} {session_label}")
    lines.append("")
    if risk.get("is_demo") or sig_snap.get("is_demo"):
        lines.append("> **【DEMO 模拟数据】当前行情为合成数据，仅用于流程测试，严禁据此实盘下单！**")
        lines.append("")
    lines.append(f"- 生成时间: {ts}")
    lines.append(f"- 行情来源: {risk.get('source')} | 全市场品种: {sig_snap.get('universe_count', 'N/A')} | 初筛候选: {sig_snap.get('candidate_count', 'N/A')}")
    lines.append(f"- 账户权益: {_fmt(risk.get('equity'))} 元 | 已实现盈亏: {_fmt(risk.get('realized_pnl'))} 元 | "
                 f"占用保证金: {_fmt(risk.get('used_margin'))} 元 ({_fmt(risk.get('margin_usage_pct'))}%)")
    lines.append(f"- 当日回撤: {_fmt(risk.get('daily_drawdown_pct'))}% | 熔断: {'已触发' if risk.get('circuit_triggered') else '未触发'}")
    lines.append("")
    lines.append("## 一、开仓建议（已通过硬风控）")
    lines.append("")
    if not approved:
        lines.append("**今日无通过硬风控的开仓建议。宁缺毋滥，请观望，不强行开仓。**")
        lines.append("")
    for i, d in enumerate(approved, 1):
        direction_cn = "做多" if d["direction"] == "long" else "做空"
        lines.append(f"### {i}. {d['name']} {d['symbol']}（{d['product']}/{d['exchange']}）— {direction_cn} | 评分 {_fmt(d['score'], 1)}/100")
        lines.append("")
        lines.append(f"- **现价**: {_fmt(d['last_price'])}")
        lines.append(f"- **建议手数**: {d['suggested_lots']} 手 | 预估保证金: {_fmt(d['margin_estimate'])} 元 "
                     f"({_fmt((d['margin_estimate'] or 0) / risk['equity'] * 100 if risk.get('equity') else 0)}% 权益)")
        lines.append(f"- **止损**: {_fmt(d['stop_price'])} | 单笔风险: {_fmt(d['risk_amount'])} 元 "
                     f"({_fmt(d['risk_pct'])}% 权益) | ATR(14): {_fmt(d['atr'])} ({_fmt(d['atr_pct'])}%)")
        lines.append(f"- **止盈**: {_fmt(d['target_price'])}（{settings['strategy']['take_profit_r']:.0f}R）")
        lines.append(f"- **参考入场区间**: {_fmt(d['entry_low'])} ~ {_fmt(d['entry_high'])}（现价附近，人工择机）")
        lines.append(f"- **入场依据**: {d['reason']}")
        flags = d.get("flags") or ""
        if isinstance(flags, list):
            flags = ",".join(flags)
        lines.append(f"- **风险提示**: {flags if flags else '无特殊标注'} | 板块: {d['sector']} | "
                     f"成交量: {_fmt(d.get('volume'), 0)} | 持仓量: {_fmt(d.get('open_interest'), 0)}")
        lines.append("")

    lines.append("## 二、风控否决记录")
    lines.append("")
    if not vetoed:
        lines.append("无。")
    else:
        for d in vetoed:
            direction_cn = "做多" if d["direction"] == "long" else "做空"
            lines.append(f"- {d['name']}({d['product']} {d['symbol']}) {direction_cn} 评分 {_fmt(d['score'], 1)} — 否决原因: {d['risk_reason']}")
    lines.append("")

    # 持仓管理
    conn = get_conn()
    positions = get_open_positions(conn)
    mrows = {r["product"].lower(): r for r in latest_market(conn)}
    lines.append("## 三、当前持仓管理")
    lines.append("")
    if not positions:
        lines.append("当前无持仓。")
        lines.append("")
    else:
        lines.append("| 合约 | 名称 | 方向 | 手数 | 开仓价 | 止损 | 止盈 | 现价 | 浮动盈亏 | 操作提示 |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|")
        for p in positions:
            q = mrows.get(p["product"].lower())
            last = float(q["last_price"]) if q else None
            mult = float(p.get("multiplier") or 1)
            sign = 1 if p["direction"] == "long" else -1
            upnl = (last - float(p["entry_price"])) * int(p["lots"]) * mult * sign if last is not None else None
            direction_cn = "多" if p["direction"] == "long" else "空"
            stop = p.get("stop_price")
            target = p.get("target_price")
            if last is None:
                tip = "无最新行情，请人工核对"
            elif stop is not None and ((p["direction"] == "long" and last <= stop) or (p["direction"] == "short" and last >= stop)):
                tip = f"已触及止损 {stop}，按纪律平仓"
            elif target is not None and ((p["direction"] == "long" and last >= target) or (p["direction"] == "short" and last <= target)):
                tip = f"已达目标 {target}，可止盈或移动止损"
            else:
                budget = float(risk["equity"]) * float(risk["rules"]["max_risk_per_trade_pct"]) / 100.0
                tip = f"持有；止损 {stop if stop is not None else '未设置'}"
                if stop is not None and last is not None and mult:
                    cur_risk = abs(last - float(stop)) * int(p["lots"]) * mult
                    tip += f"；当前距止损风险约 {cur_risk:.2f} 元（预算 {budget:.2f} 元）"
            lines.append(f"| {p['symbol']} | {p.get('name') or ''} | {direction_cn} | {p['lots']} | {_fmt(p['entry_price'])} | "
                         f"{_fmt(stop) if stop is not None else '未设置'} | {_fmt(target) if target is not None else '未设置'} | "
                         f"{_fmt(last) if last is not None else 'N/A'} | {_fmt(upnl) if upnl is not None else 'N/A'} | {tip} |")
        lines.append("")

    lines.append("## 四、市场情报摘要")
    lines.append("")
    if intel:
        breadth = intel.get("market_breadth", {})
        lines.append(f"- 涨跌家数: 上涨 {breadth.get('up_count', 'N/A')} / 下跌 {breadth.get('down_count', 'N/A')} / 平盘 {breadth.get('flat_count', 'N/A')}")
        g = ", ".join(f"{x['name']}({x['product']}) {x['change_pct']:+.2f}%" for x in intel.get("top_gainers", []))
        l = ", ".join(f"{x['name']}({x['product']}) {x['change_pct']:+.2f}%" for x in intel.get("top_losers", []))
        lines.append(f"- 领涨: {g or 'N/A'}")
        lines.append(f"- 领跌: {l or 'N/A'}")
        sec = ", ".join(f"{s['sector']} {s['avg_change_pct']:+.2f}%" for s in intel.get("sector_performance", []))
        lines.append(f"- 板块表现: {sec or 'N/A'}")
        if intel.get("news"):
            lines.append(f"- 自动抓取新闻: {len(intel['news'])} 条（详见 latest_intel.json）")
        if intel.get("unavailable"):
            lines.append(f"- 数据缺口（已如实标注）: {'; '.join(intel['unavailable'][:3])}")
        if intel.get("manual_notes"):
            lines.append("- 人工情报备注（config/intel_manual.md）:")
            for ml in intel["manual_notes"].splitlines()[:10]:
                lines.append(f"  > {ml}")
    else:
        lines.append("- 未找到情报快照。")
    lines.append("")
    lines.append("---")
    lines.append("> 本卡片所有价格/手数/止损/风险数值均由确定性脚本计算，AI 不得修改。请在人工核对后于华联期货软件下单；最终下单决策与执行由你本人负责。")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", default="")
    ap.add_argument("--session", default="", choices=["", "day", "night"])
    args = ap.parse_args()
    risk = read_snapshot("risk")
    session = args.session or (risk.get("session") if risk else "") or "day"
    md = render(args.slot, session)
    path = write_text_snapshot("cards", md, slot=args.slot or None, session=session)
    log(f"建议卡片已生成 {path}")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
