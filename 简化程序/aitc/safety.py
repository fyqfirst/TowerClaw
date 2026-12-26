"""Safety isolation self-check: paper-only guarantees."""
from __future__ import annotations

import os
import sqlite3
from typing import Any, Dict, List

from .audit import verify_audit_chain
from .paper.broker import reconcile

FORBIDDEN_ENV_HINTS = ("CTP_", "BROKER_", "TRADING_PASSWORD", "LIVE_ACCOUNT", "FUTURES_ACCOUNT")


def safety_check(conn: sqlite3.Connection) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []

    def add(name: str, passed: bool, detail: str) -> None:
        checks.append({"check": name, "passed": bool(passed), "detail": detail})

    accounts = conn.execute("SELECT id, env FROM paper_accounts").fetchall()
    add("paper_only_accounts", all(a["env"] == "paper" for a in accounts) and len(accounts) > 0,
        f"accounts={len(accounts)} envs={sorted({a['env'] for a in accounts})}")
    bad_orders = conn.execute("SELECT COUNT(*) AS n FROM orders o JOIN paper_accounts a ON a.id=o.account_id WHERE a.env != 'paper'").fetchone()["n"]
    add("no_non_paper_orders", bad_orders == 0, f"non_paper_orders={bad_orders}")
    leaked = [k for k in os.environ if any(k.startswith(h) or h in k for h in FORBIDDEN_ENV_HINTS)]
    add("no_live_credentials_in_env", len(leaked) == 0, ", ".join(leaked) if leaked else "未发现实盘凭据环境变量")
    add("audit_chain_valid", verify_audit_chain(conn), "append-only 哈希链校验")
    rec = reconcile(conn)
    add("reconciliation_passed", rec["passed"], "; ".join(rec["issues"]) or "订单/成交/持仓/资金一致")
    passed = all(c["passed"] for c in checks)
    return {"passed": passed, "checks": checks}
