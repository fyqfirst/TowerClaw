"""Paths, environment and config loaders. All paths are resolved lazily so tests
can redirect data with environment variables."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
CN_TZ = timezone(timedelta(hours=8))


def _load_dotenv() -> None:
    env_file = PROJECT_ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


_load_dotenv()


def env(key: str, default: Optional[str] = None) -> Optional[str]:
    val = os.environ.get(key)
    if val is None or val == "":
        return default
    return val


def data_dir() -> Path:
    custom = env("FUTURES_DATA_DIR")
    d = Path(custom) if custom else PROJECT_ROOT / "data"
    return d


def db_path() -> Path:
    custom = env("FUTURES_DB")
    if custom:
        return Path(custom)
    return data_dir() / "trading.db"


def snapshots_dir() -> Path:
    return data_dir() / "snapshots"


def reviews_dir() -> Path:
    return data_dir() / "reviews"


def logs_dir() -> Path:
    return data_dir() / "logs"


def context_dir() -> Path:
    return data_dir() / "context"


def ensure_dirs() -> None:
    for d in (data_dir(), snapshots_dir(), reviews_dir(), logs_dir(), context_dir()):
        d.mkdir(parents=True, exist_ok=True)


def now() -> datetime:
    """Current Shanghai time. FUTURES_NOW (ISO string) overrides for tests."""
    override = env("FUTURES_NOW")
    if override:
        dt = datetime.fromisoformat(override.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=CN_TZ)
        return dt.astimezone(CN_TZ)
    return datetime.now(CN_TZ)


def now_iso() -> str:
    return now().strftime("%Y-%m-%dT%H:%M:%S+08:00")


def today_str() -> str:
    return now().strftime("%Y-%m-%d")


def rules_path() -> Path:
    p = env("RISK_RULES_PATH")
    return Path(p) if p else CONFIG_DIR / "risk_rules.yaml"


def rules_sha_path() -> Path:
    return CONFIG_DIR / "risk_rules.sha256"


def load_rules() -> Dict[str, Any]:
    with open(rules_path(), "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_fees() -> Dict[str, Any]:
    p = CONFIG_DIR / "fees.yaml"
    if not p.exists():
        return {"commission_rate_bps_per_side": 1.0, "overrides_bps": {}}
    with open(p, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_sectors() -> Dict[str, Any]:
    return load_json(CONFIG_DIR / "sectors.json")


def load_specs() -> Dict[str, Dict[str, float]]:
    data = load_json(CONFIG_DIR / "contract_specs.json")
    return data.get("specs", {})


def product_map() -> Dict[str, Dict[str, str]]:
    data = load_sectors()
    out: Dict[str, Dict[str, str]] = {}
    for sector, products in data["sectors"].items():
        for root, meta in products.items():
            out[root.upper()] = {
                "name": meta["name"],
                "exchange": meta["exchange"],
                "sector": sector,
            }
    return out


def get_spec(root: str, rules: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    root = root.upper()
    specs = load_specs()
    if root in specs:
        s = dict(specs[root])
        s["fallback"] = False
        return s
    rules = rules or load_rules()
    return {
        "multiplier": 10.0,
        "tick_size": 1.0,
        "margin_rate": float(rules.get("margin", {}).get("default_margin_rate", 0.12)),
        "fallback": True,
    }


def initial_equity(rules: Optional[Dict[str, Any]] = None) -> float:
    rules = rules or load_rules()
    return float(rules["account"]["initial_equity"])


def llm_settings() -> Dict[str, Optional[str]]:
    return {
        "base_url": env("LLM_BASE_URL", "http://10.196.202.200/llmsec/poc"),
        "api_key": env("LLM_API_KEY"),
        "model": env("LLM_MODEL", "qwen3.8-flash"),
        "heavy_model": env("LLM_HEAVY_MODEL", "qwen3.8-max"),
        "mode": env("LLM_MODE", "auto"),
    }
