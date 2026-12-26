"""Market data provider abstraction (V1.5).

MockProvider is what the prototype uses. CtpProvider is a placeholder interface
for the next phase (CTP market data / simulated trading); it must NOT hold
secrets in the frontend and must not send live orders.
"""
from __future__ import annotations

from typing import Dict

from backend.core.models import Instrument
from backend.data import mock

EXCHANGE_MARKET_ID = {"SHFE": "113", "DCE": "114", "CZCE": "115", "INE": "142", "CFFEX": "220"}


def build_secids() -> Dict[str, str]:
    """Eastmoney main-continuous secids (e.g. RB -> 113.rbm). 26 products."""
    from backend.data.contracts import EXCHANGE_OF
    return {code: "%s.%sm" % (EXCHANGE_MARKET_ID[EXCHANGE_OF[code]], code.lower())
            for code in EXCHANGE_OF}


def parse_ulist(payload: dict, secids: Dict[str, str]) -> dict:
    """Parse Eastmoney ulist payload -> {product: quote}."""
    out: dict = {}
    rev = {}
    for code, sec in secids.items():
        sym = sec.split(".", 1)[1].lower()
        rev[sym] = code
    diff = (((payload or {}).get("data") or {}).get("diff")) or []
    for row in diff:
        sym = str(row.get("f12") or "").lower()
        code = rev.get(sym)
        if not code:
            continue
        price = row.get("f2")
        if not isinstance(price, (int, float)) or price <= 0:
            continue
        chg = row.get("f3")
        out[code] = {
            "price": float(price),
            "chg_pct": float(chg) if isinstance(chg, (int, float)) else 0.0,
            "open": row.get("f17"), "high": row.get("f15"), "low": row.get("f16"),
            "prev_close": row.get("f18"), "name": row.get("f14"),
        }
    return out


class EastmoneyProvider:
    """Real public quote endpoint for domestic futures main-continuous contracts.

    NOTE: public web endpoint for prototype research only; main-continuous is not
    a tradable contract. Production must use licensed data / CTP.
    """
    name = "eastmoney"

    def __init__(self, timeout: float = 8.0):
        self.timeout = timeout
        self.secids = build_secids()

    def build_url(self) -> str:
        ids = ",".join(self.secids[c] for c in sorted(self.secids))
        return ("https://push2.eastmoney.com/api/qt/ulist.np/get?fltt=2&invt=2&secids=%s"
                "&fields=f2,f3,f12,f13,f14,f15,f16,f17,f18" % ids)

    def fetch_quotes(self) -> dict:
        import httpx
        r = httpx.get(self.build_url(), headers={
            "Referer": "https://quote.eastmoney.com/",
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
        }, timeout=self.timeout)
        r.raise_for_status()
        return parse_ulist(r.json(), self.secids)

    def status(self) -> dict:
        return {"name": "eastmoney", "status": "已连接（公开接口）", "connected": True,
                "note": "东方财富公开行情接口（主连）；仅研究原型使用，生产应改为授权数据源 / CTP；主连≠可交易合约"}


class MockProvider:
    name = "mock"

    def instruments(self) -> Dict[str, Instrument]:
        return mock.instruments()

    def status(self) -> dict:
        return {"name": "mock", "status": "模拟", "connected": False,
                "note": "全部为模拟数据；未接入真实行情"}


class CtpProvider:
    """Placeholder for CTP (实盘行情 / SimNow 仿真) adapter — not implemented yet."""
    name = "ctp"
    REQUIRED_FIELDS = ["broker_id", "user_id", "password", "md_address", "td_address"]

    def __init__(self, config: dict | None = None):
        self.config = config or {}

    def validate_config(self) -> dict:
        """Return missing config fields only; never echo secret values."""
        missing = [k for k in self.REQUIRED_FIELDS if not self.config.get(k)]
        return {"ok": not missing, "missing": missing}

    def connect(self):
        raise NotImplementedError("CTP 接入在后续阶段实现：需期货公司凭据、行情前置与 SimNow 环境；禁止在原型阶段发送实盘委托")

    def status(self) -> dict:
        cfg = self.validate_config()
        return {"name": "ctp", "status": "未接入", "connected": False,
                "configured": cfg["ok"],
                "note": "CTP 行情 / SimNow 仿真接入在后续阶段实现；前端不保存交易凭据"}


def provider_status() -> list:
    return [MockProvider().status(), EastmoneyProvider().status(), CtpProvider().status()]
