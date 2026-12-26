"""Daily orchestrator: scan -> independent research -> strategy -> redteam -> CEO -> risk -> paper."""
from __future__ import annotations

import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import marketdata
from ..agents.runtime import AgentRuntime, derive_levels
from ..audit import append_audit
from ..budget import budget_status
from ..config import REPORTS_DIR, load_runtime
from ..contracts import INSTRUMENT_MAP
from ..ledger.predictions import append_prediction, mark_prediction
from ..market.scanner import save_regime_and_opportunities, scan_market
from ..paper.broker import compute_account_state, ensure_account, list_orders, list_positions, reconcile, submit_order
from ..risk.engine import check_order_intent
from ..strategy.validation import ensure_versions, run_comparison
from ..util import canonical_json, now_iso, parse_json, today_str


def _task(conn: sqlite3.Connection, kind: str, *, parent_id: Optional[str] = None, agent_id: Optional[str] = None,
          idem: Optional[str] = None, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if idem:
        row = conn.execute("SELECT * FROM tasks WHERE idempotency_key=?", (idem,)).fetchone()
        if row:
            return dict(row)
    tid = "T-" + uuid.uuid4().hex[:8].upper()
    conn.execute(
        "INSERT INTO tasks (id, parent_id, kind, agent_id, idempotency_key, status, payload_json) VALUES (?,?,?,?,?,?,?)",
        (tid, parent_id, kind, agent_id, idem, "queued", canonical_json(payload or {})),
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone())


def _task_event(conn: sqlite3.Connection, task_id: str, event: str, detail: str = "") -> None:
    conn.execute("INSERT INTO task_events (task_id, event, detail) VALUES (?,?,?)", (task_id, event, detail))
    conn.commit()


def _set_task(conn: sqlite3.Connection, task_id: str, status: str, result: Optional[Dict[str, Any]] = None) -> None:
    if status == "running":
        conn.execute("UPDATE tasks SET status=?, started_at=? WHERE id=?", (status, now_iso(), task_id))
    else:
        conn.execute("UPDATE tasks SET status=?, ended_at=?, result_json=? WHERE id=?",
                     (status, now_iso(), canonical_json(result or {}), task_id))
    conn.commit()


def build_evidence(snapshot: Dict[str, Any], validation: Dict[str, Any]) -> List[Dict[str, Any]]:
    src = "行情数据 " + str(snapshot.get("data_version"))
    ev = [
        {"claim": f"最新收盘 {snapshot['close']}", "source": src, "as_of": snapshot["ts"]},
        {"claim": f"5日变动 {(snapshot['roc5'] or 0) * 100:.2f}%，20日变动 {(snapshot['roc20'] or 0) * 100:.2f}%",
         "source": src, "as_of": snapshot["ts"]},
        {"claim": f"20/60均线 {snapshot['sma20']} / {snapshot['sma60']}，市场状态 {snapshot['regime']}",
         "source": "指标计算", "as_of": snapshot["ts"]},
        {"claim": f"成交量变化 {snapshot['volume_change'] * 100:.1f}%，持仓变化 {snapshot['oi_change'] * 100:.1f}%",
         "source": src, "as_of": snapshot["ts"]},
    ]
    comp = validation.get("comparison", {})
    d = comp.get("D_ai_composite", {})
    a = comp.get("A_dual_ma", {})
    ev.append({
        "claim": f"D AI 复合信号样本外 {d.get('out_of_sample', {}).get('total_return', 0) * 100:.2f}%，A 基准 {a.get('out_of_sample', {}).get('total_return', 0) * 100:.2f}%",
        "source": "策略对照验证", "as_of": snapshot["ts"],
    })
    return ev


def build_context(candidate: Dict[str, Any], validation: Dict[str, Any], evidence: List[Dict[str, Any]]) -> Dict[str, Any]:
    inst = INSTRUMENT_MAP[candidate["instrument_id"]]
    return {
        "instrument": {
            "id": inst["id"], "name": inst["name"], "contract": inst["contract"]["id"],
            "sector": inst["sector"], "exchange": inst["exchange"],
        },
        "snapshot": candidate,
        "evidence": evidence,
        "validation": {
            "instrument": validation.get("instrument"), "contract": validation.get("contract"),
            "comparison": validation.get("comparison", {}),
            "param_sensitivity": validation.get("param_sensitivity", []),
        },
    }


def _size_position(equity: float, entry: float, stop: float, multiplier: float, max_single_pct: float,
                   slippage_bps: float = 1.0) -> int:
    risk_budget = equity * max_single_pct / 100.0
    slip = slippage_bps / 10000.0
    eff_entry = entry * (1.0 + slip) if stop < entry else entry * (1.0 - slip)
    risk_per_lot = abs(eff_entry - stop) * multiplier
    if risk_per_lot <= 0:
        return 0
    return int(risk_budget // risk_per_lot)


def run_daily_cycle(conn: sqlite3.Connection, trade_date: Optional[str] = None, mode: str | None = None,
                    max_candidates: int = 2) -> Dict[str, Any]:
    runtime = load_runtime()
    trade_date = trade_date or today_str()
    day_key = trade_date.replace("-", "")
    parent = _task(conn, "daily_cycle", idem=f"cycle:{trade_date}", payload={"trade_date": trade_date})
    if parent["status"] == "succeeded":
        return {"skipped": True, "task_id": parent["id"], "result": parse_json(parent["result_json"], {})}

    _set_task(conn, parent["id"], "running")
    _task_event(conn, parent["id"], "started", trade_date)
    append_audit(conn, "program", "启动每日流程", trade_date, {"mode": mode})

    try:
        marketdata.seed_reference(conn)
        marketdata.generate_bars(conn, trade_date)
        ensure_account(conn)
        version_ids = ensure_versions(conn)

        scan = scan_market(conn)
        candidates = save_regime_and_opportunities(conn, scan, trade_date)

        agent_runtime = AgentRuntime(conn, runtime, mode=mode)
        ledger_rows: List[Dict[str, Any]] = []
        order_rows: List[Dict[str, Any]] = []
        decision_rows: List[Dict[str, Any]] = []

        for candidate in candidates[:max_candidates]:
            inst_id = candidate["instrument_id"]
            pred_id = f"PRED-{inst_id}-{day_key}"
            if conn.execute("SELECT 1 FROM predictions WHERE id=?", (pred_id,)).fetchone():
                continue

            validation = run_comparison(conn, inst_id, store=False)
            evidence = build_evidence(candidate, validation)
            context = build_context(candidate, validation, evidence)

            task_map = {}
            for agent_id in ("intel", "market", "strategy", "redteam"):
                t = _task(conn, f"agent:{agent_id}", parent_id=parent["id"], agent_id=agent_id,
                          idem=f"cycle:{trade_date}:{inst_id}:{agent_id}")
                _set_task(conn, t["id"], "running")
                task_map[agent_id] = t

            reports: Dict[str, Any] = {}
            metas: Dict[str, Any] = {}
            for agent_id in ("intel", "market", "strategy", "redteam"):
                out = agent_runtime.run(agent_id, context, task_id=task_map[agent_id]["id"])
                reports[agent_id] = out["report"]
                metas[agent_id] = out["meta"]
                _set_task(conn, task_map[agent_id]["id"], "succeeded", {"run_id": out["run_id"]})

            ceo_ctx = {**context, "reports": reports}
            ceo_task = _task(conn, "agent:ceo", parent_id=parent["id"], agent_id="ceo",
                             idem=f"cycle:{trade_date}:{inst_id}:ceo")
            _set_task(conn, ceo_task["id"], "running")
            ceo_out = agent_runtime.run("ceo", ceo_ctx, task_id=ceo_task["id"])
            ceo_report = ceo_out["report"]
            metas["ceo"] = ceo_out["meta"]
            _set_task(conn, ceo_task["id"], "succeeded", {"run_id": ceo_out["run_id"]})

            decision = str(ceo_report.get("decision", "wait")).lower()
            if decision not in ("long", "short", "wait", "observe", "no_trade"):
                decision = "wait"
            try:
                confidence = float(ceo_report.get("confidence", 0.5))
            except (TypeError, ValueError):
                confidence = 0.5
            confidence = max(0.0, min(1.0, confidence))

            contract = INSTRUMENT_MAP[inst_id]["contract"]
            tick = float(contract["tick_size"])
            multiplier = float(contract["multiplier"])
            levels = derive_levels(candidate, "short" if decision == "short" else "long", tick)

            state = compute_account_state(conn)
            equity = float(state["equity"])
            qty = 0
            if decision in ("long", "short"):
                qty = _size_position(equity, levels["entry"], levels["stop"], multiplier,
                                     runtime["risk"]["max_single_trade_pct"],
                                     float(runtime["paper"].get("slippage_bps", 1.0)))
                if qty < 1:
                    decision = "wait"
                    ceo_report["no_trade_reason"] = (
                        ceo_report.get("no_trade_reason") or "风险预算不足以开 1 手（单笔风险 ≤ 权益 0.5%）"
                    )

            prediction = append_prediction(conn, {
                "id": pred_id,
                "instrument_id": inst_id,
                "contract_id": contract["id"],
                "predicted_at": f"{trade_date}T15:20:00",
                "direction": decision if decision in ("long", "short") else "wait",
                "horizon_days": 5,
                "entry_condition": f"回撤/确认至 {levels['entry']} 附近" if decision in ("long", "short") else "",
                "invalidate_condition": str(ceo_report.get("invalidate_condition") or ""),
                "stop_loss": str(levels["stop"]) if decision in ("long", "short") else "",
                "target": str(levels["target"]) if decision in ("long", "short") else "",
                "position_hint": "≤ 权益 0.5%" if decision in ("long", "short") else "0",
                "data_snapshot_version": candidate.get("data_version", ""),
                "model_version": metas["ceo"]["model"],
                "prompt_version": "3.2.0",
                "agent_version": "3.2.0",
                "evidence": evidence,
            })
            ledger_rows.append(prediction)

            decision_id = f"DEC-{inst_id}-{day_key}"
            risk_check_id = None
            decision_status = "rejected"
            side = "buy" if decision == "long" else "sell"
            position_plan = {
                "qty": qty, "side": side, "entry": levels["entry"], "stop": levels["stop"],
                "target": levels["target"], "risk_pct": round(qty * abs(levels["entry"] - levels["stop"]) * multiplier / equity * 100, 3),
            }
            conn.execute(
                "INSERT OR REPLACE INTO decisions (id, opportunity_id, prediction_id, created_at, agent_opinions_json, redteam_report_json, "
                "ceo_decision, entry_range, stop_condition, target_range, position_plan_json, evidence_json, confidence, reason, status) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (decision_id, candidate["opportunity_id"], pred_id, now_iso(),
                 canonical_json({
                     "intel": reports["intel"], "market": reports["market"],
                     "strategy": reports["strategy"], "redteam": reports["redteam"],
                     "ceo": ceo_report,
                 }),
                 canonical_json(reports["redteam"]),
                 decision,
                 str(levels["entry"]) if decision in ("long", "short") else "—",
                 str(levels["stop"]) if decision in ("long", "short") else "—",
                 str(levels["target"]) if decision in ("long", "short") else "—",
                 canonical_json(position_plan),
                 canonical_json(evidence), confidence,
                 ceo_report.get("reason", ""),
                 "draft"),
            )
            conn.commit()

            if decision in ("long", "short"):
                risk = check_order_intent(conn, {
                    "decision_id": decision_id, "contract_id": contract["id"], "side": side,
                    "offset": "open", "qty": qty, "price": levels["entry"], "stop_loss": levels["stop"],
                    "sector": candidate["sector"], "strategy_version_id": version_ids["D_ai_composite"],
                })
                risk_check_id = risk["risk_check_id"]
                if risk["passed"]:
                    order = submit_order(
                        conn, contract_id=contract["id"], side=side, offset="open", qty=qty,
                        price=levels["entry"], decision_id=decision_id,
                        idempotency_key=f"order:{trade_date}:{inst_id}",
                        stop_loss=levels["stop"], take_profit=levels["target"],
                    )
                    decision_status = "executed"
                    mark_prediction(conn, pred_id, is_traded=True)
                    conn.execute("UPDATE opportunities SET status='approved' WHERE id=?", (candidate["opportunity_id"],))
                    order_rows.append(order["order"])
                else:
                    failed_rules = [r["rule"] for r in risk["rule_results"] if not r["passed"]]
                    decision_status = "vetoed_risk"
                    ceo_report["no_trade_reason"] = "程序硬风控拒绝：" + ", ".join(failed_rules)
                    mark_prediction(conn, pred_id, is_vetoed=True)
                    conn.execute("UPDATE opportunities SET status='vetoed' WHERE id=?", (candidate["opportunity_id"],))
                conn.execute("UPDATE decisions SET risk_check_id=?, status=?, reason=? WHERE id=?",
                             (risk_check_id, decision_status, canonical_json(ceo_report.get("reason", "")), decision_id))
            else:
                red_verdict = reports["redteam"].get("verdict", "")
                mark_prediction(conn, pred_id, is_vetoed=red_verdict in ("否决", "暂缓"))
                conn.execute("UPDATE opportunities SET status='rejected' WHERE id=?", (candidate["opportunity_id"],))
                conn.execute("UPDATE decisions SET status=?, reason=? WHERE id=?",
                             ("rejected", str(ceo_report.get("no_trade_reason") or ceo_report.get("reason", "")), decision_id))
            conn.commit()
            decision_rows.append({
                "id": decision_id, "instrument": candidate["name"], "instrument_id": inst_id,
                "decision": decision, "confidence": confidence, "status": decision_status,
                "prediction_id": pred_id, "qty": qty, "entry": levels["entry"],
                "stop": levels["stop"], "target": levels["target"],
                "no_trade_reason": ceo_report.get("no_trade_reason", ""),
                "risk_check_id": risk_check_id,
                "cost_cny": sum(m.get("cost_cny", 0.0) for m in metas.values()),
            })

        # Day-end review by ops agent.
        ops_task = _task(conn, "agent:ops", parent_id=parent["id"], agent_id="ops", idem=f"cycle:{trade_date}:ops")
        _set_task(conn, ops_task["id"], "running")
        pred_summary = {
            "total": conn.execute("SELECT COUNT(*) AS n FROM predictions").fetchone()["n"],
            "directional": conn.execute("SELECT COUNT(*) AS n FROM predictions WHERE direction IN ('long','short')").fetchone()["n"],
            "traded": conn.execute("SELECT COUNT(*) AS n FROM predictions WHERE is_traded=1").fetchone()["n"],
        }
        ops_ctx = {
            "account_state": compute_account_state(conn),
            "predictions": pred_summary,
            "orders": [dict(o) for o in list_orders(conn, limit=10)],
            "positions": [dict(p) for p in list_positions(conn)],
            "trade_date": trade_date,
        }
        ops_out = agent_runtime.run("ops", ops_ctx, task_id=ops_task["id"])
        _set_task(conn, ops_task["id"], "succeeded", {"run_id": ops_out["run_id"]})
        conn.execute(
            "INSERT INTO knowledge_items (id, kind, title, body, refs_json) VALUES (?,?,?,?,?)",
            ("KN-" + uuid.uuid4().hex[:10].upper(), "performance", f"日终复盘 {trade_date}",
             canonical_json(ops_out["report"]), canonical_json({"trade_date": trade_date})),
        )
        conn.commit()

        rec = reconcile(conn)
        report_path = _write_report(conn, trade_date, scan, decision_rows, order_rows, ops_out["report"], runtime, agent_runtime.mode)
        summary = {
            "trade_date": trade_date, "mode": agent_runtime.mode,
            "scan_count": len(scan), "candidates": [c["instrument_id"] for c in candidates[:max_candidates]],
            "decisions": decision_rows,
            "orders": [{"id": o["id"], "contract": o["contract_id"], "status": o["status"], "qty": o["qty"]} for o in order_rows],
            "account": compute_account_state(conn),
            "reconciliation": {"passed": rec["passed"], "issues": rec["issues"]},
            "budget": budget_status(conn, runtime),
            "report": str(report_path),
        }
        _set_task(conn, parent["id"], "succeeded", summary)
        _task_event(conn, parent["id"], "succeeded", f"orders={len(order_rows)}")
        append_audit(conn, "ceo", "每日流程完成", trade_date, {"orders": len(order_rows), "decisions": len(decision_rows)})
        return summary
    except Exception as exc:
        _set_task(conn, parent["id"], "failed", {"error": str(exc)})
        _task_event(conn, parent["id"], "failed", str(exc))
        append_audit(conn, "program", "每日流程失败", trade_date, {"error": str(exc)})
        raise


def _write_report(conn: sqlite3.Connection, trade_date: str, scan: List[Dict[str, Any]],
                  decisions: List[Dict[str, Any]], orders: List[Dict[str, Any]], ops_report: Dict[str, Any],
                  runtime: Dict[str, Any], mode: str) -> Path:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / f"company_daily_{trade_date}.md"
    lines = [f"# AITC 每日研究与模拟交易报告 {trade_date}", "",
             f"- 运行模式：{mode}",
             f"- 全品种扫描：{len(scan)} 个品种",
             f"- 生成决策：{len(decisions)} 个",
             f"- 模拟订单：{len(orders)} 笔", ""]
    lines.append("## 全品种扫描")
    lines.append("| 品种 | 状态 | 方向 | 评分 | 收盘 | ATR% |")
    lines.append("|---|---|---|---|---|---|")
    for s in scan:
        lines.append(f"| {s['name']} {s['contract_id']} | {s['regime']} | {s['bias']} | {s['score']} | {s['close']} | {s['atr_pct'] * 100:.2f}% |")
    lines.append("")
    lines.append("## 决策与模拟交易")
    if decisions:
        lines.append("| 品种 | 合约 | 决策 | 置信度 | 状态 | 手数 | 入场 | 止损 | 目标 | 原因/不交易理由 |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|")
        for d in decisions:
            reason = d.get("no_trade_reason") or ""
            lines.append(f"| {d['instrument']} | {d['instrument_id']} | {d['decision']} | {d['confidence']} | {d['status']} | {d['qty']} | {d['entry']} | {d['stop']} | {d['target']} | {reason} |")
    else:
        lines.append("当日无候选机会，不产生交易。")
    lines.append("")
    if orders:
        lines.append("## 模拟订单")
        for o in orders:
            lines.append(f"- {o['id']} {o['contract_id']} {o['side']} {o['offset']} {o['qty']} 手 @ {o['price']} → {o['status']}")
        lines.append("")
    lines.append("## 日终复盘")
    lines.append("```json")
    lines.append(canonical_json(ops_report))
    lines.append("```")
    lines.append("")
    lines.append("## 账户与预算")
    st = compute_account_state(conn)
    lines.append(f"- 模拟权益：{st['equity']}，可用：{st['available']}，保证金占用：{st['margin_used']}")
    bs = budget_status(conn, runtime)
    lines.append(f"- 模型费用：{bs['model_spent']} / {bs['model_cap']} 元（状态 {bs['state']}）")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
