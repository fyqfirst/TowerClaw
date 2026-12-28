"""Hermes unified gateway: natural-language intent -> controlled Python services.

Hermes never writes to the database directly; every number comes from
deterministic services. Works both for the workbench chat page and as a CLI for
an external Hermes agent.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List, Optional

from . import common as U
from . import config as C
from . import daily_context as CTX
from . import daily_review as DR
from . import db as D
from . import health_check as HC
from . import ledger as LEDGER
from . import llm as LLM
from . import market_query as MQ
from . import risk as RISK
from . import signal_manager as SM
from . import trade_advisor as ADVISOR
from . import trade_parser as PARSER


# ---------------- public interfaces (spec) ----------------
def get_market_overview(db_path: Optional[str] = None) -> Dict[str, Any]:
    return MQ.get_market_overview(db_path)


def generate_trade_recommendations(for_date: Optional[str] = None, db_path: Optional[str] = None) -> Dict[str, Any]:
    return ADVISOR.generate_trade_recommendations(for_date=for_date, db_path=db_path)


def record_manual_trade(parsed: Dict[str, Any], client_msg_id: Optional[str] = None, db_path: Optional[str] = None) -> Dict[str, Any]:
    return LEDGER.record_manual_trade(parsed, client_msg_id=client_msg_id, db_path=db_path)


def run_daily_review(date: Optional[str] = None, db_path: Optional[str] = None) -> Dict[str, Any]:
    return DR.run_daily_review(date=date, db_path=db_path)


def build_next_day_context(for_date: Optional[str] = None, db_path: Optional[str] = None) -> Dict[str, Any]:
    return CTX.build_next_day_context(for_date=for_date, db_path=db_path, persist=True)


# ---------------- intent detection ----------------
TRADE_VERBS = (
    "记账", "开了", "开多", "开空", "开仓", "加仓", "补仓", "平仓", "平掉", "平了", "减仓",
    "止损调", "止损改", "止损移", "止损上移", "止损下移", "止损设", "止损放", "止损到",
    "买入", "卖出", "做多", "做空", "买了", "卖了", "建仓", "进场",
)


def detect_intent(text: str) -> str:
    t = text or ""
    if "复盘" in t and not any(v in t for v in ("平仓", "平掉", "开了", "加仓")):
        return "review"
    if any(k in t for k in ("系统状态", "系统健康", "健康检查", "系统监控", "运行状态")) or (("系统" in t or "监控" in t) and ("状态" in t or "健康" in t or "检查" in t)):
        return "health"
    record_like = any(v in t for v in TRADE_VERBS) or ("止损" in t and any(k in t for k in ("调整", "调到", "改到", "改为", "移到", "设到", "设在")))
    if record_like:
        return "record_trade"
    if any(k in t for k in ("持仓", "仓位")) and any(k in t for k in ("查看", "现在", "我的", "情况", "多少", "什么", "?", "？")):
        return "query_positions"
    if any(k in t for k in ("权益", "资金", "盈亏", "账户", "资金占用")):
        return "query_equity"
    if any(k in t for k in ("行情", "建议", "机会", "扫描", "分析", "市场", "下单建议")):
        return "market_advice"
    return "chat"


# ---------------- message persistence ----------------
def _store_message(conn, session_id: str, role: str, content: str, intent: Optional[str] = None, meta: Optional[Dict[str, Any]] = None) -> int:
    cur = conn.execute(
        "INSERT INTO chat_messages (session_id, role, content, intent, meta_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (session_id, role, content, intent, json.dumps(U.to_jsonable(meta or {}), ensure_ascii=False), C.now_iso()),
    )
    return cur.lastrowid


def get_history(session_id: str, limit: int = 50, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    with D.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM chat_messages WHERE session_id = ? ORDER BY id ASC LIMIT ?", (session_id, limit)
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["meta"] = json.loads(d.get("meta_json") or "{}")
            except Exception:
                d["meta"] = {}
            out.append(d)
        return out


# ---------------- formatting ----------------
DIR_CN = {"LONG": "做多", "SHORT": "做空", "NEUTRAL": "震荡"}
VERDICT_CN = {"APPROVED": "通过风控（可关注）", "WATCH": "观望", "REJECTED": "风控拒绝"}


def _trend_label(direction: Optional[str]) -> str:
    if direction == "LONG":
        return "偏多"
    if direction == "SHORT":
        return "偏空"
    return "震荡"


def format_advice_report(adv: Dict[str, Any]) -> str:
    ov = adv.get("overview") or {}
    lines: List[str] = ["# 今日市场分析报告", ""]
    lines.append("交易日：%s · 分析时间：%s · 行情来源：%s" % (
        adv.get("for_date"), adv.get("generated_at"), ov.get("data_source_label") or "未知"))
    lines.append("最新行情日期：%s · 交易时段：%s · 数据状态：%s" % (
        ov.get("latest_daily_date"), (ov.get("session") or {}).get("label"), ov.get("data_status")))
    lines.append("")

    if not adv.get("ready"):
        lines.append("## 一、数据状态与观望结论")
        lines.append("- **当前结论：观望（系统不输出未经验证的交易建议）。**")
        for r in adv.get("not_ready_reasons", []):
            lines.append("- 原因：%s" % r)
        for w in adv.get("warnings", []):
            lines.append("- 提示：%s" % w)
        lines.append("- 处理：暂停生成新信号。请先恢复行情采集与情报快照后再询问。")
        lines.append("")
        lines.append("## 二、全市场扫描结果")
        lines.append("数据不完整，未输出候选。")
        lines.append("")
        lines.append("## 三、重点交易建议")
        lines.append("无（观望）。")
        lines.append("")
        lines.append("## 四、最终建议")
        lines.append("- 当前不建议交易；等待数据恢复且风控通过后再评估。")
        lines.append("")
        lines.append("> 以上为系统研究建议，实盘请本人在期货公司软件人工下单；本系统不包含任何自动下单功能。")
        return "\n".join(lines)

    d = ov.get("domestic") or {}
    lines.append("## 一、整体市场情况")
    lines.append("- 国内商品：覆盖 %s 个品种，上涨 %s / 下跌 %s / 平盘 %s，平均涨跌 %s%%。" % (
        d.get("total"), d.get("up"), d.get("down"), d.get("flat"), U.fmt(d.get("avg_change_pct"), 2)))
    if d.get("top_gainers"):
        lines.append("- 涨幅居前：" + "；".join("%s %+.2f%%" % (x["name"], x["change_pct"]) for x in d["top_gainers"]))
    if d.get("top_losers"):
        lines.append("- 跌幅居前：" + "；".join("%s %+.2f%%" % (x["name"], x["change_pct"]) for x in d["top_losers"]))
    sectors = d.get("by_sector") or []
    if sectors:
        strong = sectors[:2]
        weak = sectors[-2:]
        lines.append("- 板块强弱：偏强 " + "、".join("%s(%+.2f%%)" % (s["sector"], s["avg_change_pct"]) for s in strong)
                     + "；偏弱 " + "、".join("%s(%+.2f%%)" % (s["sector"], s["avg_change_pct"]) for s in weak))
    g = ov.get("global") or {}
    if g.get("top_movers"):
        lines.append("- 外盘联动：" + "；".join("%s %+.2f%%" % (m.get("name") or m.get("symbol"), m.get("change_pct") or 0.0) for m in g["top_movers"] if m.get("change_pct") is not None))
    else:
        lines.append("- 外盘联动：数据缺失")
    news = ov.get("news") or []
    if news:
        lines.append("- 重要资讯：")
        for n in news[:3]:
            lines.append("  - [%s] %s（%s）" % (n.get("time"), n.get("title"), n.get("source")))
    else:
        lines.append("- 重要资讯：数据缺失")
    macro = ov.get("macro_events") or []
    if macro:
        lines.append("- 宏观事件：" + "；".join("[%s %s] %s" % (m.get("date"), m.get("time"), m.get("event")) for m in macro[:3]))
    lines.append("")

    recs = adv.get("recommendations") or []
    lines.append("## 二、全市场扫描结果")
    lines.append("扫描漏斗：全市场 %s 个 → 通过初筛 %s 个 → 输出候选 %s 个。" % (
        (adv.get("screened") or {}).get("funnel", {}).get("total"),
        (adv.get("screened") or {}).get("funnel", {}).get("evaluated"),
        len(recs)))
    lines.append("")
    lines.append("| 品种 | 趋势 | 机会 |")
    lines.append("|---|---|---|")
    for r in recs:
        lines.append("| %s %s | %s | %s |" % (r.get("root"), r.get("name"), _trend_label(r.get("direction")), VERDICT_CN.get(r.get("verdict"), r.get("verdict"))))
    lines.append("")

    lines.append("## 三、重点交易建议")
    approved = [r for r in recs if r.get("verdict") == "APPROVED"]
    shown = approved + [r for r in recs if r.get("verdict") == "WATCH"][:2]
    if not shown:
        lines.append("今日无可执行建议（全部观望/拒绝）。")
    for r in shown:
        title = "%s %s（%s）" % (r.get("root"), r.get("name"), r.get("contract") or r.get("symbol"))
        advice = "建议观察做%s" % DIR_CN.get(r.get("direction"), "") if r.get("verdict") == "APPROVED" else "建议观望"
        lines.append("### %s · %s" % (title, advice))
        lines.append("")
        lines.append("| 项目 | 内容 |")
        lines.append("|---|---|")
        lines.append("| Signal ID | %s |" % r.get("signal_id"))
        lines.append("| 品种/合约 | %s %s / %s |" % (r.get("root"), r.get("name"), r.get("contract") or r.get("symbol")))
        lines.append("| 方向 | %s |" % DIR_CN.get(r.get("direction"), r.get("direction")))
        lines.append("| 当前价格 | %s（行情时间 %s，来源 %s） |" % (U.fmt(r.get("price"), 4), r.get("price_time"), r.get("price_source")))
        lines.append("| 入场条件 | %s ~ %s（参考 %s） |" % (U.fmt(r.get("entry_low"), 4), U.fmt(r.get("entry_high"), 4), U.fmt(r.get("entry"), 4)))
        lines.append("| 止损价格 | %s |" % U.fmt(r.get("hard_stop"), 4))
        lines.append("| 目标价格 | %s |" % U.fmt(r.get("target"), 4))
        lines.append("| 建议手数 | %s |" % r.get("lots"))
        lines.append("| 风险金额 | %s 元（%s%%） |" % (U.fmt(r.get("risk_amount"), 2), U.fmt(r.get("risk_pct"), 3)))
        lines.append("| 保证金占用 | %s 元 |" % U.fmt(r.get("margin_required"), 2))
        lines.append("| 策略名称 | %s |" % r.get("strategy"))
        lines.append("| 风控状态 | %s |" % VERDICT_CN.get(r.get("verdict"), r.get("verdict")))
        lines.append("| 置信度 | %s |" % r.get("confidence"))
        lines.append("")
        lines.append("**交易逻辑**：%s" % r.get("logic"))
        lines.append("")
        lines.append("**失效条件**：")
        for inv in r.get("invalidations") or []:
            lines.append("- %s" % inv)
        lines.append("")
        lines.append("**风险提示 / 风控说明**：")
        for why in r.get("reasons") or []:
            lines.append("- %s" % why)
        lines.append("")

    lines.append("## 四、最终建议")
    top_id = (adv.get("summary") or {}).get("top_pick")
    top = next((r for r in recs if r.get("signal_id") == top_id), None)
    if top:
        lines.append("- 最值得关注：%s %s（%s，Signal ID %s）。" % (top.get("root"), top.get("name"), _trend_label(top.get("direction")), top.get("signal_id")))
        lines.append("- 最优交易机会：%s（%s，入场 %s，止损 %s，目标 %s，%s 手，风险 %s 元）。" % (
            top.get("root"), DIR_CN.get(top.get("direction")), U.fmt(top.get("entry"), 4),
            U.fmt(top.get("hard_stop"), 4), U.fmt(top.get("target"), 4), top.get("lots"), U.fmt(top.get("risk_amount"), 2)))
    else:
        lines.append("- 最值得关注：无（今日无通过风控的可执行机会）。")
        lines.append("- 最优交易机会：无。")
    watch = [r for r in recs if r.get("verdict") == "WATCH"]
    rejected = [r for r in recs if r.get("verdict") == "REJECTED"]
    lines.append("- 需要等待的品种：%s" % ("、".join("%s(%s)" % (r.get("root"), r.get("name")) for r in watch) or "无"))
    lines.append("- 当前不建议交易的品种：%s" % ("、".join("%s(%s)" % (r.get("root"), r.get("name")) for r in rejected) or "无"))
    rc = adv.get("risk_check") or {}
    acct = rc.get("account") or {}
    lines.append("- 当前组合风险：账户权益 %s 元，已用保证金 %s 元，当前持仓 %s 笔，当日回撤 %s%%。" % (
        U.fmt(acct.get("equity"), 2), U.fmt(acct.get("used_margin"), 2), acct.get("open_positions"),
        U.fmt(acct.get("day_drawdown_pct"), 3)))
    if acct.get("open_positions") and isinstance(acct.get("positions"), list):
        for p in acct["positions"]:
            lines.append("  - 持仓 #%s %s %s %s手 开仓 %s 现价 %s" % (
                p.get("id"), p.get("symbol"), p.get("direction"), p.get("lots"),
                U.fmt(p.get("entry_price"), 4), U.fmt(p.get("last_price"), 4)))
    lines.append("")

    ctx = adv.get("context")
    if ctx:
        lines.append("## 五、昨日复盘与次日上下文")
        lines.append(CTX.context_summary_text(ctx))
        lines.append("")

    llm_note = _maybe_llm_narrative(adv)
    if llm_note:
        lines.append("## AI 解读（模型仅做文字解读，不参与任何数字计算）")
        lines.append(llm_note)
        lines.append("")

    lines.append("> 以上为系统研究建议，实盘请本人在期货公司软件人工下单；本系统不包含任何自动下单功能。")
    return "\n".join(lines)


def _maybe_llm_narrative(adv: Dict[str, Any]) -> Optional[str]:
    s = LLM.status()
    if not s.get("configured"):
        return None
    evidence = {
        "for_date": adv.get("for_date"),
        "domestic": (adv.get("overview") or {}).get("domestic"),
        "global_movers": ((adv.get("overview") or {}).get("global") or {}).get("top_movers"),
        "news": (adv.get("overview") or {}).get("news", [])[:5],
        "macro": (adv.get("overview") or {}).get("macro_events", [])[:5],
        "candidates": [{
            "root": r.get("root"), "name": r.get("name"), "direction": r.get("direction"),
            "verdict": r.get("verdict"), "score": r.get("score"), "entry": r.get("entry"),
            "hard_stop": r.get("hard_stop"), "target": r.get("target"), "lots": r.get("lots"),
            "risk_amount": r.get("risk_amount"), "signal_id": r.get("signal_id"),
        } for r in (adv.get("recommendations") or [])],
    }
    res = LLM.chat([
        {"role": "system", "content": "你是 Hermes 期货研究助手。只能引用给定证据，禁止计算或编造任何数字、价格、手数、风控金额。用简洁中文总结市场情绪与机会，150字内。"},
        {"role": "user", "content": json.dumps(U.to_jsonable(evidence), ensure_ascii=False)},
    ], max_tokens=400, temperature=0.2)
    return res.get("text") if res.get("ok") else None


def format_trade_confirmation(res: Dict[str, Any]) -> str:
    if not res.get("ok"):
        if res.get("need_clarification"):
            return "# 交易记账确认\n\n**需要补充信息**\n\n%s\n\n未写入任何账本记录。" % res.get("question")
        return "# 交易记账确认\n\n**记录失败**：%s\n\n未写入账本记录。" % res.get("error")
    if res.get("duplicate"):
        return ("# 交易记账确认\n\n**检测到重复成交消息，未重复记账。**\n\n"
                "- 原记录事件 ID：%s\n- 类型：%s\n- 品种：%s %s\n- 手数：%s\n- 价格：%s\n- 时间：%s\n- 信号关联：%s\n"
                % (res.get("event_id"), res.get("event_type"), res.get("root"), res.get("name"),
                   res.get("lots"), U.fmt(res.get("price"), 4), res.get("trade_time"), res.get("signal_id") or "无"))
    lines = ["# 交易记账确认", "", "**记录成功（人工申报成交，非交易所实际成交回报）**", ""]
    lines.append("| 字段 | 记录 |")
    lines.append("|---|---|")
    lines.append("| 事件 ID | %s |" % res.get("event_id"))
    lines.append("| 动作 | %s |" % res.get("event_type"))
    lines.append("| 品种 | %s %s |" % (res.get("root"), res.get("name")))
    lines.append("| 合约 | %s |" % (res.get("contract") or res.get("symbol")))
    lines.append("| 方向 | %s |" % DIR_CN.get(res.get("direction"), res.get("direction")))
    if res.get("event_type") == "ADJUST_STOP":
        lines.append("| 新止损价格 | %s |" % U.fmt(res.get("stop_loss"), 4))
    else:
        lines.append("| 成交价格 | %s |" % U.fmt(res.get("price"), 4))
        lines.append("| 手数 | %s |" % res.get("lots"))
    lines.append("| 成交时间 | %s |" % res.get("trade_time"))
    lines.append("| 信号关联 | %s |" % (res.get("signal_id") or "未匹配到对应 Signal（仅人工申报）"))
    lines.append("| 记录类型 | 人工申报成交（manual_declared） |")
    lines.append("| 手续费 | %s 元 |" % U.fmt(res.get("fee"), 2))
    if res.get("realized_pnl") is not None:
        lines.append("| 已实现盈亏 | %s 元 |" % U.fmt(res.get("realized_pnl"), 2))
    if res.get("closed_lots") is not None:
        lines.append("| 平仓/剩余手数 | %s / %s |" % (res.get("closed_lots"), res.get("remaining_lots")))
    lines.append("")
    pos = res.get("position")
    if pos:
        lines.append("## 持仓已更新")
        lines.append("- %s（%s）%s %s 手，开仓均价 %s，止损 %s，现价 %s，未实现盈亏 %s 元" % (
            pos.get("symbol"), (C.product_map().get(pos.get("root") or "", {}) or {}).get("name", ""),
            DIR_CN.get(pos.get("direction"), pos.get("direction")), pos.get("lots"),
            U.fmt(pos.get("entry_price"), 4), U.fmt(pos.get("stop_loss"), 4),
            U.fmt(pos.get("last_price"), 4), U.fmt(pos.get("unrealized_pnl"), 2)))
    acct = res.get("account") or {}
    lines.append("")
    lines.append("## 记账后账户（人工申报 / 模拟研究口径分账）")
    lines.append("- 账户权益：%s 元；已用保证金：%s 元；未实现盈亏：%s 元；当前持仓：%s 笔" % (
        U.fmt(acct.get("equity"), 2), U.fmt(acct.get("used_margin"), 2),
        U.fmt(acct.get("unrealized_pnl"), 2), acct.get("open_positions")))
    books = acct.get("books") or {}
    if books:
        lines.append("- paper 账本权益：%s 元（建议模拟表现）" % U.fmt((books.get("paper") or {}).get("equity"), 2))
        lines.append("- manual 账本权益：%s 元（人工申报成交）" % U.fmt((books.get("manual") or {}).get("equity"), 2))
    return "\n".join(lines)


def format_positions(res: Dict[str, Any]) -> str:
    lines = ["# 当前持仓（人工申报/模拟研究分账）", ""]
    acct = res.get("account") or {}
    lines.append("- 账户权益：%s 元；已用保证金：%s 元；未实现盈亏：%s 元" % (
        U.fmt(acct.get("equity"), 2), U.fmt(acct.get("used_margin"), 2), U.fmt(acct.get("unrealized_pnl"), 2)))
    lines.append("")
    if not res.get("positions"):
        lines.append("当前无未平仓持仓。")
        return "\n".join(lines)
    lines.append("| # | 合约 | 方向 | 手数 | 开仓价 | 止损 | 现价 | 未实现盈亏 | 来源 |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for p in res["positions"]:
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            p.get("id"), p.get("symbol"), DIR_CN.get(p.get("direction"), p.get("direction")),
            p.get("lots"), U.fmt(p.get("entry_price"), 4), U.fmt(p.get("stop_loss"), 4),
            U.fmt(p.get("last_price"), 4), U.fmt(p.get("unrealized_pnl"), 2), p.get("source")))
    return "\n".join(lines)


def format_equity(acct: Dict[str, Any]) -> str:
    lines = ["# 账户权益与风险", ""]
    lines.append("- 初始权益：%s 元；当前权益：%s 元；含未实现：%s 元" % (
        U.fmt(acct.get("initial_equity"), 2), U.fmt(acct.get("equity"), 2), U.fmt(acct.get("equity_including_unrealized"), 2)))
    lines.append("- 当日盈亏（实现）：%s 元；当日回撤：%s%%" % (U.fmt(acct.get("day_pnl"), 2), U.fmt(acct.get("day_drawdown_pct"), 3)))
    lines.append("- 已实现盈亏（净）：%s 元；手续费：%s 元；未实现盈亏：%s 元" % (
        U.fmt(acct.get("realized_pnl_net"), 2), U.fmt(acct.get("fees"), 2), U.fmt(acct.get("unrealized_pnl"), 2)))
    lines.append("- 已用保证金：%s 元；当前持仓：%s 笔" % (U.fmt(acct.get("used_margin"), 2), acct.get("open_positions")))
    books = acct.get("books") or {}
    if books:
        lines.append("")
        lines.append("| 账本 | 已实现净盈亏 | 权益 |")
        lines.append("|---|---|---|")
        for b, v in books.items():
            lines.append("| %s | %s | %s |" % (b, U.fmt(v.get("realized_pnl_net"), 2), U.fmt(v.get("equity"), 2)))
    return "\n".join(lines)


def format_health(h: Dict[str, Any]) -> str:
    lines = ["# 系统健康状态", ""]
    lines.append("- 状态：%s · 版本：%s · 时间：%s" % (h.get("status"), h.get("version"), h.get("generated_at")))
    m = h.get("market") or {}
    lines.append("- 行情数据：%s；最新日线：%s；可用于建议：%s" % (m.get("data_status"), m.get("latest_daily_date"), m.get("ready_for_advice")))
    lines.append("- 交易时段：%s" % ((m.get("session") or {}).get("label")))
    lines.append("- 风控规则完整性：%s" % (h.get("risk_rules") or {}).get("integrity"))
    llm = h.get("llm") or {}
    lines.append("- 模型：%s（%s）" % (llm.get("model"), "已配置" if not llm.get("degraded") else "未配置/已降级"))
    lines.append("- 审计链：%s" % ("OK" if (h.get("audit") or {}).get("ok") else "异常"))
    if h.get("warnings"):
        lines.append("- 提示：")
        for w in h["warnings"]:
            lines.append("  - %s" % w)
    return "\n".join(lines)


def format_review_latest(db_path: Optional[str] = None) -> str:
    reviews = DR.list_reviews(db_path)
    if not reviews:
        return "# 每日复盘\n\n暂无复盘记录。"
    latest = reviews[0]
    doc = DR.get_review(latest["trade_date"], db_path)
    if not doc:
        return "# 每日复盘\n\n复盘记录 %s 存在，但文件/摘要缺失。" % latest["trade_date"]
    sp = doc.get("signal_performance") or {}
    man = doc.get("manual_trading") or {}
    lines = ["# 每日复盘 %s" % doc.get("date"), ""]
    lines.append("- 交易建议：%s 条（通过 %s / 观望 %s / 拒绝 %s）；模拟触发 %s 笔，模拟胜率 %s%%，模拟盈亏 %s 元" % (
        sp.get("total_suggestions"), sp.get("approved"), sp.get("watch"), sp.get("rejected"),
        sp.get("filled"), U.fmt(sp.get("win_rate_pct")), U.fmt(sp.get("total_pnl"), 2)))
    lines.append("- 人工申报：已实现净盈亏 %s 元，手续费 %s 元，未实现盈亏 %s 元，平仓 %s 笔" % (
        U.fmt(man.get("realized_pnl_net"), 2), U.fmt(man.get("fees"), 2),
        U.fmt(man.get("unrealized_pnl"), 2), man.get("trade_count")))
    lines.append("- 文件：%s" % doc.get("_md_path", latest.get("md_path")))
    if doc.get("error_analysis"):
        lines.append("- 错误/错失：")
        for e in doc["error_analysis"][:5]:
            lines.append("  - %s" % e)
    if doc.get("improvements"):
        lines.append("- 改进建议：")
        for s in doc["improvements"][:5]:
            lines.append("  - %s" % s)
    return "\n".join(lines)


# ---------------- main handler ----------------
def handle_message(
    session_id: str,
    text: str,
    client_msg_id: Optional[str] = None,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    text = (text or "").strip()
    intent = detect_intent(text)
    with D.connect(db_path) as conn:
        _store_message(conn, session_id, "user", text, intent, {"client_msg_id": client_msg_id})

    data: Any = None
    reply: str = ""
    meta: Dict[str, Any] = {}

    if intent == "market_advice":
        adv = ADVISOR.generate_trade_recommendations(db_path=db_path)
        data = adv
        reply = format_advice_report(adv)
        meta = {"for_date": adv.get("for_date"), "ready": adv.get("ready"), "summary": adv.get("summary")}
    elif intent == "record_trade":
        with D.connect(db_path) as conn:
            open_positions = RISK.open_positions(conn)
        parsed = PARSER.parse_trade_message(text, positions=open_positions)
        data = {"parsed": parsed}
        if not parsed.get("ok"):
            reply = format_trade_confirmation({"ok": False, "need_clarification": True, "question": parsed.get("question"), "missing": parsed.get("missing")})
            meta = {"parsed": parsed}
        else:
            res = LEDGER.record_manual_trade(parsed, client_msg_id=client_msg_id, db_path=db_path)
            data = {"parsed": parsed, "result": res}
            reply = format_trade_confirmation(res)
            meta = {"event_id": res.get("event_id"), "duplicate": res.get("duplicate")}
    elif intent == "query_positions":
        res = LEDGER.positions_summary(db_path=db_path)
        data = res
        reply = format_positions(res)
    elif intent == "query_equity":
        with D.connect(db_path) as conn:
            acct = RISK.account_state(conn)
        data = acct
        reply = format_equity(acct)
    elif intent == "review":
        data = {"reviews": DR.list_reviews(db_path)}
        reply = format_review_latest(db_path)
    elif intent == "health":
        h = HC.health_check(db_path)
        data = h
        reply = format_health(h)
    else:
        reply = _chat_fallback(text)
        data = {"chat": True}

    with D.connect(db_path) as conn:
        _store_message(conn, session_id, "assistant", reply, intent, meta)
    return {
        "ok": True, "session_id": session_id, "intent": intent, "reply": reply,
        "data": data, "client_msg_id": client_msg_id, "generated_at": C.now_iso(),
    }


def _chat_fallback(text: str) -> str:
    help_text = (
        "我是 Hermes 期货研究助手，可以直接用自然语言提问：\n"
        "- 行情与建议：发送「今天行情怎么样？给我下单建议。」\n"
        "- 人工记账：发送「我在 3800 价格开了 2 手 RB 多单，帮我记账。」\n"
        "- 持仓查询：发送「帮我查看现在持仓情况。」\n"
        "- 复盘查询：发送「查看昨天复盘」。\n"
        "- 系统状态：发送「系统健康状态」。\n"
        "所有价格、手数、风控与盈亏均由确定性 Python 服务计算；本系统不自动下单。"
    )
    if not LLM.status().get("configured"):
        return help_text
    res = LLM.chat([
        {"role": "system", "content": "你是 Hermes 期货研究助手。禁止编造行情、价格或交易建议；若用户询问行情/交易建议，引导其发送「今天行情怎么样？给我下单建议。」；回答简洁中文。"},
        {"role": "user", "content": text},
    ], max_tokens=300, temperature=0.2)
    if res.get("ok") and res.get("text"):
        return res["text"] + "\n\n---\n" + help_text
    return help_text


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Hermes gateway CLI")
    parser.add_argument("--chat", help="natural language message")
    parser.add_argument("--session", default="cli")
    parser.add_argument("--client-msg-id", default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.chat:
        parser.print_help()
        return 1
    res = handle_message(args.session, args.chat, client_msg_id=args.client_msg_id)
    if args.json:
        print(json.dumps(U.to_jsonable(res), ensure_ascii=False, indent=2))
    else:
        print(res["reply"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
