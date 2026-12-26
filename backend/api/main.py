"""TowerClaw V1.5 FastAPI layer (mock data, local prototype).

Run:  python3 -m uvicorn backend.api.main:app --reload --port 8000
Docs: http://127.0.0.1:8000/docs
"""
from __future__ import annotations

import asyncio
import os
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from backend.ai.service import AiService
from backend.data import calendar as trading_calendar
from backend.data import contracts as contract_master
from backend.data import mock, providers, quality
from backend.env import load_dotenv
from backend.services.state import ApiError, AppState

load_dotenv()

DEFAULT_DB = str(Path(__file__).resolve().parent.parent / "towerclaw.db")


class ConfigUpdate(BaseModel):
    key: str
    value: float


class EmergencyBody(BaseModel):
    stop: bool


class AitcCommandBody(BaseModel):
    action: str
    date: Optional[str] = None
    mode: Optional[str] = None
    instrument: Optional[str] = None
    kind: Optional[str] = None


class WatchBody(BaseModel):
    code: str


def _contract_info(product: str) -> dict:
    try:
        c = contract_master.main_contract(product, mock.REF_DATE)
        return {"code": c.code, "exchange": c.exchange, "delivery_month": c.delivery_month,
                "list_date": c.list_date, "last_trade": c.last_trading_day,
                "roll": c.roll_date, "note": c.note}
    except KeyError:
        return {"code": "—", "last_trade": "示例", "roll": "示例", "note": "未知品种"}


