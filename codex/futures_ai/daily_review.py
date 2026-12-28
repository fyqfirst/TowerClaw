"""Daily review engine.

Reads the day's signals, manual fills and daily bars. Produces deterministic
Markdown + JSON in data/reviews/YYYY/MM/YYYY-MM-DD.{md,json} and persists a
review row. Idempotent for a given trade date.

Accounting separation:
  - `paper` book  : simulated performance of AI suggestions (建议模拟表现)
  - `manual` book : manual-declared fills (人工申报账本)
Symbols without manual fills never contribute to manual account PnL.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from . import common as U
from . import config as C
from . import db as D
from . import llm as LLM
from . import market_query as MQ
from . import risk as RISK
from . import signal_manager as SM


def _fmt(x: Optional[float], nd: int = 2) -> str:
    if x is None:
        return "—"
    return f"{float(x):.{nd}f}"


def _bar_for_date(conn, symbol: str, date: str) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT * FROM bars WHERE symbol = ? AND period = 'daily' AND datetime = ?",
        (symbol, date),
    ).fetchone()
    if row:
        return dict(row)
    row = conn.execute(
        "SELECT * FROM bars WHERE symbol = ? AND period = 'daily' AND datetime <= ? ORDER BY datetime DESC LIMIT 1",
        (symbol, date),
    ).fetchone()
    return dict(row) if row else None


def _eval_signal(conn, s: Dict[str, Any], date: str, rules: Dict[str, Any]) -> Dict[str, Any]:
    root = s.get("root") or U.root_from_symbol(s.get("symbol", ""))
    spec = C.get_spec(root, rules)
    mult = float(spec["multiplier"])
    direction = str(s.get("direction") or "").upper()
    lots = int(s.get("lots") or 0)
    entry = U.safe_float(s.get("entry"))
    stop = U.safe_float(s.get("hard_stop"))
    target = U.safe_float(s.get("target"))
    res: Dict[str, Any] = {
        "signal_id": s.get("signal_id"), "symbol": s.get("symbol"), "root": root, "name": s.get("name"),
        "sector": s.get("sector"), "direction": direction, "verdict": s.get("verdict"),
        "entry": entry, "hard_stop": stop, "target": target, "lots": lots,
        "confidence": s.get("confidence"), "score": s.get("score"),
        "outcome": "WATCH" if s.get("verdict") == "WATCH" else ("REJECTED" if s.get("verdict") != "APPROVED" else "NO_DATA"),
        "exit_price": None, "pnl": 0.0, "r_multiple": None, "bar": None,
    }
    if s.get("verdict") != "APPROVED" or direction not in ("LONG", "SHORT") or lots <= 0:
        return res
    bar = _bar_for_date(conn, s["symbol"], date) or _bar_for_date(conn, U.main_symbol(root), date)
    if not bar or str(bar.get("datetime")) != date:
        # only use a bar dated exactly `date` for evaluation; historical fallback for pricing is not a valid signal day
        exact = conn.execute(
            "SELECT * FROM bars WHERE (symbol = ? OR symbol = ?) AND period='daily' AND datetime = ?",
            (s["symbol"], U.main_symbol(root), date),
        ).fetchone()
        bar = dict(exact) if exact else None
    res["bar"] = bar
    if not bar or entry is None or stop is None or target is None:
        res["outcome"] = "NO_DATA"
        res["pnl"] = None
        return res
    low, high, close = float(bar["low"]), float(bar["high"]), float(bar["close"])
    triggered = (low <= entry) if direction == "LONG" else (high >= entry)
    if not triggered:
        res["outcome"] = "NOT_TRIGGERED"
        res["pnl"] = 0.0
        return res
    if direction == "LONG":
        if low <= stop:
            exit_price, outcome = stop, "STOPPED"
        elif high >= target:
            exit_price, outcome = target, "TARGET"
        else:
            exit_price, outcome = close, "CLOSED_EOD"
        sign = 1.0
    else:
        if high >= stop:
            exit_price, outcome = stop, "STOPPED"
        elif low <= target:
            exit_price, outcome = target, "TARGET"
        else:
            exit_price, outcome = close, "CLOSED_EOD"
        sign = -1.0
    pnl = (exit_price - entry) * lots * mult * sign
    stop_dist = abs(entry - stop)
    r_mult = (exit_price - entry) * sign / stop_dist if stop_dist > 0 else None
    res.update({"outcome": outcome, "exit_price": exit_price, "pnl": round(pnl, 2),
                "r_multiple": round(r_mult, 4) if r_mult is not None else None})
    return res


def _stats_for_signals(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    filled_outcomes = ("TARGET", "STOPPED", "CLOSED_EOD")
    filled = [r for r in results if r["outcome"] in filled_outcomes]
    wins = [r for r in filled if (r["pnl"] or 0) > 0]
    losses = [r for r in filled if (r["pnl"] or 0) < 0]
    avg_win = sum(float(r["pnl"]) for r in wins) / len(wins) if wins else 0.0
    avg_loss = abs(sum(float(r["pnl"]) for r in losses) / len(losses)) if losses else 0.0
    gross_profit = sum(float(r["pnl"]) for r in wins)
    gross_loss = abs(sum(float(r["pnl"]) for r in losses))
    r_vals = [float(r["r_multiple"]) for r in filled if r["r_multiple"] is not None]
    return {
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
        "wins": len(wins), "losses": len(losses),
        "win_rate_pct": round(len(wins) / len(filled) * 100.0, 2) if filled else None,
        "avg_win": round(avg_win, 2), "avg_loss": round(avg_loss, 2),
        "payoff_ratio": round(avg_win / avg_loss, 4) if avg_loss > 0 else None,
        "profit_factor": round(gross_profit / gross_loss, 4) if gross_loss > 0 else None,
        "avg_r_multiple": round(sum(r_vals) / len(r_vals), 4) if r_vals else None,
        "total_pnl": round(sum(float(r["pnl"] or 0.0) for r in filled), 2),
    }


def _manual_analysis(conn, date: str, rules: Dict[str, Any], signal_map: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    events = [dict(r) for r in conn.execute(
        "SELECT * FROM trade_events WHERE trade_date = ? AND book = 'manual' ORDER BY id ASC", (date,)
    ).fetchall()]
    opens = [e for e in events if e["event_type"] in ("OPEN", "ADD")]
    closes = [e for e in events if e["event_type"] == "CLOSE"]
    stops = [e for e in events if e["event_type"] == "ADJUST_STOP"]
    realized_gross = sum(float(e.get("realized_pnl") or 0.0) for e in closes)
    fees = sum(float(e.get("fee") or 0.0) for e in events)
    closed_wins = [e for e in closes if float(e.get("realized_pnl") or 0.0) > 0]
    closed_losses = [e for e in closes if float(e.get("realized_pnl") or 0.0) < 0]
    avg_win = sum(float(e.get("realized_pnl") or 0.0) for e in closed_wins) / len(closed_wins) if closed_wins else 0.0
    avg_loss = abs(sum(float(e.get("realized_pnl") or 0.0) for e in closed_losses) / len(closed_losses)) if closed_losses else 0.0

    open_rows = [dict(r) for r in conn.execute("SELECT * FROM positions WHERE status='OPEN' ORDER BY id ASC").fetchall()]
    open_views = []
    unrealized = 0.0
    for p in open_rows:
        root = (p.get("root") or U.root_from_symbol(p.get("symbol", ""))).upper()
        spec = C.get_spec(root, rules)
        bar = _bar_for_date(conn, U.main_symbol(root), date)
        last = U.safe_float(bar["close"]) if bar else None
        lots = int(p.get("lots") or 0)
        entry = float(p.get("entry_price") or 0.0)
        sign = 1.0 if str(p.get("direction")).upper() == "LONG" else -1.0
        upl = (last - entry) * lots * float(spec["multiplier"]) * sign if last is not None else None
        if upl is not None:
            unrealized += upl
        open_views.append({
            "id": p["id"], "symbol": p["symbol"], "root": root, "direction": p["direction"],
            "lots": lots, "entry_price": entry, "stop_loss": p.get("stop_loss"),
            "last_price": last, "unrealized_pnl": round(upl, 2) if upl is not None else None,
            "opened_at": p.get("opened_at"), "signal_id": p.get("signal_id"),
            "source": p.get("source"),
        })

    comparisons = []
    for e in opens:
        sig = signal_map.get(e.get("signal_id") or "")
        if sig is None:
            cand = [s for s in signal_map.values() if (s.get("root") or "").upper() == (e.get("root") or "").upper()]
            sig = sorted(cand, key=lambda x: x.get("trade_date") or "")[-1] if cand else None
        if sig and sig.get("entry") is not None and e.get("price") is not None:
            diff = float(e["price"]) - float(sig["entry"])
            comparisons.append({
                "event_id": e["event_id"], "root": e.get("root"), "signal_id": sig.get("signal_id"),
                "signal_entry": sig.get("entry"), "actual_price": e.get("price"),
                "diff": round(diff, 4),
                "diff_pct": round(diff / float(sig["entry"]) * 100.0, 4) if sig.get("entry") else None,
            })

    return {
        "events": events,
        "open_events": opens, "close_events": closes, "stop_events": stops,
        "realized_pnl_gross": round(realized_gross, 2),
        "fees": round(fees, 2),
        "realized_pnl_net": round(realized_gross - fees, 2),
        "unrealized_pnl": round(unrealized, 2),
        "open_positions": open_views,
        "trade_count": len(closes),
        "win_count": len(closed_wins), "loss_count": len(closed_losses),
        "win_rate_pct": round(len(closed_wins) / len(closes) * 100.0, 2) if closes else None,
        "payoff_ratio": round(avg_win / avg_loss, 4) if avg_loss > 0 else None,
        "price_comparison": comparisons,
    }


def _market_summary(conn, date: str) -> Dict[str, Any]:
    rows = conn.execute(
        "SELECT symbol, close FROM bars WHERE period='daily' AND datetime = ? ORDER BY symbol", (date,)
    ).fetchall()
    prev_rows = conn.execute(
        "SELECT symbol, close FROM bars WHERE period='daily' AND datetime = (SELECT MAX(datetime) FROM bars WHERE period='daily' AND datetime < ?)",
        (date,),
    ).fetchall()
    prev = {r["symbol"]: float(r["close"]) for r in prev_rows if r["close"] is not None}
    movers = []
    up = down = 0
    for r in rows:
        sym = r["symbol"]
        if sym not in prev or r["close"] is None or prev[sym] == 0:
            continue
        chg = (float(r["close"]) - prev[sym]) / prev[sym] * 100.0
        if chg > 0:
            up += 1
        elif chg < 0:
            down += 1
        movers.append({"symbol": sym, "change_pct": round(chg, 3), "close": float(r["close"])})
    movers.sort(key=lambda x: -x["change_pct"])
    return {
        "date": date, "bars_count": len(rows), "up": up, "down": down,
        "top_gainers": movers[:5], "top_losers": list(reversed(movers[-5:])),
        "available": len(rows) > 0,
    }


def _llm_narrative(doc: Dict[str, Any]) -> Optional[str]:
    status = LLM.status()
    if not status.get("configured"):
        return None
    evidence = {
        "date": doc.get("date"),
        "market_summary": doc.get("market_summary"),
        "signal_performance": doc.get("signal_performance"),
        "manual_trading": {k: (doc.get("manual_trading") or {}).get(k) for k in (
            "realized_pnl_gross", "fees", "realized_pnl_net", "unrealized_pnl", "trade_count",
            "win_count", "loss_count", "win_rate_pct", "payoff_ratio")},
        "account": doc.get("account"),
        "error_analysis": doc.get("error_analysis", [])[:8],
        "improvements": doc.get("improvements", []),
    }
    res = LLM.chat([
        {"role": "system", "content": "你是期货复盘助手。只能引用给定证据，严禁计算或编造任何数字、价格、盈亏。用简洁中文总结当日成功、失败与错失机会，150字内。"},
        {"role": "user", "content": json.dumps(U.to_jsonable(evidence), ensure_ascii=False)},
    ], max_tokens=400, temperature=0.2)
    return res.get("text") if res.get("ok") else None


def _build_markdown(doc: Dict[str, Any]) -> str:
    date = doc["date"]
    sig_stats = doc["signal_performance"]
    man = doc["manual_trading"]
    acct = doc["account"]
    lines: List[str] = []
    lines.append(f"# 每日复盘 {date}")
    lines.append("")
    lines.append(f"- 生成时间：{doc['generated_at']}")
    lines.append("- 事实来源：data/trading.db（行情、交易建议信号、人工申报成交、持仓）+ 确定性 Python 计算")
    lines.append("- 口径：`paper` 为交易建议模拟表现，`manual` 为人工申报成交账本，两者分账统计、不混算；无人工成交的品种不计入实际账户盈亏。")
    lines.append("- 声明：本系统不包含任何自动下单功能；实盘由账户持有人本人在期货公司软件人工下单。")
    lines.append("")

    lines.append("## 一、市场总结")
    ms = doc["market_summary"]
    if not ms.get("available"):
        lines.append("- 当日行情数据缺失。")
    else:
        lines.append(f"- 当日有行情品种 {ms['bars_count']} 个，上涨 {ms['up']} / 下跌 {ms['down']}。")
        if ms.get("top_gainers"):
            lines.append("- 涨幅居前：" + "；".join("%s %+.2f%%" % (x["symbol"], x["change_pct"]) for x in ms["top_gainers"]))
        if ms.get("top_losers"):
            lines.append("- 跌幅居前：" + "；".join("%s %+.2f%%" % (x["symbol"], x["change_pct"]) for x in ms["top_losers"]))
    lines.append("")

    lines.append("## 二、机会总结")
    lines.append(f"- 当日系统共生成交易建议 {sig_stats['total_suggestions']} 条：通过风控 {sig_stats['approved']}、观望 {sig_stats['watch']}、拒绝 {sig_stats['rejected']}。")
    approved_syms = [r["symbol"] for r in doc["signals"] if r["verdict"] == "APPROVED"]
    lines.append("- 通过风控候选：" + ("、".join(approved_syms) if approved_syms else "无"))
    lines.append("")

    lines.append("## 三、信号表现（交易建议模拟表现）")
    if not doc["signals"]:
        lines.append("- 当日无交易建议记录。")
    else:
        lines.append("| Signal ID | 品种 | 方向 | 风控结论 | 入场 | 硬止损 | 目标 | 手数 | 结果 | 出场价 | 模拟盈亏(元) | R倍数 |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for r in doc["signals"]:
            lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                r.get("signal_id"), r.get("symbol"), r.get("direction") or "—", r.get("verdict") or "—",
                _fmt(r.get("entry"), 4), _fmt(r.get("hard_stop"), 4), _fmt(r.get("target"), 4),
                r.get("lots"), r.get("outcome"), _fmt(r.get("exit_price"), 4),
                _fmt(r.get("pnl"), 2), _fmt(r.get("r_multiple"), 2)))
    lines.append("")
    lines.append(f"- 触发成交 {sig_stats['filled']} 笔（止盈 {sig_stats['target']} / 止损 {sig_stats['stopped']} / 收盘平仓 {sig_stats['closed_eod']} / 未触发 {sig_stats['not_triggered']} / 缺数据 {sig_stats['no_data']}）。")
    lines.append(f"- 胜率：{_fmt(sig_stats['win_rate_pct'])}%　盈亏比：{_fmt(sig_stats['payoff_ratio'], 4)}　盈利因子：{_fmt(sig_stats['profit_factor'], 4)}")
    lines.append(f"- 交易建议模拟盈亏（paper 口径）：{_fmt(sig_stats['total_pnl'], 2)} 元")
    lines.append("")

    lines.append("## 四、成交情况（人工申报成交）")
    if not man["events"]:
        lines.append("- 当日无人工申报成交记录。")
    else:
        lines.append(f"- 事件数 {len(man['events'])}：开仓/加仓 {len(man['open_events'])}、平仓 {len(man['close_events'])}、改止损 {len(man['stop_events'])}。")
        lines.append("")
        lines.append("| 事件ID | 类型 | 品种 | 方向 | 手数 | 价格 | 手续费 | 已实现盈亏(元) | 时间 |")
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for e in man["events"]:
            lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                e.get("event_id"), e.get("event_type"), e.get("root") or e.get("symbol"),
                e.get("direction") or "—", e.get("lots") or "—", _fmt(e.get("price"), 4),
                _fmt(e.get("fee"), 2), _fmt(e.get("realized_pnl"), 2), e.get("trade_time")))
    if man["price_comparison"]:
        lines.append("")
        lines.append("### AI 建议价格 vs 实际成交价格")
        lines.append("| 品种 | Signal ID | 建议入场 | 实际成交 | 偏差 | 偏差% |")
        lines.append("|---|---|---|---|---|---|")
        for c in man["price_comparison"]:
            lines.append("| %s | %s | %s | %s | %s | %s |" % (
                c.get("root"), c.get("signal_id"), _fmt(c.get("signal_entry"), 4),
                _fmt(c.get("actual_price"), 4), _fmt(c.get("diff"), 4), _fmt(c.get("diff_pct"), 3)))
    lines.append("")

    lines.append("## 五、盈亏分析")
    lines.append(f"- 人工申报已实现盈亏（毛）：{_fmt(man['realized_pnl_gross'], 2)} 元")
    lines.append(f"- 交易成本（手续费）：{_fmt(man['fees'], 2)} 元")
    lines.append(f"- 人工申报已实现盈亏（净）：{_fmt(man['realized_pnl_net'], 2)} 元")
    if man["open_positions"]:
        lines.append(f"- 人工申报未实现盈亏：{_fmt(man['unrealized_pnl'], 2)} 元（持仓 {len(man['open_positions'])} 笔）")
        for p in man["open_positions"]:
            lines.append("  - #%s %s %s %s手 开仓 %s 现价 %s 未实现 %s（人工申报）" % (
                p["id"], p["symbol"], p["direction"], p["lots"], _fmt(p["entry_price"], 4),
                _fmt(p["last_price"], 4), _fmt(p["unrealized_pnl"], 2)))
    else:
        lines.append("- 人工申报当前无未平仓持仓。")
    lines.append(f"- 建议模拟盈亏（paper 口径，非账户盈亏）：{_fmt(sig_stats['total_pnl'], 2)} 元")
    lines.append(f"- 账户权益（合并账面）：{_fmt(acct['equity'], 2)} 元　当日实现盈亏：{_fmt(acct['day_pnl'], 2)} 元　当日回撤：{_fmt(acct['day_drawdown_pct'], 3)}%")
    books = acct.get("books") or {}
    if books:
        lines.append("  - paper 账本权益：%s 元（已实现净 %s）" % (_fmt(books.get("paper", {}).get("equity"), 2), _fmt(books.get("paper", {}).get("realized_pnl_net"), 2)))
        lines.append("  - manual 账本权益：%s 元（已实现净 %s）" % (_fmt(books.get("manual", {}).get("equity"), 2), _fmt(books.get("manual", {}).get("realized_pnl_net"), 2)))
    lines.append("")

    lines.append("## 六、策略表现")
    lines.append(f"- 交易建议（paper）：触发 {sig_stats['filled']} 笔，胜率 {_fmt(sig_stats['win_rate_pct'])}%，盈亏比 {_fmt(sig_stats['payoff_ratio'], 4)}，平均 R {_fmt(sig_stats['avg_r_multiple'], 4)}。")
    lines.append(f"- 人工申报（manual）：平仓 {man['trade_count']} 笔，胜率 {_fmt(man['win_rate_pct'])}%，盈亏比 {_fmt(man['payoff_ratio'], 4)}。")
    lines.append("")

    lines.append("## 七、风险分析")
    lines.append(f"- 账户权益 {_fmt(acct['equity'], 2)} 元，已用保证金 {_fmt(acct['used_margin'], 2)} 元，保证金占用 {_fmt(acct['used_margin'] / acct['equity'] * 100.0 if acct['equity'] else None, 3)}%。")
    sectors: Dict[str, int] = {}
    for p in man["open_positions"]:
        sec = (C.product_map().get(p["root"], {}) or {}).get("sector", "未知")
        sectors[sec] = sectors.get(sec, 0) + 1
    if sectors:
        lines.append("- 持仓板块集中度：" + "；".join("%s %d 个" % (k, v) for k, v in sorted(sectors.items())) + "。")
    else:
        lines.append("- 当前无持仓集中度风险。")
    lines.append(f"- 当交易日回撤 {_fmt(acct['day_drawdown_pct'], 3)}%，熔断阈值 {C.load_rules()['risk']['daily_drawdown_circuit_pct']}%。")
    lines.append("")

    lines.append("## 八、错误分析")
    errs = doc["error_analysis"]
    if not errs:
        lines.append("- 当日无可识别的错误或错失机会。")
    else:
        for e in errs:
            lines.append("- " + e)
    lines.append("")

    lines.append("## 九、改进建议")
    for s in doc["improvements"]:
        lines.append("- " + s)
    lines.append("")
    lines.append("## 十、AI 复盘解读（模型仅做文字解读，不参与任何数字计算）")
    if doc.get("ai_narrative"):
        lines.append(doc["ai_narrative"])
    else:
        lines.append("- 模型未配置或已降级，本复盘为确定性摘要。")
    lines.append("")
    return "\n".join(lines)


def run_daily_review(date: Optional[str] = None, db_path: Optional[str] = None) -> Dict[str, Any]:
    rules = C.load_rules()
    with D.connect(db_path) as conn:
        if not date:
            today = C.today_str()
            today_bars = conn.execute("SELECT COUNT(*) AS c FROM bars WHERE period='daily' AND datetime=?", (today,)).fetchone()["c"]
            today_sig = conn.execute("SELECT COUNT(*) AS c FROM signals WHERE trade_date=?", (today,)).fetchone()["c"]
            if today_bars or today_sig:
                date = today
            else:
                date = MQ.latest_daily_date(conn) or today
        date = date[:10]

        sig_rows = SM.list_signals(conn, trade_date=date)
        signal_map = {s["signal_id"]: s for s in sig_rows}
        results = [_eval_signal(conn, s, date, rules) for s in sig_rows]
        sig_stats = _stats_for_signals(results)

        # Idempotent rewrite of paper book for this date
        conn.execute("DELETE FROM paper_trades WHERE trade_date = ?", (date,))
        conn.execute("DELETE FROM equity_events WHERE date = ? AND book = 'paper' AND source = 'paper_review'", (date,))
        now = C.now_iso()
        for r in results:
            SM.update_status(conn, r["signal_id"], SM.STATUS_EXPIRED if r["outcome"] in ("NOT_TRIGGERED", "NO_DATA") else (
                SM.STATUS_TRIGGERED if r["verdict"] == "APPROVED" else (
                    SM.STATUS_WATCH if r["verdict"] == "WATCH" else SM.STATUS_REJECTED)),
                outcome=r["outcome"], exit_price=r["exit_price"], pnl=r["pnl"], r_multiple=r["r_multiple"], reviewed_at=now)
            if r["verdict"] == "APPROVED":
                conn.execute(
                    """INSERT INTO paper_trades (trade_date, signal_id, symbol, direction, entry, exit_price, hard_stop,
                                                 target, lots, outcome, pnl, r_multiple, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(trade_date, signal_id) DO UPDATE SET
                         symbol=excluded.symbol, direction=excluded.direction, entry=excluded.entry,
                         exit_price=excluded.exit_price, hard_stop=excluded.hard_stop, target=excluded.target,
                         lots=excluded.lots, outcome=excluded.outcome, pnl=excluded.pnl,
                         r_multiple=excluded.r_multiple, updated_at=excluded.updated_at""",
                    (date, r["signal_id"], r["symbol"], r["direction"], r["entry"], r["exit_price"],
                     r["hard_stop"], r["target"], r["lots"], r["outcome"], r["pnl"] or 0.0,
                     r["r_multiple"], now),
                )
                if r["outcome"] in ("TARGET", "STOPPED", "CLOSED_EOD") and r["pnl"] is not None:
                    conn.execute(
                        "INSERT INTO equity_events (date, book, source, ref, pnl, fee, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (date, "paper", "paper_review", "paper:%s:%s" % (date, r["symbol"]), float(r["pnl"]), 0.0,
                         "%s %s %s" % (r["symbol"], r["direction"], r["outcome"]), now),
                    )

        manual = _manual_analysis(conn, date, rules, signal_map)
        market = _market_summary(conn, date)
        acct = RISK.account_state(conn, rules, date)

        # error analysis
        errors: List[str] = []
        for r in results:
            if r["outcome"] == "NO_DATA":
                errors.append("%s(%s) 缺少 %s 日线数据，无法评估信号结果（数据缺失）" % (r["symbol"], r["signal_id"], date))
            elif r["outcome"] == "STOPPED":
                errors.append("%s(%s) 触发止损，方向判断失败（模拟）" % (r["symbol"], r["signal_id"]))
        for r in results:
            if r["outcome"] == "NOT_TRIGGERED" and r["verdict"] == "APPROVED":
                errors.append("%s(%s) 入场条件未触发，属于错失/等待机会" % (r["symbol"], r["signal_id"]))
        missed_manual = [c for c in manual["price_comparison"] if c.get("diff_pct") is not None and abs(c["diff_pct"]) > 0.5]
        for c in missed_manual:
            errors.append("%s 实际成交价与建议入场价偏差 %.2f%%（建议 %s，实际 %s）" % (
                c["root"], c["diff_pct"], _fmt(c["signal_entry"], 4), _fmt(c["actual_price"], 4)))

        improvements: List[str] = []
        if sig_stats["filled"] == 0 and sig_stats["total_suggestions"] > 0:
            improvements.append("当日建议未触发成交，建议检查入场条件区间与波动率匹配度，避免追高/追空。")
        if sig_stats["stopped"] > 0:
            improvements.append("出现止损信号，建议复核 ATR 止损倍数与板块相关性控制，避免同板块过度集中。")
        if sig_stats["no_data"] > 0:
            improvements.append("部分信号缺少当日行情，建议核查行情采集任务与数据源稳定性。")
        if manual["events"] and manual["open_positions"]:
            improvements.append("有未平仓人工申报持仓，次日需重点跟踪止损与失效条件，并评估是否继续持有。")
        if manual["fees"] > 0:
            improvements.append("当日交易成本合计 %.2f 元，注意控制频繁交易带来的摩擦成本。" % manual["fees"])
        if not improvements:
            improvements.append("保持纪律：继续以确定性风控为准，数据不完整时坚持观望。")

        doc = {
            "date": date, "generated_at": now,
            "market_summary": market,
            "signals": results,
            "signal_performance": sig_stats,
            "manual_trading": manual,
            "account": {
                "equity": acct["equity"], "day_pnl": acct["day_pnl"],
                "day_drawdown_pct": acct["day_drawdown_pct"], "used_margin": acct["used_margin"],
                "unrealized_pnl": acct["unrealized_pnl"], "realized_pnl_gross": acct["realized_pnl_gross"],
                "fees": acct["fees"], "realized_pnl_net": acct["realized_pnl_net"],
                "books": acct["books"],
            },
            "error_analysis": errors,
            "improvements": improvements,
            "disclaimer": "本复盘由确定性 Python 计算；不构成投资建议；系统不包含自动下单。",
        }
        doc["ai_narrative"] = _llm_narrative(doc)
        doc["llm_status"] = {
            "configured": bool((LLM.status() or {}).get("configured")),
            "model": (LLM.status() or {}).get("model"),
            "degraded": bool((LLM.status() or {}).get("degraded")),
        }

        year, month = date[:4], date[5:7]
        out_dir = C.reviews_dir() / year / month
        out_dir.mkdir(parents=True, exist_ok=True)
        md_path = out_dir / ("%s.md" % date)
        json_path = out_dir / ("%s.json" % date)
        md_path.write_text(_build_markdown(doc), encoding="utf-8")
        U.save_json(json_path, doc)
        conn.execute(
            "INSERT INTO reviews (trade_date, md_path, json_path, summary_json, created_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(trade_date) DO UPDATE SET md_path=excluded.md_path, json_path=excluded.json_path, "
            "summary_json=excluded.summary_json, created_at=excluded.created_at",
            (date, str(md_path), str(json_path),
             json.dumps(U.to_jsonable({
                 "signal_performance": sig_stats,
                 "manual": {k: manual[k] for k in ("realized_pnl_gross", "fees", "realized_pnl_net", "unrealized_pnl", "trade_count")},
                 "account": doc["account"],
             }), ensure_ascii=False), now),
        )
        D.save_snapshot(conn, "review_%s" % date, doc, as_of=now)

    return {
        "ok": True, "script": "daily_review.run_daily_review", "date": date, "generated_at": now,
        "md_path": str(md_path), "json_path": str(json_path),
        "signal_performance": sig_stats,
        "manual_trading": {k: manual[k] for k in ("realized_pnl_gross", "fees", "realized_pnl_net", "unrealized_pnl", "trade_count", "win_rate_pct")},
        "account": doc["account"],
        "error_count": len(errors), "improvements": improvements,
    }


def list_reviews(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    with D.connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM reviews ORDER BY trade_date DESC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["summary"] = json.loads(d.get("summary_json") or "{}")
            except Exception:
                d["summary"] = {}
            out.append(d)
        return out


def get_review(date: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    with D.connect(db_path) as conn:
        row = conn.execute("SELECT * FROM reviews WHERE trade_date = ?", (date,)).fetchone()
        if row:
            doc = D.load_snapshot(conn, "review_%s" % date)
            if doc and doc.get("payload"):
                return doc["payload"]
    year, month = date[:4], date[5:7]
    p = C.reviews_dir() / year / month / ("%s.json" % date)
    if p.exists():
        return U.load_json(p)
    return None
