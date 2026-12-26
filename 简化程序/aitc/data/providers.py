"""Free market-data providers (default: Sina futures daily K-line feed).

Real-data adapters are isolated here. Bars are normalized to the fields used by
`marketdata.sync_bars` and carry an explicit source/data_version in storage.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any, Dict, List

SINA_DAILY_URL = (
    "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_{symbol}=/"
    "InnerFuturesNewService.getDailyKLine?symbol={symbol}"
)


class ProviderError(RuntimeError):
    pass


def parse_sina_daily(text: str) -> List[Dict[str, Any]]:
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end <= start:
        raise ProviderError("sina daily response missing JSON array")
    try:
        payload = json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise ProviderError(f"sina daily response invalid JSON: {exc}") from exc
    bars: List[Dict[str, Any]] = []
    for row in payload:
        try:
            open_p = float(row["o"])
            high = float(row["h"])
            low = float(row["l"])
            close = float(row["c"])
            volume = float(row.get("v") or 0.0)
            open_interest = float(row.get("p") or 0.0)
            ts = str(row["d"])
        except (KeyError, TypeError, ValueError):
            continue
        if ts.count("-") != 2 or min(open_p, high, low, close) <= 0 or high < low:
            continue
        bars.append({
            "ts": ts, "open": open_p, "high": high, "low": low, "close": close,
            "volume": volume, "open_interest": open_interest,
        })
    bars.sort(key=lambda b: b["ts"])
    return bars


class SinaProvider:
    name = "sina"

    def __init__(self, timeout: float = 15.0) -> None:
        self.timeout = timeout

    def fetch_daily(self, contract_id: str) -> List[Dict[str, Any]]:
        symbol = urllib.parse.quote(contract_id)
        url = SINA_DAILY_URL.format(symbol=symbol)
        request = urllib.request.Request(url, headers={
            "Referer": "https://finance.sina.com.cn",
            "User-Agent": "Mozilla/5.0 (AITC research)",
        })
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as resp:
                raw = resp.read()
        except Exception as exc:
            raise ProviderError(f"sina fetch {contract_id} failed: {exc}") from exc
        bars = parse_sina_daily(raw.decode("utf-8", errors="replace"))
        if not bars:
            raise ProviderError(f"sina returned no valid daily bars for {contract_id}")
        return bars


PROVIDERS = {"sina": SinaProvider}


def get_provider(name: str):
    cls = PROVIDERS.get(name)
    if not cls:
        raise ProviderError(f"unknown market data provider: {name}")
    return cls()
