#!/usr/bin/env python3
"""Daily review: compare the day's suggestions with actual daily bars, update
paper PnL and equity events, and generate a Markdown review in data/reviews/.

Idempotent for a given trade date. Outputs deterministic JSON.
"""
import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402


def _fmt(x: Optional[float], nd: int = 2) -> str:
    if x is None:
        return "—"
    return f"{float(x):.{nd}f}"


def _eval_one(conn, s: Dict[str, Any], date: str, rules: Dict[str, Any]) -> Dict[str, Any]:
    root = s.get("root") or C.root_from_symbol(s["symbol"])
    spec = C.get_spec(root, rules)
    mult = float(spec["multiplier"])
    direction = str(s.get("direction") or "").upper()
    lots = int(s.get("lots") or 0)
    entry = C.safe_float(s.get("entry"))
    stop = C.safe_float(s.get("hard_stop"))
    target = C.safe_float(s.get("target"))
    row = conn.execute(
        "SELECT datetime, open, high, low, close FROM bars WHERE symbol=? AND period='daily' AND datetime=?",
        (s["symbol"], date),
    ).fetchone()
    bar = dict(row) if row else None

    result: Dict[str, Any] = {
        "symbol": s["symbol"],
        "name": s.get("name"),
        "sector": s.get("sector"),
        "direction": direction,
        "verdict": s.get("verdict"),
        "entry": entry,
        "hard_stop": stop,
        "target": target,
        "lots": lots,
        "confidence": s.get("confidence"),
        "score": s.get("score"),
        "bar": bar,
        "outcome": "WATCH" if s.get("verdict") == "WATCH" else "REJECTED",
        "exit_price": None,
        "pnl": 0.0,
        "r_multiple": None,
    }
    if s.get("verdict") != "APPROVED" or direction not in ("LONG", "SHORT") or lots <= 0:
        return result
    if bar is None:
        result["outcome"] = "NO_DATA"
        result["pnl"] = None
        return result
    if entry is None or stop is None or target is None:
        result["outcome"] = "NO_DATA"
        result["pnl"] = None
        return result

    low, high, close = float(bar["low"]), float(bar["high"]), float(bar["close"])
    triggered = (low <= entry) if direction == "LONG" else (high >= entry)
    if not triggered:
        result["outcome"] = "NOT_TRIGGERED"
        result["pnl"] = 0.0
        return result

    if direction == "LONG":
        if low <= stop and high >= target:
            exit_price, outcome = stop, "STOPPED"
        elif low <= stop:
            exit_price, outcome = stop, "STOPPED"
        elif high >= target:
            exit_price, outcome = target, "TARGET"
        else:
            exit_price, outcome = close, "CLOSED_EOD"
        sign = 1.0
    else:
        if high >= stop and low <= target:
            exit_price, outcome = stop, "STOPPED"
        elif high >= stop:
            exit_price, outcome = stop, "STOPPED"
        elif low <= target:
            exit_price, outcome = target, "TARGET"
        else:
            exit_price, outcome = close, "CLOSED_EOD"
        sign = -1.0

    pnl = (exit_price - entry) * lots * mult * sign
    stop_dist = abs(entry - stop)
    r_mult = (exit_price - entry) * sign / stop_dist if stop_dist > 0 else None
    result.update(
        {
            "outcome": outcome,
            "exit_price": exit_price,
            "pnl": pnl,
            "r_multiple": r_mult,
        }
    )
    return result


