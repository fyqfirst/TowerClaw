"""Assemble dashboard payload from SQLite for the live web workbench."""
from __future__ import annotations

import math
import sqlite3
from typing import Any, Dict, List

from ..audit import verify_audit_chain
from ..budget import budget_status
from ..config import load_agents, load_runtime, model_mode
from ..paper.broker import compute_account_state, list_orders, list_positions
from ..risk.engine import current_exposure
from ..util import parse_json, today_str

AGENT_DISPLAY = {
    "ceo": ("CEO", "总指挥"),
    "intel": ("情报研究", "01 · INTEL"),
    "market": ("市场分析", "02 · MARKET"),
    "strategy": ("量化策略", "03 · STRATEGY"),
    "redteam": ("反方研究", "04 · RED TEAM"),
    "ops": ("交易运营复盘", "05 · OPS"),
}


def _pct(v: float) -> float:
    return round(float(v) * 100.0, 2)


def _floor2(v: float) -> float:
    return math.floor(float(v) * 100.0) / 100.0


def _breadth_and_sectors(conn: sqlite3.Connection) -> Dict[str, Any]:
    rows = conn.execute(
        "SELECT i.id, i.name, i.sector FROM instruments i ORDER BY i.id"
    ).fetchall()
    up = down = flat = 0
    sector_changes: Dict[str, List[float]] = {}
    for r in rows:
        contract = conn.execute("SELECT id FROM contracts WHERE instrument_id=? LIMIT 1", (r["id"],)).fetchone()
        if not contract:
            continue
        bars = conn.execute("SELECT close FROM bars WHERE contract_id=? AND period='1d' ORDER BY ts DESC LIMIT 2",
                            (contract["id"],)).fetchall()
        if len(bars) < 2:
            continue
        chg = bars[0]["close"] / bars[1]["close"] - 1.0
        if chg > 0.0005:
            up += 1
        elif chg < -0.0005:
            down += 1
        else:
            flat += 1
        sector_changes.setdefault(r["sector"], []).append(chg)
    sectors = []
    for name, vals in sector_changes.items():
        sectors.append({"name": name, "value": round(sum(vals) / len(vals) * 100.0, 2)})
    sectors.sort(key=lambda x: x["value"], reverse=True)
    return {"breadth": {"up": up, "down": down, "flat": flat, "total": up + down + flat}, "sectors": sectors}


def _decision_fields(opp_row: Dict[str, Any], decision: Dict[str, Any] | None, prediction: Dict[str, Any] | None,
                     signals: Dict[str, Any]) -> Dict[str, str]:
    plan = parse_json(decision["position_plan_json"], {}) if decision else {}
    if decision:
        d = decision["ceo_decision"]
        if d in ("long", "short"):
            direction = "做多（模拟）" if d == "long" else "做空（模拟）"
            qty = int(plan.get("qty", 0) or 0)
            position = f"≤ 权益 0.5%（{qty} 手）"
        elif d == "wait":
            direction = "观望（不交易）"
            position = "0（不交易）"
        else:
            direction = "不交易"
            position = "0（不交易）"
        confidence = str(decision.get("confidence", "—"))
        entry = decision.get("entry_range") or "—"
        stop = decision.get("stop_condition") or "—"
        target = decision.get("target_range") or "—"
    else:
        direction = signals.get("bias", "待定")
        confidence = "—"
        position = "待定"
        entry = stop = target = "—"
    return {
        "方向": direction,
        "入场区间": entry,
        "止损条件": stop,
        "目标区间": target,
        "计划持仓周期": f"{prediction['horizon_days']} 个交易日" if prediction and prediction.get("horizon_days") else "—",
        "仓位建议": position,
        "置信度": confidence,
        "市场状态": signals.get("regime", "—"),
    }


