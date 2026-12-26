"""Deterministic hard risk engine. Agents cannot bypass or modify these rules."""
from __future__ import annotations

import sqlite3
import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from ..audit import append_audit
from ..config import load_runtime
from ..util import canonical_json, now_iso, parse_json


def _contract(conn: sqlite3.Connection, contract_id: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM contracts WHERE id=?", (contract_id,)).fetchone()


def account_equity(conn: sqlite3.Connection) -> Dict[str, float]:
    from ..paper.broker import compute_account_state
    state = compute_account_state(conn)
    return {"equity": state["equity"], "margin_used": state["margin_used"]}


def current_exposure(conn: sqlite3.Connection) -> Dict[str, Any]:
    rows = conn.execute(
        "SELECT p.*, c.instrument_id, c.multiplier, c.margin_rate, i.sector FROM positions p "
        "JOIN contracts c ON c.id=p.contract_id JOIN instruments i ON i.id=c.instrument_id WHERE p.qty > 0"
    ).fetchall()
    total_risk = 0.0
    sector_risk: Dict[str, float] = {}
    margin = 0.0
    detail = []
    for r in rows:
        mult = float(r["multiplier"])
        stop = r["stop_loss"] if r["stop_loss"] is not None else r["avg_price"]
        risk = abs(float(r["avg_price"]) - float(stop)) * mult * float(r["qty"])
        total_risk += risk
        sector_risk[r["sector"]] = sector_risk.get(r["sector"], 0.0) + risk
        margin += float(r["avg_price"]) * mult * float(r["qty"]) * float(r["margin_rate"] or 0.1)
        detail.append({"contract": r["contract_id"], "sector": r["sector"], "risk": round(risk, 2)})
    return {"total_risk": total_risk, "sector_risk": sector_risk, "margin": margin, "positions": detail}


def check_order_intent(conn: sqlite3.Connection, intent: Dict[str, Any]) -> Dict[str, Any]:
    runtime = load_runtime()
    risk_cfg = runtime["risk"]
    rules: List[Dict[str, Any]] = []

    def add(rule: str, passed: bool, detail: str = "") -> None:
        rules.append({"rule": rule, "passed": bool(passed), "detail": detail})

    acc = conn.execute("SELECT * FROM paper_accounts WHERE env='paper' LIMIT 1").fetchone()
    add("paper_env_only", acc is not None, "模拟账户存在" if acc else "缺少模拟账户")

    contract = _contract(conn, intent.get("contract_id", ""))
    add("contract_exists", contract is not None, intent.get("contract_id", ""))
    if contract is not None:
        try:
            exp = datetime.strptime(contract["expire_date"], "%Y-%m-%d").date()
            days_to_expiry = (exp - date.today()).days
            add("not_expired", days_to_expiry > 0, f"距到期 {days_to_expiry} 天")
            add("delivery_restriction", days_to_expiry > 20, "临近交割月限制（个人客户）" if days_to_expiry <= 20 else "未进入交割月限制")
        except (TypeError, ValueError):
            add("not_expired", False, "到期日无法解析")

    qty = float(intent.get("qty") or 0)
    price = float(intent.get("price") or 0)
    add("positive_qty_price", qty > 0 and price > 0, f"qty={qty} price={price}")

    state = account_equity(conn)
    equity = max(state["equity"], 1.0)
    mult = float(contract["multiplier"]) if contract is not None else 1.0
    slip = float(runtime["paper"].get("slippage_bps", 1.0)) / 10000.0
    eff_price = price * (1.0 + slip) if intent.get("side") == "buy" else price * (1.0 - slip)
    stop = intent.get("stop_loss")
    if stop is None:
        add("stop_required", False, "新开仓必须提供止损")
        risk_amount = 0.0
    else:
        risk_amount = abs(eff_price - float(stop)) * mult * qty
        single_pct = risk_amount / equity * 100.0
        add("single_trade_risk", single_pct <= risk_cfg["max_single_trade_pct"],
            f"{single_pct:.3f}% <= {risk_cfg['max_single_trade_pct']}%")

    exposure = current_exposure(conn)
    total_pct = (exposure["total_risk"] + risk_amount) / equity * 100.0
    add("total_risk", total_pct <= risk_cfg["max_total_risk_pct"],
        f"{total_pct:.3f}% <= {risk_cfg['max_total_risk_pct']}%")

    sector = intent.get("sector") or (conn.execute(
        "SELECT sector FROM instruments WHERE id=?", (contract["instrument_id"],)
    ).fetchone()["sector"] if contract is not None else "unknown")
    sector_pct = (exposure["sector_risk"].get(sector, 0.0) + risk_amount) / equity * 100.0
    add("sector_risk", sector_pct <= risk_cfg["max_sector_risk_pct"],
        f"{sector}={sector_pct:.3f}% <= {risk_cfg['max_sector_risk_pct']}%")

    margin_after = state["margin_used"] + price * mult * qty * float(contract["margin_rate"] or 0.1)
    margin_pct = margin_after / equity * 100.0
    add("margin_usage", margin_pct <= risk_cfg["max_margin_pct"],
        f"{margin_pct:.2f}% <= {risk_cfg['max_margin_pct']}%")

    # Daily loss: realized pnl + fees today from cash ledger.
    today = date.today().isoformat()
    row = conn.execute(
        "SELECT COALESCE(SUM(amount),0) AS s FROM cash_ledger WHERE account_id=? AND substr(ts,1,10)=? AND kind IN ('pnl','fee')",
        (acc["id"] if acc else "", today),
    ).fetchone()
    day_pnl_pct = (row["s"] if row else 0.0) / equity * 100.0
    add("daily_loss_limit", day_pnl_pct > -risk_cfg["max_daily_loss_pct"],
        f"当日 {day_pnl_pct:.3f}% > -{risk_cfg['max_daily_loss_pct']}%")

    strategy_version_id = intent.get("strategy_version_id")
    if strategy_version_id:
        sv = conn.execute("SELECT status FROM strategy_versions WHERE id=?", (strategy_version_id,)).fetchone()
        status = sv["status"] if sv else "RESEARCH"
        add("strategy_active", status in ("BACKTESTED", "SHADOW", "PAPER"),
            f"status={status}")
    else:
        add("strategy_active", True, "未绑定策略版本")

    passed = all(r["passed"] for r in rules)
    check_id = f"RC-{now_iso()}-{intent.get('contract_id','')}-{uuid.uuid4().hex[:6]}"
    conn.execute(
        "INSERT INTO risk_checks (id, decision_id, checked_at, passed, rule_results_json, engine_version) VALUES (?,?,?,?,?,?)",
        (check_id, intent.get("decision_id") or None, now_iso(), 1 if passed else 0,
         canonical_json(rules), runtime["version"]),
    )
    conn.commit()
    append_audit(conn, "program", "硬风控检查", intent.get("contract_id", ""),
                 {"passed": passed, "check_id": check_id, "rules": rules})
    return {"passed": passed, "risk_check_id": check_id, "rule_results": rules}
