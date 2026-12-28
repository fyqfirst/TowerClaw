#!/usr/bin/env python3
"""情报采集：外盘/宏观/新闻（可用则取，不可用明确标注 N/A，禁止编造）+ 本地行情派生摘要。"""
from __future__ import annotations

import argparse
import signal
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    CONFIG_DIR,
    get_conn,
    load_settings,
    log,
    now_cn,
    read_snapshot,
    write_snapshot,
)

NEWS_ATTEMPTS = [
    ("期货资讯-上海金属网", "futures_news_shmet"),
    ("全球财经快讯-财联社", "stock_news_global_cls"),
    ("全球财经快讯-东方财富", "stock_news_global_em"),
]


class _Timeout(Exception):
    pass


def _alarm(signum, frame):
    raise _Timeout()


def try_fetch_news(limit: int = 8, timeout_sec: int = 8) -> tuple[list[dict], list[str]]:
    items: list[dict] = []
    errors: list[str] = []
    try:
        import akshare as ak
    except Exception as e:
        return [], [f"akshare 不可用: {e}"]
    old = signal.signal(signal.SIGALRM, _alarm)
    for title, fn_name in NEWS_ATTEMPTS:
        fn = getattr(ak, fn_name, None)
        if fn is None:
            continue
        try:
            signal.alarm(timeout_sec)
            df = fn()
            signal.alarm(0)
            if df is None or len(df) == 0:
                continue
            cols = list(df.columns)
            text_col = next((c for c in cols if any(k in str(c) for k in ("标题", "内容", "title", "摘要"))), cols[0])
            time_col = next((c for c in cols if any(k in str(c) for k in ("时间", "日期", "time"))), None)
            for _, row in df.head(limit).iterrows():
                content = str(row[text_col]).strip()
                if not content or content == "nan":
                    continue
                items.append({
                    "category": "news", "title": title, "content": content[:300],
                    "time": str(row[time_col]) if time_col else "",
                    "source": f"akshare:{fn_name}",
                })
            if items:
                break
        except Exception as e:
            signal.alarm(0)
            errors.append(f"{title}({fn_name}) 不可用: {type(e).__name__}: {e}")
    signal.alarm(0)
    signal.signal(signal.SIGALRM, old)
    return items, errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", default="")
    ap.add_argument("--no-news", action="store_true")
    args = ap.parse_args()

    load_settings()
    market = read_snapshot("market")
    if not market:
        print("[ERROR] 未找到行情快照，请先运行 fetch_market.py", file=sys.stderr)
        return 1
    quotes = market.get("quotes", [])
    session = market.get("session") or "day"
    ts = now_cn().strftime("%Y-%m-%d %H:%M:%S")

    valid = [q for q in quotes if q.get("change_pct") is not None]
    gainers = sorted(valid, key=lambda q: q["change_pct"], reverse=True)[:5]
    losers = sorted(valid, key=lambda q: q["change_pct"])[:5]
    sector_map: dict[str, list[float]] = defaultdict(list)
    for q in valid:
        sector_map[q["sector"]].append(float(q["change_pct"]))
    sectors = [
        {"sector": k, "avg_change_pct": round(sum(v) / len(v), 3), "count": len(v)}
        for k, v in sector_map.items()
    ]
    sectors.sort(key=lambda x: x["avg_change_pct"], reverse=True)

    news, errors = ([], ["已通过 --no-news 跳过"]) if args.no_news else try_fetch_news()
    manual_path = CONFIG_DIR / "intel_manual.md"
    manual = manual_path.read_text(encoding="utf-8").strip() if manual_path.exists() else ""

    unavailable = []
    if not news:
        unavailable.append("外盘/宏观新闻自动抓取不可用（网络受限或接口变更），请人工查阅后写入 config/intel_manual.md")
    unavailable.extend(errors)

    intel = {
        "ts": ts, "trade_date": market.get("trade_date"), "session": session,
        "source": market.get("source"), "is_demo": market.get("is_demo", False),
        "market_breadth": {
            "up_count": sum(1 for q in valid if q["change_pct"] > 0),
            "down_count": sum(1 for q in valid if q["change_pct"] < 0),
            "flat_count": sum(1 for q in valid if q["change_pct"] == 0),
        },
        "top_gainers": [
            {"product": q["product"], "name": q["name"], "sector": q["sector"],
             "change_pct": round(q["change_pct"], 2), "last_price": q["last_price"]}
            for q in gainers
        ],
        "top_losers": [
            {"product": q["product"], "name": q["name"], "sector": q["sector"],
             "change_pct": round(q["change_pct"], 2), "last_price": q["last_price"]}
            for q in losers
        ],
        "sector_performance": sectors,
        "news": news,
        "manual_notes": manual,
        "unavailable": unavailable,
    }

    conn = get_conn()
    for item in news:
        conn.execute(
            "INSERT INTO intel(ts, trade_date, session, category, title, content, source) VALUES (?,?,?,?,?,?,?)",
            (ts, market.get("trade_date"), session, item["category"], item["title"], item["content"], item["source"]),
        )
    conn.commit()

    path = write_snapshot("intel", intel, slot=args.slot or None, session=session)
    log(f"情报采集完成 news={len(news)} 不可用来源={len(unavailable)}")
    print(f"情报摘要 source={intel['source']} 涨/跌={intel['market_breadth']['up_count']}/{intel['market_breadth']['down_count']}")
    print("领涨: " + ", ".join(f"{q['name']}{q['change_pct']:+.2f}%" for q in intel["top_gainers"]))
    print("领跌: " + ", ".join(f"{q['name']}{q['change_pct']:+.2f}%" for q in intel["top_losers"]))
    print("板块: " + ", ".join(f"{s['sector']}{s['avg_change_pct']:+.2f}%" for s in sectors))
    print(f"新闻条目: {len(news)}; 数据不可用项: {len(unavailable)}")
    print(f"snapshot={path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
