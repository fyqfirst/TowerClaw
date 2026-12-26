"""Deterministic news preprocessing: dedupe, source trace, symbol tagging, credibility and hints."""
from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, Iterable, List, Tuple

from .models import NewsItem
from .universe import (
    BEARISH_HINTS,
    BULLISH_HINTS,
    MACRO_TAG,
    MAJOR_KEYWORDS,
    NEWS_KEYWORD_RULES,
    OFFICIAL_KEYWORDS,
    RUMOR_KEYWORDS,
    SHORT_TERM_KEYWORDS,
)

_TITLE_RE = re.compile(r"【([^】]+)】")
_PUNCT_RE = re.compile(r"[\s\W_]+", re.UNICODE)
_PERIOD_POLICY_KEYWORDS = ("政策", "关税", "制裁", "禁令", "协议", "会议", "数据")


def normalize_title(title: str) -> str:
    return _PUNCT_RE.sub("", title or "").lower()


def title_hash(title: str) -> str:
    return hashlib.sha1(normalize_title(title).encode("utf-8")).hexdigest()[:16]


def extract_title_content(text: str) -> Tuple[str, str]:
    text = (text or "").strip()
    match = _TITLE_RE.search(text)
    if match:
        title = match.group(1).strip()
        content = text[match.end():].strip() or text
        return title, content
    head = text.split("。", 1)[0]
    title = (head or text)[:60]
    return title, text


def tag_symbols(text: str) -> List[str]:
    found = set()
    for keywords, symbols in NEWS_KEYWORD_RULES:
        if any(keyword in text for keyword in keywords):
            found.update(symbols)
    return sorted(found)


def score_credibility(text: str, source: str = "") -> Tuple[float, str]:
    score = 0.6
    if "【" in text and "】" in text:
        score += 0.1
    if any(keyword in text for keyword in OFFICIAL_KEYWORDS):
        score += 0.15
    if any(keyword in text for keyword in RUMOR_KEYWORDS):
        score -= 0.25
    score = round(min(0.9, max(0.25, score)), 2)
    if score >= 0.75:
        label = "高"
    elif score >= 0.5:
        label = "中"
    else:
        label = "低"
    return score, label


def hint_direction(text: str) -> Tuple[str, str]:
    bullish = any(keyword in text for keyword in BULLISH_HINTS)
    bearish = any(keyword in text for keyword in BEARISH_HINTS)
    if bullish and bearish:
        direction = "待判断（多空信号并存）"
    elif bullish:
        direction = "偏多（供给/政策扰动，需AI核实）"
    elif bearish:
        direction = "偏空（供给恢复/需求走弱，需AI核实）"
    else:
        direction = "待判断"
    if any(keyword in text for keyword in SHORT_TERM_KEYWORDS):
        period = "短期(1-5个交易日)"
    elif any(keyword in text for keyword in _PERIOD_POLICY_KEYWORDS):
        period = "中期(1-4周)"
    else:
        period = "待判断"
    return direction, period


def is_major_event(text: str, symbols: Iterable[str]) -> bool:
    if not any(keyword in text for keyword in MAJOR_KEYWORDS):
        return False
    return any(symbol != MACRO_TAG for symbol in symbols)


def process_raw_item(raw: Dict[str, Any]) -> NewsItem:
    source = str(raw.get("source") or "unknown")
    source_id = str(raw.get("source_id") or "")
    text = str(raw.get("text") or raw.get("content") or "").strip()
    title, content = extract_title_content(text)
    symbols = tag_symbols(text)
    credibility, credibility_label = score_credibility(text, source)
    direction_hint, period_hint = hint_direction(text)
    major = is_major_event(text, symbols)
    stable_key = source + "|" + (source_id or normalize_title(title))
    item_id = hashlib.sha1(stable_key.encode("utf-8")).hexdigest()[:16]
    return NewsItem(
        id=item_id,
        source=source,
        source_id=source_id,
        title=title,
        content=content,
        published_at=str(raw.get("published_at") or ""),
        symbols=symbols,
        direction_hint=direction_hint,
        period_hint=period_hint,
        credibility=credibility,
        credibility_label=credibility_label,
        is_major=major,
        url=str(raw.get("url") or ""),
        title_hash=title_hash(title),
        event_time=raw.get("event_time"),
    )


def process_raw_items(raw_items: Iterable[Dict[str, Any]]) -> List[NewsItem]:
    seen_ids = set()
    seen_titles = set()
    result: List[NewsItem] = []
    for raw in raw_items:
        item = process_raw_item(raw)
        if item.id in seen_ids or item.title_hash in seen_titles:
            continue
        seen_ids.add(item.id)
        seen_titles.add(item.title_hash)
        result.append(item)
    return result
