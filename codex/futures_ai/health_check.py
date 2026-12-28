"""System health check: data, DB, LLM, risk rules, audit chain, scheduler jobs."""
from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

from . import __version__
from . import audit as AUDIT
from . import config as C
from . import db as D
from . import llm as LLM
from . import market_query as MQ
from . import risk as RISK


def health_check(db_path: Optional[str] = None) -> Dict[str, Any]:
    warnings = []
    with D.connect(db_path) as conn:
        bars = conn.execute("SELECT COUNT(*) AS c FROM bars").fetchone()["c"]
        latest = MQ.latest_daily_date(conn)
        signals = conn.execute("SELECT COUNT(*) AS c FROM signals").fetchone()["c"]
        events = conn.execute("SELECT COUNT(*) AS c FROM trade_events").fetchone()["c"]
        jobs = [dict(r) for r in conn.execute("SELECT job_id, started_at, finished_at, ok, error FROM jobs ORDER BY id DESC LIMIT 10").fetchall()]
        audit = AUDIT.verify_audit_chain(conn)
    integrity = RISK.rules_integrity()
    llm_status = LLM.status()
    pmap = C.product_map()
    specs = C.load_specs()
    missing_specs = sorted([r for r in pmap if r not in specs])
    config_check = {
        "products": len(pmap), "specs": len(specs),
        "missing_specs": missing_specs,
        "fees_file_exists": (C.CONFIG_DIR / "fees.yaml").exists(),
        "sectors": len(C.load_sectors().get("sectors", {})),
    }
    ov = MQ.get_market_overview(db_path)
    if missing_specs:
        warnings.append("合约参数缺失: %s" % ", ".join(missing_specs))
    if ov.get("data_status") != "ok":
        warnings.append("行情数据状态: %s" % ov.get("data_status"))
    if not ov.get("ready_for_advice"):
        warnings.extend(ov.get("not_ready_reasons", []))
    if integrity.get("status") != "ok":
        warnings.append("风控规则完整性: %s" % integrity.get("status"))
    if not audit.get("ok"):
        warnings.append("审计链校验失败")
    if llm_status.get("degraded"):
        warnings.append("LLM 未配置/已降级（使用确定性模板）")
    if not jobs:
        warnings.append("尚无定时任务运行记录")
    status = "ok" if not warnings else ("degraded" if ov.get("data_status") in ("ok", "stale") else "error")
    return {
        "ok": True, "status": status, "version": __version__, "generated_at": C.now_iso(),
        "database": {
            "path": str(C.db_path()), "bars": bars, "latest_daily_date": latest,
            "signals": signals, "trade_events": events,
        },
        "market": {
            "data_status": ov.get("data_status"),
            "ready_for_advice": ov.get("ready_for_advice"),
            "session": ov.get("session"),
            "latest_daily_date": latest,
            "sources": ov.get("sources"),
        },
        "intel": {
            "as_of": (ov.get("global") or {}).get("as_of"),
            "news_count": len(ov.get("news") or []),
            "macro_count": len(ov.get("macro_events") or []),
        },
        "risk_rules": {"integrity": integrity.get("status"), "path": str(C.rules_path())},
        "config_check": config_check,
        "llm": llm_status,
        "audit": audit,
        "scheduler": {"last_jobs": jobs},
        "warnings": warnings,
    }


def main() -> int:
    import argparse
    import json

    from .common import to_jsonable

    parser = argparse.ArgumentParser(description="TowerClaw health check")
    parser.add_argument("--json", action="store_true", default=True)
    parser.parse_args()
    print(json.dumps(to_jsonable(health_check()), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
