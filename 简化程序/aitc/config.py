"""Runtime configuration loading and path helpers."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT.parent
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
REPORTS_DIR = ROOT / "reports"
SCHEMA_PATH = ROOT / "sql" / "schema.sql"
WEB_DIR = ROOT / "aitc" / "web"


def _load_dotenv() -> None:
    """Load DEEPSEEK_API_KEY etc. from repo-root .env without overriding env vars."""
    for path in (WORKSPACE / ".env", ROOT / ".env"):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


_dotenv_loaded = False


def load_runtime() -> Dict[str, Any]:
    global _dotenv_loaded
    if not _dotenv_loaded:
        _load_dotenv()
        _dotenv_loaded = True
    with (CONFIG_DIR / "runtime.json").open(encoding="utf-8") as fh:
        return json.load(fh)


def load_agents() -> Dict[str, Dict[str, Any]]:
    with (CONFIG_DIR / "agents.json").open(encoding="utf-8") as fh:
        items = json.load(fh)
    return {item["id"]: item for item in items}


def db_path() -> Path:
    override = os.environ.get("AITC_DB")
    if override:
        return Path(override)
    return DATA_DIR / "aitc.db"


def model_mode(runtime: Dict[str, Any]) -> str:
    mode = os.environ.get("AITC_MODEL_MODE") or runtime["model"].get("mode", "auto")
    if mode in ("live", "stub"):
        return mode
    return "live" if os.environ.get("DEEPSEEK_API_KEY") else "stub"
