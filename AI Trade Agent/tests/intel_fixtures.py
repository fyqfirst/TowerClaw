from __future__ import annotations

from typing import Any, Dict, List, Optional

from ai_trade_company.intel.sources import IntelSourceError
from tests.test_intel_scanner import make_bars, make_quote


class FakeIntelSource:
    def __init__(
        self,
        quotes: Optional[List[Any]] = None,
        bars: Optional[Dict[Any, List[Any]]] = None,
        news: Optional[List[Dict[str, Any]]] = None,
        quotes_error: Optional[str] = None,
        news_error: Optional[str] = None,
        daily_errors: Optional[Dict[Any, str]] = None,
    ):
        self.quotes = quotes or []
        self.bars = bars or {}
        self.news = news or []
        self.quotes_error = quotes_error
        self.news_error = news_error
        self.daily_errors = daily_errors or {}

    def fetch_quotes(self, domestic, intl):
        if self.quotes_error:
            raise IntelSourceError(self.quotes_error)
        result = []
        for quote in self.quotes:
            if quote.market == "domestic" and quote.symbol in domestic:
                result.append(quote)
            elif quote.market == "intl" and quote.symbol in intl:
                result.append(quote)
        return result

    def fetch_daily(self, market, symbol, limit=60):
        key = (market, symbol)
        if key in self.daily_errors:
            raise IntelSourceError(self.daily_errors[key])
        return list(self.bars.get(key, []))[-limit:] if limit else list(self.bars.get(key, []))

    def fetch_news(self, limit=50):
        if self.news_error:
            raise IntelSourceError(self.news_error)
        return list(self.news)[:limit]


def sample_intel_data() -> Dict[str, Any]:
    quotes = [
        make_quote("RB", "domestic", last=111.0, prev=108.0, open_=106.0, high=112.0,
                   low=105.0, volume=35350.0, oi=1100.0, trade_date="2026-12-25"),
        make_quote("SC", "domestic", last=520.0, prev=520.0, open_=520.0, high=525.0,
                   low=515.0, volume=100000.0, oi=80000.0, trade_date="2026-12-25"),
        make_quote("CL", "intl", last=86.0, prev=80.0, open_=80.0, high=87.0, low=79.0,
                   volume=None, oi=None, trade_date="2026-12-25"),
    ]
    bars = {
        ("domestic", "RB"): make_bars("domestic", "RB", last_close=108.0,
                                      last_volume=350.0, last_oi=1100.0),
        ("domestic", "SC"): make_bars("domestic", "SC", base=520.0, vol=100000.0,
                                      oi=80000.0),
        ("intl", "CL"): make_bars("intl", "CL", base=80.0, vol=0.0, oi=0.0,
                                  last_close=86.0),
    }
    news = [
        {"source": "sina_live", "source_id": "101",
         "text": "【海外铜矿突发事故宣布停产】据外媒报道，该矿山年产铜精矿约10万吨。",
         "published_at": "2026-12-26 08:10:00"},
        {"source": "sina_live", "source_id": "102",
         "text": "【OPEC宣布原油减产】国际油价盘中上涨。",
         "published_at": "2026-12-26 08:20:00"},
        {"source": "sina_live", "source_id": "103",
         "text": "【OPEC宣布原油减产】国际油价盘中上涨。",
         "published_at": "2026-12-26 08:21:00"},
    ]
    return {"quotes": quotes, "bars": bars, "news": news}


def fake_source(data: Optional[Dict[str, Any]] = None, **kwargs) -> FakeIntelSource:
    data = data or sample_intel_data()
    return FakeIntelSource(
        quotes=data.get("quotes"),
        bars=data.get("bars"),
        news=data.get("news"),
        **kwargs,
    )
