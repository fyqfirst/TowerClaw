#!/usr/bin/env python3
"""Fetch overseas linked futures quotes + domestic commodity news + macro events.

Outputs data/snapshots/intel_latest.json. All numbers come directly from data
sources; the LLM only interprets JSON, never computes indicators.
"""
import argparse
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

FOREIGN_SYMBOLS = [
    {"symbol": "CT", "name_cn": "NYBOT-棉花", "keywords": ["棉花"], "linked": ["CF", "CY"]},
    {"symbol": "GC", "name_cn": "COMEX黄金", "keywords": ["黄金"], "linked": ["AU", "AG"]},
    {"symbol": "SI", "name_cn": "COMEX白银", "keywords": ["白银"], "linked": ["AG"]},
    {"symbol": "CL", "name_cn": "NYMEX原油", "keywords": ["原油"], "linked": ["SC", "FU", "LU", "BU", "TA", "MA", "L", "PP", "V", "EG", "EB", "PG"]},
    {"symbol": "HG", "name_cn": "COMEX铜", "keywords": ["铜"], "linked": ["CU", "BC", "AL", "ZN"]},
    {"symbol": "S", "name_cn": "CBOT-黄豆", "keywords": ["黄豆"], "linked": ["A", "B", "M"]},
    {"symbol": "NG", "name_cn": "NYMEX天然气", "keywords": ["天然气"], "linked": ["PG", "L", "MA", "UR"]},
    {"symbol": "BO", "name_cn": "CBOT-黄豆油", "keywords": ["黄豆油", "豆油"], "linked": ["Y", "P", "OI"]},
    {"symbol": "C", "name_cn": "CBOT-玉米", "keywords": ["玉米"], "linked": ["C", "CS", "LH", "JD"]},
]

NEWS_KEYWORDS = [
    "期货", "商品", "黄金", "白银", "原油", "铜", "铝", "锌", "镍", "锡", "螺纹", "铁矿",
    "焦煤", "焦炭", "钢材", "大豆", "豆粕", "豆油", "棕榈", "玉米", "白糖", "棉花",
    "苹果", "生猪", "碳酸锂", "工业硅", "多晶硅", "玻璃", "纯碱", "甲醇", "橡胶", "尿素",
    "烧碱", "PTA", "乙烯", "丙烯", "苯乙烯", "氧化铝", "集运", "库存", "产量", "出口",
    "美联储", "关税", "降息", "加息", "OPEC", "地缘",
]


def fetch_foreign() -> Dict[str, Any]:
    import akshare as ak

    symbols = ",".join(f["symbol"] for f in FOREIGN_SYMBOLS)
    out: Dict[str, Any] = {"ok": True, "items": [], "errors": []}
    try:
        df = ak.futures_foreign_commodity_realtime(symbol=symbols)
    except Exception as e:  # noqa: BLE001
        out["ok"] = False
        out["errors"].append(f"{type(e).__name__}: {e}")
        return out

    rows = df.to_dict("records")
    used = set()
    for meta in FOREIGN_SYMBOLS:
        match_idx = None
        for i, row in enumerate(rows):
            if i in used:
                continue
            nm = str(row.get("名称", ""))
            if any(k in nm for k in meta["keywords"]):
                match_idx = i
                break
        if match_idx is None:
            out["errors"].append(f"{meta['symbol']}: no matching row")
            continue
        used.add(match_idx)
        row = rows[match_idx]
        item = {
            "symbol": meta["symbol"],
            "name": str(row.get("名称", meta["name_cn"])),
            "linked_products": meta["linked"],
            "last": C.safe_float(row.get("最新价")),
            "cny_price": C.safe_float(row.get("人民币报价")),
            "change": C.safe_float(row.get("涨跌额")),
            "change_pct": C.safe_float(row.get("涨跌幅")),
            "open": C.safe_float(row.get("开盘价")),
            "high": C.safe_float(row.get("最高价")),
            "low": C.safe_float(row.get("最低价")),
            "prev_settle": C.safe_float(row.get("昨日结算价")),
            "quote_time": str(row.get("行情时间", "")),
            "quote_date": str(row.get("日期", "")),
        }
        out["items"].append(item)
    return out


