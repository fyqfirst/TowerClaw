from __future__ import annotations

from datetime import datetime

from ai_trade_company.agents import build_agents
from ai_trade_company.commander import Commander
from ai_trade_company.config import Settings
from ai_trade_company.db import Database
from ai_trade_company.gateway import Gateway
from ai_trade_company.task_center import TaskCenter


class FixedClock:
    def __init__(self, when: datetime):
        self.when = when

    def __call__(self) -> datetime:
        return self.when

    def advance(self, **kwargs) -> None:
        from datetime import timedelta
        self.when = self.when + timedelta(**kwargs)


def settings_for_test(**overrides) -> Settings:
    base = Settings(
        db_path=":memory:",
        provider="mock",
        monthly_budget_cny=1000.0,
        task_max_cost_cny=2.0,
    )
    for key, value in overrides.items():
        setattr(base, key, value)
    return base


def build_env(clock=None, prices=None, responders=None, **settings_overrides):
    settings = settings_for_test(**settings_overrides)
    db = Database(":memory:")
    tc = TaskCenter(db, clock=clock, default_task_cost=settings.task_max_cost_cny)
    gateway = Gateway(db, settings, prices=prices, clock=clock)
    if responders:
        for name, responder in responders.items():
            from ai_trade_company.gateway import MockProvider
            gateway.providers[name] = MockProvider(responder)
    agents = build_agents(tc, gateway)
    commander = Commander(tc, agents)
    return {
        "settings": settings,
        "db": db,
        "tc": tc,
        "gateway": gateway,
        "agents": agents,
        "commander": commander,
    }
