"""Trade advisor: orchestrates scan -> counter-check -> risk -> signal cards.

All numbers are deterministic Python output. The LLM never computes prices, lots
or risk amounts.
"""
from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Dict, List, Optional

from . import common as U
from . import config as C
from . import daily_context as CTX
from . import db as D
from . import market_query as MQ
from . import risk as RISK
from . import screener as SCREEN
from . import signal_manager as SM


def _round_tick(price: Optional[float], tick: Optional[float]) -> Optional[float]:
    if price is None:
        return None
    if not tick or tick <= 0:
        return round(price, 4)
    return round(round(price / tick) * tick, 6)


def _period_trend(conn, symbol: str, period: str) -> Optional[str]:
    bars = MQ.recent_bars(conn, symbol, period, limit=80)
    closes = [float(b["close"]) for b in bars if b.get("close") is not None]
    if len(closes) < 20:
        return None
    sma5 = sum(closes[-5:]) / 5.0
    sma20 = sum(closes[-20:]) / 20.0
    last = closes[-1]
    if last > sma20 and sma5 > sma20:
        return "LONG"
    if last < sma20 and sma5 < sma20:
        return "SHORT"
    return "NEUTRAL"


def counter_check(conn, symbol: str, direction: str) -> Dict[str, Any]:
    if direction not in ("LONG", "SHORT"):
        return {"ok": False, "conflicts": [], "missing": [], "note": "方向中性，无需反向校验"}
    conflicts: List[str] = []
    missing: List[str] = []
    trends: Dict[str, Optional[str]] = {}
    for p in ("60m", "15m"):
        t = _period_trend(conn, symbol, p)
        trends[p] = t
        if t is None:
            missing.append(p)
        elif t != "NEUTRAL" and t != direction:
            conflicts.append(p)
    ok = not (len(conflicts) >= 2)
    note = "分钟周期反向冲突: %s" % ",".join(conflicts) if conflicts else "分钟周期未发现明显反向冲突"
    if missing:
        note += "；分钟数据缺失: %s" % ",".join(missing)
    return {"ok": ok, "conflicts": conflicts, "missing": missing, "trends": trends, "note": note}


def _logic_text(c: Dict[str, Any], direction: str) -> str:
    parts = []
    score = float(c.get("score") or 0.0)
    parts.append("日线趋势评分 %.2f（%s）" % (score, direction))
    for k, v in (c.get("score_components") or {}).items():
        parts.append("%s=%+.2f" % (k, float(v)))
    if c.get("volume_ratio_20d") is not None:
        parts.append("20日量比 %.2f" % c["volume_ratio_20d"])
    if c.get("oi_change_5d_pct") is not None:
        parts.append("5日持仓变化 %.2f%%" % c["oi_change_5d_pct"])
    if c.get("rsi14") is not None:
        parts.append("RSI14 %.1f" % c["rsi14"])
    return "；".join(parts)


def _invalidations(c: Dict[str, Any], stop: Optional[float], direction: str, spec: Dict[str, Any]) -> List[str]:
    out = []
    if stop is not None:
        out.append("价格触及硬止损 %.4f" % stop)
    if direction == "LONG" and c.get("sma20") is not None:
        out.append("日线收盘跌破 SMA20 %.4f" % c["sma20"])
    if direction == "SHORT" and c.get("sma20") is not None:
        out.append("日线收盘突破 SMA20 %.4f" % c["sma20"])
    out.append("行情数据源中断或数据过期")
    out.append("触发硬风控熔断或板块持仓超限")
    return out


def _confidence(c: Dict[str, Any], counter: Dict[str, Any], verdict: str) -> str:
    if verdict != "APPROVED":
        return "观望"
    score = abs(float(c.get("score") or 0.0))
    vr = U.safe_float(c.get("volume_ratio_20d")) or 0.0
    if score >= 50 and vr >= 1.2 and counter.get("ok") and not counter.get("missing"):
        return "高"
    if score >= 35 and counter.get("ok"):
        return "中"
    return "低"


def resolve_for_date(as_of: Optional[str], for_date: Optional[str] = None) -> str:
    if for_date:
        return for_date
    today = C.today_str()
    if as_of and today > as_of:
        fd = today
    elif as_of:
        fd = U.next_trading_day(as_of)
    else:
        fd = today
    d = datetime.strptime(fd, "%Y-%m-%d").date()
    while d.weekday() >= 5:
        d = datetime.strptime(U.next_trading_day(d.isoformat()), "%Y-%m-%d").date()
    return d.isoformat()


