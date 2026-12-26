"""Deterministic paper broker: simulated account, positions, trades, fees, slippage and PnL."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from ..db import Database
from .risk_engine import RiskLimits, evaluate_plan
from .specs import lookup_symbol

ACCOUNT_ID = "default"

SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS paper_accounts (
      id TEXT PRIMARY KEY, name TEXT, initial_capital REAL NOT NULL,
      realized_pnl REAL NOT NULL DEFAULT 0, margin_used REAL NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS paper_positions (
      id TEXT PRIMARY KEY, account_id TEXT NOT NULL, symbol TEXT NOT NULL, name TEXT,
      sector TEXT, direction TEXT NOT NULL, lots INTEGER NOT NULL,
      entry_price REAL NOT NULL, reference_entry REAL,
      stop_price REAL NOT NULL, target_price REAL NOT NULL,
      multiplier REAL NOT NULL, margin REAL NOT NULL, margin_rate REAL NOT NULL,
      status TEXT NOT NULL, opened_at TEXT NOT NULL, closed_at TEXT,
      exit_price REAL, pnl REAL NOT NULL DEFAULT 0, exit_reason TEXT,
      plan_task_id TEXT, strategy_task_id TEXT, risk_task_id TEXT, research_json TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS paper_trades (
      trade_id TEXT PRIMARY KEY, position_id TEXT NOT NULL, account_id TEXT NOT NULL,
      symbol TEXT NOT NULL, direction TEXT NOT NULL, action TEXT NOT NULL,
      lots INTEGER NOT NULL, price REAL NOT NULL, reference_price REAL,
      fee REAL NOT NULL, slippage_cost REAL NOT NULL, pnl REAL NOT NULL DEFAULT 0,
      reason TEXT, executed_at TEXT NOT NULL, plan_task_id TEXT, strategy_task_id TEXT,
      research_json TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS paper_decisions (
      id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL,
      plan_task_id TEXT, symbol TEXT, action TEXT, status TEXT, reason TEXT,
      detail TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_positions_status ON paper_positions(status)",
    "CREATE INDEX IF NOT EXISTS idx_trades_position ON paper_trades(position_id)",
)


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _loads(raw: Optional[str]) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return raw


class PaperBroker:
    def __init__(
        self,
        db: Database,
        limits: Optional[RiskLimits] = None,
        initial_capital: Optional[float] = None,
        clock: Optional[Callable[[], datetime]] = None,
    ):
        self.db = db
        self.limits = limits or RiskLimits()
        self.clock = clock or datetime.now
        for statement in SCHEMA:
            self.db.execute(statement)
        capital = float(initial_capital) if initial_capital is not None else 30000.0
        self._ensure_account(capital)

    def now_iso(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    def _day_prefix(self, stem: str) -> str:
        return "%s-%s-" % (stem, self.clock().strftime("%Y%m%d"))

    def _next_id(self, table: str, prefix: str) -> str:
        column = "trade_id" if table == "paper_trades" else "id"
        rows = self.db.query_all(
            "SELECT %s AS id FROM %s WHERE %s LIKE ?" % (column, table, column),
            (prefix + "%",),
        )
        max_n = 0
        for row in rows:
            suffix = row["id"][len(prefix):]
            if suffix.isdigit():
                max_n = max(max_n, int(suffix))
        return "%s%03d" % (prefix, max_n + 1)

    def _ensure_account(self, initial_capital: float) -> None:
        row = self.db.query_one("SELECT id FROM paper_accounts WHERE id = ?", (ACCOUNT_ID,))
        if row is not None:
            return
        now = self.now_iso()
        self.db.execute(
            """
            INSERT INTO paper_accounts (
              id, name, initial_capital, realized_pnl, margin_used, created_at, updated_at
            ) VALUES (?, ?, ?, 0, 0, ?, ?)
            """,
            (ACCOUNT_ID, "华联期货模拟账户", initial_capital, now, now),
        )

    def _account_row(self) -> Dict[str, Any]:
        row = self.db.query_one("SELECT * FROM paper_accounts WHERE id = ?", (ACCOUNT_ID,))
        return dict(row) if row else {}

    def _position_from_row(self, row: Any) -> Dict[str, Any]:
        entry = dict(row)
        entry["research"] = _loads(entry.pop("research_json", None))
        return entry

    def _trade_from_row(self, row: Any) -> Dict[str, Any]:
        entry = dict(row)
        entry["research"] = _loads(entry.pop("research_json", None))
        return entry

    def open_positions(self) -> List[Dict[str, Any]]:
        rows = self.db.query_all(
            """
            SELECT * FROM paper_positions
            WHERE account_id = ? AND status = 'open' ORDER BY opened_at, id
            """,
            (ACCOUNT_ID,),
        )
        return [self._position_from_row(r) for r in rows]

    def get_position(self, position_id: str) -> Optional[Dict[str, Any]]:
        row = self.db.query_one(
            "SELECT * FROM paper_positions WHERE id = ?", (position_id,)
        )
        return self._position_from_row(row) if row else None

    def positions(self, status: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        if status:
            rows = self.db.query_all(
                "SELECT * FROM paper_positions WHERE status = ? ORDER BY opened_at DESC LIMIT ?",
                (status, limit),
            )
        else:
            rows = self.db.query_all(
                "SELECT * FROM paper_positions ORDER BY opened_at DESC LIMIT ?", (limit,)
            )
        return [self._position_from_row(r) for r in rows]

    def get_trade(self, trade_id: str) -> Optional[Dict[str, Any]]:
        row = self.db.query_one(
            "SELECT * FROM paper_trades WHERE trade_id = ?", (trade_id,)
        )
        return self._trade_from_row(row) if row else None

    def trades(self, limit: int = 50) -> List[Dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM paper_trades ORDER BY rowid DESC LIMIT ?", (limit,)
        )
        return [self._trade_from_row(r) for r in rows]

    def decisions(self, limit: int = 30) -> List[Dict[str, Any]]:
        rows = self.db.query_all(
            "SELECT * FROM paper_decisions ORDER BY id DESC LIMIT ?", (limit,)
        )
        result = []
        for row in rows:
            entry = dict(row)
            entry["detail"] = _loads(entry.get("detail"))
            result.append(entry)
        return result

    def account_snapshot(self, prices: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
        prices = prices or {}
        account = self._account_row()
        positions = self.open_positions()
        unrealized = 0.0
        for position in positions:
            mark = float(prices.get(position["symbol"], position["entry_price"]))
            sign = 1.0 if position["direction"] == "long" else -1.0
            unrealized += (
                (mark - position["entry_price"]) * position["multiplier"]
                * position["lots"] * sign
            )
        initial = float(account.get("initial_capital") or 0.0)
        realized = float(account.get("realized_pnl") or 0.0)
        margin_used = float(account.get("margin_used") or 0.0)
        equity = initial + realized + unrealized
        return {
            "account_id": account.get("id", ACCOUNT_ID),
            "name": account.get("name", ""),
            "initial_capital": round(initial, 4),
            "realized_pnl": round(realized, 4),
            "unrealized_pnl": round(unrealized, 4),
            "margin_used": round(margin_used, 4),
            "cash": round(initial + realized - margin_used, 4),
            "equity": round(equity, 4),
            "open_positions": positions,
            "last_prices": dict(prices),
        }

    def record_decision(self, plan_task_id: Optional[str], symbol: str,
                        decision: Dict[str, Any]) -> None:
        self.db.execute(
            """
            INSERT INTO paper_decisions (ts, plan_task_id, symbol, action, status, reason, detail)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                self.now_iso(), plan_task_id, symbol, decision.get("action"),
                decision.get("status"),
                decision.get("reason") or "；".join(decision.get("violations") or []),
                _dumps(decision),
            ),
        )

    def execute_plan(
        self,
        *,
        task_id: Optional[str],
        symbol: str,
        plan: Dict[str, Any],
        risk_verdict: Optional[str],
        strategy_task_id: Optional[str] = None,
        risk_task_id: Optional[str] = None,
        prices: Optional[Dict[str, float]] = None,
    ) -> Dict[str, Any]:
        plan = plan if isinstance(plan, dict) else {}
        if risk_verdict != "approve":
            decision: Dict[str, Any] = {
                "allowed": False, "action": "no_trade",
                "status": "blocked_by_risk_officer",
                "reason": "独立风控结论为 %s" % risk_verdict,
                "lots": 0, "violations": [], "checks": [], "metrics": {},
            }
            self.record_decision(task_id, symbol, decision)
            return decision

        snapshot = self.account_snapshot(prices)
        decision = evaluate_plan(plan, symbol, snapshot, self.limits)
        decision.setdefault("violations", [])
        decision.setdefault("checks", [])
        decision.setdefault("metrics", {})
        if decision.get("allowed") and decision.get("action") == "open":
            opened = self._open(
                task_id, symbol, plan, decision, strategy_task_id, risk_task_id
            )
            decision.update({
                "status": "executed",
                "position_id": opened["position"]["id"],
                "trade_id": opened["trade"]["trade_id"],
                "fill_price": opened["trade"]["price"],
                "fee": round(opened["fee"], 4),
                "margin": round(opened["margin"], 4),
            })
        elif decision.get("action") == "no_trade":
            decision["status"] = "no_trade"
        else:
            decision["status"] = "rejected"
        self.record_decision(task_id, symbol, decision)
        return decision

    def _open(
        self,
        task_id: Optional[str],
        symbol: str,
        plan: Dict[str, Any],
        decision: Dict[str, Any],
        strategy_task_id: Optional[str],
        risk_task_id: Optional[str],
    ) -> Dict[str, Any]:
        spec = lookup_symbol(symbol)
        direction = str(plan["direction"]).strip().lower()
        entry_ref = float(plan["entry"])
        stop_price = float(plan["stop"])
        target_price = float(plan["target"])
        lots = int(decision["lots"])
        multiplier = spec["multiplier"]
        margin_rate = spec["margin_rate"]
        slippage = self.limits.slippage_rate
        fill = entry_ref * (1.0 + slippage) if direction == "long" else entry_ref * (1.0 - slippage)
        notional = fill * multiplier * lots
        fee = notional * self.limits.fee_rate
        margin = entry_ref * multiplier * lots * margin_rate
        slippage_cost = abs(fill - entry_ref) * multiplier * lots
        now = self.now_iso()
        position_id = self._next_id("paper_positions", self._day_prefix("POS"))
        trade_id = self._next_id("paper_trades", self._day_prefix("TRD"))
        research = {
            "plan_task_id": task_id,
            "strategy_task_id": strategy_task_id,
            "risk_task_id": risk_task_id,
            "plan": plan,
            "decision": {"lots": lots, "metrics": decision.get("metrics", {})},
        }
        self.db.execute(
            """
            INSERT INTO paper_positions (
              id, account_id, symbol, name, sector, direction, lots,
              entry_price, reference_entry, stop_price, target_price,
              multiplier, margin, margin_rate, status, opened_at,
              plan_task_id, strategy_task_id, risk_task_id, research_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?)
            """,
            (
                position_id, ACCOUNT_ID, symbol, spec["name"], spec["sector"], direction,
                lots, fill, entry_ref, stop_price, target_price, multiplier, margin,
                margin_rate, now, task_id, strategy_task_id, risk_task_id, _dumps(research),
            ),
        )
        self.db.execute(
            """
            INSERT INTO paper_trades (
              trade_id, position_id, account_id, symbol, direction, action, lots,
              price, reference_price, fee, slippage_cost, pnl, reason,
              executed_at, plan_task_id, strategy_task_id, research_json
            ) VALUES (?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?, 0, 'open', ?, ?, ?, ?)
            """,
            (
                trade_id, position_id, ACCOUNT_ID, symbol, direction, lots, fill,
                entry_ref, fee, slippage_cost, now, task_id, strategy_task_id,
                _dumps(research),
            ),
        )
        account = self._account_row()
        self.db.execute(
            """
            UPDATE paper_accounts SET realized_pnl = realized_pnl - ?,
              margin_used = margin_used + ?, updated_at = ?
            WHERE id = ?
            """,
            (fee, margin, now, ACCOUNT_ID),
        )
        return {
            "position": self.get_position(position_id),
            "trade": self.get_trade(trade_id),
            "fee": fee,
            "margin": margin,
            "account_before": account,
        }

    def close_position(
        self,
        position_id: str,
        price: float,
        reason: str = "manual",
        reference_price: Optional[float] = None,
    ) -> Dict[str, Any]:
        position = self.get_position(position_id)
        if position is None:
            raise ValueError("持仓不存在: %s" % position_id)
        if position["status"] != "open":
            raise ValueError("持仓已平: %s" % position_id)
        price = float(price)
        reference = float(reference_price) if reference_price is not None else price
        slippage = self.limits.slippage_rate
        direction = position["direction"]
        if direction == "long":
            fill = price * (1.0 - slippage)
            sign = 1.0
        else:
            fill = price * (1.0 + slippage)
            sign = -1.0
        multiplier = float(position["multiplier"])
        lots = int(position["lots"])
        notional = fill * multiplier * lots
        fee = notional * self.limits.fee_rate
        gross = (fill - position["entry_price"]) * multiplier * lots * sign
        pnl = gross - fee
        slippage_cost = abs(fill - reference) * multiplier * lots
        trade_id = self._next_id("paper_trades", self._day_prefix("TRD"))
        now = self.now_iso()
        self.db.execute(
            """
            UPDATE paper_positions SET status = 'closed', closed_at = ?, exit_price = ?,
              pnl = ?, exit_reason = ?
            WHERE id = ?
            """,
            (now, fill, pnl, reason, position_id),
        )
        self.db.execute(
            """
            INSERT INTO paper_trades (
              trade_id, position_id, account_id, symbol, direction, action, lots,
              price, reference_price, fee, slippage_cost, pnl, reason,
              executed_at, plan_task_id, strategy_task_id, research_json
            ) VALUES (?, ?, ?, ?, ?, 'close', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trade_id, position_id, ACCOUNT_ID, position["symbol"], direction, lots,
                fill, reference, fee, slippage_cost, pnl, reason, now,
                position.get("plan_task_id"), position.get("strategy_task_id"),
                position.get("research_json"),
            ),
        )
        self.db.execute(
            """
            UPDATE paper_accounts SET realized_pnl = realized_pnl + ?,
              margin_used = MAX(0, margin_used - ?), updated_at = ?
            WHERE id = ?
            """,
            (pnl, position["margin"], now, ACCOUNT_ID),
        )
        decision = {
            "allowed": True, "action": "close", "status": "executed",
            "position_id": position_id, "symbol": position["symbol"], "lots": lots,
            "fill_price": fill, "pnl": round(pnl, 4), "fee": round(fee, 4),
            "reason": reason, "violations": [], "checks": [], "metrics": {},
        }
        self.record_decision(position.get("plan_task_id"), position["symbol"], decision)
        return {
            "position": self.get_position(position_id),
            "trade": self.get_trade(trade_id),
            "pnl": pnl,
        }

    def check_exits(self, prices: Dict[str, float]) -> List[Dict[str, Any]]:
        closed: List[Dict[str, Any]] = []
        for position in self.open_positions():
            last = prices.get(position["symbol"])
            if last is None:
                continue
            last = float(last)
            stop = float(position["stop_price"])
            target = float(position["target_price"])
            trigger: Optional[tuple] = None
            if position["direction"] == "long":
                if last <= stop:
                    trigger = ("stop_loss", stop)
                elif last >= target:
                    trigger = ("take_profit", target)
            else:
                if last >= stop:
                    trigger = ("stop_loss", stop)
                elif last <= target:
                    trigger = ("take_profit", target)
            if trigger is None:
                continue
            reason, reference = trigger
            result = self.close_position(
                position["id"], reference, reason=reason, reference_price=reference
            )
            closed.append({
                "position_id": position["id"],
                "symbol": position["symbol"],
                "reason": reason,
                "exit_price": result["trade"]["price"],
                "pnl": round(result["pnl"], 4),
            })
        return closed
