"""Review service: forward prediction evaluation, periodic review reports, agent metrics."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict

from ..agents.runtime import AgentRuntime
from ..audit import append_audit
from ..config import REPORTS_DIR, load_runtime
from ..ledger.predictions import evaluate_pending_predictions
from ..paper.broker import compute_account_state, reconcile
from ..strategy.validation import forward_evidence_summary
from ..util import canonical_json, now_iso, today_str


def collect_review_context(conn: sqlite3.Connection, end_date: str) -> Dict[str, Any]:
    pred = conn.execute(
        "SELECT COUNT(*) AS total, "
        "SUM(CASE WHEN outcome='hit' THEN 1 ELSE 0 END) AS hit, "
        "SUM(CASE WHEN outcome='miss' THEN 1 ELSE 0 END) AS miss, "
        "SUM(CASE WHEN outcome='pending' THEN 1 ELSE 0 END) AS pending, "
        "SUM(CASE WHEN is_traded=1 THEN 1 ELSE 0 END) AS traded, "
        "SUM(CASE WHEN is_vetoed=1 THEN 1 ELSE 0 END) AS vetoed "
        "FROM predictions"
    ).fetchone()
    agent_rows = conn.execute(
        "SELECT agent_id, COUNT(*) AS runs, COALESCE(SUM(tokens_in),0) AS tin, COALESCE(SUM(tokens_out),0) AS tout, "
        "COALESCE(SUM(cost_cny),0) AS cost, COALESCE(AVG(duration_ms),0) AS avg_ms "
        "FROM agent_runs GROUP BY agent_id ORDER BY runs DESC"
    ).fetchall()
    strategies = conn.execute(
        "SELECT sv.id, sv.name, sv.status, sh.status AS health FROM strategy_versions sv "
        "LEFT JOIN strategy_health sh ON sh.strategy_version_id = sv.id "
        "GROUP BY sv.id"
    ).fetchall()
    return {
        "end_date": end_date,
        "account": compute_account_state(conn),
        "predictions": dict(pred) if pred else {},
        "forward_evidence": forward_evidence_summary(conn),
        "agents": [dict(a) for a in agent_rows],
        "strategies": [dict(s) for s in strategies],
        "positions": conn.execute("SELECT COUNT(*) AS n FROM positions WHERE qty > 0").fetchone()["n"],
        "orders": conn.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"],
        "reconciliation": reconcile(conn),
    }


def generate_review(conn: sqlite3.Connection, kind: str = "weekly", end_date: str | None = None,
                    mode: str | None = None) -> Dict[str, Any]:
    runtime = load_runtime()
    end_date = end_date or today_str()
    evaluated = evaluate_pending_predictions(conn)
    context = collect_review_context(conn, end_date)

    rt = AgentRuntime(conn, runtime, mode=mode)
    out = rt.run("ops", {"review_kind": kind, "context": context})
    report = out["report"]

    for a in context["agents"]:
        conn.execute(
            "INSERT INTO agent_metrics (agent_id, period, quality_score, metrics_json) VALUES (?,?,?,?)",
            (a["agent_id"], end_date, None, canonical_json(a)),
        )
    conn.execute(
        "INSERT INTO knowledge_items (id, kind, title, body, refs_json) VALUES (?,?,?,?,?)",
        ("KN-" + now_iso().replace(":", "").replace("-", "")[:18], "performance",
         f"{kind} 复盘 {end_date}", canonical_json(report), canonical_json({"kind": kind, "end_date": end_date})),
    )
    conn.commit()

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / f"company_{kind}_{end_date}.md"
    lines = [
        f"# AITC {kind} 复盘报告 {end_date}", "",
        "## 预测账本（前向）",
        f"- 累计预测：{context['predictions'].get('total', 0)}，已交易：{context['predictions'].get('traded', 0)}，"
        f"被否决：{context['predictions'].get('vetoed', 0)}，待评价：{context['predictions'].get('pending', 0)}",
        f"- 命中：{context['predictions'].get('hit', 0) or 0}，未命中：{context['predictions'].get('miss', 0) or 0}",
        f"- 说明：{context['forward_evidence'].get('note', '')}", "",
        "## 账户",
        f"- 权益：{context['account']['equity']}，可用：{context['account']['available']}，保证金：{context['account']['margin_used']}",
        f"- 持仓数：{context['positions']}，订单数：{context['orders']}，对账：{'通过' if context['reconciliation']['passed'] else '异常'}", "",
        "## Agent 运行与费用",
        "| Agent | 运行次数 | 输入 Tokens | 输出 Tokens | 费用(元) | 平均耗时(ms) |",
        "|---|---|---|---|---|---|",
    ]
    for a in context["agents"]:
        lines.append(f"| {a['agent_id']} | {a['runs']} | {a['tin']} | {a['tout']} | {round(a['cost'], 4)} | {int(a['avg_ms'])} |")
    lines += ["", "## 复盘 Agent 输出", "```json", canonical_json(report), "```", ""]
    path.write_text("\n".join(lines), encoding="utf-8")

    append_audit(conn, "agent", f"{kind} 复盘完成", end_date, {"evaluated": evaluated, "report": str(path)})
    return {"kind": kind, "end_date": end_date, "evaluated": evaluated, "context": context,
            "report": report, "path": str(path), "agent_meta": out["meta"]}
