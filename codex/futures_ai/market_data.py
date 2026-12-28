"""Real market data ingestion via akshare/Sina public endpoints.

No mock data. Every bar carries its source and fetch time. When a fetch fails
that product is reported in `failures` and never fabricated.
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional, Tuple

from . import common as U
from . import config as C
from . import db as D

SINA_MARK_ALIASES = {
    "AD": "铸造铝合金期货",
    "AL": "沪铝",
    "AP": "鲜苹果",
    "CS": "玉米淀粉",
    "CU": "沪铜",
    "EC": "集运指数(欧线)期货",
    "FU": "燃油",
    "MA": "郑醇",
    "NI": "沪镍",
    "OP": "胶版印刷纸期货",
    "P": "棕榈",
    "PB": "沪铅",
    "PP": "PP",
    "PR": "瓶级聚酯切片",
    "PX": "二甲苯",
    "RU": "橡胶",
    "SN": "沪锡",
    "ZN": "沪锌",
}


def _ak():
    from .net import apply_timeout

    apply_timeout(10.0)
    import akshare as ak

    return ak


def upsert_bars(conn, rows: List[Dict[str, Any]]) -> int:
    n = 0
    fetched = C.now_iso()
    for r in rows:
        conn.execute(
            """INSERT INTO bars (symbol, period, datetime, open, high, low, close, volume, open_interest, source, fetched_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(symbol, period, datetime) DO UPDATE SET
                 open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close,
                 volume=excluded.volume, open_interest=excluded.open_interest,
                 source=excluded.source, fetched_at=excluded.fetched_at""",
            (
                r["symbol"], r["period"], r["datetime"],
                U.safe_float(r.get("open")), U.safe_float(r.get("high")),
                U.safe_float(r.get("low")), U.safe_float(r.get("close")),
                U.safe_float(r.get("volume")), U.safe_float(r.get("open_interest")),
                r.get("source") or "akshare/sina", r.get("fetched_at") or fetched,
            ),
        )
        n += 1
    return n


def _fetch_product(root: str, meta: Dict[str, str], periods: Tuple[str, ...], daily_limit: int, minute_limit: int, get_main: bool) -> Dict[str, Any]:
    ak = _ak()
    sym = U.main_symbol(root)
    out: Dict[str, Any] = {
        "root": root, "symbol": sym, "ok": True, "main_contract": None,
        "rows": [], "errors": [],
    }
    for period in periods:
        try:
            if period == "daily":
                df = ak.futures_zh_daily_sina(symbol=sym)
                if df is None or len(df) == 0:
                    raise ValueError("empty daily dataframe")
                df = df.tail(daily_limit)
                for _, r in df.iterrows():
                    out["rows"].append({
                        "symbol": sym, "period": "daily", "datetime": str(r["date"])[:10],
                        "open": r.get("open"), "high": r.get("high"), "low": r.get("low"), "close": r.get("close"),
                        "volume": r.get("volume"), "open_interest": r.get("hold"),
                    })
            else:
                period_arg = "60" if period == "60m" else period.replace("m", "")
                df = ak.futures_zh_minute_sina(symbol=sym, period=period_arg)
                if df is None or len(df) == 0:
                    raise ValueError("empty %s dataframe" % period)
                df = df.tail(minute_limit)
                for _, r in df.iterrows():
                    out["rows"].append({
                        "symbol": sym, "period": period, "datetime": str(r["datetime"])[:19],
                        "open": r.get("open"), "high": r.get("high"), "low": r.get("low"), "close": r.get("close"),
                        "volume": r.get("volume"), "open_interest": r.get("hold"),
                    })
        except Exception as e:  # noqa: BLE001
            out["ok"] = False
            out["errors"].append("%s: %s: %s" % (period, type(e).__name__, e))

    if get_main:
        try:
            name = SINA_MARK_ALIASES.get(root) or str(meta.get("name", "")).replace("连续", "").strip()
            if name:
                rt = ak.futures_zh_realtime(symbol=name)
                best_code, best_pos = None, -1.0
                for _, r in rt.iterrows():
                    code = str(r.get("symbol", "")).upper()
                    if code == sym or not U.is_contract_code(code):
                        continue
                    pos = U.safe_float(r.get("position")) or 0.0
                    if pos > best_pos:
                        best_code, best_pos = code, pos
                out["main_contract"] = best_code
        except Exception as e:  # noqa: BLE001
            out["errors"].append("main_contract: %s: %s" % (type(e).__name__, e))
    return out


def refresh_market(
    roots: Optional[List[str]] = None,
    periods: Tuple[str, ...] = ("daily", "60m", "15m"),
    daily_limit: int = 160,
    minute_limit: int = 120,
    get_main: bool = True,
    max_workers: int = 6,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Fetch real bars for products and persist to DB. Deterministic JSON summary."""
    pmap = C.product_map()
    root_list = [r.upper() for r in roots] if roots else sorted(pmap.keys())
    root_list = [r for r in root_list if r in pmap]
    started = C.now_iso()
    t0 = time.time()
    results: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = {ex.submit(_fetch_product, r, pmap[r], periods, daily_limit, minute_limit, get_main): r for r in root_list}
        for fut in as_completed(futs):
            try:
                results.append(fut.result())
            except Exception as e:  # noqa: BLE001
                results.append({"root": futs[fut], "ok": False, "rows": [], "errors": [str(e)]})

    total_rows = 0
    ok_roots, failed_roots = [], []
    with D.connect(db_path) as conn:
        now_iso = C.now_iso()
        for res in sorted(results, key=lambda x: x["root"]):
            root = res["root"]
            if res.get("rows"):
                total_rows += upsert_bars(conn, res["rows"])
                info = pmap[root]
                spec = C.get_spec(root)
                contract = res.get("main_contract") or U.main_symbol(root)
                conn.execute(
                    """INSERT INTO contracts (symbol, root, name, exchange, sector, main_contract, multiplier, tick_size, margin_rate, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(symbol) DO UPDATE SET
                         root=excluded.root, name=excluded.name, exchange=excluded.exchange, sector=excluded.sector,
                         main_contract=excluded.main_contract, multiplier=excluded.multiplier,
                         tick_size=excluded.tick_size, margin_rate=excluded.margin_rate, updated_at=excluded.updated_at""",
                    (U.main_symbol(root), root, info["name"], info["exchange"], info["sector"], contract,
                     spec["multiplier"], spec["tick_size"], spec["margin_rate"], now_iso),
                )
            if res.get("ok") or res.get("rows"):
                ok_roots.append(root)
            else:
                failed_roots.append(root)
        latest = None
        row = conn.execute("SELECT MAX(datetime) AS d FROM bars WHERE period='daily'").fetchone()
        if row:
            latest = row["d"]
        summary = {
            "script": "market_data.refresh_market", "ok": len(failed_roots) == 0,
            "partial": 0 < len(failed_roots) < len(root_list),
            "started_at": started, "finished_at": C.now_iso(), "elapsed_sec": round(time.time() - t0, 2),
            "source": "akshare/sina", "requested": len(root_list),
            "symbols_ok": len(ok_roots), "symbols_failed": len(failed_roots),
            "failed_roots": failed_roots, "rows_written": total_rows,
            "latest_daily_date": latest,
        }
        D.save_snapshot(conn, "market_latest", summary, as_of=latest or C.now_iso())
    return summary


def refresh_symbol_minutes(root: str, periods: Tuple[str, ...] = ("60m", "15m", "5m"), minute_limit: int = 120, db_path: Optional[str] = None) -> Dict[str, Any]:
    pmap = C.product_map()
    root = root.upper()
    if root not in pmap:
        return {"ok": False, "error": "未知品种 %s" % root}
    res = _fetch_product(root, pmap[root], periods, 0, minute_limit, get_main=False)
    with D.connect(db_path) as conn:
        n = upsert_bars(conn, res.get("rows") or [])
    return {"ok": res.get("ok"), "root": root, "rows_written": n, "errors": res.get("errors")}
