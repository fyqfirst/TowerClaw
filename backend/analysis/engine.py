"""Evidence-driven AI research model (deterministic, no preset direction, no rng).

Note: this is a rule-based reasoning demo for the V1.5 prototype. A real LLM
(DeepSeek) will replace the narrative generation in a later phase; the
evidence/score/conclusion contract stays the same.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional

from backend.core.config import Config
from backend.core.models import (
    AnalysisResult,
    Fundamental,
    GlobalQuote,
    Instrument,
    NewsItem,
)
from backend.risk.plan import build_plan

DIM_W = {"技术": 0.30, "资金": 0.20, "基本面": 0.20, "资讯": 0.10, "宏观": 0.10, "跨市场": 0.10}
DIM_Q = {
    "技术": "是否只是短期假突破 / 假跌破？需回踩或反抽确认。",
    "资金": "量仓能否确认资金方向？需排除套保与短线资金。",
    "基本面": "库存 / 基差是否滞后或口径不同？需交叉验证。",
    "资讯": "消息是否已被价格提前反映？关注兑现后量能与持仓。",
    "宏观": "美元与利率变化是否逆转当前逻辑？",
    "跨市场": "外盘领先 / 滞后关系是否改变？是否已透支？",
}
DIM_SRC = {
    "技术": "系统量化计算（模拟）",
    "资金": "系统量化计算（模拟）",
    "基本面": "交易所公开口径（模拟）",
    "资讯": "全球资讯（模拟）",
    "宏观": "全球宏观（模拟）",
    "跨市场": "全球行情（模拟）",
}


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _jround(x: float) -> int:
    return int(math.floor(x + 0.5))


def _fmt_price(p: float) -> str:
    if abs(p * 100 - round(p * 100)) > 1e-6:
        d = 2
    elif abs(p * 10 - round(p * 10)) > 1e-6:
        d = 1
    else:
        d = 0
    return "{:,.{}f}".format(p, d)


def _pct(n: float) -> str:
    return ("+" if n >= 0 else "") + "%.2f%%" % n


def _strength(s: float) -> str:
    a = abs(s)
    return "强" if a >= 60 else ("中" if a >= 25 else "弱")


def analysis_for(
    instrument: Instrument,
    config: Config,
    fundamental: Optional[Fundamental] = None,
    flow: float = 0.0,
    news: Optional[List[NewsItem]] = None,
    globals_: Optional[List[GlobalQuote]] = None,
) -> AnalysisResult:
    news = news or []
    globals_ = globals_ or []

    signed: Dict[str, float] = {}
    signed["技术"] = _clamp((instrument.trend - 50) * 2, -100, 100)
    signed["资金"] = _clamp(flow * 12, -100, 100)
    if fundamental is not None:
        f = fundamental
        fs = f.trend_sign * 35
        fs += 25 if "升水" in f.basis else -25
        if "偏紧" in f.supply:
            fs += 20
        elif "偏松" in f.supply:
            fs -= 20
        signed["基本面"] = _clamp(fs, -100, 100)

    nsum = 0
    for n in news:
        if instrument.code in n.codes:
            w = 3 if n.impact == "高" else (2 if n.impact == "中" else 1)
            s = 1 if n.direction == "up" else (-1 if n.direction == "down" else 0)
            nsum += s * w
    signed["资讯"] = _clamp(nsum * 12, -100, 100)

    dxy = next((g for g in globals_ if g.code == "DXY"), None)
    us10 = next((g for g in globals_ if g.code == "US10Y"), None)
    macro_chg = (dxy.chg_pct if dxy else 0.0) + (us10.chg_pct * 0.5 if us10 else 0.0)
    signed["宏观"] = _clamp(-macro_chg * 18, -100, 100)

    linked = [g for g in globals_ if g.link == instrument.code and g.group == "国际期货"]
    cross = (sum(g.chg_pct for g in linked) / len(linked)) if linked else 0.0
    signed["跨市场"] = _clamp(cross * 30, -100, 100)

    dims: Dict[str, Optional[int]] = {}
    for k in DIM_W:
        dims[k] = None if k not in signed else _jround((signed[k] + 100) / 2)

    net = 0.0
    net_w = 0.0
    for k, w in DIM_W.items():
        if k in signed:
            net += w * signed[k]
            net_w += w
    net = (net / net_w) if net_w else 0.0

    long_score = int(_clamp(_jround(50 + net * 0.62), 0, 100))
    short_score = int(_clamp(_jround(50 - net * 0.62), 0, 100))

    sign = 1 if net > 0 else (-1 if net < 0 else 0)
    counter_w = 0.0
    for k, w in DIM_W.items():
        if k not in signed or sign == 0:
            continue
        if (signed[k] > 0) != (sign > 0) and signed[k] != 0:
            counter_w += w
    missing_fund = fundamental is None
    sufficiency = "部分不足（基本面未接入）" if missing_fund else "充分"

    if missing_fund and abs(net) < 22:
        direction = "neutral"
        conclusion = "无法判断（数据不足）"
        conclusion_note = "该品种基本面数据未接入，且多维证据不一致，暂无法形成可靠判断。"
        confidence = "低"
    elif abs(net) < 12:
        direction = "neutral"
        conclusion = "中性观察"
        conclusion_note = "多空证据接近均衡，暂不形成方向性结论。"
        confidence = "低"
    elif counter_w >= 0.45:
        direction = "neutral"
        conclusion = "中性观察"
        conclusion_note = "反向证据较强，方向不稳定，建议观察等待确认。"
        confidence = "低"
    elif counter_w >= 0.25:
        direction = "long" if net > 0 else "short"
        conclusion = "降低置信度"
        conclusion_note = "存在明显反向证据，置信度下调，需等待确认。"
        confidence = "中"
    else:
        direction = "long" if net > 0 else "short"
        conclusion = "方向初步成立"
        conclusion_note = "多维证据基本一致，按条件式计划观察触发。"
        if missing_fund:
            confidence = "中"
        else:
            confidence = "中高" if abs(net) >= 55 else "中"

    plan_dir = instrument.signal_dir if direction == "neutral" else direction
    plan = build_plan(instrument, config, plan_dir)

    if fundamental is not None:
        f = fundamental
        fund_text = "库存 %s%s（%s），基差%s %s，开工率 %s，供需%s。" % (
            f.inv, f.inv_unit, f.inv_trend, f.basis, f.basis_val, f.op_rate, f.supply
        )
    else:
        fund_text = "基本面数据未接入（V2 补齐），该维度不参与评分。"

    rationale = {
        "技术": "趋势强度 %s（%s），涨跌幅 %s，信号 %s。" % (
            instrument.trend, "偏强" if instrument.trend >= 50 else "偏弱",
            _pct(instrument.chg_pct), " / ".join(instrument.tags)
        ),
        "资金": "持仓变化 %s，成交 %s 万手，量仓%s。" % (
            _pct(flow), instrument.volume, "偏多" if flow >= 0 else "偏空"
        ),
        "基本面": fund_text,
        "资讯": "关联资讯净影响 %s%s（影响方向与程度加权，已去重）。" % (
            "+" if nsum > 0 else "", nsum
        ),
        "宏观": "美元指数 %s，美债 10Y %s，对商品偏%s。" % (
            _pct(dxy.chg_pct if dxy else 0.0), _pct(us10.chg_pct if us10 else 0.0),
            "多" if signed["宏观"] >= 0 else "空"
        ),
        "跨市场": ("外盘联动：" + "、".join("%s %s" % (g.code, _pct(g.chg_pct)) for g in linked) + "。")
        if linked else "暂无对应外盘映射。",
    }

    analysts = [
        {"k": "行情分析", "s": dims["技术"], "t": rationale["技术"]},
        {"k": "资金分析", "s": dims["资金"], "t": rationale["资金"]},
        {"k": "基本面", "s": "—" if dims["基本面"] is None else dims["基本面"], "t": rationale["基本面"]},
        {"k": "国际资讯", "s": dims["资讯"], "t": rationale["资讯"]},
        {"k": "宏观分析", "s": dims["宏观"], "t": rationale["宏观"]},
        {"k": "跨市场", "s": dims["跨市场"], "t": rationale["跨市场"]},
    ]

    pairs: List[List[str]] = []
    for k in DIM_W:
        if k not in signed:
            continue
        side = "多头" if signed[k] >= 0 else "空头"
        pairs.append([
            "%s：%s" % (k, rationale[k]),
            "%s（当前该维度偏向%s，强度%s）" % (DIM_Q[k], side, _strength(signed[k])),
        ])

    evidence: List[Dict[str, str]] = []
    idx = 1
    for k in DIM_W:
        if k not in signed:
            evidence.append({
                "id": "E%d" % idx, "t": k + "：数据未接入", "src": DIM_SRC[k],
                "when": "—", "strength": "—", "status": "未接入",
            })
        else:
            evidence.append({
                "id": "E%d" % idx, "t": "%s：%s" % (k, rationale[k]), "src": DIM_SRC[k],
                "when": "12-25", "strength": _strength(signed[k]), "status": "模拟",
            })
        idx += 1

    if direction == "long":
        base_inval = "日线跌破 %s（结构失效）" % _fmt_price(plan.stop)
    elif direction == "short":
        base_inval = "日线站上 %s（结构失效）" % _fmt_price(plan.stop)
    else:
        base_inval = "方向明确后按统一计划设置失效价（当前参考 %s）" % _fmt_price(plan.stop)
    invalidations = [
        base_inval,
        "基本面数据接入后重新评估" if missing_fund else "交易所库存 / 基差趋势反转",
        "出现系统性宏观风险事件或政策突变",
    ]
    mismatch = direction != "neutral" and direction != instrument.signal_dir

    return AnalysisResult(
        signed=signed,
        dims=dims,
        net=net,
        long_score=long_score,
        short_score=short_score,
        direction=direction,
        conclusion=conclusion,
        conclusion_note=conclusion_note,
        confidence=confidence,
        sufficiency=sufficiency,
        rationale=rationale,
        analysts=analysts,
        pairs=pairs,
        evidence=evidence,
        invalidations=invalidations,
        plan=plan,
        mismatch=mismatch,
        meta={
            "model": "rule-based demo（未接入真实 LLM API）",
            "version": "analysis-v1.5",
            "time": "2026-12-25 14:30（模拟）",
            "snapshot": "snap-20261225-1430",
        },
    )
