"""Model budget ledger and enforcement (1000 CNY/month all-in, model 600)."""
from __future__ import annotations

import sqlite3
from typing import Any, Dict

from .util import now_iso


class BudgetExceeded(RuntimeError):
    pass


def record_spend(conn: sqlite3.Connection, *, scope: str, scope_key: str, tokens_in: int = 0,
                 tokens_out: int = 0, cost_cny: float = 0.0, category: str = "model") -> None:
    conn.execute(
        "INSERT INTO budget_ledger (ts, scope, scope_key, tokens_in, tokens_out, cost_cny, category) VALUES (?,?,?,?,?,?,?)",
        (now_iso(), scope, scope_key, tokens_in, tokens_out, round(cost_cny, 6), category),
    )
    conn.commit()


def _sum(conn: sqlite3.Connection, category: str, month: str | None = None, day: str | None = None) -> float:
    if day:
        row = conn.execute(
            "SELECT COALESCE(SUM(cost_cny),0) AS s FROM budget_ledger WHERE category=? AND substr(ts,1,10)=?",
            (category, day),
        ).fetchone()
    elif month:
        row = conn.execute(
            "SELECT COALESCE(SUM(cost_cny),0) AS s FROM budget_ledger WHERE category=? AND substr(ts,1,7)=?",
            (category, month),
        ).fetchone()
    else:
        row = conn.execute("SELECT COALESCE(SUM(cost_cny),0) AS s FROM budget_ledger WHERE category=?", (category,)).fetchone()
    return float(row["s"] if row else 0.0)


def budget_status(conn: sqlite3.Connection, runtime: Dict[str, Any]) -> Dict[str, Any]:
    month = now_iso()[:7]
    day = now_iso()[:10]
    cfg = runtime["budget"]
    model_spent = _sum(conn, "model", month=month)
    data_spent = _sum(conn, "data", month=month)
    infra_spent = _sum(conn, "infra", month=month)
    reserve_spent = _sum(conn, "reserve", month=month)
    total_spent = model_spent + data_spent + infra_spent + reserve_spent
    total = float(cfg["monthly_total_cny"])
    model_cap = float(cfg["model_monthly_cny"])
    day_spent = _sum(conn, "model", day=day)
    pct = (model_spent / model_cap * 100.0) if model_cap else 0.0
    if model_spent >= model_cap or total_spent >= total:
        state = "stopped"
    elif pct >= float(cfg["compress_at_pct"]):
        state = "compress"
    else:
        state = "normal"
    return {
        "month": month,
        "model_spent": round(model_spent, 4), "model_cap": model_cap,
        "data_spent": round(data_spent, 4), "data_cap": float(cfg["data_monthly_cny"]),
        "infra_spent": round(infra_spent, 4), "infra_cap": float(cfg["infra_monthly_cny"]),
        "reserve_spent": round(reserve_spent, 4), "reserve_cap": float(cfg["reserve_monthly_cny"]),
        "total_spent": round(total_spent, 4), "total_cap": total,
        "day_spent": round(day_spent, 4), "daily_soft_cny": float(cfg["daily_soft_cny"]),
        "daily_hard_cny": float(cfg["daily_hard_cny"]),
        "state": state, "model_pct": round(pct, 2),
    }


def enforce_budget(conn: sqlite3.Connection, runtime: Dict[str, Any]) -> None:
    status = budget_status(conn, runtime)
    if status["state"] == "stopped":
        raise BudgetExceeded("monthly model budget exhausted")
    if status["day_spent"] >= status["daily_hard_cny"]:
        raise BudgetExceeded("daily hard budget limit reached")