def fetch_news(limit: int) -> Dict[str, Any]:
    import akshare as ak

    out: Dict[str, Any] = {"ok": True, "source": "SHMET", "total_raw": 0, "items": [], "errors": []}
    try:
        df = ak.futures_news_shmet(symbol="全部")
    except Exception as e:  # noqa: BLE001
        out["ok"] = False
        out["errors"].append(f"{type(e).__name__}: {e}")
        return out
    out["total_raw"] = int(len(df))
    collected: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        content = str(row.get("内容", "")).strip()
        if not content:
            continue
        if not any(k in content for k in NEWS_KEYWORDS):
            continue
        title_match = re.match(r"^【([^】]+)】", content)
        title = title_match.group(1) if title_match else content[:60]
        summary = content[len(title_match.group(0)):].strip() if title_match else content
        if len(summary) > 240:
            summary = summary[:240] + "..."
        collected.append(
            {
                "time": str(row.get("发布时间", ""))[:19],
                "title": title,
                "summary": summary,
                "source": "SHMET",
            }
        )
        if len(collected) >= limit:
            break
    out["items"] = collected
    return out


def fetch_events(limit: int = 15) -> Dict[str, Any]:
    import akshare as ak

    d = C.today_str().replace("-", "")
    out: Dict[str, Any] = {"ok": True, "date": C.today_str(), "items": [], "errors": []}
    try:
        df = ak.news_economic_baidu(date=d)
    except Exception as e:  # noqa: BLE001
        out["ok"] = False
        out["errors"].append(f"{type(e).__name__}: {e}")
        return out
    items: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        importance = C.safe_float(row.get("重要性")) or 0.0
        if importance < 2:
            continue
        items.append(
            {
                "date": str(row.get("日期", ""))[:10],
                "time": str(row.get("时间", "")),
                "region": str(row.get("地区", "")),
                "event": str(row.get("事件", "")),
                "actual": None if row.get("公布") is None or str(row.get("公布")) == "nan" else str(row.get("公布")),
                "forecast": None if row.get("预期") is None or str(row.get("预期")) == "nan" else str(row.get("预期")),
                "previous": None if row.get("前值") is None or str(row.get("前值")) == "nan" else str(row.get("前值")),
                "importance": int(importance),
            }
        )
    items.sort(key=lambda x: (-x["importance"], x["time"]))
    out["items"] = items[:limit]
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="抓取外盘联动品种、国内商品新闻与宏观事件")
    parser.add_argument("--news-limit", type=int, default=20)
    parser.add_argument("--events-limit", type=int, default=15)
    args = parser.parse_args()

    foreign = fetch_foreign()
    news = fetch_news(args.news_limit)
    events = fetch_events(args.events_limit)

    # Deterministic ranking of overseas moves (by absolute % change, already from source)
    movers = sorted(
        [x for x in foreign["items"] if x.get("change_pct") is not None],
        key=lambda x: -abs(float(x["change_pct"])),
    )[:5]

    out = {
        "script": "fetch_intel.py",
        "ok": bool(foreign["ok"] or news["ok"]),
        "generated_at": C.now_iso(),
        "disclaimer": "外盘涨跌幅与新闻均为数据源原始字段，未做二次计算；仅作情报参考，不构成下单依据。",
        "foreign": foreign,
        "top_foreign_movers": movers,
        "news": news,
        "macro_events": events,
        "summary": {
            "foreign_items": len(foreign["items"]),
            "foreign_errors": len(foreign["errors"]),
            "news_items": len(news["items"]),
            "news_total_raw": news["total_raw"],
            "macro_events": len(events["items"]),
        },
    }
    C.save_json(C.SNAPSHOT_DIR / "intel_latest.json", out)
    C.print_json(out)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        C.emit_error("fetch_intel.py", e)
        sys.exit(1)
