"""AppState: in-memory state + SQLite persistence for the V1.5 mock API.

All market data is mock/simulation only. Persistence is for the local
prototype (config, positions, orders, trades, watchlist, audit, emergency).
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from dataclasses import asdict
from typing import Dict, List, Optional

from backend.analysis.engine import analysis_for
from backend.core.config import CFG_RULES, Config, validate_config_value
from backend.core.models import Instrument, Position, Trade
from backend.data import mock
from backend.data import providers as data_providers
from backend.risk.exposure import account_summary, current_exposure
from backend.risk.plan import plan_for, round_to_tick
from backend.risk.rules import compute_rules

_CAMEL_TO_SNAKE = {
    "riskBudgetPct": "risk_budget_pct", "stopPct": "stop_pct", "maxMarginPct": "max_margin_pct",
    "maxContracts": "max_contracts", "maxTotalLots": "max_total_lots",
    "maxSingleLots": "max_single_lots", "sectorCapPct": "sector_cap_pct",
    "brokerBuffer": "broker_buffer", "feeRate": "fee_rate", "slippageRate": "slippage_rate",
}


def now_hms() -> str:
    return time.strftime("%H:%M:%S")


class ApiError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class AppState:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

        # static mock market data (not persisted)
        self.instruments: Dict[str, Instrument] = mock.instruments()
        self.fundamentals = mock.fundamentals()
        self.flow = dict(mock.flow)
        self.news = mock.news_items()
        self.globals = mock.globals_()
        self.equity_curve = mock.equity_curve()
        self.predictions = mock.predictions()

        # market data provider + refresh metadata
        self.market_provider = data_providers.EastmoneyProvider()
        self.market_meta = {
            "provider": "mock", "status": "模拟", "last_refresh": None,
            "updated": 0, "missing": [],
            "note": "尚未刷新真实行情，当前为模拟数据",
        }

        # mutable state (persisted)
        self.config = Config()
        self.emergency = False
        self.positions: List[Position] = []
        self.orders: List[dict] = []
        self.trades: List[Trade] = []
        self.watchlist: List[dict] = []
        self.audit_log: List[dict] = []
        self._load_or_seed()

    # ---------- schema / load / save ----------
    def _init_schema(self):
        c = self.conn
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS positions (
              id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT, contract TEXT, name TEXT,
              dir TEXT, lots INTEGER, open_price REAL, price REAL, mult INTEGER, stop REAL);
            CREATE TABLE IF NOT EXISTS orders (
              id TEXT PRIMARY KEY, time TEXT, code TEXT, name TEXT, dir TEXT, type TEXT,
              lots INTEGER, price REAL, status TEXT, note TEXT, fee REAL);
            CREATE TABLE IF NOT EXISTS trades (
              id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, code TEXT, name TEXT,
              dir TEXT, lots INTEGER, open_price REAL, close_price REAL, pnl REAL);
            CREATE TABLE IF NOT EXISTS watchlist (
              code TEXT PRIMARY KEY, entry REAL, stop REAL, target REAL, lots INTEGER, status TEXT);
            CREATE TABLE IF NOT EXISTS audit (
              id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT, action TEXT, detail TEXT);
            """
        )
        c.commit()

    def _get_setting(self, key: str) -> Optional[str]:
        row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def _set_setting(self, key: str, value: str):
        self.conn.execute(
            "INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    def _load_or_seed(self):
        with self.lock:
            cfg_raw = self._get_setting("config")
            if cfg_raw:
                try:
                    self.config = Config(**json.loads(cfg_raw))
                except Exception:
                    self.config = Config()
            em_raw = self._get_setting("emergency")
            self.emergency = bool(json.loads(em_raw)) if em_raw else False
            mm_raw = self._get_setting("market_meta")
            if mm_raw:
                try:
                    self.market_meta = json.loads(mm_raw)
                except Exception:
                    pass

            seeded = self._get_setting("seeded")
            if not seeded:
                self.positions = mock.positions()
                self.orders = [dict(o, id="seed-%d" % i) for i, o in enumerate(mock.orders())]
                self.trades = mock.trades()
                self.watchlist = []
                self._write_positions()
                self._write_orders()
                self._write_trades()
                self._set_setting("seeded", "1")
                self.conn.commit()
            else:
                self._read_all()
            self.audit_log = [
                {"time": r["time"], "action": r["action"], "detail": r["detail"]}
                for r in self.conn.execute("SELECT time,action,detail FROM audit ORDER BY id DESC LIMIT 60")
            ]

    def _read_all(self):
        self.positions = [
            Position(r["code"], r["contract"], r["name"], r["dir"], r["lots"],
                     r["open_price"], r["price"], r["mult"], r["stop"])
            for r in self.conn.execute("SELECT * FROM positions ORDER BY id")
        ]
        self.orders = [
            {"id": r["id"], "time": r["time"], "code": r["code"], "name": r["name"],
             "dir": r["dir"], "type": r["type"], "lots": r["lots"], "price": r["price"],
             "status": r["status"], "note": r["note"], "fee": r["fee"]}
            for r in self.conn.execute("SELECT * FROM orders ORDER BY rowid DESC")
        ]
        self.trades = [
            Trade(r["date"], r["code"], r["name"], r["dir"], r["lots"],
                  r["open_price"], r["close_price"], r["pnl"])
            for r in self.conn.execute("SELECT * FROM trades ORDER BY id")
        ]
        self.watchlist = [
            {"code": r["code"], "entry": r["entry"], "stop": r["stop"],
             "target": r["target"], "lots": r["lots"], "status": r["status"]}
            for r in self.conn.execute("SELECT * FROM watchlist ORDER BY code")
        ]

    def _write_positions(self):
        self.conn.execute("DELETE FROM positions")
        self.conn.executemany(
            "INSERT INTO positions(code,contract,name,dir,lots,open_price,price,mult,stop) VALUES(?,?,?,?,?,?,?,?,?)",
            [(p.code, p.contract, p.name, p.dir, p.lots, p.open, p.price, p.mult, p.stop) for p in self.positions],
        )

    def _write_orders(self):
        self.conn.execute("DELETE FROM orders")
        self.conn.executemany(
            "INSERT INTO orders(id,time,code,name,dir,type,lots,price,status,note,fee) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            [(o.get("id"), o.get("time"), o.get("code"), o.get("name"), o.get("dir"), o.get("type"),
              o.get("lots"), o.get("price"), o.get("status"), o.get("note"), o.get("fee", 0)) for o in self.orders],
        )

    def _write_trades(self):
        self.conn.execute("DELETE FROM trades")
        self.conn.executemany(
            "INSERT INTO trades(date,code,name,dir,lots,open_price,close_price,pnl) VALUES(?,?,?,?,?,?,?,?)",
            [(t.date, t.code, t.name, t.dir, t.lots, t.open, t.close, t.pnl) for t in self.trades],
        )

    def _write_watchlist(self):
        self.conn.execute("DELETE FROM watchlist")
        self.conn.executemany(
            "INSERT INTO watchlist(code,entry,stop,target,lots,status) VALUES(?,?,?,?,?,?)",
            [(w["code"], w["entry"], w["stop"], w["target"], w["lots"], w.get("status", "观察中")) for w in self.watchlist],
        )

    def _audit(self, action: str, detail: str):
        self.conn.execute("INSERT INTO audit(time,action,detail) VALUES(?,?,?)", (now_hms(), action, detail))
        self.audit_log.insert(0, {"time": now_hms(), "action": action, "detail": detail})
        self.audit_log = self.audit_log[:60]

    # ---------- config ----------
    def get_config(self) -> dict:
        return asdict(self.config)

    def update_config(self, key: str, value) -> dict:
        key = _CAMEL_TO_SNAKE.get(key, key)
        if key not in CFG_RULES:
            raise ApiError("未知参数: %s" % key)
        ok, msg = validate_config_value(key, value)
        if not ok:
            raise ApiError("参数无效：" + msg)
        with self.lock:
            prev = getattr(self.config, key)
            if key in ("max_contracts", "max_total_lots", "max_single_lots"):
                value = int(value)
            else:
                value = float(value)
            setattr(self.config, key, value)
            self._set_setting("config", json.dumps(asdict(self.config)))
            self._audit("修改参数", "%s: %s → %s" % (key, prev, value))
            self.conn.commit()
        return self.get_config()

    # ---------- real market refresh (public quote provider) ----------
    def market_status(self) -> dict:
        return {
            "provider": getattr(self.market_provider, "name", "unknown"),
            "providers": data_providers.provider_status(),
            "meta": self.market_meta,
            "data_status": "真实行情（公开接口）" if self.market_meta.get("provider") == "eastmoney" and self.market_meta.get("status") in ("正常", "部分缺失") else "模拟",
            "note": "真实行情刷新后，价格 / 涨跌幅 / 期限价格使用真实主连行情；量化评分、基本面、资讯、全球市场仍为模拟 / 示例。",
        }

    def refresh_market(self) -> dict:
        with self.lock:
            started = now_hms()
            try:
                quotes = self.market_provider.fetch_quotes()
            except Exception as e:
                msg = str(e)[:120]
                self.market_meta = {
                    "provider": getattr(self.market_provider, "name", "unknown"),
                    "status": "异常", "last_refresh": started, "updated": 0,
                    "missing": [], "error": msg,
                    "note": "真实行情刷新失败；保留原有价格不变",
                }
                self._set_setting("market_meta", json.dumps(self.market_meta))
                self._audit("刷新行情", "失败: %s" % msg)
                self.conn.commit()
                return dict(self.market_meta, ok=False, count=0)

            updated = 0
            missing = []
            for code, inst in self.instruments.items():
                q = quotes.get(code)
                if not q:
                    missing.append(code)
                    continue
                inst.price = float(q["price"])
                inst.chg_pct = float(q["chg_pct"])
                updated += 1
            # update current price on positions
            for p in self.positions:
                inst = self.instruments.get(p.code)
                if inst:
                    p.price = inst.price
            self._write_positions()
            self.market_meta = {
                "provider": getattr(self.market_provider, "name", "unknown"),
                "status": "正常" if not missing else "部分缺失",
                "last_refresh": started, "updated": updated,
                "missing": missing, "error": "",
                "note": "真实公开行情接口（主连）；评分 / 基本面 / 资讯 / 全球仍为模拟或示例",
            }
            self._set_setting("market_meta", json.dumps(self.market_meta))
            self._audit("刷新行情", "%s 更新 %d/%d 品种（%s）" % (
                self.market_meta["provider"], updated, len(self.instruments), started))
            self.conn.commit()
            return dict(self.market_meta, ok=True, count=updated)

    # ---------- market data helpers ----------
    def instrument(self, code: str) -> Instrument:
        inst = self.instruments.get(code.upper())
        if not inst:
            raise ApiError("未知品种: %s" % code, 404)
        return inst

    def analysis(self, code: str) -> dict:
        inst = self.instrument(code)
        res = analysis_for(
            inst, self.config, self.fundamentals.get(inst.code),
            self.flow.get(inst.code, 0.0), self.news, self.globals,
        )
        return asdict(res)

    def plan(self, code: str) -> dict:
        inst = self.instrument(code)
        res = plan_for(inst, self.positions, self.instruments, self.config)
        return asdict(res)

    def exposure(self) -> dict:
        return asdict(current_exposure(self.positions, self.instruments, self.config))

    def account(self) -> dict:
        return asdict(account_summary(self.positions, self.trades, self.equity_curve))

    def risks(self) -> List[dict]:
        rules = compute_rules(
            self.positions, self.trades, self.instruments, self.config,
            self.equity_curve, self.emergency,
        )
        return [{"name": r.name, "current": r.current, "limit": r.limit, "status": r.status} for r in rules]

    def set_emergency(self, stop: bool) -> bool:
        with self.lock:
            self.emergency = bool(stop)
            self._set_setting("emergency", json.dumps(self.emergency))
            self._audit("人工紧急停止" if stop else "恢复交易", "触发并持久化" if stop else "人工确认恢复")
            self.conn.commit()
        return self.emergency

    # ---------- watchlist / orders / simulation ----------
    def add_watch(self, code: str) -> dict:
        inst = self.instrument(code)
        with self.lock:
            if self.emergency:
                raise ApiError("已紧急停止，禁止新开仓")
            pr = plan_for(inst, self.positions, self.instruments, self.config)
            if not pr.passed:
                raise ApiError("风控拦截：该品种不满足资金 / 风险约束（瓶颈：%s）" % pr.binding)
            an = analysis_for(inst, self.config, self.fundamentals.get(inst.code),
                              self.flow.get(inst.code, 0.0), self.news, self.globals)
            if an.direction == "neutral" or an.direction != inst.signal_dir:
                raise ApiError("AI 研判方向不明确或与量化初筛不一致，暂不加入观察池")
            if any(w["code"] == inst.code for w in self.watchlist):
                raise ApiError("%s 已在观察池中" % inst.code)
            item = {"code": inst.code, "entry": pr.plan.entry, "stop": pr.plan.stop,
                    "target": pr.plan.target1, "lots": pr.final_lots, "status": "观察中"}
            self.watchlist.append(item)
            self._write_watchlist()
            self._audit("加入观察池", "%s %s · %d 手 · 触发 %s / 止损 %s" % (
                inst.name, inst.code, pr.final_lots, pr.plan.entry, pr.plan.stop))
            self.conn.commit()
            return item

    def remove_watch(self, code: str) -> None:
        with self.lock:
            self.watchlist = [w for w in self.watchlist if w["code"] != code.upper()]
            self._write_watchlist()
            self.conn.commit()

    def watch_to_order(self, code: str) -> dict:
        code = code.upper()
        with self.lock:
            if self.emergency:
                raise ApiError("已紧急停止，禁止新开仓")
            w = next((w for w in self.watchlist if w["code"] == code), None)
            if not w:
                raise ApiError("观察池中没有该品种", 404)
            inst = self.instrument(code)
            oid = "ord-%d" % int(time.time() * 1000)
            order = {"id": oid, "time": now_hms(), "code": inst.code, "name": inst.name,
                     "dir": "buy" if inst.signal_dir == "long" else "sell", "type": "条件单",
                     "lots": w["lots"], "price": w["entry"], "status": "待撮合",
                     "note": "由观察池生成（演示委托 · 待撮合）", "fee": 0}
            self.orders.insert(0, order)
            self.save_orders()
            self.watchlist = [x for x in self.watchlist if x["code"] != code]
            self._write_watchlist()
            self._audit("生成演示委托", "%s %s · %d 手 · 待撮合" % (inst.name, inst.code, w["lots"]))
            self.conn.commit()
            return order

    def save_orders(self):
        self._write_orders()

    def cancel_order(self, order_id: str) -> dict:
        with self.lock:
            o = next((x for x in self.orders if x["id"] == order_id), None)
            if not o:
                raise ApiError("委托不存在", 404)
            if o["status"] not in ("待撮合", "监控中"):
                raise ApiError("当前状态不可撤单：%s" % o["status"])
            o["status"] = "已撤单"
            o["note"] = "人工撤单"
            self.save_orders()
            self._audit("撤单", "%s %s" % (o["name"], o["code"]))
            self.conn.commit()
            return o

    def run_sim(self) -> dict:
        with self.lock:
            if self.emergency:
                raise ApiError("已紧急停止，禁止撮合新开仓")
            handled = 0
            filled = 0
            for o in self.orders:
                if o["status"] != "待撮合":
                    continue
                inst = self.instrument(o["code"])
                pr = plan_for(inst, self.positions, self.instruments, self.config)
                if not pr.passed or o["lots"] > pr.final_lots:
                    o["status"] = "被风控拦截"
                    o["note"] = "撮合前风控复核：%s约束不足" % pr.binding
                    handled += 1
                    continue
                is_buy = o["dir"] == "buy"
                slip = inst.price * self.config.slippage_rate * (1 if is_buy else -1)
                fill = round_to_tick(o["price"] + slip, inst.tick)
                fee = round(fill * inst.mult * o["lots"] * self.config.fee_rate)
                stop = round_to_tick(fill * (1 - self.config.stop_pct / 100 if is_buy else 1 + self.config.stop_pct / 100), inst.tick)
                o["status"] = "已成交"
                o["price"] = fill
                o["fee"] = fee
                o["note"] = "演示撮合成交（含滑点）"
                self.positions.append(Position(
                    inst.code, inst.contract, inst.name, "long" if is_buy else "short",
                    o["lots"], fill, inst.price, inst.mult, stop,
                ))
                handled += 1
                filled += 1
            if handled:
                self.save_orders()
                self._write_positions()
                self._audit("演示撮合", "处理 %d 笔委托（本地模拟规则）" % handled)
                self.conn.commit()
            return {"handled": handled, "filled": filled}

    def check_stops(self) -> dict:
        with self.lock:
            if self.emergency:
                raise ApiError("已紧急停止，暂不支持自动止损检查")
            closed = 0
            remain: List[Position] = []
            for p in self.positions:
                hit = (p.price <= p.stop) if p.dir == "long" else (p.price >= p.stop)
                if hit:
                    exit_price = p.stop
                    pnl = ((exit_price - p.open) if p.dir == "long" else (p.open - exit_price)) * p.mult * p.lots
                    self.trades.append(Trade("12-25", p.code, p.name, p.dir, p.lots, p.open, exit_price, round(pnl)))
                    closed += 1
                else:
                    remain.append(p)
            if closed:
                self.positions = remain
                self._write_positions()
                self._write_trades()
                self._audit("止损检查", "%d 笔触发止损并平仓（演示）" % closed)
                self.conn.commit()
            return {"closed": closed}
