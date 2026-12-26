"""Intel domain models: quotes, daily bars, news, anomalies and snapshots."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Quote:
    market: str
    symbol: str
    name: str
    last: float
    open: float
    high: float
    low: float
    prev_settle: float
    volume: Optional[float]
    open_interest: Optional[float]
    quote_time: str
    trade_date: str
    source: str
    change_pct: Optional[float] = None


@dataclass
class DailyBar:
    market: str
    symbol: str
    trade_date: str
    open: float
    high: float
    low: float
    close: float
    settle: Optional[float] = None
    volume: float = 0.0
    open_interest: float = 0.0


@dataclass
class NewsItem:
    id: str
    source: str
    source_id: str
    title: str
    content: str
    published_at: str
    symbols: List[str]
    direction_hint: str
    period_hint: str
    credibility: float
    credibility_label: str
    is_major: bool
    url: str = ""
    title_hash: str = ""
    event_time: Optional[str] = None


@dataclass
class Anomaly:
    market: str
    symbol: str
    name: str
    kind: str
    severity: str
    summary: str
    metrics: Dict[str, Any]
    observed_at: str


def _news_brief(item: NewsItem) -> Dict[str, Any]:
    return {
        "title": item.title,
        "published_at": item.published_at,
        "symbols": item.symbols,
        "direction_hint": item.direction_hint,
        "period_hint": item.period_hint,
        "credibility": item.credibility,
        "credibility_label": item.credibility_label,
        "is_major": item.is_major,
        "source": item.source,
    }


def _quote_brief(quote: Quote) -> Dict[str, Any]:
    return {
        "market": quote.market,
        "symbol": quote.symbol,
        "name": quote.name,
        "last": quote.last,
        "change_pct": quote.change_pct,
        "prev_settle": quote.prev_settle,
        "volume": quote.volume,
        "open_interest": quote.open_interest,
        "quote_time": quote.quote_time,
        "trade_date": quote.trade_date,
    }


@dataclass
class IntelSnapshot:
    date: str
    generated_at: str
    quotes: List[Quote] = field(default_factory=list)
    anomalies: List[Anomaly] = field(default_factory=list)
    news: List[NewsItem] = field(default_factory=list)
    quality_issues: List[Dict[str, Any]] = field(default_factory=list)
    source_status: List[Dict[str, Any]] = field(default_factory=list)
    news_new_count: int = 0
    report_path: Optional[str] = None

    def movers(self, market: Optional[str] = None, limit: int = 15) -> List[Quote]:
        rows = [
            q for q in self.quotes
            if q.change_pct is not None and (market is None or q.market == market)
        ]
        rows.sort(key=lambda q: abs(q.change_pct or 0.0), reverse=True)
        return rows[:limit]

    def major_news(self, limit: int = 10) -> List[NewsItem]:
        return [n for n in self.news if n.is_major][:limit]

    def symbol_context(self, symbol: str, max_news: int = 10) -> Dict[str, Any]:
        tags = {symbol, "intl:" + symbol}
        quote: Optional[Quote] = None
        for candidate in self.quotes:
            if candidate.symbol != symbol:
                continue
            if candidate.market == "domestic":
                quote = candidate
                break
            if quote is None:
                quote = candidate
        anomalies = [
            {
                "kind": a.kind, "severity": a.severity, "summary": a.summary,
                "metrics": a.metrics, "observed_at": a.observed_at,
            }
            for a in self.anomalies if a.symbol == symbol
        ]
        news = [n for n in self.news if tags & set(n.symbols)][:max_news]
        quality = [
            issue for issue in self.quality_issues
            if symbol in str(issue.get("symbol") or "")
        ][:5]
        return {
            "date": self.date,
            "symbol": symbol,
            "quote": _quote_brief(quote) if quote else None,
            "anomalies": anomalies,
            "news": [_news_brief(n) for n in news],
            "quality": quality,
        }

    def macro_context(self, max_news: int = 10) -> Dict[str, Any]:
        macro_news = [n for n in self.news if "MACRO" in n.symbols][:max_news]
        return {
            "date": self.date,
            "macro_news": [_news_brief(n) for n in macro_news],
            "top_movers": [_quote_brief(q) for q in self.movers(limit=10)],
            "quality": {"sources": self.source_status,
                        "issues": self.quality_issues[:5]},
        }

    def agent_context(self, max_anomalies: int = 25, max_news: int = 25) -> Dict[str, Any]:
        movers = self.movers(limit=15)
        return {
            "date": self.date,
            "generated_at": self.generated_at,
            "quality": {
                "sources": self.source_status,
                "issues": self.quality_issues[:10],
            },
            "quotes": {
                "count": len(self.quotes),
                "domestic_count": sum(1 for q in self.quotes if q.market == "domestic"),
                "intl_count": sum(1 for q in self.quotes if q.market == "intl"),
                "top_movers": [
                    {
                        "market": q.market,
                        "symbol": q.symbol,
                        "name": q.name,
                        "last": q.last,
                        "change_pct": q.change_pct,
                        "volume": q.volume,
                        "open_interest": q.open_interest,
                        "quote_time": q.quote_time,
                    }
                    for q in movers
                ],
            },
            "anomalies": [
                {
                    "market": a.market,
                    "symbol": a.symbol,
                    "name": a.name,
                    "kind": a.kind,
                    "severity": a.severity,
                    "summary": a.summary,
                    "metrics": a.metrics,
                }
                for a in self.anomalies[:max_anomalies]
            ],
            "news": {
                "count": len(self.news),
                "new_count": self.news_new_count,
                "major": [_news_brief(n) for n in self.news if n.is_major][:10],
                "items": [_news_brief(n) for n in self.news[:max_news]],
            },
        }

    def summary_dict(self) -> Dict[str, Any]:
        severity_counts: Dict[str, int] = {}
        for a in self.anomalies:
            severity_counts[a.severity] = severity_counts.get(a.severity, 0) + 1
        return {
            "date": self.date,
            "quotes": len(self.quotes),
            "anomalies": len(self.anomalies),
            "anomaly_severity": severity_counts,
            "news": len(self.news),
            "news_new": self.news_new_count,
            "major_news": len(self.major_news(limit=1000)),
            "quality_issues": len(self.quality_issues),
            "sources": self.source_status,
        }