def _opinions(decision: Dict[str, Any] | None) -> List[Dict[str, Any]]:
    if not decision:
        return []
    ops = parse_json(decision["agent_opinions_json"], {}) or {}
    out: List[Dict[str, Any]] = []
    intel = ops.get("intel") or {}
    if intel:
        out.append({"role": "情报研究", "sub": "INTEL", "side": "已整理", "color": "blue",
                    "conf": str(intel.get("confidence", "—")), "text": intel.get("summary", "")})
    market = ops.get("market") or {}
    if market:
        stance = market.get("stance", "待定")
        color = "red" if stance == "看多" else "green" if stance == "看空" else "gray"
        out.append({"role": "市场分析", "sub": "MARKET", "side": stance, "color": color,
                    "conf": str(market.get("confidence", "—")), "text": market.get("summary", "")})
    strategy = ops.get("strategy") or {}
    if strategy:
        out.append({"role": "量化策略", "sub": "STRATEGY", "side": "有条件通过", "color": "amber",
                    "conf": str(strategy.get("confidence", "—")), "text": strategy.get("summary", "")})
    red = ops.get("redteam") or {}
    if red:
        verdict = red.get("verdict", "暂缓")
        color = "green" if verdict in ("放行", "有条件放行") else "red" if verdict == "否决" else "amber"
        cond = "；".join(red.get("required_conditions", []) or [])
        out.append({"role": "反方研究", "sub": "RED TEAM", "side": verdict, "color": color,
                    "conf": str(red.get("confidence", "—")),
                    "text": (red.get("summary", "") + ("。要求：" + cond if cond else "")).strip()})
    ceo = ops.get("ceo") or {}
    if ceo:
        d = ceo.get("decision", "wait")
        side = {"long": "做多 · 模拟", "short": "做空 · 模拟", "wait": "观望 · 不交易",
                "observe": "观察 · 不交易", "no_trade": "不交易"}.get(d, "观望")
        color = "purple" if d in ("long", "short") else "gray"
        text = ceo.get("reason", "") if d in ("long", "short") else (ceo.get("no_trade_reason") or ceo.get("reason", ""))
        out.append({"role": "CEO", "sub": "DECISION", "side": side, "color": color,
                    "conf": str(ceo.get("confidence", "—")), "text": text})
    return out