def create_app(db_path: Optional[str] = None) -> FastAPI:
    app = FastAPI(
        title="TowerClaw V1.5 API",
        version="1.5.0",
        description="AI 期货研究与交易决策系统原型 API（全部为模拟数据，未接入真实行情 / 模型 / 交易接口）",
    )
    app.add_middleware(
        CORSMiddleware, allow_origins=["*"], allow_credentials=True,
        allow_methods=["*"], allow_headers=["*"],
    )

    state = AppState(db_path or os.environ.get("TOWERCLAW_DB", DEFAULT_DB))
    app.state.tower = state
    ai_service = AiService(state)
    app.state.ai = ai_service

    @app.exception_handler(ApiError)
    async def _api_error(_request, exc: ApiError):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    # ---------- meta ----------
    @app.get("/api/health")
    def health():
        return {"status": "ok", "version": "1.5.0", "data": "mock",
                "note": "全部为模拟数据；未接入真实行情 / 模型 API / 交易接口"}

    @app.get("/api/meta")
    def meta():
        return {
            "data_status": "模拟",
            "disclaimer": "原型 V1.5 · 全部行情 / 资讯 / 分析 / 交易均为模拟数据，不构成投资建议。",
            "sectors": ["黑色", "有色", "能化", "农产品", "贵金属", "金融"],
            "config": state.get_config(),
            "contract_map": mock.CONTRACT_MAP,
            "tick_map": mock.TICK_MAP,
            "instruments": [asdict(v) for v in state.instruments.values()],
        }

    @app.get("/api/instruments")
    def instruments():
        return [asdict(v) for v in state.instruments.values()]

    @app.get("/api/instruments/{code}")
    def instrument_detail(code: str):
        inst = state.instrument(code)
        fund = state.fundamentals.get(inst.code)
        return {
            "instrument": asdict(inst),
            "fundamental": asdict(fund) if fund else None,
            "fundamental_status": "模拟" if fund else "未接入",
            "contract_info": _contract_info(inst.code),
            "meta": {"type": "模拟", "status": "正常（模拟）", "source": inst.exchange + " 行情（模拟）",
                     "data_time": "2026-12-25 14:32", "updated_at": "14:32:05", "confidence": "高（模拟）"},
        }

    @app.get("/api/contracts/{product}")
    def contracts(product: str):
        try:
            main = contract_master.main_contract(product, mock.REF_DATE)
            chain = contract_master.contract_chain(product, mock.REF_DATE, limit=6)
        except KeyError:
            raise ApiError("未知品种: %s" % product, 404)
        return {
            "ref_date": mock.REF_DATE.isoformat(),
            "main": asdict(main),
            "chain": [asdict(c) for c in chain],
            "note": "示例主力规则（交割月 15 日 / 提前 45 天）；正式版接入交易所合约日历与主数据",
        }

    @app.get("/api/calendar/status")
    def calendar_status(product: str = "CU", time: Optional[str] = None):
        if time:
            try:
                dt = datetime.fromisoformat(time)
            except ValueError:
                raise ApiError("时间格式需为 ISO8601，例如 2026-12-25T14:32:00+08:00")
        else:
            dt = datetime.now(trading_calendar.SHANGHAI)
        return trading_calendar.session_status(dt, product)

    # ---------- cockpit / news ----------
    @app.get("/api/cockpit")
    def cockpit():
        vals = list(state.instruments.values())
        longs = sorted([v for v in vals if v.signal_dir == "long"], key=lambda x: -x.score)[:5]
        shorts = sorted([v for v in vals if v.signal_dir == "short"], key=lambda x: -x.score)[:5]
        sectors = {}
        for s in ["黑色", "有色", "能化", "农产品", "贵金属", "金融"]:
            arr = [v for v in vals if v.sector == s]
            sectors[s] = round(sum(v.trend for v in arr) / len(arr)) if arr else 0
        return {
            "data_status": "模拟",
            "counts": {"instruments": len(vals), "candidates": 12, "watch": 5 + len(state.watchlist)},
            "market_trend_strength": 76,
            "daily_summary": {
                "model": "deepseek-reasoner（示例 / 未接入真实 API）",
                "snapshot": "2026-12-25 08:45（模拟）",
                "points": [
                    "海外：美联储纪要偏鹰、美元走强，有色与贵金属承压；LME 铜高位震荡。",
                    "国内：11 月 PMI 回升，黑色系情绪回暖；螺纹钢、铁矿石放量突破。",
                    "能化：OPEC+ 维持减产支撑油价，SC 内盘偏弱；甲醇 / 纯碱维持空头结构。",
                    "风险：今晚 21:30 美国 PCE、周六 02:00 FOMC，建议控制隔夜仓位。",
                ],
            },
            "leaderboards": {
                "long": [{"code": v.code, "name": v.name, "sector": v.sector, "score": v.score, "chg_pct": v.chg_pct} for v in longs],
                "short": [{"code": v.code, "name": v.name, "sector": v.sector, "score": v.score, "chg_pct": v.chg_pct} for v in shorts],
            },
            "heatmap": [{"code": v.code, "name": v.name, "sector": v.sector, "score": v.score,
                         "trend": v.trend, "dir": v.signal_dir} for v in
                        sorted(vals, key=lambda x: -x.score)],
            "sector_trend": sectors,
            "global": mock.global_feed(),
            "events": mock.EVENTS,
            "alerts": mock.ALERTS,
            "emergency": state.emergency,
        }

    @app.get("/api/news")
    def news(cat: Optional[str] = None, code: Optional[str] = None):
        rows = mock.NEWS_FEED
        if cat and cat != "全部":
            rows = [n for n in rows if n["cat"] == cat]
        if code:
            rows = [n for n in rows if code.upper() in n["codes"]]
        return {"data_status": "模拟", "items": rows}

    # ---------- analysis / plan / config / risk ----------
    @app.get("/api/analysis/{code}")
    def analysis(code: str):
        return state.analysis(code)

    @app.get("/api/plan/{code}")
    def plan(code: str):
        return state.plan(code)

    @app.get("/api/config")
    def get_config():
        return state.get_config()

    @app.put("/api/config")
    def put_config(body: ConfigUpdate):
        return {"config": state.update_config(body.key, body.value)}

    @app.get("/api/risk")
    def risk():
        return {
            "data_status": "模拟",
            "rules": state.risks(),
            "exposure": state.exposure(),
            "account": state.account(),
            "emergency": state.emergency,
            "config": state.get_config(),
        }

    @app.post("/api/risk/emergency")
    def emergency(body: EmergencyBody):
        return {"emergency": state.set_emergency(body.stop)}

    # ---------- watchlist / orders / paper / sim ----------
    @app.get("/api/watchlist")
    def watchlist():
        return {"items": state.watchlist, "emergency": state.emergency}

    @app.post("/api/watchlist")
    def add_watch(body: WatchBody):
        return {"item": state.add_watch(body.code), "items": state.watchlist}

    @app.delete("/api/watchlist/{code}")
    def remove_watch(code: str):
        state.remove_watch(code)
        return {"items": state.watchlist}

    @app.post("/api/watchlist/{code}/order")
    def watch_order(code: str):
        return {"order": state.watch_to_order(code), "items": state.watchlist}

    @app.get("/api/orders")
    def orders():
        return {"orders": state.orders}

    @app.post("/api/orders/{order_id}/cancel")
    def cancel_order(order_id: str):
        return {"order": state.cancel_order(order_id)}

    @app.post("/api/sim/run")
    def sim_run():
        return state.run_sim()

    @app.post("/api/sim/check-stops")
    def sim_check_stops():
        return state.check_stops()

    @app.get("/api/paper")
    def paper():
        return {
            "data_status": "模拟",
            "account": state.account(),
            "positions": [asdict(p) for p in state.positions],
            "orders": state.orders,
            "trades": [asdict(t) for t in state.trades],
            "equity_curve": state.equity_curve,
            "exposure": state.exposure(),
        }

    # ---------- verify / admin ----------
    @app.get("/api/predictions")
    def predictions():
        return {"data_status": "模拟记录", "items": state.predictions}

    @app.get("/api/backtest")
    def backtest():
        return {"data_status": "模拟回测（合成行情）", **mock.BACKTEST}

    @app.get("/api/data-quality")
    def data_quality():
        return {"data_status": "模拟", "sources": mock.DATA_SOURCES,
                "status_vocab": quality.STATUS_VOCAB}

    @app.get("/api/admin")
    def admin():
        return {
            "models": [
                {"name": "deepseek-chat", "type": "轻量模型", "role": "新闻去重 / 分类 / 摘要、一般任务", "status": "未接入（原型）"},
                {"name": "deepseek-reasoner（R1）", "type": "推理模型", "role": "综合研判 / 反向验证 / 研究报告 / 复盘归因", "status": "未接入（原型）"},
            ],
            "agents": [
                {"name": "行情分析", "mode": "程序（指标计算）", "note": "角色化呈现，不单独调模型"},
                {"name": "资金分析", "mode": "程序（量仓计算）", "note": "角色化呈现"},
                {"name": "基本面分析", "mode": "程序 + 免费库存口径", "note": "角色化呈现"},
                {"name": "国际资讯", "mode": "deepseek-chat 摘要", "note": "仅重点品种 / 新闻"},
                {"name": "宏观分析", "mode": "程序 + 资讯摘要", "note": "角色化呈现"},
                {"name": "跨市场分析", "mode": "程序（比价 / 相关）", "note": "角色化呈现"},
                {"name": "综合研判", "mode": "deepseek-reasoner", "note": "4 个关键 LLM 节点之一"},
                {"name": "反向验证", "mode": "deepseek-reasoner", "note": "4 个关键 LLM 节点之一"},
                {"name": "风险控制", "mode": "确定性程序", "note": "AI 不可绕过"},
                {"name": "交易计划 / 复盘", "mode": "程序 + deepseek-reasoner", "note": "复盘归因节点"},
            ],
            "tasks": [
                {"node": "国内开盘前", "task": "汇总海外市场、隔夜新闻、重要事件", "status": "运行", "trigger": "08:30"},
                {"node": "开盘前研究", "task": "生成今日重点观察品种与风险提示", "status": "运行", "trigger": "08:50"},
                {"node": "交易时段", "task": "更新行情、扫描异动、触发条件预警", "status": "定时快照", "trigger": "每 1–5 分钟"},
                {"node": "午间休市", "task": "更新上午分析、检查机会变化", "status": "运行", "trigger": "11:35"},
                {"node": "国内收盘后", "task": "全市场复盘、更新趋势与候选名单", "status": "运行", "trigger": "15:10"},
                {"node": "夜盘前", "task": "关注海外变化、事件与夜盘风险", "status": "运行", "trigger": "20:45"},
                {"node": "每日结束", "task": "汇总信号表现、模拟交易、错误归因", "status": "运行", "trigger": "23:10"},
            ],
            "cost": {
                "today": 1.84, "day_limit": 5.0, "month": 28.60, "month_limit": 100.0,
                "policy": "超限降级为纯程序、不调 AI",
                "breakdown": [
                    {"node": "资讯去重 / 分类 / 摘要", "model": "deepseek-chat", "cost": 0.42, "calls": 12},
                    {"node": "重点品种综合研判", "model": "deepseek-reasoner", "cost": 0.86, "calls": 3},
                    {"node": "反向验证", "model": "deepseek-reasoner", "cost": 0.38, "calls": 3},
                    {"node": "研究报告 / 复盘", "model": "deepseek-reasoner", "cost": 0.18, "calls": 2},
                ],
                "note": "全部为模拟计费数据；未接入真实模型 API",
            },
            "audit": state.audit_log,
        }

    @app.get("/api/audit")
    def audit():
        return {"items": state.audit_log}

    # ---------- AI report (DeepSeek optional + budget guard + fallback) ----------
    @app.get("/api/ai/status")
    def ai_status():
        return ai_service.status()

    @app.post("/api/report/{code}")
    def generate_report(code: str):
        return ai_service.generate_report(code)

    @app.get("/api/reports/{code}")
    def list_reports(code: str):
        return {"data_status": "模拟", "items": ai_service.latest_reports(code)}

    @app.get("/api/providers")
    def data_providers():
        return {"data_status": "模拟", "providers": providers.provider_status()}

    # ---------- real market data refresh (public quote endpoint; research only) ----------
    @app.get("/api/market/status")
    def market_status():
        return state.market_status()

    @app.post("/api/market/refresh")
    def market_refresh():
        res = state.refresh_market()
        if not res.get("ok"):
            raise HTTPException(status_code=502, detail="真实行情刷新失败: %s" % res.get("error", "unknown"))
        return res

    # ---------- WebSocket skeleton ----------
    @app.websocket("/ws")
    async def ws_endpoint(websocket: WebSocket):
        await websocket.accept()
        await websocket.send_json({
            "type": "hello", "version": "1.5.0", "data": "模拟",
            "message": "TowerClaw V1.5 WebSocket skeleton（模拟，不含真实推送）",
        })
        try:
            while True:
                await asyncio.sleep(2)
                await websocket.send_json({
                    "type": "tick", "emergency": state.emergency,
                    "positions": len(state.positions), "orders": len(state.orders),
                    "data": "模拟",
                })
        except WebSocketDisconnect:
            return

    # ---------- AITC 智能体团队代理（读取 简化程序 内运行的 AITC 服务） ----------
    AITC_URL = os.environ.get("AITC_URL", "http://127.0.0.1:8020").rstrip("/")

    @app.get("/api/aitc/dashboard")
    def aitc_dashboard():
        try:
            r = httpx.get(AITC_URL + "/api/dashboard", timeout=3.0)
            r.raise_for_status()
            data = r.json()
            data["available"] = True
            data["aitc_url"] = AITC_URL
            return data
        except Exception as exc:  # noqa: BLE001
            return {"available": False, "aitc_url": AITC_URL, "error": str(exc)}

    @app.post("/api/aitc/command")
    def aitc_command(body: AitcCommandBody):
        try:
            payload = {k: v for k, v in body.dict().items() if v is not None}
            r = httpx.post(AITC_URL + "/api/command", json=payload, timeout=240.0)
            if r.status_code >= 400:
                detail = "AITC 指令失败"
                try:
                    detail = str(r.json().get("detail") or detail)
                except Exception:  # noqa: BLE001
                    pass
                raise ApiError(detail, r.status_code)
            data = r.json()
            data["available"] = True
            return data
        except ApiError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ApiError("AITC 服务不可用（请先在 简化程序 目录执行 bash scripts/start.sh）：" + str(exc), 502)

    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"

    @app.get("/")
    def root():
        if dist.is_dir() and (dist / "index.html").is_file():
            return FileResponse(str(dist / "index.html"))
        return {"name": "TowerClaw V1.5 API", "docs": "/docs", "health": "/api/health", "data": "mock"}

    # Serve built React frontend if present (npm run build -> frontend/dist)
    if dist.is_dir():
        from fastapi.staticfiles import StaticFiles
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="frontend")

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
