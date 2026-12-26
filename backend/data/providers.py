"""Market data provider abstraction (V1.5).

MockProvider is what the prototype uses. CtpProvider is a placeholder interface
for the next phase (CTP market data / simulated trading); it must NOT hold
secrets in the frontend and must not send live orders.
"""
from __future__ import annotations

from typing import Dict

from backend.core.models import Instrument
from backend.data import mock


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
    return [MockProvider().status(), CtpProvider().status()]
