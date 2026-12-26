"""Intel pipeline: fetch quotes/history/news, run deterministic detection and write the daily report."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from ..config import Settings, load_settings
from ..db import Database
from .models import DailyBar, IntelSnapshot
from .news_processor import process_raw_item
from .report import render_daily_report
from .scanner import check_quality, detect_anomalies
from .sources import SinaIntelSource
from .store import IntelStore
from .universe import DOMESTIC_SYMBOLS, INTL_SYMBOLS


class IntelPipeline:
    def __init__(
        self,
        db: Database,
        settings: Optional[Settings] = None,
        source: Any = None,
        clock: Optional[Callable[[], datetime]] = None,
    ):
        self.db = db
        self.settings = settings or load_settings()
        self.source = source or SinaIntelSource()
        self.store = IntelStore(db)
        self.clock = clock or datetime.now

    def run(
        self,
        symbols: Optional[Sequence[str]] = None,
        intl_symbols: Optional[Sequence[str]] = None,
        history: bool = True,
        history_limit: int = 60,
        history_workers: int = 6,
        news_limit: int = 50,
        report: bool = True,
    ) -> IntelSnapshot:
        now = self.clock()
        run_date = now.strftime("%Y-%m-%d")
        generated_at = now.isoformat(timespec="seconds")
        domestic = list(symbols) if symbols is not None else [s for s, _, _ in DOMESTIC_SYMBOLS]
        intl = list(intl_symbols) if intl_symbols is not None else [s for s, _, _ in INTL_SYMBOLS]

        source_status: List[Dict[str, Any]] = []
        quality_issues: List[Dict[str, Any]] = []

        quotes = []
        try:
            quotes = self.source.fetch_quotes(domestic, intl)
            source_status.append({"source": "sina_quotes", "ok": True, "count": len(quotes)})
        except Exception as exc:
            source_status.append({"source": "sina_quotes", "ok": False, "error": str(exc)})
            quality_issues.append({
                "level": "error", "symbol": "-", "issue": "行情获取失败", "detail": str(exc),
            })

        found = {(q.market, q.symbol) for q in quotes}
        missing = [("domestic", s) for s in domestic if ("domestic", s) not in found]
        missing += [("intl", s) for s in intl if ("intl", s) not in found]
        if missing:
            detail = ", ".join("%s:%s" % pair for pair in missing[:20])
            if len(missing) > 20:
                detail += " 等共%d个" % len(missing)
            quality_issues.append({
                "level": "warn", "symbol": "-", "issue": "部分品种行情缺失", "detail": detail,
            })

        bars_by_key: Dict[Tuple[str, str], List[DailyBar]] = {}
        pairs = [("domestic", s) for s in domestic] + [("intl", s) for s in intl]
        if history:
            fetched, errors = self._fetch_history(pairs, history_limit, history_workers)
            bars_by_key.update(fetched)
            all_bars: List[DailyBar] = []
            for bars in fetched.values():
                all_bars.extend(bars)
            if all_bars:
                self.store.upsert_bars(all_bars)
            source_status.append({
                "source": "sina_daily", "ok": len(errors) == 0,
                "count": len(fetched), "failed": len(errors),
            })
            if errors:
                quality_issues.append({
                    "level": "warn", "symbol": "-", "issue": "部分品种日线获取失败",
                    "detail": ", ".join(
                        "%s:%s(%s)" % (m, s, e[:40]) for (m, s), e in errors[:10]
                    ),
                })
        else:
            for market, symbol in pairs:
                bars = self.store.get_bars(market, symbol, history_limit)
                if bars:
                    bars_by_key[(market, symbol)] = bars

        quality_issues.extend(check_quality(quotes, bars_by_key, now))
        anomalies = detect_anomalies(quotes, bars_by_key, generated_at)

        news = []
        news_new_count = 0
        try:
            raw_items = self.source.fetch_news(news_limit)
            news = self._normalize_news(raw_items)
            news_new_count = self.store.insert_news(news, generated_at)
            source_status.append({
                "source": "sina_live_news", "ok": True,
                "count": len(news), "new": news_new_count,
            })
        except Exception as exc:
            source_status.append({"source": "sina_live_news", "ok": False, "error": str(exc)})
            quality_issues.append({
                "level": "warn", "symbol": "-", "issue": "资讯获取失败", "detail": str(exc),
            })

        self.store.upsert_quotes(run_date, quotes, generated_at)
        self.store.replace_anomalies(run_date, anomalies)

        snapshot = IntelSnapshot(
            date=run_date,
            generated_at=generated_at,
            quotes=quotes,
            anomalies=anomalies,
            news=news,
            quality_issues=quality_issues,
            source_status=source_status,
            news_new_count=news_new_count,
        )
        if report:
            markdown = render_daily_report(snapshot)
            reports_dir = Path(self.settings.reports_dir)
            reports_dir.mkdir(parents=True, exist_ok=True)
            path = reports_dir / ("daily_intel_%s.md" % run_date)
            path.write_text(markdown, encoding="utf-8")
            snapshot.report_path = str(path)
            self.store.save_report(run_date, generated_at, str(path), snapshot.summary_dict())
        return snapshot

    @staticmethod
    def _normalize_news(raw_items: Any) -> List[Any]:
        if hasattr(raw_items, "title_hash"):
            return [raw_items]
        result = []
        seen_ids = set()
        seen_titles = set()
        for raw in raw_items or []:
            item = raw if hasattr(raw, "title_hash") else process_raw_item(raw)
            if item.id in seen_ids or item.title_hash in seen_titles:
                continue
            seen_ids.add(item.id)
            seen_titles.add(item.title_hash)
            result.append(item)
        return result

    def _fetch_history(
        self,
        pairs: List[Tuple[str, str]],
        limit: int,
        workers: int,
    ) -> Tuple[Dict[Tuple[str, str], List[DailyBar]], List[Tuple[Tuple[str, str], str]]]:
        bars_by_key: Dict[Tuple[str, str], List[DailyBar]] = {}
        errors: List[Tuple[Tuple[str, str], str]] = []

        def fetch(pair: Tuple[str, str]):
            return self.source.fetch_daily(pair[0], pair[1], limit=limit)

        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futures = {pool.submit(fetch, pair): pair for pair in pairs}
            for future in as_completed(futures):
                pair = futures[future]
                try:
                    bars = future.result()
                    if bars:
                        bars_by_key[pair] = bars
                except Exception as exc:
                    errors.append((pair, str(exc)))
        return bars_by_key, errors
