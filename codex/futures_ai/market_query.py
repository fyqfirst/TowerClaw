"""Market query service: latest quotes, freshness, session and overview."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from . import common as U
from . import config as C
from . import db as D


def latest_bar(conn, symbol: str, period: str = "daily") -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT * FROM bars WHERE symbol = ? AND period = ? ORDER BY datetime DESC LIMIT 1",
        (symbol, period),
    ).fetchone()
    return dict(row) if row else None


def previous_bar(conn, symbol: str, period: str = "daily", before: Optional[str] = None) -> Optional[Dict[str, Any]]:
    if before:
        row = conn.execute(
            "SELECT * FROM bars WHERE symbol = ? AND period = ? AND datetime < ? ORDER BY datetime DESC LIMIT 1",
            (symbol, period, before),
        ).fetchone()
    else:
        rows = conn.execute(
            "SELECT * FROM bars WHERE symbol = ? AND period = ? ORDER BY datetime DESC LIMIT 2",
            (symbol, period),
        ).fetchall()
        row = rows[1] if len(rows) > 1 else None
    return dict(row) if row else None


def latest_daily_date(conn) -> Optional[str]:
    row = conn.execute("SELECT MAX(datetime) AS d FROM bars WHERE period = 'daily'").fetchone()
    return row["d"] if row and row["d"] else None


def recent_bars(conn, symbol: str, period: str = "daily", limit: int = 120) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM bars WHERE symbol = ? AND period = ? ORDER BY datetime DESC LIMIT ?",
        (symbol, period, limit),
    ).fetchall()
    return list(reversed([dict(r) for r in rows]))


def reference_min_date(today: Optional[str] = None) -> str:
    today = today or C.today_str()
    dt = datetime.strptime(today, "%Y-%m-%d").date()
    if dt.weekday() < 5:
        return U.prev_trading_day(today)
    return U.prev_trading_day(dt.isoformat())


def quotes_map(conn) -> Dict[str, Dict[str, Any]]:
    """Latest daily quote per root, with source & timestamp. No fabrication."""
    pmap = C.product_map()
    out: Dict[str, Dict[str, Any]] = {}
    for root in sorted(pmap.keys()):
        sym = U.main_symbol(root)
        cur = latest_bar(conn, sym, "daily")
        if not cur:
            continue
        prev = previous_bar(conn, sym, "daily", before=cur["datetime"])
        last = U.safe_float(cur.get("close"))
        prev_close = U.safe_float(prev.get("close")) if prev else None
        chg_pct = ((last - prev_close) / prev_close * 100.0) if (last is not None and prev_close) else None
        out[root] = {
            "root": root, "symbol": sym, "name": pmap[root]["name"],
            "exchange": pmap[root]["exchange"], "sector": pmap[root]["sector"],
            "last": last, "prev_close": prev_close,
            "change": round(last - prev_close, 4) if (last is not None and prev_close is not None) else None,
            "change_pct": round(chg_pct, 4) if chg_pct is not None else None,
            "open": U.safe_float(cur.get("open")), "high": U.safe_float(cur.get("high")),
            "low": U.safe_float(cur.get("low")),
            "volume": U.safe_float(cur.get("volume")), "open_interest": U.safe_float(cur.get("open_interest")),
            "datetime": cur["datetime"], "source": cur.get("source") or "unknown",
        }
    return out


def _intel_snapshot(conn) -> Optional[Dict[str, Any]]:
    snap = D.load_snapshot(conn, "intel_latest")
    if snap and snap.get("payload"):
        return snap
    p = C.snapshots_dir() / "intel_latest.json"
    if p.exists():
        try:
            return {"key": "intel_latest", "as_of": U.load_json(p).get("generated_at"), "payload": U.load_json(p)}
        except Exception:
            return None
    return None


def get_market_overview(db_path: Optional[str] = None) -> Dict[str, Any]:
    today = C.today_str()
    now_dt = C.now()
    session = U.trading_session(now_dt)
    warnings: List[str] = []
    with D.connect(db_path) as conn:
        latest_date = latest_daily_date(conn)
        qmap = quotes_map(conn)
        intel_snap = _intel_snapshot(conn)

    if not qmap or not latest_date:
        data_status = "missing"
        warnings.append("本地行情数据库无数据，请先执行行情采集")
    else:
        min_date = reference_min_date(today)
        if latest_date[:10] < min_date:
            data_status = "stale"
            warnings.append("最新日线日期 %s 早于参考交易日 %s，行情已过期" % (latest_date, min_date))
        else:
            data_status = "ok"

    intel_payload = (intel_snap or {}).get("payload") or {}
    intel_as_of = (intel_snap or {}).get("as_of") or intel_payload.get("generated_at")
    intel_ready = False
    if intel_snap is None:
        warnings.append("缺少国内外情报快照（intel_latest）")
    else:
        try:
            intel_day = str(intel_as_of or intel_payload.get("generated_at") or "")[:10]
            if intel_day and intel_day >= reference_min_date(today):
                intel_ready = True
            else:
                warnings.append("情报快照日期 %s 已过期" % (intel_day or "未知"))
        except Exception:
            warnings.append("情报快照时间无法解析")
    if intel_payload.get("warnings"):
        warnings.extend([str(w) for w in intel_payload["warnings"]])

    valid = [q for q in qmap.values() if q.get("change_pct") is not None]
    up = sum(1 for q in valid if (q["change_pct"] or 0) > 0)
    down = sum(1 for q in valid if (q["change_pct"] or 0) < 0)
    flat = sum(1 for q in valid if (q["change_pct"] or 0) == 0)
    avg_chg = round(sum(q["change_pct"] for q in valid) / len(valid), 4) if valid else None
    gainers = sorted(valid, key=lambda q: -q["change_pct"])[:5]
    losers = sorted(valid, key=lambda q: q["change_pct"])[:5]
    by_sector: Dict[str, Dict[str, Any]] = {}
    for q in valid:
        s = by_sector.setdefault(q["sector"], {"sector": q["sector"], "count": 0, "up": 0, "down": 0, "avg_change_pct": 0.0})
        s["count"] += 1
        s["up"] += 1 if q["change_pct"] > 0 else 0
        s["down"] += 1 if q["change_pct"] < 0 else 0
        s["avg_change_pct"] += q["change_pct"]
    for s in by_sector.values():
        s["avg_change_pct"] = round(s["avg_change_pct"] / s["count"], 4) if s["count"] else None
        s["avg_change_pct"] = s["avg_change_pct"]

    ready = data_status == "ok" and intel_ready
    reasons: List[str] = []
    if data_status != "ok":
        reasons.append("国内行情数据状态=%s" % data_status)
    if not intel_ready:
        reasons.append("国内外情报数据缺失或过期")

    realtime_sources = sorted({q.get("source") or "unknown" for q in qmap.values()})
    sources = [
        {"name": "akshare/sina", "kind": "domestic_futures", "as_of": latest_date, "status": "ok" if data_status == "ok" else data_status},
        {"name": "akshare/foreign+shmet+baidu", "kind": "intel", "as_of": intel_as_of, "status": "ok" if intel_ready else ("missing" if not intel_snap else "stale")},
    ]
    return {
        "generated_at": C.now_iso(),
        "today": today,
        "session": session,
        "trading_date": U.next_trading_day(latest_date) if latest_date else today,
        "latest_daily_date": latest_date,
        "data_status": data_status,
        "ready_for_advice": ready,
        "not_ready_reasons": reasons,
        "warnings": warnings,
        "sources": sources,
        "data_source_label": "、".join(realtime_sources) if realtime_sources else "无",
        "quotes": list(qmap.values()),
        "domestic": {
            "total": len(qmap), "with_change": len(valid), "up": up, "down": down, "flat": flat,
            "avg_change_pct": avg_chg,
            "top_gainers": [{"root": q["root"], "name": q["name"], "change_pct": q["change_pct"], "last": q["last"]} for q in gainers],
            "top_losers": [{"root": q["root"], "name": q["name"], "change_pct": q["change_pct"], "last": q["last"]} for q in losers],
            "by_sector": sorted(by_sector.values(), key=lambda x: -x["avg_change_pct"]),
        },
        "global": {
            "as_of": intel_as_of,
            "items": (intel_payload.get("foreign") or {}).get("items", []),
            "top_movers": intel_payload.get("top_foreign_movers", []),
        },
        "news": (intel_payload.get("news") or {}).get("items", []),
        "macro_events": (intel_payload.get("macro_events") or {}).get("items", []),
    }


def get_quote(root: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    with D.connect(db_path) as conn:
        return quotes_map(conn).get(root.upper())
