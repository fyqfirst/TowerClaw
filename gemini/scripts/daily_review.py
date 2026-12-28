#!/usr/bin/env python3
"""收盘复盘：汇总权益、持仓、当日交易、信号与风控统计、情报，写入 data/reviews/YYYY-MM-DD.md。"""
from __future__ import annotations

import argparse
import json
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
    today_cn,
    write_snapshot,
)
from ledger import record_account  # noqa: E402


def _fmt(v, nd=2):
    if v is None:
        return "N/A"
    return f"{float(v):.{nd}f}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="")
    args = ap.parse_args()

    settings = load_settings()
    today = args.date or today_cn().isoformat()
    conn = get_conn()
    equity, realized, used_margin = get_equity(conn, settings)
    initial = float(settings["account"]["initial_equity"])
    account = record_account(conn, settings, "daily review")
    unrealized = account["unrealized_pnl"]
    market_rows = {r["product"].lower(): r for r in latest_market(conn)}

    closed_today = [dict(r) for r in conn.execute(
        "SELECT * FROM positions WHERE status='closed' AND substr(closed_at,1,10)=? ORDER BY closed_at", (today,)
    ).fetchall()]
    closed_all = [dict(r) for r in conn.execute(
        "SELECT * FROM positions WHERE status='closed' ORDER BY closed_at"
    ).fetchall()]
    wins = [p for p in closed_all if (p.get("pnl") or 0) > 0]
    losses = [p for p in closed_all if (p.get("pnl") or 0) <= 0]
    gross_profit = sum((p.get("pnl") or 0) for p in wins)
    gross_loss = abs(sum((p.get("pnl") or 0) for p in losses))
    stats = {
        "closed_trades": len(closed_all),
        "win_rate_pct": round(len(wins) / len(closed_all) * 100, 2) if closed_all else None,
        "profit_factor": round(gross_profit / gross_loss, 3) if gross_loss > 0 else None,
        "today_realized": round(sum((p.get("pnl") or 0) for p in closed_today), 2),
    }
    positions = get_open_positions(conn)

    sig_rows = [dict(r) for r in conn.execute(
        "SELECT * FROM signals WHERE trade_date=? ORDER BY id", (today,)
    ).fetchall()]
    approved = [s for s in sig_rows if s.get("risk_status") == "approved"]
    vetoed = [s for s in sig_rows if s.get("risk_status") == "vetoed"]
    intel = read_snapshot("intel") or {}
    market = read_snapshot("market") or {}

    lines: list[str] = []
    lines.append(f"# 每日复盘 | {today}")
    lines.append("")
    lines.append(f"- 生成时间: {now_cn().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- 行情来源: {market.get('source', 'N/A')}" + ("（DEMO 合成数据）" if market.get("is_demo") else ""))
    lines.append("")
    lines.append("## 一、账户权益")
    lines.append("")
    lines.append(f"- 初始权益: {_fmt(initial)} 元")
    lines.append(f"- 已实现盈亏累计: {_fmt(realized)} 元 | 当日已实现: {_fmt(stats['today_realized'])} 元")
    lines.append(f"- 浮动盈亏: {_fmt(unrealized)} 元 | 动态权益: {_fmt(account['equity'])} 元")
    lines.append(f"- 占用保证金: {_fmt(used_margin)} 元 ({_fmt(used_margin / equity * 100 if equity else 0)}%)")
    lines.append("")
    lines.append("## 二、当日已平仓交易")
    lines.append("")
    if not closed_today:
        lines.append("无平仓交易。")
    else:
        lines.append("| 合约 | 方向 | 手数 | 开仓价 | 平仓价 | 盈亏 | 平仓时间 |")
        lines.append("|---|---|---|---|---|---|---|")
        for p in closed_today:
            lines.append(f"| {p['symbol']} | {'多' if p['direction'] == 'long' else '空'} | {p['lots']} | "
                         f"{_fmt(p['entry_price'])} | {_fmt(p['exit_price'])} | {_fmt(p['pnl'])} | {p['closed_at']} |")
    lines.append("")
    lines.append("## 三、当前持仓")
    lines.append("")
    if not positions:
        lines.append("当前无持仓。")
    else:
        lines.append("| 合约 | 名称 | 方向 | 手数 | 开仓价 | 止损 | 止盈 | 现价 | 浮动盈亏 |")
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for p in positions:
            q = market_rows.get(p["product"].lower())
            last = float(q["last_price"]) if q else None
            mult = float(p.get("multiplier") or 1)
            sign = 1 if p["direction"] == "long" else -1
            upnl = (last - float(p["entry_price"])) * int(p["lots"]) * mult * sign if last is not None else None
            lines.append(f"| {p['symbol']} | {p.get('name') or ''} | {'多' if p['direction'] == 'long' else '空'} | "
                         f"{p['lots']} | {_fmt(p['entry_price'])} | "
                         f"{_fmt(p['stop_price']) if p['stop_price'] is not None else '未设置'} | "
                         f"{_fmt(p['target_price']) if p['target_price'] is not None else '未设置'} | "
                         f"{_fmt(last) if last is not None else 'N/A'} | {_fmt(upnl) if upnl is not None else 'N/A'} |")
    lines.append("")
    lines.append("## 四、当日信号与风控")
    lines.append("")
    lines.append(f"- 信号总数: {len(sig_rows)} | 风控通过: {len(approved)} | 风控否决: {len(vetoed)}")
    if approved:
        for s in approved:
            lines.append(f"  - 通过: {s['name']}({s['product']} {s['symbol']}) "
                         f"{'做多' if s['direction'] == 'long' else '做空'} 评分 {s['score']} "
                         f"建议 {s['suggested_lots']} 手 止损 {s['stop_price']} 目标 {s['target_price']} 风险 {s['risk_pct']}%")
    if vetoed:
        for s in vetoed:
            lines.append(f"  - 否决: {s['name']}({s['product']}) — {s['risk_reason']}")
    lines.append("")
    lines.append("## 五、历史交易统计")
    lines.append("")
    lines.append(f"- 累计已平仓: {stats['closed_trades']} 笔 | 胜率: {stats['win_rate_pct'] if stats['win_rate_pct'] is not None else 'N/A'}% | "
                 f"盈亏比(PF): {stats['profit_factor'] if stats['profit_factor'] is not None else 'N/A'}")
    lines.append("")
    lines.append("## 六、市场情报摘要")
    lines.append("")
    if intel:
        breadth = intel.get("market_breadth", {})
        lines.append(f"- 涨跌家数: 上涨 {breadth.get('up_count', 'N/A')} / 下跌 {breadth.get('down_count', 'N/A')}")
        g = ", ".join(f"{x['name']} {x['change_pct']:+.2f}%" for x in intel.get("top_gainers", []))
        l = ", ".join(f"{x['name']} {x['change_pct']:+.2f}%" for x in intel.get("top_losers", []))
        lines.append(f"- 领涨: {g or 'N/A'}")
        lines.append(f"- 领跌: {l or 'N/A'}")
        if intel.get("unavailable"):
            lines.append(f"- 数据缺口: {'; '.join(intel['unavailable'][:3])}")
    else:
        lines.append("无情报快照。")
    lines.append("")
    lines.append("## 七、次日注意事项（确定性提示）")
    lines.append("")
    if not approved and sig_rows:
        lines.append("- 当日无通过风控的信号，保持空仓/观望，不强行交易。")
    if positions:
        lines.append(f"- 当前持有 {len(positions)} 笔持仓，明日开盘前检查止损位与夜盘跳空风险。")
    if stats["closed_trades"] and stats["closed_trades"] >= 10 and stats["win_rate_pct"] is not None and stats["win_rate_pct"] < 40:
        lines.append("- 累计胜率低于 40%，建议暂停新开仓并复盘策略参数（由人工决定，AI 不得自行调参）。")
    lines.append("- 以上统计基于模拟盘/人工回填账本，请持续回填真实成交以保证复盘有效。")
    lines.append("")
    lines.append(f"> 同期建议卡片: data/snapshots/latest_cards.md | 下一交易日分析请先读取本复盘。")

    review_dir = Path(settings["review"]["dir"])
    if not review_dir.is_absolute():
        review_dir = Path(__file__).resolve().parent.parent / review_dir
    review_dir.mkdir(parents=True, exist_ok=True)
    md = "\n".join(lines)
    path = review_dir / f"{today}.md"
    path.write_text(md, encoding="utf-8")

    data = {
        "ts": now_cn().strftime("%Y-%m-%d %H:%M:%S"), "date": today,
        "account": account, "stats": stats,
        "closed_today": closed_today, "positions": positions,
        "signals": {"total": len(sig_rows), "approved": len(approved), "vetoed": len(vetoed)},
        "review_path": str(path),
    }
    write_snapshot("review", data)
    log(f"复盘已生成 {path}")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