def generate_trade_recommendations(
    for_date: Optional[str] = None,
    top_n: Optional[int] = None,
    db_path: Optional[str] = None,
    include_context: bool = True,
) -> Dict[str, Any]:
    rules = C.load_rules()
    integrity = RISK.rules_integrity()
    overview = MQ.get_market_overview(db_path)
    generated = C.now_iso()

    if not overview.get("ready_for_advice"):
        out = {
            "ok": False, "ready": False, "generated_at": generated,
            "for_date": for_date or C.today_str(),
            "data_status": overview.get("data_status"),
            "not_ready_reasons": overview.get("not_ready_reasons", []),
            "warnings": overview.get("warnings", []),
            "overview": _overview_brief(overview),
            "recommendations": [],
            "summary": {"total_candidates": 0, "approved": 0, "watch": 0, "rejected": 0, "top_pick": None},
            "risk_check": {"integrity": integrity, "account": None},
            "context": None,
            "message": "行情数据不完整或已过期，已暂停生成新信号；请先更新行情与情报，当前结论：观望。",
        }
        with D.connect(db_path) as conn:
            D.save_snapshot(conn, "advice_latest", out, as_of=generated)
        return out

    with D.connect(db_path) as conn:
        screened = SCREEN.screen_universe(conn, top_n=top_n, db_path=db_path)
        candidates = screened.get("candidates", [])
        fd = resolve_for_date(screened.get("as_of"), for_date)
        expired_count = SM.expire_active_before(conn, fd)
        account = RISK.account_state(conn, rules, fd)

        recommendations: List[Dict[str, Any]] = []
        approved_count = watch_count = rejected_count = 0
        for c in candidates:
            root = c["root"]
            spec = C.get_spec(root, rules)
            tick = float(spec["tick_size"])
            direction = c.get("trend") or "NEUTRAL"
            close = float(c["close"])
            entry = _round_tick(close, tick)
            atr14 = U.safe_float(c.get("atr14"))
            stop = _round_tick(U.safe_float(c.get("stop_ref")), tick) if direction in ("LONG", "SHORT") else None
            target = _round_tick(U.safe_float(c.get("target_ref")), tick) if direction in ("LONG", "SHORT") else None
            if direction == "LONG":
                entry_low, entry_high = _round_tick(close - 0.25 * (atr14 or 0.0), tick), _round_tick(close + 0.25 * (atr14 or 0.0), tick)
            elif direction == "SHORT":
                entry_low, entry_high = _round_tick(close - 0.25 * (atr14 or 0.0), tick), _round_tick(close + 0.25 * (atr14 or 0.0), tick)
            else:
                entry_low = entry_high = None

            cand_eval = dict(c)
            cand_eval["entry"] = entry
            risk_eval = RISK.evaluate_candidate(conn, cand_eval, rules, integrity, fd)

            counter = counter_check(conn, c.get("contract") or c["symbol"], direction)
            verdict = risk_eval["verdict"]
            reasons = list(risk_eval.get("reasons") or [])
            if verdict == "APPROVED" and not counter.get("ok"):
                verdict = "WATCH"
                reasons.append("反向研究校验未通过：%s" % counter.get("note"))
            elif counter.get("conflicts"):
                reasons.append("反向校验提示：%s" % counter.get("note"))

            status = SM.VERDICT_STATUS.get(verdict, "WATCH")
            confidence = _confidence(c, counter, verdict)
            signal_id = SM.make_signal_id(fd, root)
            strategy = _strategy_name(direction)
            logic = _logic_text(c, direction)
            if verdict != "APPROVED":
                lots = 0
                risk_amount = 0.0
                margin_required = 0.0
                risk_pct = 0.0
                rr_ratio = risk_eval.get("rr_ratio")
            else:
                lots = int(risk_eval["lots"])
                risk_amount = float(risk_eval["risk_amount"])
                margin_required = float(risk_eval["margin_required"])
                risk_pct = float(risk_eval["risk_pct"])
                rr_ratio = risk_eval.get("rr_ratio")

            sig = {
                "signal_id": signal_id, "trade_date": fd, "for_date": fd,
                "symbol": c["symbol"], "contract": c.get("contract") or c["symbol"],
                "root": root, "name": c.get("name"), "exchange": c.get("exchange"), "sector": c.get("sector"),
                "direction": direction if direction in ("LONG", "SHORT") else "NEUTRAL",
                "verdict": verdict, "status": status, "strategy": strategy,
                "entry": entry, "entry_low": entry_low, "entry_high": entry_high,
                "hard_stop": stop, "target": target, "lots": lots,
                "confidence": confidence, "score": c.get("score"), "atr14": atr14,
                "price": close, "price_time": c.get("as_of"), "price_source": c.get("source"),
                "risk_amount": round(risk_amount, 2), "margin_required": round(margin_required, 2),
                "risk_pct": round(risk_pct, 3), "rr_ratio": rr_ratio,
                "reasons": reasons, "invalidations": _invalidations(c, stop, direction, spec),
                "logic": logic, "data_status": overview.get("data_status"),
                "expires_at": "%sT15:00:00+08:00" % fd,
                "counter_check": counter,
            }
            saved = SM.upsert_signal(conn, sig)
            rec = dict(sig)
            rec["status"] = saved.get("status", status)
            recommendations.append(rec)
            if verdict == "APPROVED":
                approved_count += 1
            elif verdict == "REJECTED":
                rejected_count += 1
            else:
                watch_count += 1

        approved = [r for r in recommendations if r["verdict"] == "APPROVED"]
        top_pick = max(approved, key=lambda r: abs(float(r.get("score") or 0.0))) if approved else None

        out = {
            "ok": True, "ready": True, "generated_at": generated,
            "for_date": fd, "data_status": overview.get("data_status"),
            "overview": _overview_brief(overview),
            "recommendations": recommendations,
            "summary": {
                "total_candidates": len(recommendations),
                "approved": approved_count, "watch": watch_count, "rejected": rejected_count,
                "top_pick": top_pick["signal_id"] if top_pick else None,
            },
            "risk_check": {
                "integrity": integrity,
                "account": {k: account[k] for k in (
                    "initial_equity", "equity", "realized_pnl_net", "unrealized_pnl", "day_pnl",
                    "day_drawdown_pct", "used_margin", "open_positions", "books")},
                "thresholds": {
                    "max_risk_per_trade_pct": rules["risk"]["max_risk_per_trade_pct"],
                    "max_total_margin_pct": rules["risk"]["max_total_margin_pct"],
                    "max_symbols_per_sector": rules["risk"]["max_symbols_per_sector"],
                    "daily_drawdown_circuit_pct": rules["risk"]["daily_drawdown_circuit_pct"],
                },
            },
            "screened": {"funnel": screened.get("funnel"), "as_of": screened.get("as_of")},
            "expired_previous_signals": expired_count,
        }

    context = None
    if include_context:
        context = CTX.build_next_day_context(fd, db_path=db_path, persist=True)
    out["context"] = context
    with D.connect(db_path) as conn:
        D.save_snapshot(conn, "advice_latest", out, as_of=generated)
    U.save_json(C.snapshots_dir() / "advice_latest.json", out)
    return out


