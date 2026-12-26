"""Configuration locked from the requirements confirmation meeting."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Mapping, Optional, Tuple

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_DIR / "data" / "company.db"
DEFAULT_REPORTS_DIR = PROJECT_DIR / "reports"

CONFIRMED_DECISIONS: Dict[str, object] = {
    "market": "国内商品期货为主，同时扫描海外市场；国内全品种扫描并自动筛选研究对象",
    "style": "趋势波段，持仓数天",
    "execution": "初期仅模拟交易；验证后再评估实盘；华联期货；初始资金 1万-5万元",
    "runtime_mode": "C: 定时研究 + 重大事件实时触发",
    "autonomy": "C: 总指挥自主发现机会、创建研究任务、调度团队；保留独立风控与预算限制",
    "model_usage": "C: 按任务难度/成本/效果动态选择模型，支持本地模型",
    "deployment": "C: 本地 Mac 开发验证，成熟后迁移云端持续运行",
    "approval": "普通任务自动分配执行，重要操作需人工审批",
    "monthly_budget_cny": 1000.0,
}

DEFAULT_SYMBOLS = ("RB", "SC")

CNY_PER_MTOK: Dict[str, Tuple[float, float]] = {
    "deepseek-chat": (2.0, 3.0),
    "deepseek-reasoner": (4.0, 16.0),
    "gpt-4o-mini": (1.1, 4.4),
    "local": (0.0, 0.0),
    "mock": (0.0, 0.0),
}


@dataclass
class Settings:
    db_path: Path = DEFAULT_DB_PATH
    reports_dir: Path = DEFAULT_REPORTS_DIR
    provider: str = "mock"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    local_base_url: str = "http://127.0.0.1:11434/v1"
    local_api_key: str = "local"
    model_light: str = "deepseek-chat"
    model_standard: str = "deepseek-chat"
    model_deep: str = "deepseek-reasoner"
    local_model: str = "qwen2.5:7b"
    monthly_budget_cny: float = 1000.0
    task_max_cost_cny: float = 2.0
    warn_ratio: float = 0.8
    max_tokens_default: int = 1200
    paper_initial_capital: float = 30000.0
    paper_fee_rate: float = 0.0001
    paper_slippage_rate: float = 0.0002
    daily_budget_cny: float = 50.0
    task_timeout_minutes: int = 30
    event_max_per_run: int = 3


def load_settings(env: Optional[Mapping[str, str]] = None) -> Settings:
    env = os.environ if env is None else env
    provider = env.get("ATC_PROVIDER", "auto").strip().lower()
    if provider == "auto":
        provider = "deepseek" if env.get("DEEPSEEK_API_KEY") else "mock"
    if provider not in {"mock", "deepseek", "local"}:
        raise ValueError("ATC_PROVIDER 必须是 mock / deepseek / local / auto")

    def _float(key, default):
        raw = env.get(key)
        if raw is None or raw == "":
            return default
        return float(raw)

    return Settings(
        db_path=Path(env.get("ATC_DB_PATH") or DEFAULT_DB_PATH),
        reports_dir=Path(env.get("ATC_REPORTS_DIR") or DEFAULT_REPORTS_DIR),
        provider=provider,
        deepseek_api_key=env.get("DEEPSEEK_API_KEY", ""),
        deepseek_base_url=env.get("ATC_DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        local_base_url=env.get("ATC_LOCAL_BASE_URL", "http://127.0.0.1:11434/v1"),
        local_api_key=env.get("ATC_LOCAL_API_KEY", "local"),
        model_light=env.get("ATC_MODEL_LIGHT", "deepseek-chat"),
        model_standard=env.get("ATC_MODEL_STANDARD", "deepseek-chat"),
        model_deep=env.get("ATC_MODEL_DEEP", "deepseek-reasoner"),
        local_model=env.get("ATC_LOCAL_MODEL", "qwen2.5:7b"),
        monthly_budget_cny=_float("ATC_MONTHLY_BUDGET_CNY", 1000.0),
        task_max_cost_cny=_float("ATC_TASK_MAX_COST_CNY", 2.0),
        paper_initial_capital=_float("ATC_PAPER_INITIAL_CAPITAL", 30000.0),
        paper_fee_rate=_float("ATC_PAPER_FEE_RATE", 0.0001),
        paper_slippage_rate=_float("ATC_PAPER_SLIPPAGE_RATE", 0.0002),
        daily_budget_cny=_float("ATC_DAILY_BUDGET_CNY", 50.0),
        task_timeout_minutes=int(_float("ATC_TASK_TIMEOUT_MINUTES", 30)),
        event_max_per_run=int(_float("ATC_EVENT_MAX_PER_RUN", 3)),
    )
