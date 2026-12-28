"""Shared deterministic helpers (symbols, dates, JSON, hashing)."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import config as C

CONTRACT_RE = re.compile(r"^([A-Za-z]{1,2})(\d{3,4})$")


def safe_float(x: Any) -> Optional[float]:
    try:
        if x is None:
            return None
        v = float(x)
        if math.isnan(v) or math.isinf(v):
            return None
        return v
    except Exception:
        return None


def round_or_none(x: Optional[float], nd: int = 4) -> Optional[float]:
    if x is None:
        return None
    return round(float(x), nd)


def json_default(o: Any) -> Any:
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    if hasattr(o, "item"):
        try:
            return o.item()
        except Exception:
            pass
    return str(o)


def to_jsonable(obj: Any) -> Any:
    return json.loads(json.dumps(obj, ensure_ascii=False, default=json_default))


def save_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(to_jsonable(obj), f, ensure_ascii=False, indent=2, default=json_default)
        f.write("\n")
    os.replace(tmp, path)


def load_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def root_from_symbol(symbol: str) -> str:
    s = (symbol or "").strip().upper()
    m = CONTRACT_RE.match(s)
    if m:
        return m.group(1)
    if s.endswith("0") and len(s) > 1:
        return s[:-1]
    letters = "".join(ch for ch in s if ch.isalpha())
    return letters


def main_symbol(root: str) -> str:
    return "%s0" % root.upper()


def is_contract_code(symbol: str) -> bool:
    return bool(CONTRACT_RE.match((symbol or "").strip().upper()))


def next_trading_day(date_str: str) -> str:
    d = datetime.strptime(date_str[:10], "%Y-%m-%d").date() + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.isoformat()


def prev_trading_day(date_str: str) -> str:
    d = datetime.strptime(date_str[:10], "%Y-%m-%d").date() - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.isoformat()


def delivery_date_from_contract(contract: str) -> Optional[date]:
    m = CONTRACT_RE.match((contract or "").strip().upper())
    if not m:
        digits = "".join(ch for ch in (contract or "") if ch.isdigit())
        if len(digits) < 4:
            return None
        digits = digits[-4:]
    else:
        digits = m.group(2)
    yy = int(digits[-4:-2])
    mm = int(digits[-2:])
    if not (1 <= mm <= 12):
        return None
    try:
        return date(2000 + yy, mm, 15)
    except ValueError:
        return None


FX_A_USD = None  # placeholder for readability


def fmt(x: Optional[float], nd: int = 2, dash: str = "—") -> str:
    if x is None:
        return dash
    return f"{float(x):.{nd}f}"


def trading_session(dt: Optional[datetime] = None) -> Dict[str, Any]:
    """Classify China futures session (Asia/Shanghai) deterministically."""
    dt = dt or C.now()
    hhmm = dt.hour * 100 + dt.minute
    weekday = dt.weekday()
    is_weekday = weekday < 5
    label = "休市"
    active = False
    if is_weekday and (900 <= hhmm <= 1130 or 1330 <= hhmm <= 1500):
        label = "日盘"
        active = True
    elif (weekday < 5 and hhmm >= 2100) or (weekday in (1, 2, 3, 4, 5) and hhmm <= 230):
        label = "夜盘"
        active = True
    return {"code": "day" if label == "日盘" else "night" if label == "夜盘" else "closed", "label": label, "active": active}