def _build_markdown(date: str, results: List[Dict[str, Any]], stats: Dict[str, Any], account: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append(f"# 每日复盘 {date}")
    lines.append("")
    lines.append(f"- 生成时间：{C.now_iso()}")
    lines.append("- 数据来源：data/trading.db（系统建议 + 当日日线，确定性 Python 计算）")
    lines.append("- 说明：所有价格、盈亏、胜率、盈亏比、回撤均由 Python 脚本输出；如当日无建议记录则统计为 0。")
    lines.append("")
    lines.append("## 一、当日建议与实际走势对比")
    lines.append("")
    if not results:
        lines.append("当日无建议记录。")
    else:
        lines.append("| 品种 | 板块 | 方向 | 风控结论 | 入场参考 | 硬止损 | 目标止盈 | 手数 | 置信度 | 当日开/高/低/收 | 结果 | 出场价 | 盈亏(元) | R 倍数 |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for r in results:
            b = r.get("bar")
            ohlc = f"{_fmt(b['open'])}/{_fmt(b['high'])}/{_fmt(b['low'])}/{_fmt(b['close'])}" if b else "无数据"
            lines.append(
                "| {sym} | {sec} | {dir} | {verdict} | {entry} | {stop} | {target} | {lots} | {conf} | {ohlc} | {outcome} | {exitp} | {pnl} | {r} |".format(
                    sym=r["symbol"], sec=r.get("sector") or "—", dir=r.get("direction") or "—",
                    verdict=r.get("verdict") or "—", entry=_fmt(r.get("entry"), 4),
                    stop=_fmt(r.get("hard_stop"), 4), target=_fmt(r.get("target"), 4),
                    lots=r.get("lots"), conf=r.get("confidence") or "—", ohlc=ohlc,
                    outcome=r.get("outcome"), exitp=_fmt(r.get("exit_price"), 4),
                    pnl=_fmt(r.get("pnl"), 2), r=_fmt(r.get("r_multiple"), 2),
                )
            )
    lines.append("")
    lines.append("## 二、模拟盘统计")
    lines.append("")
    lines.append(f"- 建议总数：{stats['total_suggestions']}（通过 {stats['approved']} / 观望 {stats['watch']} / 拦截 {stats['rejected']}）")
    lines.append(f"- 触发成交：{stats['filled']}（止盈 {stats['target']} / 止损 {stats['stopped']} / 收盘平仓 {stats['closed_eod']} / 未触发 {stats['not_triggered']} / 缺数据 {stats['no_data']}）")
    lines.append(f"- 胜率：{_fmt(stats['win_rate_pct'])}%　盈亏比：{_fmt(stats['payoff_ratio'], 4)}　盈利因子：{_fmt(stats['profit_factor'], 4)}")
    lines.append(f"- 当日模拟盈亏：{_fmt(stats['total_pnl'])} 元　平均 R 倍数：{_fmt(stats['avg_r_multiple'], 4)}")
    lines.append(f"- 模拟权益：{_fmt(account['equity'])} 元（初始 {_fmt(account['initial_equity'])} 元）　当日回撤：{_fmt(account['day_drawdown_pct'], 3)}%")
    lines.append("")
    lines.append("## 三、复盘要点（确定性摘要）")
    lines.append("")
    if stats["total_suggestions"] == 0:
        lines.append("- 当日无系统建议，未产生模拟交易。")
    else:
        lines.append(f"- 系统共给出 {stats['total_suggestions']} 条候选结论，其中通过硬风控 {stats['approved']} 条、观望 {stats['watch']} 条、被拦截 {stats['rejected']} 条。")
        if stats["filled"] > 0:
            lines.append(
                f"- 实际触发 {stats['filled']} 笔：止盈 {stats['target']} 笔、止损 {stats['stopped']} 笔、"
                f"收盘平仓 {stats['closed_eod']} 笔；胜率 {_fmt(stats['win_rate_pct'])}%，盈亏比 {_fmt(stats['payoff_ratio'], 4)}。"
            )
        else:
            lines.append("- 当日没有建议触发入场，保持空仓/观望。")
        sector_breakdown = stats.get("sector_breakdown") or []
        if sector_breakdown:
            parts = [f"{x['sector']} {x['count']} 条 / 盈亏 {_fmt(x['pnl'])} 元" for x in sector_breakdown]
            lines.append("- 板块分布：" + "；".join(parts) + "。")
        direction_breakdown = stats.get("direction_breakdown") or []
        if direction_breakdown:
            parts = [f"{x['direction']} {x['count']} 条 / 盈亏 {_fmt(x['pnl'])} 元" for x in direction_breakdown]
            lines.append("- 方向分布：" + "；".join(parts) + "。")
        lines.append("- 复盘口径：若同一根日 K 同时触及止损与止盈，按保守原则先计止损；未触及入场价视为未触发。")
    lines.append("")
    lines.append("## 四、人工执行提醒")
    lines.append("")
    lines.append("- 本系统禁止实盘自动下单；任何真实委托均由账户持有人本人在华联期货软件人工完成。")
    lines.append("- 硬风控阈值文件 config/risk_rules.yaml 未被本脚本修改。")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="每日复盘：对比建议与实际走势，更新模拟盘并生成 Markdown")
    parser.add_argument("--date", default="", help="复盘交易日 YYYY-MM-DD；默认最新日线日期")
    parser.add_argument("--no-write", action="store_true", help="只计算并输出，不写库与文件")
    args = parser.parse_args()

    rules = C.load_rules()
    with C.db() as conn:
        date = args.date.strip() or C.latest_daily_date(conn)
        if not date:
            raise RuntimeError("数据库无日线数据，请先运行 scripts/fetch_market.py")
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM suggestions WHERE trade_date = ? ORDER BY id ASC", (date,)
        ).fetchall()]

        results = [_eval_one(conn, s, date, rules) for s in rows]

        filled_outcomes = ("TARGET", "STOPPED", "CLOSED_EOD")
        filled = [r for r in results if r["outcome"] in filled_outcomes]
        wins = [r for r in filled if (r["pnl"] or 0) > 0]
        losses = [r for r in filled if (r["pnl"] or 0) < 0]
        avg_win = sum(float(r["pnl"]) for r in wins) / len(wins) if wins else 0.0
        avg_loss = abs(sum(float(r["pnl"]) for r in losses) / len(losses)) if losses else 0.0
        gross_profit = sum(float(r["pnl"]) for r in wins)
        gross_loss = abs(sum(float(r["pnl"]) for r in losses))
        r_vals = [float(r["r_multiple"]) for r in filled if r["r_multiple"] is not None]
        total_pnl = sum(float(r["pnl"] or 0) for r in results if r["outcome"] in filled_outcomes)

        sector_stats: Dict[str, Dict[str, Any]] = {}
        direction_stats: Dict[str, Dict[str, Any]] = {}
        for r in results:
            sec = r.get("sector") or "未知"
            dr = r.get("direction") or "NEUTRAL"
            if sec not in sector_stats:
                sector_stats[sec] = {"sector": sec, "count": 0, "pnl": 0.0}
            sector_stats[sec]["count"] += 1
            sector_stats[sec]["pnl"] += float(r.get("pnl") or 0) if r["outcome"] in filled_outcomes else 0.0
            if dr not in direction_stats:
                direction_stats[dr] = {"direction": dr, "count": 0, "pnl": 0.0}
            direction_stats[dr]["count"] += 1
            direction_stats[dr]["pnl"] += float(r.get("pnl") or 0) if r["outcome"] in filled_outcomes else 0.0

        stats = {
            "total_suggestions": len(results),
            "approved": sum(1 for r in results if r["verdict"] == "APPROVED"),
            "watch": sum(1 for r in results if r["verdict"] == "WATCH"),
            "rejected": sum(1 for r in results if r["verdict"] == "REJECTED"),
            "filled": len(filled),
            "target": sum(1 for r in results if r["outcome"] == "TARGET"),
            "stopped": sum(1 for r in results if r["outcome"] == "STOPPED"),
            "closed_eod": sum(1 for r in results if r["outcome"] == "CLOSED_EOD"),
            "not_triggered": sum(1 for r in results if r["outcome"] == "NOT_TRIGGERED"),
            "no_data": sum(1 for r in results if r["outcome"] == "NO_DATA"),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate_pct": round(len(wins) / len(filled) * 100.0, 2) if filled else None,
            "avg_win": round(avg_win, 2),
            "avg_loss": round(avg_loss, 2),
            "payoff_ratio": round(avg_win / avg_loss, 4) if avg_loss > 0 else None,
            "profit_factor": round(gross_profit / gross_loss, 4) if gross_loss > 0 else None,
            "avg_r_multiple": round(sum(r_vals) / len(r_vals), 4) if r_vals else None,
            "total_pnl": round(total_pnl, 2),
            "sector_breakdown": sorted(sector_stats.values(), key=lambda x: (-x["count"], x["sector"])),
            "direction_breakdown": sorted(direction_stats.values(), key=lambda x: (-x["count"], x["direction"])),
        }

        if not args.no_write:
            # Idempotent rewrite for this date
            conn.execute("DELETE FROM paper_trades WHERE trade_date = ?", (date,))
            conn.execute("DELETE FROM equity_events WHERE date = ? AND source = 'paper_review'", (date,))
            now = C.now_iso()
            for r in results:
                if r["verdict"] not in ("APPROVED", "WATCH"):
                    conn.execute(
                        "UPDATE suggestions SET outcome=?, exit_price=?, pnl=?, r_multiple=?, reviewed_at=? WHERE trade_date=? AND symbol=?",
                        (r["outcome"], r["exit_price"], r["pnl"], r["r_multiple"], now, date, r["symbol"]),
                    )
                    continue
                conn.execute(
                    "UPDATE suggestions SET outcome=?, exit_price=?, pnl=?, r_multiple=?, reviewed_at=? WHERE trade_date=? AND symbol=?",
                    (r["outcome"], r["exit_price"], r["pnl"], r["r_multiple"], now, date, r["symbol"]),
                )
                conn.execute(
                    """INSERT INTO paper_trades (trade_date, symbol, direction, entry, exit_price, hard_stop, target,
                                                 lots, outcome, pnl, r_multiple, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(trade_date, symbol) DO UPDATE SET
                           direction=excluded.direction, entry=excluded.entry, exit_price=excluded.exit_price,
                           hard_stop=excluded.hard_stop, target=excluded.target, lots=excluded.lots,
                           outcome=excluded.outcome, pnl=excluded.pnl, r_multiple=excluded.r_multiple,
                           updated_at=excluded.updated_at""",
                    (
                        date, r["symbol"], r["direction"], r["entry"], r["exit_price"], r["hard_stop"],
                        r["target"], r["lots"], r["outcome"], r["pnl"] if r["pnl"] is not None else 0.0,
                        r["r_multiple"], now,
                    ),
                )
                if r["pnl"] is not None:
                    C.upsert_equity_event(
                        conn, date, "paper_review", f"review:{date}:{r['symbol']}", float(r["pnl"]),
                        f"{r['symbol']} {r['direction']} {r['lots']}手 {r['outcome']}",
                    )
            conn.commit()

        day_start = C.equity_before(conn, date, rules)
        equity = C.equity_through(conn, date, rules)
        day_dd_pct = (day_start - equity) / day_start * 100.0 if day_start > 0 else 0.0
        account = {
            "initial_equity": C.initial_equity(rules),
            "day_start_equity": round(day_start, 2),
            "equity": round(equity, 2),
            "day_pnl": round(equity - day_start, 2),
            "day_drawdown_pct": round(day_dd_pct, 3),
        }

        review_path = C.REVIEW_DIR / f"review_{date}.md"
        md = _build_markdown(date, results, stats, account)
        if not args.no_write:
            review_path.parent.mkdir(parents=True, exist_ok=True)
            review_path.write_text(md, encoding="utf-8")
            C.save_json(C.SNAPSHOT_DIR / f"review_{date}.json", {
                "script": "daily_review.py", "date": date, "stats": stats, "account": account, "results": results,
            })

    out = {
        "script": "daily_review.py",
        "ok": True,
        "generated_at": C.now_iso(),
        "date": date,
        "review_path": str(review_path),
        "stats": stats,
        "account": account,
        "results": results,
    }
    C.print_json(out)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        C.emit_error("daily_review.py", e)
        sys.exit(1)
