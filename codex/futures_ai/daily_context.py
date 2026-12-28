"""Next-day context builder.

Reads yesterday's review + ledger + current positions + recent performance so
Hermes does not rely on conversational memory. Facts come from DB/files.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from . import analog as ANALOG
from . import common as U
from . import config as C
from . import daily_review as DR
from . import db as D
from . import risk as RISK
from . import signal_manager as SM


def _latest_review_before(conn, for_date: str) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT * FROM reviews WHERE trade_date < ? ORDER BY trade_date DESC LIMIT 1", (for_date,)
    ).fetchone()
    if not row:
        return None
    snap = D.load_snapshot(conn, "review_%s" % row["trade_date"])
    payload = snap.get("payload") if snap else None
    if payload is None:
        path = row.get("json_path")
        if path and U.load_json:
            try:
                import pathlib

                p = pathlib.Path(path)
                if p.exists():
                    payload = U.load_json(p)
            except Exception:
                payload = None
    return {"trade_date": row["trade_date"], "payload": payload}


def _recent_reviews(conn, for_date: str, limit: int = 5) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT trade_date, summary_json FROM reviews WHERE trade_date < ? ORDER BY trade_date DESC LIMIT ?",
        (for_date, limit),
    ).fetchall()
    out = []
    for r in rows:
        try:
            summary = json.loads(r["summary_json"] or "{}")
        except Exception:
            summary = {}
        out.append({"trade_date": r["trade_date"], "summary": summary})
    return out


def build_next_day_context(for_date: Optional[str] = None, db_path: Optional[str] = None, persist: bool = True) -> Dict[str, Any]:
    with D.connect(db_path) as conn:
        if not for_date:
            row = conn.execute("SELECT MAX(trade_date) AS d FROM reviews").fetchone()
            base = row["d"] if row and row["d"] else C.today_str()
            for_date = U.next_trading_day(base)
        for_date = for_date[:10]

        warnings: List[str] = []
        prev = _latest_review_before(conn, for_date)
        prev_review = prev["payload"] if prev else None
        prev_date = prev["trade_date"] if prev else None
        if not prev_review:
            warnings.append("未找到 %s 之前的复盘记录" % for_date)

        prev_signals: List[Dict[str, Any]] = []
        unfinished: List[Dict[str, Any]] = []
        if prev_date:
            prev_signals = SM.list_signals(conn, trade_date=prev_date)
        else:
            all_sig = SM.list_signals(conn, limit=50)
            prev_date = all_sig[0]["trade_date"] if all_sig else None
            if prev_date:
                prev_signals = [s for s in all_sig if s["trade_date"] == prev_date]
        for s in prev_signals:
            if s.get("verdict") == "APPROVED" and s.get("outcome") in (None, "NOT_TRIGGERED") and s.get("status") in ("ACTIVE", "EXPIRED"):
                unfinished.append({
                    "signal_id": s.get("signal_id"), "symbol": s.get("symbol"), "root": s.get("root"),
                    "name": s.get("name"), "direction": s.get("direction"),
                    "entry": s.get("entry"), "hard_stop": s.get("hard_stop"), "target": s.get("target"),
                    "lots": s.get("lots"), "status": s.get("status"), "outcome": s.get("outcome"),
                })

        rules = C.load_rules()
        acct = RISK.account_state(conn, rules)
        open_views = [RISK.position_market_view(conn, p, rules) for p in RISK.open_positions(conn)]
        positions = {
            "ok": True, "generated_at": C.now_iso(), "count": len(open_views), "positions": open_views,
            "total_unrealized_pnl": round(sum(float(v.get("unrealized_pnl") or 0.0) for v in open_views), 2),
            "total_margin_used": round(sum(float(v.get("margin_used") or 0.0) for v in open_views), 2),
            "account": acct,
        }
        recent = _recent_reviews(conn, for_date, limit=5)

        analog_roots: List[str] = []
        for p in positions.get("positions") or []:
            r = (p.get("root") or "").upper()
            if r and r not in analog_roots:
                analog_roots.append(r)
        for u in unfinished:
            r = (u.get("root") or "").upper()
            if r and r not in analog_roots:
                analog_roots.append(r)
        for s in prev_signals:
            if s.get("verdict") == "APPROVED":
                r = (s.get("root") or "").upper()
                if r and r not in analog_roots:
                    analog_roots.append(r)
        historical_analogs: Dict[str, Any] = {}
        for r in analog_roots[:6]:
            try:
                historical_analogs[r] = ANALOG.analog_stats(conn, r)
            except Exception as e:  # noqa: BLE001
                historical_analogs[r] = {"ok": False, "root": r, "reason": "%s: %s" % (type(e).__name__, e)}

        # recent performance + consecutive losses
        paper_pnls = []
        win_rates = []
        drawdowns = []
        for r in reversed(recent):
            s = r.get("summary") or {}
            sp = s.get("signal_performance") or {}
            paper_pnls.append(float(sp.get("total_pnl") or 0.0))
            if sp.get("win_rate_pct") is not None:
                win_rates.append(float(sp["win_rate_pct"]))
            acct = s.get("account") or {}
            if acct.get("day_drawdown_pct") is not None:
                drawdowns.append(float(acct["day_drawdown_pct"]))
        consecutive_losses = 0
        for p in reversed(paper_pnls):
            if p < 0:
                consecutive_losses += 1
            else:
                break
        recent_performance = {
            "reviews_count": len(recent),
            "paper_pnl_series": paper_pnls,
            "win_rate_series": win_rates,
            "drawdown_series": drawdowns,
            "consecutive_loss_days": consecutive_losses,
            "max_recent_drawdown_pct": max(drawdowns) if drawdowns else None,
        }

        prev_summary = {}
        if prev_review:
            prev_summary = {
                "signal_performance": prev_review.get("signal_performance"),
                "manual_trading_summary": {
                    k: (prev_review.get("manual_trading") or {}).get(k)
                    for k in ("realized_pnl_gross", "fees", "realized_pnl_net", "unrealized_pnl", "trade_count", "win_rate_pct")
                },
                "account": prev_review.get("account"),
                "market_summary": prev_review.get("market_summary"),
                "error_analysis": prev_review.get("error_analysis", []),
                "improvements": prev_review.get("improvements", []),
            }

        doc = {
            "for_date": for_date,
            "previous_review_date": prev_date,
            "previous_review": prev_summary,
            "previous_signals": [
                {k: s.get(k) for k in ("signal_id", "symbol", "root", "name", "direction", "verdict", "status",
                                       "entry", "hard_stop", "target", "lots", "outcome", "pnl")}
                for s in prev_signals
            ],
            "unfinished_plans": unfinished,
            "current_positions": positions,
            "historical_analogs": historical_analogs,
            "recent_reviews": recent,
            "recent_performance": recent_performance,
            "risk_changes": {
                "current_day_drawdown_pct": (positions.get("account") or {}).get("day_drawdown_pct"),
                "current_used_margin": (positions.get("account") or {}).get("used_margin"),
                "current_equity": (positions.get("account") or {}).get("equity"),
                "recent_max_drawdown_pct": recent_performance["max_recent_drawdown_pct"],
            },
            "warnings": warnings,
            "generated_at": C.now_iso(),
        }
        if persist:
            path = C.context_dir() / ("%s.json" % for_date)
            U.save_json(path, doc)
            D.save_snapshot(conn, "context_%s" % for_date, doc, as_of=doc["generated_at"])
            doc["context_path"] = str(path)
        return doc


def load_context(for_date: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    with D.connect(db_path) as conn:
        snap = D.load_snapshot(conn, "context_%s" % for_date)
        if snap and snap.get("payload"):
            return snap["payload"]
    p = C.context_dir() / ("%s.json" % for_date)
    if p.exists():
        return U.load_json(p)
    return None


def context_summary_text(ctx: Optional[Dict[str, Any]]) -> str:
    if not ctx:
        return "无昨日复盘上下文。"
    prev = ctx.get("previous_review_date")
    if not prev:
        return "无昨日复盘记录（首次运行或历史数据缺失）。"
    rp = ctx.get("recent_performance") or {}
    pos = (ctx.get("current_positions") or {}).get("count", 0)
    acc = (ctx.get("current_positions") or {}).get("account") or {}
    lines = [
        "已读取昨日复盘（%s）：" % prev,
        "当前持仓 %d 笔，账户权益 %s 元，当日回撤 %s%%。" % (
            pos, U.fmt(acc.get("equity"), 2), U.fmt(acc.get("day_drawdown_pct"), 3)),
        "近期连续亏损天数 %s；未完成交易计划 %d 条。" % (
            rp.get("consecutive_loss_days"), len(ctx.get("unfinished_plans") or [])),
    ]
    prev_review = ctx.get("previous_review") or {}
    if prev_review.get("improvements"):
        lines.append("昨日改进建议：" + "；".join(prev_review["improvements"][:3]))
    analogs = ctx.get("historical_analogs") or {}
    if analogs:
        parts = []
        for root, a in list(analogs.items())[:4]:
            if a.get("ok") and a.get("up_rate_pct") is not None:
                parts.append("%s 相似样本上涨率 %s%% / 平均后续 %s%%" % (
                    root, U.fmt(a.get("up_rate_pct"), 1), U.fmt(a.get("avg_forward_pct"), 2)))
        if parts:
            lines.append("历史相似行情：" + "；".join(parts))
    return "\n".join(lines)
