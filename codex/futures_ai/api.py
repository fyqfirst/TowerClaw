"""FastAPI workbench + Hermes gateway HTTP API (TowerClaw V2.0).

Read-only market/research endpoints; all writes go through controlled services
(ledger, review, signal manager) with audit logging. No live order endpoint.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from . import __version__
from . import audit as AUDIT
from . import common as U
from . import config as C
from . import daily_context as CTX
from . import daily_review as DR
from . import db as D
from . import health_check as HC
from . import hermes_gateway as HG
from . import intel as INTEL
from . import ledger as LEDGER
from . import llm as LLM
from . import market_data as MD
from . import market_query as MQ
from . import risk as RISK
from . import scheduler as SCH
from . import screener as SCREEN
from . import signal_manager as SM
from . import trade_advisor as ADVISOR
from . import trade_parser as PARSER

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


class ChatBody(BaseModel):
    session_id: str = "web"
    message: str
    client_msg_id: Optional[str] = None


class ManualBody(BaseModel):
    message: Optional[str] = None
    parsed: Optional[Dict[str, Any]] = None
    client_msg_id: Optional[str] = None


class ReviewBody(BaseModel):
    date: Optional[str] = None


class RefreshBody(BaseModel):
    roots: Optional[List[str]] = None
    periods: Optional[List[str]] = None


def create_app() -> FastAPI:
    app = FastAPI(title="TowerClaw V2.0 API", version=__version__,
                  description="AI futures research & trading closed-loop system. Hermes entry + deterministic Python services. No live order placement.")
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(ValueError)
    async def _value_error(_request, exc: ValueError):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.get("/api/health")
    def health():
        return HC.health_check()

    @app.get("/api/meta")
    def meta():
        rules = C.load_rules()
        return {
            "version": __version__,
            "name": "TowerClaw V2.0",
            "disclaimer": "AI 期货智能分析系统 V2.0 · 模拟研究模式；不构成投资建议；不包含任何自动下单功能。",
            "account_mode": "模拟研究模式",
            "data_root": str(C.data_dir()),
            "llm": LLM.status(),
            "risk_rules": rules,
            "risk_integrity": RISK.rules_integrity(),
            "products": C.product_map(),
            "sectors": C.load_sectors().get("sectors", {}),
            "pages": [
                {"key": "assistant", "label": "AI交易助手"},
                {"key": "global", "label": "全球市场"},
                {"key": "scan", "label": "全市场扫描"},
                {"key": "research", "label": "策略研究"},
                {"key": "decision", "label": "交易决策"},
                {"key": "risk", "label": "风险中心"},
                {"key": "portfolio", "label": "投资组合"},
                {"key": "ledger", "label": "交易账本"},
                {"key": "review", "label": "每日复盘"},
                {"key": "system", "label": "系统监控"},
            ],
        }

    # ---------- Hermes ----------
    @app.post("/api/hermes/chat")
    def hermes_chat(body: ChatBody):
        return HG.handle_message(body.session_id, body.message, client_msg_id=body.client_msg_id)

    @app.get("/api/hermes/history")
    def hermes_history(session_id: str = "web", limit: int = 50):
        return {"items": HG.get_history(session_id, limit=limit)}

    # ---------- Dashboard ----------
    @app.get("/api/dashboard")
    def dashboard():
        ov = MQ.get_market_overview()
        with D.connect() as conn:
            adv_snap = D.load_snapshot(conn, "advice_latest")
            signals = SM.list_signals(conn, limit=12)
            pos_rows = RISK.open_positions(conn)
            rules = C.load_rules()
            acct = RISK.account_state(conn, rules)
            pos_views = [RISK.position_market_view(conn, p, rules) for p in pos_rows]
            reviews = DR.list_reviews()
            ctx_latest = D.load_snapshot(conn, "context_latest")
        health = HC.health_check()
        latest_review = None
        if reviews:
            latest_review = {"trade_date": reviews[0]["trade_date"], "summary": reviews[0].get("summary")}
        latest_for_date = signals[0]["trade_date"] if signals else None
        today_signals = [s for s in signals if s["trade_date"] == latest_for_date] if latest_for_date else []
        return {
            "generated_at": C.now_iso(),
            "market": {
                "data_status": ov.get("data_status"),
                "ready_for_advice": ov.get("ready_for_advice"),
                "session": ov.get("session"),
                "today": ov.get("today"),
                "trading_date": ov.get("trading_date"),
                "latest_daily_date": ov.get("latest_daily_date"),
                "sources": ov.get("sources"),
                "domestic": ov.get("domestic"),
                "global": ov.get("global"),
                "news": (ov.get("news") or [])[:4],
                "macro_events": (ov.get("macro_events") or [])[:4],
                "warnings": ov.get("warnings"),
                "not_ready_reasons": ov.get("not_ready_reasons"),
            },
            "account": acct,
            "positions": pos_views,
            "signals": today_signals,
            "advice_snapshot": adv_snap.get("payload") if adv_snap else None,
            "latest_review": latest_review,
            "health": {
                "status": health.get("status"),
                "version": health.get("version"),
                "risk_rules": health.get("risk_rules"),
                "llm": health.get("llm"),
                "warnings": health.get("warnings"),
            },
        }

    # ---------- Market ----------
    @app.get("/api/market/overview")
    def market_overview():
        return MQ.get_market_overview()

    @app.post("/api/market/refresh")
    def market_refresh(body: Optional[RefreshBody] = None):
        body = body or RefreshBody()
        periods = tuple(body.periods) if body.periods else ("daily",)
        return MD.refresh_market(roots=body.roots, periods=periods)

    @app.post("/api/intel/refresh")
    def intel_refresh():
        return INTEL.refresh_intel()

    @app.get("/api/scan")
    def scan():
        with D.connect() as conn:
            return SCREEN.screen_universe(conn)

    @app.get("/api/research/{root}")
    def research(root: str):
        return ADVISOR.research_symbol(root)

    # ---------- Advice ----------
    @app.get("/api/advice")
    def advice():
        with D.connect() as conn:
            snap = D.load_snapshot(conn, "advice_latest")
            signals = SM.list_signals(conn, limit=100)
        return {"advice": snap.get("payload") if snap else None, "signals": signals}

    @app.post("/api/advice/generate")
    def advice_generate():
        return ADVISOR.generate_trade_recommendations()

    # ---------- Risk / portfolio / ledger ----------
    @app.get("/api/risk")
    def risk_center():
        rules = C.load_rules()
        with D.connect() as conn:
            acct = RISK.account_state(conn, rules)
            integrity = RISK.rules_integrity()
            advice_snap = D.load_snapshot(conn, "advice_latest")
        return {
            "integrity": integrity,
            "account": acct,
            "thresholds": {
                "max_risk_per_trade_pct": rules["risk"]["max_risk_per_trade_pct"],
                "max_total_margin_pct": rules["risk"]["max_total_margin_pct"],
                "max_symbols_per_sector": rules["risk"]["max_symbols_per_sector"],
                "daily_drawdown_circuit_pct": rules["risk"]["daily_drawdown_circuit_pct"],
                "liquidity": rules["liquidity"],
                "stops": rules["stops"],
            },
            "advice_risk": ((advice_snap or {}).get("payload") or {}).get("risk_check"),
        }

    @app.get("/api/portfolio")
    def portfolio():
        return LEDGER.positions_summary()

    @app.get("/api/ledger")
    def ledger():
        return LEDGER.ledger_report()

    @app.post("/api/ledger/manual")
    def ledger_manual(body: ManualBody):
        if body.parsed:
            parsed = body.parsed
        elif body.message:
            with D.connect() as conn:
                positions = RISK.open_positions(conn)
            parsed = PARSER.parse_trade_message(body.message, positions=positions)
        else:
            raise HTTPException(status_code=400, detail="需要 message 或 parsed")
        return LEDGER.record_manual_trade(parsed, client_msg_id=body.client_msg_id)

    # ---------- Reviews / context ----------
    @app.get("/api/reviews")
    def reviews():
        return {"items": DR.list_reviews(), "latest_context": CTX.load_context(C.today_str())}

    @app.get("/api/reviews/{date}")
    def review_detail(date: str):
        doc = DR.get_review(date)
        if not doc:
            raise HTTPException(status_code=404, detail="未找到该日期复盘")
        return doc

    @app.post("/api/reviews/run")
    def review_run(body: Optional[ReviewBody] = None):
        body = body or ReviewBody()
        return DR.run_daily_review(date=body.date)

    @app.get("/api/context/{for_date}")
    def context_detail(for_date: str):
        ctx = CTX.load_context(for_date)
        if not ctx:
            ctx = CTX.build_next_day_context(for_date, persist=True)
        return ctx

    # ---------- System ----------
    @app.get("/api/system")
    def system():
        h = HC.health_check()
        with D.connect() as conn:
            audit = AUDIT.list_audit(conn, limit=50)
            audit_verify = AUDIT.verify_audit_chain(conn)
        return {
            "health": h,
            "jobs": SCH.job_status(limit=20),
            "audit": audit,
            "audit_chain": audit_verify,
            "config": {
                "data_root": str(C.data_dir()),
                "db_path": str(C.db_path()),
                "risk_rules": str(C.rules_path()),
                "llm": LLM.status(),
            },
            "disclaimer": "系统不包含任何实盘自动下单接口；所有真实委托由账户持有人人工完成。",
        }

    # ---------- frontend static ----------
    @app.get("/")
    def root():
        idx = FRONTEND_DIR / "index.html"
        if idx.exists():
            return FileResponse(str(idx))
        return JSONResponse({"message": "TowerClaw V2.0 API", "docs": "/docs", "frontend": "missing"})

    @app.get("/{asset_path:path}")
    def static_files(asset_path: str):
        if asset_path.startswith("api/") or asset_path in ("docs", "openapi.json", "redoc"):
            raise HTTPException(status_code=404)
        p = (FRONTEND_DIR / asset_path).resolve()
        if str(p).startswith(str(FRONTEND_DIR.resolve())) and p.exists() and p.is_file():
            return FileResponse(str(p))
        idx = FRONTEND_DIR / "index.html"
        if idx.exists():
            return FileResponse(str(idx))
        raise HTTPException(status_code=404)

    return app


app = create_app()


def main():
    import uvicorn

    port = int(C.env("PORT", "8010") or 8010)
    uvicorn.run("futures_ai.api:app", host="127.0.0.1", port=port, reload=False)


if __name__ == "__main__":
    main()