def _strategy_name(direction: str) -> str:
    if direction == "LONG":
        return "日线趋势跟随-多头"
    if direction == "SHORT":
        return "日线趋势跟随-空头"
    return "观望-无方向"


def _overview_brief(ov: Dict[str, Any]) -> Dict[str, Any]:
    d = ov.get("domestic") or {}
    return {
        "generated_at": ov.get("generated_at"),
        "today": ov.get("today"),
        "trading_date": ov.get("trading_date"),
        "session": ov.get("session"),
        "latest_daily_date": ov.get("latest_daily_date"),
        "data_status": ov.get("data_status"),
        "ready_for_advice": ov.get("ready_for_advice"),
        "not_ready_reasons": ov.get("not_ready_reasons", []),
        "warnings": ov.get("warnings", []),
        "sources": ov.get("sources", []),
        "data_source_label": ov.get("data_source_label"),
        "domestic": {
            "total": d.get("total"), "up": d.get("up"), "down": d.get("down"), "flat": d.get("flat"),
            "avg_change_pct": d.get("avg_change_pct"),
            "top_gainers": d.get("top_gainers", []), "top_losers": d.get("top_losers", []),
            "by_sector": d.get("by_sector", []),
        },
        "global": ov.get("global", {}),
        "news": ov.get("news", [])[:8],
        "macro_events": ov.get("macro_events", [])[:8],
    }


def research_symbol(root: str, db_path: Optional[str] = None) -> Dict[str, Any]:
    root = root.upper()
    pmap = C.product_map()
    if root not in pmap:
        return {"ok": False, "error": "未知品种 %s" % root}
    rules = C.load_rules()
    with D.connect(db_path) as conn:
        symbol = U.main_symbol(root)
        quote = MQ.quotes_map(conn).get(root)
        timeframes: Dict[str, Any] = {}
        for period in ("daily", "60m", "15m", "5m"):
            bars = MQ.recent_bars(conn, symbol, period, limit=120)
            closes = [float(b["close"]) for b in bars if b.get("close") is not None]
            highs = [float(b["high"]) for b in bars if b.get("high") is not None]
            lows = [float(b["low"]) for b in bars if b.get("low") is not None]
            timeframes[period] = {
                "bars": len(bars),
                "last_time": bars[-1]["datetime"] if bars else None,
                "last_close": closes[-1] if closes else None,
                "sma5": U.round_or_none(sum(closes[-5:]) / 5.0 if len(closes) >= 5 else None, 4),
                "sma20": U.round_or_none(sum(closes[-20:]) / 20.0 if len(closes) >= 20 else None, 4),
                "sma60": U.round_or_none(sum(closes[-60:]) / 60.0 if len(closes) >= 60 else None, 4),
                "atr14": U.round_or_none(_atr(highs, lows, closes, 14), 4),
                "trend": _period_trend(conn, symbol, period),
                "source": bars[-1].get("source") if bars else None,
                "series": [{"t": b["datetime"], "o": b["open"], "h": b["high"], "l": b["low"], "c": b["close"],
                            "v": b.get("volume")} for b in bars[-60:]],
            }
        return {
            "ok": True, "root": root, "symbol": symbol,
            "meta": pmap[root], "spec": C.get_spec(root, rules),
            "quote": quote, "timeframes": timeframes,
            "generated_at": C.now_iso(),
        }


def _atr(highs: List[float], lows: List[float], closes: List[float], n: int = 14) -> Optional[float]:
    from . import indicators as IND

    return IND.atr(highs, lows, closes, n)
