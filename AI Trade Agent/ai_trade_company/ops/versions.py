"""Version snapshots: program, prompts, model routing, backtest engine and strategy params."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from .. import __version__
from ..backtest.engine import DEFAULT_PARAMS, ENGINE_VERSION
from ..config import Settings
from ..db import Database
from ..registry import REGISTRY

SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS version_snapshots (
      id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL,
      checksum TEXT UNIQUE NOT NULL, payload TEXT NOT NULL
    )
    """,
)


def prompt_checksum() -> str:
    data = {
        role_id: {
            "prompt": spec.prompt,
            "outputs": list(spec.outputs),
            "tier": spec.tier,
            "tools": list(spec.tools),
        }
        for role_id, spec in REGISTRY.items()
    }
    encoded = json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha1(encoded).hexdigest()[:16]


def collect_versions(settings: Optional[Settings] = None) -> Dict[str, Any]:
    versions: Dict[str, Any] = {
        "program_version": __version__,
        "backtest_engine_version": ENGINE_VERSION,
        "prompt_checksum": prompt_checksum(),
        "default_strategy_params": dict(DEFAULT_PARAMS),
    }
    if settings is not None:
        provider = settings.provider
        if provider == "mock":
            routes = {"light": "mock", "standard": "mock", "deep": "mock"}
        elif provider == "local":
            routes = {"light": settings.local_model, "standard": settings.local_model,
                      "deep": settings.local_model}
        else:
            routes = {
                "light": settings.model_light,
                "standard": settings.model_standard,
                "deep": settings.model_deep,
            }
        versions.update({
            "model_provider": provider,
            "model_routes": routes,
            "monthly_budget_cny": settings.monthly_budget_cny,
            "daily_budget_cny": settings.daily_budget_cny,
        })
    return versions


class VersionRegistry:
    def __init__(self, db: Database, clock: Optional[Callable[[], datetime]] = None):
        self.db = db
        self.clock = clock or datetime.now
        for statement in SCHEMA:
            self.db.execute(statement)

    def record(
        self, settings: Optional[Settings] = None
    ) -> Dict[str, Any]:
        payload = collect_versions(settings)
        checksum = hashlib.sha1(
            json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:16]
        now = self.clock().isoformat(timespec="seconds")
        existing = self.db.query_one(
            "SELECT id FROM version_snapshots WHERE checksum = ?", (checksum,)
        )
        created = False
        if existing is None:
            self.db.execute(
                "INSERT INTO version_snapshots (ts, checksum, payload) VALUES (?, ?, ?)",
                (now, checksum, json.dumps(payload, ensure_ascii=False, sort_keys=True)),
            )
            created = True
        return dict(payload, checksum=checksum, created=created, ts=now)

    def list(self, limit: int = 20) -> List[Dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM version_snapshots ORDER BY id DESC LIMIT ?", (limit,)
        )
        result = []
        for row in rows:
            entry = json.loads(row["payload"])
            entry["id"] = row["id"]
            entry["checksum"] = row["checksum"]
            entry["ts"] = row["ts"]
            result.append(entry)
        return result
