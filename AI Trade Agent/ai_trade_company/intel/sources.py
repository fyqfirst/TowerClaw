"""Public free data source adapters: Sina futures quotes, daily history and 7x24 live news."""
from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Optional, Sequence

import httpx

from .models import DailyBar, NewsItem, Quote
from .news_processor import process_raw_items

SINA_HEADERS = {
    "Referer": "https://finance.sina.com.cn",
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
}

QUOTE_URL = "https://hq.sinajs.cn/list="
DAILY_URL_PREFIX = "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_"
NEWS_URL = (
    "https://zhibo.sina.com.cn/api/zhibo/feed"
    "?page=%(page)d&page_size=%(size)d&zhibo_id=152&tag_id=0&dire=f&dpc=1"
)


class IntelSourceError(RuntimeError):
    pass


def _find_json_array(text: str) -> List[Dict[str, Any]]:
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end <= start:
        return []
    try:
        data = json.loads(text[start:end + 1])
    except ValueError as exc:
        raise IntelSourceError("JSON 解析失败: %s" % exc) from exc
    return data if isinstance(data, list) else []


class SinaIntelSource:
    def __init__(self, timeout: float = 12.0, retries: int = 1):
        self.timeout = timeout
        self.retries = retries

    def _get_text(self, url: str, encoding: str = "utf-8") -> str:
        last_error: Optional[Exception] = None
        for _ in range(self.retries + 1):
            try:
                response = httpx.get(
                    url, headers=SINA_HEADERS, timeout=self.timeout, follow_redirects=True
                )
                if response.status_code >= 400:
                    raise IntelSourceError("HTTP %s" % response.status_code)
                if encoding == "gbk":
                    return response.content.decode("gbk", errors="ignore")
                return response.text
            except IntelSourceError as exc:
                last_error = exc
            except Exception as exc:
                last_error = exc
        raise IntelSourceError("数据源请求失败: %s" % last_error)

    def fetch_quotes(self, domestic: Sequence[str], intl: Sequence[str]) -> List[Quote]:
        codes = ["nf_%s0" % symbol for symbol in domestic]
        codes += ["hf_%s" % code for code in intl]
        if not codes:
            return []
        text = self._get_text(QUOTE_URL + ",".join(codes), encoding="gbk")
        quotes: List[Quote] = []
        for line in text.strip().splitlines():
            if '="' not in line:
                continue
            head, payload = line.split('="', 1)
            payload = payload.rstrip('";')
            if not payload or "hq_str_" not in head:
                continue
            key = head.split("hq_str_", 1)[1]
            parts = payload.split(",")
            if key.startswith("nf_"):
                symbol = key[3:-1] if key.endswith("0") else key[3:]
                quote = self._parse_domestic(symbol, parts)
            elif key.startswith("hf_"):
                quote = self._parse_intl(key[3:], parts)
            else:
                continue
            if quote is not None:
                quotes.append(quote)
        return quotes

    def _parse_domestic(self, symbol: str, parts: List[str]) -> Optional[Quote]:
        if len(parts) < 18:
            return None

        def num(index: int) -> float:
            try:
                return float(parts[index])
            except (ValueError, IndexError):
                return 0.0

        time_raw = parts[1].strip()
        trade_date = parts[17].strip()
        if len(time_raw) >= 6:
            quote_time = "%s %s:%s:%s" % (
                trade_date, time_raw[0:2], time_raw[2:4], time_raw[4:6]
            )
        else:
            quote_time = trade_date
        last = num(8)
        prev_settle = num(10)
        change = (last - prev_settle) / prev_settle * 100.0 if prev_settle > 0 and last > 0 else None
        return Quote(
            market="domestic",
            symbol=symbol,
            name=parts[0].strip(),
            last=last,
            open=num(2),
            high=num(3),
            low=num(4),
            prev_settle=prev_settle,
            volume=num(14),
            open_interest=num(13),
            quote_time=quote_time,
            trade_date=trade_date,
            source="sina_hq",
            change_pct=round(change, 2) if change is not None else None,
        )

    def _parse_intl(self, code: str, parts: List[str]) -> Optional[Quote]:
        if len(parts) < 14:
            return None

        def num(index: int) -> float:
            try:
                return float(parts[index])
            except (ValueError, IndexError):
                return 0.0

        last = num(0)
        prev_close = num(7)
        trade_date = parts[12].strip()
        clock = parts[6].strip()
        quote_time = ("%s %s" % (trade_date, clock)).strip() if clock else trade_date
        change = (last - prev_close) / prev_close * 100.0 if prev_close > 0 and last > 0 else None
        return Quote(
            market="intl",
            symbol=code,
            name=parts[13].strip(),
            last=last,
            open=num(8),
            high=num(4),
            low=num(5),
            prev_settle=prev_close,
            volume=None,
            open_interest=None,
            quote_time=quote_time,
            trade_date=trade_date,
            source="sina_hq",
            change_pct=round(change, 2) if change is not None else None,
        )

    def fetch_daily(self, market: str, symbol: str, limit: int = 60) -> List[DailyBar]:
        if market == "domestic":
            service = "InnerFuturesNewService.getDailyKLine"
            query_symbol = symbol + "0"
        else:
            service = "GlobalFuturesService.getGlobalFuturesDailyKLine"
            query_symbol = symbol
        url = DAILY_URL_PREFIX + query_symbol + "=/" + service + "?symbol=" + query_symbol
        text = self._get_text(url)
        rows = _find_json_array(text)
        bars: List[DailyBar] = []
        for row in rows:
            try:
                if market == "domestic":
                    bar = DailyBar(
                        market=market,
                        symbol=symbol,
                        trade_date=str(row["d"]),
                        open=float(row["o"]),
                        high=float(row["h"]),
                        low=float(row["l"]),
                        close=float(row["c"]),
                        settle=float(row.get("s") or 0.0),
                        volume=float(row.get("v") or 0.0),
                        open_interest=float(row.get("p") or 0.0),
                    )
                else:
                    bar = DailyBar(
                        market=market,
                        symbol=symbol,
                        trade_date=str(row["date"]),
                        open=float(row["open"]),
                        high=float(row["high"]),
                        low=float(row["low"]),
                        close=float(row["close"]),
                        settle=float(row.get("settlement") or 0.0),
                        volume=float(row.get("volume") or 0.0),
                        open_interest=float(row.get("position") or 0.0),
                    )
            except (KeyError, ValueError, TypeError):
                continue
            bars.append(bar)
        bars.sort(key=lambda b: b.trade_date)
        return bars[-limit:] if limit else bars

    def fetch_news(self, limit: int = 50) -> List[NewsItem]:
        raw_items: List[Dict[str, Any]] = []
        page = 1
        while len(raw_items) < limit and page <= 5:
            size = min(50, limit - len(raw_items))
            text = self._get_text(NEWS_URL % {"page": page, "size": size})
            try:
                payload = json.loads(text)
            except ValueError as exc:
                raise IntelSourceError("快讯响应解析失败: %s" % exc) from exc
            entries = (
                payload.get("result", {}).get("data", {}).get("feed", {}).get("list", [])
            )
            if not entries:
                break
            for entry in entries:
                tags = entry.get("tag") or []
                raw_items.append({
                    "source": "sina_live",
                    "source_id": str(entry.get("id", "")),
                    "text": entry.get("rich_text") or "",
                    "published_at": entry.get("create_time") or "",
                    "url": entry.get("docurl") or "",
                    "tags": [t.get("name") for t in tags if isinstance(t, dict)],
                })
            if len(entries) < size:
                break
            page += 1
        return process_raw_items(raw_items[:limit])
