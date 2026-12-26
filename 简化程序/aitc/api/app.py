"""FastAPI app: JSON API + live web workbench."""
from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..audit import verify_audit_chain
from ..budget import budget_status
from ..config import WEB_DIR, load_runtime, model_mode
from ..db import connect_initialized
from ..market.scanner import scan_market
from ..marketdata import seed_reference, generate_bars
from ..paper.broker import compute_account_state, reconcile
from ..pipeline.orchestrator import run_daily_cycle
from ..review.service import generate_review
from ..safety import safety_check
from ..strategy.validation import run_comparison
from ..util import today_str
from .dashboard import build_dashboard

app = FastAPI(title="AITC V3.2", version="3.2.0")


class CommandRequest(BaseModel):
    action: str
    date: Optional[str] = None
    mode: Optional[str] = None
    instrument: Optional[str] = None
    kind: Optional[str] = None


def _conn():
    return connect_initialized()


@app.get("/api/health")
def health():
    runtime = load_runtime()
    conn = _conn()
    try:
        ok = conn.execute("SELECT 1").fetchone() is not None
        return {
            "status": "ok" if ok else "degraded",
            "version": runtime["version"],
            "mode": model_mode(runtime),
            "env": "paper",
            "live_trading_enabled": False,
            "audit_chain_ok": verify_audit_chain(conn),
        }
    finally:
        conn.close()


@app.get("/api/dashboard")
def dashboard():
    runtime = load_runtime()
    conn = _conn()
    try:
        return build_dashboard(conn, runtime)
    finally:
        conn.close()


@app.get("/api/account")
def account():
    conn = _conn()
    try:
        return compute_account_state(conn)
    finally:
        conn.close()


@app.get("/api/budget")
def budget():
    conn = _conn()
    try:
        return budget_status(conn, load_runtime())
    finally:
        conn.close()


@app.get("/api/audit/verify")
def audit_verify():
    conn = _conn()
    try:
        return {"verified": verify_audit_chain(conn)}
    finally:
        conn.close()


@app.get("/api/safety")
def safety():
    conn = _conn()
    try:
        return safety_check(conn)
    finally:
        conn.close()


@app.post("/api/command")
def command(req: CommandRequest):
    runtime = load_runtime()
    conn = _conn()
    try:
        date = req.date or today_str()
        if req.action == "cycle":
            return run_daily_cycle(conn, date, mode=req.mode)
        if req.action == "review":
            return generate_review(conn, req.kind or "weekly", date, mode=req.mode)
        if req.action == "validate":
            return run_comparison(conn, req.instrument or "CU", store=True)
        if req.action == "scan":
            seed_reference(conn)
            generate_bars(conn, date)
            return {"scan": scan_market(conn)}
        if req.action == "reconcile":
            return reconcile(conn)
        raise HTTPException(status_code=400, detail=f"unknown action {req.action}")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        conn.close()


if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
