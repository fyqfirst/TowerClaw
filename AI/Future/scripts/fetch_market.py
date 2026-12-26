#!/usr/bin/env python3
"""Fetch all domestic commodity futures main continuous bars (daily / 60m / 15m)
and store them in data/trading.db. Outputs a deterministic JSON summary.

Data source: akshare (Sina futures endpoints, free).
No orders are placed; read-only market data only.
"""
import argparse
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

PERIOD_LABELS = {"daily": "daily", "60m": "60m", "15m": "15m"}
CONTRACT_RE = re.compile(r"^[A-Z]{1,2}\d{3,4}$")

# Sina realtime product-name aliases (names in futures_symbol_mark, not display_main name)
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


def _load_akshare():
    import akshare as ak  # imported lazily so --help works without deps

    return ak


def _strip_continuous(name: str) -> str:
    return str(name).replace("连续", "").strip()


def fetch_product(root: str, meta: Dict[str, str], periods: List[str], daily_limit: int, minute_limit: int, get_main: bool) -> Dict[str, Any]:
    ak = _load_akshare()
    sym = C.main_symbol(root)
    out: Dict[str, Any] = {
        "root": root,
        "symbol": sym,
        "ok": True,
        "main_contract": None,
        "rows": {"daily": [], "60m": [], "15m": []},
        "errors": [],
    }
    for period in periods:
        try:
            if period == "daily":
                df = ak.futures_zh_daily_sina(symbol=sym)
                if df is None or len(df) == 0:
                    raise ValueError("empty daily dataframe")
                df = df.tail(daily_limit)
                for _, r in df.iterrows():
                    out["rows"]["daily"].append(
                        (
                            sym,
                            "daily",
                            str(r["date"])[:10],
                            C.safe_float(r.get("open")),
                            C.safe_float(r.get("high")),
                            C.safe_float(r.get("low")),
                            C.safe_float(r.get("close")),
                            C.safe_float(r.get("volume")),
                            C.safe_float(r.get("hold")),
                        )
                    )
            else:
                period_arg = "60" if period == "60m" else "15"
                df = ak.futures_zh_minute_sina(symbol=sym, period=period_arg)
                if df is None or len(df) == 0:
                    raise ValueError(f"empty {period} dataframe")
                df = df.tail(minute_limit)
                for _, r in df.iterrows():
                    out["rows"][period].append(
                        (
                            sym,
                            period,
                            str(r["datetime"])[:19],
                            C.safe_float(r.get("open")),
                            C.safe_float(r.get("high")),
                            C.safe_float(r.get("low")),
                            C.safe_float(r.get("close")),
                            C.safe_float(r.get("volume")),
                            C.safe_float(r.get("hold")),
                        )
                    )
        except Exception as e:  # noqa: BLE001
            out["ok"] = False
            out["errors"].append(f"{period}: {type(e).__name__}: {e}")

    if get_main:
        try:
            name = SINA_MARK_ALIASES.get(root) or _strip_continuous(meta.get("name", ""))
            if name:
                rt = ak.futures_zh_realtime(symbol=name)
                best_code, best_pos = None, -1.0
                for _, r in rt.iterrows():
                    code = str(r.get("symbol", "")).upper()
                    if code == sym or not CONTRACT_RE.match(code):
                        continue
                    pos = C.safe_float(r.get("position")) or 0.0
                    if pos > best_pos:
                        best_code, best_pos = code, pos
                out["main_contract"] = best_code
        except Exception as e:  # noqa: BLE001
            out["errors"].append(f"main_contract: {type(e).__name__}: {e}")

    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="拉取全市场商品期货主力连续 K 线并写入 sqlite")
    parser.add_argument("--symbols", default="", help="逗号分隔品种代码，如 RB,I,AU；默认全市场 79 个品种")
    parser.add_argument("--periods", default="daily,60m,15m", help="daily,60m,15m 任意组合")
    parser.add_argument("--workers", type=int, default=8, help="并发线程数")
    parser.add_argument("--daily-limit", type=int, default=1500, help="每品种保留最近 N 根日线")
    parser.add_argument("--minute-limit", type=int, default=1000, help="每品种保留最近 N 根分钟线")
    parser.add_argument("--no-main-contract", action="store_true", help="跳过主力实际合约映射（更快）")
    args = parser.parse_args()

    periods = [p.strip() for p in args.periods.split(",") if p.strip()]
    for p in periods:
        if p not in PERIOD_LABELS:
            raise SystemExit(f"unsupported period: {p}")

    pmap = C.product_map()
    if args.symbols:
        roots = []
        for token in args.symbols.split(","):
            t = token.strip().upper()
            if not t:
                continue
            t = C.root_from_symbol(t)
            if t not in pmap:
                raise SystemExit(f"unknown product: {token}")
            roots.append(t)
    else:
        roots = sorted(pmap.keys())

    t0 = time.time()
    results: List[Dict[str, Any]] = []
    failures: List[Dict[str, Any]] = []
    bars_written = {"daily": 0, "60m": 0, "15m": 0}
    contracts_with_main = 0

    with C.db() as conn:
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = {
                pool.submit(
                    fetch_product, root, pmap[root], periods, args.daily_limit, args.minute_limit, not args.no_main_contract
                ): root
                for root in roots
            }
            for fut in as_completed(futs):
                root = futs[fut]
                try:
                    res = fut.result()
                except Exception as e:  # noqa: BLE001
                    failures.append({"root": root, "error": f"{type(e).__name__}: {e}"})
                    continue
                meta = pmap[root]
                sym = res["symbol"]
                spec = C.get_spec(root)
                for period in periods:
                    rows = res["rows"].get(period, [])
                    if rows:
                        conn.executemany(
                            """INSERT INTO bars (symbol, period, datetime, open, high, low, close, volume, open_interest)
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                               ON CONFLICT(symbol, period, datetime) DO UPDATE SET
                                   open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close,
                                   volume=excluded.volume, open_interest=excluded.open_interest""",
                            rows,
                        )
                        bars_written[period] += len(rows)
                existing = C.get_contract(conn, sym) or {}
                main_contract = res.get("main_contract") or existing.get("main_contract")
                if main_contract:
                    contracts_with_main += 1
                conn.execute(
                    """INSERT INTO contracts (symbol, root, name, exchange, sector, main_contract,
                                              multiplier, tick_size, margin_rate, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(symbol) DO UPDATE SET
                           root=excluded.root, name=excluded.name, exchange=excluded.exchange,
                           sector=excluded.sector, main_contract=excluded.main_contract,
                           multiplier=excluded.multiplier, tick_size=excluded.tick_size,
                           margin_rate=excluded.margin_rate, updated_at=excluded.updated_at""",
                    (
                        sym, root, meta["name"], meta["exchange"], meta["sector"], main_contract,
                        spec["multiplier"], spec["tick_size"], spec["margin_rate"], C.now_iso(),
                    ),
                )
                conn.commit()
                rows_summary = {p: len(res["rows"].get(p, [])) for p in periods}
                results.append(
                    {
                        "root": root,
                        "symbol": sym,
                        "name": meta["name"],
                        "exchange": meta["exchange"],
                        "sector": meta["sector"],
                        "main_contract": main_contract,
                        "rows": rows_summary,
                        "ok": res["ok"],
                        "errors": res["errors"],
                    }
                )
                if not res["ok"]:
                    failures.append({"root": root, "symbol": sym, "errors": res["errors"]})

        trading_date = C.latest_daily_date(conn)
        total_rows = {}
        for period in ("daily", "60m", "15m"):
            total_rows[period] = int(
                conn.execute("SELECT COUNT(*) AS n FROM bars WHERE period = ?", (period,)).fetchone()["n"]
            )

    results.sort(key=lambda x: x["root"])
    summary = {
        "script": "fetch_market.py",
        "ok": len(failures) == 0,
        "generated_at": C.now_iso(),
        "elapsed_sec": round(time.time() - t0, 2),
        "source": "akshare/sina",
        "db": str(C.DB_PATH),
        "trading_date": trading_date,
        "periods": periods,
        "symbols_requested": len(roots),
        "symbols_ok": sum(1 for r in results if r["ok"]),
        "symbols_failed": len(failures),
        "bars_written": bars_written,
        "total_rows_in_db": total_rows,
        "contracts_with_main_contract": contracts_with_main,
        "failures": failures,
        "symbols": results,
    }
    C.save_json(C.SNAPSHOT_DIR / "market_latest.json", summary)
    C.print_json({k: v for k, v in summary.items() if k != "symbols"} | {"symbols_sample": results[:5]})


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        C.emit_error("fetch_market.py", e)
        sys.exit(1)