def _build_opportunities(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    opps = conn.execute("SELECT * FROM opportunities ORDER BY scanned_at DESC, score DESC LIMIT 6").fetchall()
    seen = set()
    items: List[Dict[str, Any]] = []
    for o in opps:
        inst_id = o["instrument_id"]
        if inst_id in seen:
            continue
        seen.add(inst_id)
        inst = conn.execute("SELECT * FROM instruments WHERE id=?", (inst_id,)).fetchone()
        signals = parse_json(o["signals_json"], {}) or {}
        dec = conn.execute("SELECT * FROM decisions WHERE opportunity_id=? ORDER BY created_at DESC LIMIT 1", (o["id"],)).fetchone()
        decision = dict(dec) if dec else None
        pred = None
        if decision and decision.get("prediction_id"):
            p = conn.execute("SELECT * FROM predictions WHERE id=?", (decision["prediction_id"],)).fetchone()
            pred = dict(p) if p else None
        d = decision["ceo_decision"] if decision else ""
        if decision:
            status_map = {"executed": ("已执行（模拟）", "green"), "vetoed_risk": ("风控否决", "red"),
                          "rejected": ("CEO：不交易（观望）", "amber"), "draft": ("草稿", "blue")}
            status, color = status_map.get(decision.get("status", ""), ("待处理", "blue"))
        else:
            status, color = ("研究中", "blue")
        if decision and d == "long":
            dir_label, dir_color = "偏多", "red"
        elif decision and d == "short":
            dir_label, dir_color = "偏空", "green"
        elif decision:
            dir_label, dir_color = "观望", "gray"
        else:
            dir_label = signals.get("bias", "待定")
            dir_color = "red" if dir_label == "偏多" else "green" if dir_label == "偏空" else "gray"
        no_trade = None
        if decision and decision.get("status") in ("rejected", "vetoed_risk"):
            no_trade = decision.get("reason") or ""
        red = parse_json(decision["redteam_report_json"], {}) if decision else {}
        red_text = red.get("summary", "")
        if red.get("required_conditions"):
            red_text += "；要求：" + "；".join(red["required_conditions"])
        items.append({
            "id": inst_id.lower(),
            "instrument_id": inst_id,
            "name": inst["name"] if inst else inst_id,
            "code": o["contract_id"],
            "exchange": inst["exchange"] if inst else "",
            "sector": inst["sector"] if inst else "",
            "score": o["score"],
            "direction": dir_label,
            "direction_color": dir_color,
            "status": status,
            "statusColor": color,
            "updated": (o["scanned_at"] or "")[5:16].replace("T", " "),
            "fields": _decision_fields(dict(o), decision, pred, signals),
            "opinions": _opinions(decision),
            "evidence": parse_json(decision["evidence_json"], []) if decision else signals.get("evidence", []),
            "redteam": {"verdict": red.get("verdict", "待审查"), "text": red_text or "尚无审查"},
            "noTrade": no_trade,
        })
    return items


def _equity_curve(conn: sqlite3.Connection, current_equity: float, initial: float) -> List[float]:
    rows = conn.execute("SELECT detail_json FROM reconciliations ORDER BY id ASC").fetchall()
    pts = []
    for r in rows:
        detail = parse_json(r["detail_json"], {}) or {}
        eq = detail.get("state", {}).get("equity")
        if eq is not None:
            pts.append(float(eq))
    if len(pts) >= 2:
        return pts
    return [initial, current_equity]


def _risk_gauges(conn: sqlite3.Connection, runtime: Dict[str, Any], state: Dict[str, Any]) -> List[Dict[str, Any]]:
    cfg = runtime["risk"]
    equity = max(float(state.get("equity") or 1.0), 1.0)
    exp = current_exposure(conn)
    single_max = 0.0
    for p in exp.get("positions", []):
        single_max = max(single_max, p["risk"])
    single_pct = _floor2(single_max / equity * 100)
    total_pct = _floor2(exp["total_risk"] / equity * 100)
    sector_max = _floor2((max(exp["sector_risk"].values()) / equity * 100) if exp["sector_risk"] else 0.0)
    margin_pct = float(state.get("margin_used") or 0.0) / equity * 100
    today = today_str()
    day_pnl = conn.execute(
        "SELECT COALESCE(SUM(amount),0) AS s FROM cash_ledger WHERE substr(ts,1,10)=? AND kind IN ('pnl','fee')", (today,)
    ).fetchone()["s"]
    daily_loss_pct = max(0.0, -(day_pnl / equity * 100))
    return [
        {"name": "单笔风险", "val": round(single_pct, 2), "max": cfg["max_single_trade_pct"], "unit": "%",
         "state": "warn" if single_pct > cfg["max_single_trade_pct"] * 0.8 else "ok", "note": f"上限 {cfg['max_single_trade_pct']}% 权益"},
        {"name": "总在险风险", "val": round(total_pct, 2), "max": cfg["max_total_risk_pct"], "unit": "%",
         "state": "warn" if total_pct > cfg["max_total_risk_pct"] * 0.8 else "ok", "note": f"上限 {cfg['max_total_risk_pct']}% 权益"},
        {"name": "单一板块风险", "val": round(sector_max, 2), "max": cfg["max_sector_risk_pct"], "unit": "%",
         "state": "warn" if sector_max > cfg["max_sector_risk_pct"] * 0.8 else "ok", "note": f"上限 {cfg['max_sector_risk_pct']}% 权益"},
        {"name": "保证金占用", "val": round(margin_pct, 1), "max": cfg["max_margin_pct"], "unit": "%",
         "state": "warn" if margin_pct > cfg["max_margin_pct"] * 0.8 else "ok", "note": f"上限 {cfg['max_margin_pct']}%"},
        {"name": "当日亏损", "val": round(daily_loss_pct, 2), "max": cfg["max_daily_loss_pct"], "unit": "%",
         "state": "warn" if daily_loss_pct > cfg["max_daily_loss_pct"] * 0.8 else "ok", "note": f"达 {cfg['max_daily_loss_pct']}% 停止新开仓"},
        {"name": "策略回撤", "val": 0.0, "max": cfg["max_strategy_drawdown_pct"], "unit": "%",
         "state": "ok", "note": f"达 {cfg['max_strategy_drawdown_pct']}% 暂停策略（前向样本不足）"},
    ]


def build_dashboard(conn: sqlite3.Connection, runtime: Dict[str, Any] | None = None) -> Dict[str, Any]:
    runtime = runtime or load_runtime()
    state = compute_account_state(conn)
    initial = float(state.get("initial") or runtime["paper"]["initial_capital"])
    equity = float(state.get("equity") or initial)
    total_return = _pct(equity / initial - 1.0) if initial else 0.0
    today = today_str()
    day_pnl = conn.execute(
        "SELECT COALESCE(SUM(amount),0) AS s FROM cash_ledger WHERE substr(ts,1,10)=? AND kind IN ('pnl','fee')", (today,)
    ).fetchone()["s"]
    today_pnl = float(day_pnl) + float(state.get("unrealized") or 0.0)

    bs = budget_status(conn, runtime)
    budgets = [
        {"name": "模型 API", "spent": round(bs["model_spent"], 2), "total": int(bs["model_cap"]), "fill": "blue"},
        {"name": "数据行情", "spent": round(bs["data_spent"], 2), "total": int(bs["data_cap"]), "fill": "amber"},
        {"name": "运行基础设施", "spent": round(bs["infra_spent"], 2), "total": int(bs["infra_cap"]), "fill": "green"},
        {"name": "应急预留", "spent": round(bs["reserve_spent"], 2), "total": int(bs["reserve_cap"]), "fill": "blue"},
    ]

    # Agents: aggregate today's runs
    agent_cfg = load_agents()
    agents = []
    for agent_id, (name, role) in AGENT_DISPLAY.items():
        today_runs = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(tokens_in+tokens_out),0) AS tk, COALESCE(SUM(cost_cny),0) AS cost "
            "FROM agent_runs WHERE agent_id=? AND substr(started_at,1,10)=?", (agent_id, today)
        ).fetchone()
        latest = conn.execute("SELECT model, output_json FROM agent_runs WHERE agent_id=? ORDER BY started_at DESC LIMIT 1",
                              (agent_id,)).fetchone()
        status = "完成" if today_runs["n"] else "空闲"
        color = "green" if today_runs["n"] else "gray"
        task = ""
        if latest:
            rep = parse_json(latest["output_json"], {}) or {}
            task = str(rep.get("summary", ""))[:46] or "已完成"
        else:
            task = "等待任务"
        agents.append({
            "id": agent_id, "name": name, "role": role, "status": status, "color": color,
            "task": task,
            "tokens": f"{int(today_runs['tk'])}" if today_runs["n"] else "0",
            "cost": f"¥{round(today_runs['cost'], 2)}",
            "score": "—",
            "model": (latest["model"] if latest else "—"),
        })

    tasks_rows = conn.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT 8").fetchall()
    tasks = []
    for t in tasks_rows:
        st = t["status"]
        color = {"succeeded": "green", "running": "amber", "queued": "gray", "failed": "red", "retrying": "amber"}.get(st, "gray")
        label = {"succeeded": "完成", "running": "运行中", "queued": "排队", "failed": "失败", "retrying": "重试"}.get(st, st)
        tasks.append({"id": t["id"], "kind": t["kind"], "agent": t["agent_id"] or "程序",
                      "status": label, "color": color, "dur": "—"})

    # Orders / positions formatting
    orders = []
    for o in list_orders(conn, 12):
        st_map = {"filled": ("全部成交", "green"), "cancelled": ("已撤销", "gray"), "failed": ("失败", "red"),
                  "partial": ("部分成交", "blue"), "submitted": ("已提交", "blue"), "pending": ("待提交", "gray")}
        st_label, st_color = st_map.get(o["status"], (o["status"], "gray"))
        side_label = {"buy": "买", "sell": "卖"}.get(o["side"], o["side"]) + ("开" if o["offset"] == "open" else "平")
        orders.append({"id": o["id"], "contract": o["contract_id"], "side": side_label, "qty": o["qty"],
                       "price": f"{o['price']:,.2f}" if o["price"] else "—", "status": st_label,
                       "color": st_color, "time": (o["created_at"] or "")[11:19]})
    positions = []
    for p in list_positions(conn):
        positions.append({
            "contract": p["contract_id"], "dir": "多" if p["direction"] == "long" else "空",
            "qty": p["qty"], "avg": f"{float(p['avg_price']):,.2f}", "last": f"{float(p['last']):,.2f}",
            "pnl": round(p["unrealized_pnl"], 2), "pct": f"{p['pnl_pct'] * 100:+.2f}%",
        })

    audit_rows = conn.execute("SELECT ts, actor, action, target FROM audit_log ORDER BY seq DESC LIMIT 10").fetchall()
    audit = [{"ts": (r["ts"] or "")[11:19], "actor": r["actor"], "action": r["action"], "target": r["target"]} for r in audit_rows]

    last_rec = conn.execute("SELECT passed FROM reconciliations ORDER BY id DESC LIMIT 1").fetchone()
    rec_ok = bool(last_rec["passed"]) if last_rec else False
    audit_ok = verify_audit_chain(conn)
    isolation = [
        {"text": "实盘凭据", "sub": "未配置", "cls": "ok", "ic": "✓"},
        {"text": "实盘下单网关", "sub": "未安装", "cls": "ok", "ic": "✓"},
        {"text": "模拟环境标识", "sub": "env = paper", "cls": "lock", "ic": "●"},
        {"text": "Agent 写权限", "sub": "仅提交意图", "cls": "ok", "ic": "✓"},
        {"text": "审计链", "sub": "append-only 正常" if audit_ok else "校验异常", "cls": "ok" if audit_ok else "lock", "ic": "✓" if audit_ok else "!"},
        {"text": "日终对账", "sub": "一致" if rec_ok else "未对账/异常", "cls": "ok" if rec_ok else "lock", "ic": "✓" if rec_ok else "!"},
    ]

    gauges = _risk_gauges(conn, runtime, state)
    alerts = []
    for g in gauges:
        if g["state"] == "warn":
            alerts.append({"tag": "amber", "text": g["name"] + " " + str(g["val"]) + g["unit"] + "，接近 " + str(g["max"]) + g["unit"] + " 硬上限",
                           "sub": "风控引擎"})
    opp_items = _build_opportunities(conn)
    for o in opp_items[:3]:
        if o["status"].startswith("CEO：不交易"):
            alerts.append({"tag": "blue", "text": f"{o['name']} {o['code']} CEO 选择不交易（观望）", "sub": "CEO 决策"})
        elif "已执行" in o["status"]:
            alerts.append({"tag": "blue", "text": f"{o['name']} {o['code']} 已进入模拟交易（{o['direction']}）", "sub": "CEO 决策"})
    if bs["state"] != "normal":
        alerts.append({"tag": "red", "text": f"模型预算状态：{bs['state']}", "sub": "预算控制"})
    if not alerts:
        alerts.append({"tag": "blue", "text": "当前无高危告警；模拟环境运行正常", "sub": "系统监控"})

    breadth_sectors = _breadth_and_sectors(conn)
    last_cycle = conn.execute(
        "SELECT result_json FROM tasks WHERE kind='daily_cycle' AND status='succeeded' ORDER BY ended_at DESC LIMIT 1"
    ).fetchone()
    cycle_mode = None
    if last_cycle:
        cycle_mode = (parse_json(last_cycle["result_json"], {}) or {}).get("mode")
    return {
        "meta": {"date": today, "mode": cycle_mode or model_mode(runtime), "version": runtime["version"]},
        "account": {
            "initial": initial, "equity": equity, "available": float(state.get("available") or 0.0),
            "margin": float(state.get("margin_used") or 0.0), "todayPnl": round(today_pnl, 2),
            "totalReturn": total_return / 100.0,
        },
        "breadth": breadth_sectors["breadth"],
        "sectors": breadth_sectors["sectors"],
        "opportunities": opp_items,
        "agents": agents,
        "tasks": tasks,
        "budgets": budgets,
        "alerts": alerts,
        "riskGauges": gauges,
        "isolation": isolation,
        "audit": audit,
        "orders": orders,
        "positions": positions,
        "equityCurve": _equity_curve(conn, equity, initial),
    }
