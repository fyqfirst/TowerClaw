"""Deterministic hard risk gate. AI cannot bypass or modify these thresholds."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from . import common as U
from . import config as C
from . import db as D
from . import market_query as MQ


def rules_integrity() -> Dict[str, Any]:
    path = C.rules_path()
    actual = U.sha256_file(path)
    sha_path = C.rules_sha_path()
    if not sha_path.exists():
        return {"status": "unrecorded", "actual_sha256": actual}
    recorded = sha_path.read_text(encoding="utf-8").strip().split()[0]
    ok = recorded == actual
    return {
        "status": "ok" if ok else "MISMATCH",
        "actual_sha256": actual,
        "recorded_sha256": recorded,
        "warning": None if ok else "risk_rules.yaml 与校验和不一致，请人工确认阈值调整；已按硬规则拦截新建议。",
    }


def _sum_equity(conn, book: Optional[str] = None, date_before: Optional[str] = None, date_through: Optional[str] = None) -> Dict[str, float]:
    clauses, params = [], []
    if book:
        clauses.append("book = ?")
        params.append(book)
    if date_before:
        clauses.append("date < ?")
        params.append(date_before)
    if date_through:
        clauses.append("date <= ?")
        params.append(date_through)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    row = conn.execute(
        "SELECT COALESCE(SUM(pnl),0) AS pnl, COALESCE(SUM(fee),0) AS fee FROM equity_events" + where,
        tuple(params),
    ).fetchone()
    return {"pnl": float(row["pnl"] or 0.0), "fee": float(row["fee"] or 0.0)}


def open_positions(conn) -> List[Dict[str, Any]]:
    rows = conn.execute("SELECT * FROM positions WHERE status = 'OPEN' ORDER BY id ASC").fetchall()
    return [dict(r) for r in rows]


def position_market_view(conn, pos: Dict[str, Any], rules: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    rules = rules or C.load_rules()
    root = pos.get("root") or U.root_from_symbol(pos.get("symbol", ""))
    spec = C.get_spec(root, rules)
    bar = MQ.latest_bar(conn, U.main_symbol(root), "daily")
    last = U.safe_float(bar["close"]) if bar else None
    if last is None:
        last = U.safe_float(pos.get("entry_price"))
    lots = int(pos.get("lots") or 0)
    direction = str(pos.get("direction", "LONG")).upper()
    sign = 1.0 if direction in ("LONG", "多", "BUY") else -1.0
    entry = float(pos.get("entry_price") or 0.0)
    mult = float(spec["multiplier"])
    unrealized = (last - entry) * lots * mult * sign if last is not None else None
    margin = last * lots * mult * float(spec["margin_rate"]) if last is not None else 0.0
    d = dict(pos)
    d.update({
        "root": root, "last_price": last, "multiplier": mult,
        "unrealized_pnl": round(unrealized, 2) if unrealized is not None else None,
        "margin_used": round(margin, 2),
        "price_time": bar["datetime"] if bar else None,
    })
    return d


def account_state(conn, rules: Optional[Dict[str, Any]] = None, for_date: Optional[str] = None) -> Dict[str, Any]:
    rules = rules or C.load_rules()
    init = C.initial_equity(rules)
    day = for_date or C.today_str()
    realized_all = _sum_equity(conn)
    realized_before = _sum_equity(conn, date_before=day)
    by_book: Dict[str, Dict[str, Any]] = {}
    for b in ("paper", "manual", "real"):
        r = _sum_equity(conn, book=b)
        by_book[b] = {
            "realized_pnl_gross": round(r["pnl"], 2),
            "fees": round(r["fee"], 2),
            "realized_pnl_net": round(r["pnl"] - r["fee"], 2),
            "equity": round(init + r["pnl"] - r["fee"], 2),
        }
    realized_net = realized_all["pnl"] - realized_all["fee"]
    before_net = realized_before["pnl"] - realized_before["fee"]
    equity = init + realized_net
    day_start = init + before_net
    day_pnl = equity - day_start
    day_dd_pct = ((day_start - equity) / day_start * 100.0) if day_start > 0 else 0.0
    positions = [position_market_view(conn, p, rules) for p in open_positions(conn)]
    unrealized = sum(float(p.get("unrealized_pnl") or 0.0) for p in positions)
    used_margin = sum(float(p.get("margin_used") or 0.0) for p in positions)
    return {
        "initial_equity": init,
        "realized_pnl_gross": round(realized_all["pnl"], 2),
        "fees": round(realized_all["fee"], 2),
        "realized_pnl_net": round(realized_net, 2),
        "unrealized_pnl": round(unrealized, 2),
        "equity": round(equity, 2),
        "equity_including_unrealized": round(equity + unrealized, 2),
        "day_start_equity": round(day_start, 2),
        "day_pnl": round(day_pnl, 2),
        "day_drawdown_pct": round(day_dd_pct, 3),
        "open_positions": len(positions),
        "positions": positions,
        "used_margin": round(used_margin, 2),
        "books": by_book,
        "date": day,
    }


def _pearson(xs: List[float], ys: List[float]) -> Optional[float]:
    n = min(len(xs), len(ys))
    if n < 3:
        return None
    xs, ys = xs[:n], ys[:n]
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = sum((x - mx) ** 2 for x in xs) ** 0.5
    dy = sum((y - my) ** 2 for y in ys) ** 0.5
    if dx == 0 or dy == 0:
        return None
    return num / (dx * dy)


def sector_correlation(conn, lookback: int = 30) -> Dict[str, Any]:
    """Deterministic between-sector return correlation matrix (Pearson)."""
    pmap = C.product_map()
    rows = conn.execute(
        "SELECT symbol, datetime, close FROM bars WHERE period = 'daily' ORDER BY datetime"
    ).fetchall()
    series_by_root: Dict[str, List[Any]] = {}
    for r in rows:
        root = U.root_from_symbol(r["symbol"])
        if root not in pmap or r["symbol"] != U.main_symbol(root):
            continue
        if r["close"] is None:
            continue
        series_by_root.setdefault(root, []).append((r["datetime"], float(r["close"])))
    root_rets: Dict[str, Dict[str, float]] = {}
    all_dates = set()
    for root, series in series_by_root.items():
        series = series[-(lookback + 1):]
        rets: Dict[str, float] = {}
        for i in range(1, len(series)):
            d0, c0 = series[i - 1]
            d1, c1 = series[i]
            if c0:
                rets[d1] = (c1 - c0) / c0 * 100.0
        root_rets[root] = rets
        all_dates.update(rets.keys())
    all_dates_sorted = sorted(all_dates)
    sectors = sorted({meta["sector"] for meta in pmap.values()})
    sector_series: Dict[str, Dict[str, float]] = {}
    for s in sectors:
        sroots = [r for r, m in pmap.items() if m["sector"] == s and r in root_rets]
        ser: Dict[str, float] = {}
        for d in all_dates_sorted:
            vals = [root_rets[r][d] for r in sroots if d in root_rets[r]]
            if vals:
                ser[d] = sum(vals) / len(vals)
        sector_series[s] = ser
    active = [s for s in sectors if len(sector_series[s]) >= 5]
    matrix: List[List[Optional[float]]] = []
    for a in active:
        row: List[Optional[float]] = []
        for b in active:
            if a == b:
                row.append(1.0)
                continue
            common = sorted(set(sector_series[a]) & set(sector_series[b]))
            val = _pearson([sector_series[a][d] for d in common], [sector_series[b][d] for d in common])
            row.append(round(val, 3) if val is not None else None)
        matrix.append(row)
    return {
        "lookback": lookback, "sectors": active, "matrix": matrix,
        "data_points": {s: len(sector_series[s]) for s in active},
        "generated_at": C.now_iso(),
    }


def evaluate_candidate(
    conn,
    candidate: Dict[str, Any],
    rules: Dict[str, Any],
    integrity: Dict[str, Any],
    for_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Return deterministic verdict for one candidate: APPROVED / WATCH / REJECTED."""
    rcfg = rules["risk"]
    init = C.initial_equity(rules)
    acct = account_state(conn, rules, for_date)
    equity = acct["equity"]
    used_margin = acct["used_margin"]
    margin_limit = equity * float(rcfg["max_total_margin_pct"]) / 100.0
    available_margin = max(0.0, margin_limit - used_margin)
    max_sector = int(rcfg["max_symbols_per_sector"])
    circuit_pct = float(rcfg["daily_drawdown_circuit_pct"])
    risk_budget = equity * float(rcfg["max_risk_per_trade_pct"]) / 100.0
    reasons: List[str] = []
    base = {
        "thresholds": {
            "max_risk_per_trade_pct": float(rcfg["max_risk_per_trade_pct"]),
            "max_total_margin_pct": float(rcfg["max_total_margin_pct"]),
            "max_symbols_per_sector": max_sector,
            "daily_drawdown_circuit_pct": circuit_pct,
        },
        "equity": equity, "used_margin": round(used_margin, 2),
        "margin_limit": round(margin_limit, 2), "available_margin": round(available_margin, 2),
        "risk_budget_per_trade": round(risk_budget, 2),
        "day_drawdown_pct": acct["day_drawdown_pct"],
        "circuit_triggered": acct["day_drawdown_pct"] >= circuit_pct,
        "lots": 0, "risk_amount": 0.0, "risk_pct": 0.0,
        "margin_required": 0.0, "rr_ratio": None,
    }

    def verdict(v: str, why: List[str]) -> Dict[str, Any]:
        out = dict(base)
        out["verdict"] = v
        out["reasons"] = why
        return out

    if integrity.get("status") != "ok":
        return verdict("REJECTED", ["硬风控规则完整性校验失败: %s" % integrity.get("status")])

    if acct["day_drawdown_pct"] >= circuit_pct:
        return verdict("REJECTED", ["触发单日回撤熔断: %.2f%% >= %.2f%%" % (acct["day_drawdown_pct"], circuit_pct)])

    direction = str(candidate.get("trend") or candidate.get("direction") or "NEUTRAL").upper()
    if direction not in ("LONG", "SHORT"):
        return verdict("WATCH", ["策略条件不成立：方向评分中性（%.2f < 阈值 %.2f）" % (
            abs(float(candidate.get("score") or 0.0)), float(rules["screening"]["min_abs_score"]))])

    entry = U.safe_float(candidate.get("entry"))
    if entry is None:
        entry = U.safe_float(candidate.get("close"))
    stop = U.safe_float(candidate.get("stop_ref"))
    target = U.safe_float(candidate.get("target_ref"))
    if entry is None or stop is None or target is None:
        return verdict("WATCH", ["策略条件不成立：缺少入场/止损/目标价格"])

    root = candidate["root"]
    spec = C.get_spec(root, rules)
    mult = float(spec["multiplier"])
    margin_rate = float(spec["margin_rate"])
    stop_dist = abs(entry - stop)
    target_dist = abs(target - entry)
    if stop_dist <= 0:
        return verdict("WATCH", ["策略条件不成立：止损距离为 0"])
    rr = target_dist / stop_dist
    risk_per_lot = stop_dist * mult
    if risk_per_lot <= 0:
        return verdict("WATCH", ["策略条件不成立：单笔风险为 0"])

    lots_by_risk = int(math.floor(risk_budget / risk_per_lot))
    margin_per_lot = entry * mult * margin_rate
    lots_by_margin = int(math.floor(available_margin / margin_per_lot)) if margin_per_lot > 0 else 0

    sector = candidate.get("sector")
    sector_open = [p for p in acct["positions"] if p.get("sector") == sector]
    sector_count = len(sector_open)
    if sector_count >= max_sector:
        return verdict("REJECTED", ["板块持仓超限：%s 已有 %d 个品种（上限 %d）" % (sector, sector_count, max_sector)])

    if lots_by_margin < 1:
        return verdict("REJECTED", ["可用保证金不足：可用 %.2f 元，单手保证金 %.2f 元" % (available_margin, margin_per_lot)])

    if lots_by_risk < 1:
        return verdict("WATCH", ["单笔风险预算不足 1 手：风险预算 %.2f 元，单手止损风险 %.2f 元" % (risk_budget, risk_per_lot)])

    lots = min(lots_by_risk, lots_by_margin)
    risk_amount = lots * risk_per_lot
    margin_required = lots * margin_per_lot
    out = dict(base)
    out.update({
        "verdict": "APPROVED",
        "lots": lots,
        "risk_amount": round(risk_amount, 2),
        "risk_pct": round(risk_amount / equity * 100.0, 3) if equity > 0 else 0.0,
        "margin_required": round(margin_required, 2),
        "rr_ratio": round(rr, 4),
        "reasons": ["硬风控通过：单笔风险 %.2f 元（%.2f%%）、保证金 %.2f 元、盈亏比 %.2f" % (
            risk_amount, (risk_amount / equity * 100.0 if equity > 0 else 0.0), margin_required, rr)],
        "lots_binding": "risk" if lots_by_risk <= lots_by_margin else "margin",
        "lots_by_risk": lots_by_risk, "lots_by_margin": lots_by_margin,
        "stop_distance": round(stop_dist, 4), "target_distance": round(target_dist, 4),
        "risk_per_lot": round(risk_per_lot, 2), "margin_per_lot": round(margin_per_lot, 2),
        "sector_open_count": sector_count,
    })
    return out
