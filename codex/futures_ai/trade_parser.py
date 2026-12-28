"""Natural-language parser for manual trade declarations.

Deterministic regex/number parsing. Never guesses a missing key field: if a
required field cannot be determined uniquely it returns a clarification question.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from . import common as U
from . import config as C

FULLWIDTH = str.maketrans("０１２３４５６７８９，。：；＠（）　", "0123456789,.:;@() ")

CN_NUM = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

ALIASES = {
    "螺纹钢": "RB", "螺纹": "RB", "热轧卷板": "HC", "热卷": "HC", "铁矿石": "I", "铁矿": "I",
    "焦炭": "J", "焦煤": "JM", "硅铁": "SF", "锰硅": "SM", "玻璃": "FG", "原木": "LG",
    "沪铜": "CU", "铜": "CU", "沪铝": "AL", "铝": "AL", "沪锌": "ZN", "锌": "ZN", "沪铅": "PB", "铅": "PB",
    "沪镍": "NI", "镍": "NI", "沪锡": "SN", "锡": "SN", "氧化铝": "AO", "国际铜": "BC",
    "黄金": "AU", "白银": "AG", "不锈钢": "SS", "原油": "SC", "燃料油": "FU", "燃油": "FU",
    "沥青": "BU", "天然橡胶": "RU", "橡胶": "RU", "20号胶": "NR", "丁二烯橡胶": "BR",
    "PTA": "TA", "甲醇": "MA", "乙二醇": "EG", "苯乙烯": "EB", "液化石油气": "PG",
    "PVC": "V", "塑料": "L", "聚丙烯": "PP", "纯碱": "SA", "尿素": "UR", "烧碱": "SH",
    "对二甲苯": "PX", "瓶片": "PR", "短纤": "PF", "纸浆": "SP", "集运指数": "EC",
    "豆一": "A", "豆二": "B", "豆粕": "M", "豆油": "Y", "棕榈油": "P", "棕榈": "P",
    "玉米": "C", "淀粉": "CS", "玉米淀粉": "CS", "鸡蛋": "JD", "生猪": "LH",
    "菜油": "OI", "菜粕": "RM", "白糖": "SR", "棉花": "CF", "棉纱": "CY", "苹果": "AP",
    "红枣": "CJ", "花生": "PK", "工业硅": "SI", "碳酸锂": "LC", "多晶硅": "PS", "氢氧化锂": "LI",
}


def cn_int(token: str) -> Optional[int]:
    token = token.strip()
    if not token:
        return None
    if token.isdigit():
        return int(token)
    if token == "十":
        return 10
    if "十" in token:
        left, _, right = token.partition("十")
        tens = CN_NUM.get(left, 1) if left else 1
        ones = CN_NUM.get(right, 0) if right else 0
        return tens * 10 + ones
    if len(token) == 1 and token in CN_NUM:
        return CN_NUM[token]
    return None


NUM_TOKEN = r"(?:\d+(?:\.\d+)?|[零一二两三四五六七八九十]+)"


def _normalize(text: str) -> str:
    return text.translate(FULLWIDTH).strip()


def _detect_action(text: str) -> str:
    if "止损" in text and any(k in text for k in ("调整", "调到", "改到", "改为", "移动", "上移", "下移", "设到", "设在", "放到", "放在", "修改", "更新", "止损到")):
        return "ADJUST_STOP"
    if any(k in text for k in ("平仓", "平掉", "平了", "清仓", "平多", "平空", "全部平", "止盈", "减仓")):
        return "CLOSE"
    if any(k in text for k in ("加仓", "补仓", "又加", "再加", "加了")):
        return "ADD"
    if any(k in text for k in ("开仓", "开了", "开多", "开空", "买入", "卖出", "买多", "卖空", "做多", "做空", "买了", "卖了", "建仓", "进场")):
        return "OPEN"
    if any(k in text for k in ("持仓", "持有什么", "仓位")) and any(k in text for k in ("查看", "现在", "我的", "情况", "多少", "?")) and not any(k in text for k in ("开", "平", "买", "卖", "加", "止损")):
        return "QUERY_POSITIONS"
    if any(k in text for k in ("权益", "资金", "盈亏", "账户")):
        return "QUERY_EQUITY"
    if any(k in text for k in ("持仓", "我的仓位")):
        return "QUERY_POSITIONS"
    return "UNKNOWN"


def _detect_direction(text: str) -> Optional[str]:
    long_k = ("多单", "做多", "开多", "买多", "平多", "多头", "买入", "买了")
    short_k = ("空单", "做空", "开空", "卖空", "平空", "空头", "卖出", "卖了")
    is_long = any(k in text for k in long_k)
    is_short = any(k in text for k in short_k)
    if is_long and not is_short:
        return "LONG"
    if is_short and not is_long:
        return "SHORT"
    if is_long and is_short:
        return None
    if "多" in text and "空" not in text:
        return "LONG"
    if "空" in text and "多" not in text:
        return "SHORT"
    return None


def _detect_symbol(text: str, pmap: Dict[str, Any]) -> Dict[str, Any]:
    m = re.search(r"(?<![A-Za-z])([A-Za-z]{1,2})\s*(\d{3,4})(?![0-9])", text)
    if m:
        root = m.group(1).upper()
        if root in pmap:
            return {"root": root, "contract": (m.group(1) + m.group(2)).upper(), "ambiguous": False}
    upper = text.upper()
    # literal root tokens first (longest root names like 'RM' before 'M')
    for root in sorted(pmap.keys(), key=len, reverse=True):
        if re.search(r"(?<![A-Za-z])%s(?![A-Za-z])" % re.escape(root.upper()), upper):
            return {"root": root, "contract": None, "ambiguous": False}
    # Chinese aliases (longest first)
    for alias in sorted(ALIASES.keys(), key=len, reverse=True):
        if alias in text:
            root = ALIASES[alias]
            if root in pmap:
                return {"root": root, "contract": None, "ambiguous": False}
    # product full names
    for root, meta in pmap.items():
        name = meta.get("name") or ""
        if name and name in text:
            return {"root": root, "contract": None, "ambiguous": False}
    return {"root": None, "contract": None, "ambiguous": False}


def _strip_dates_times(text: str) -> str:
    t = re.sub(r"\d{4}[-/年]\d{1,2}[-/月]\d{1,2}日?", " ", text)
    t = re.sub(r"\d{1,2}:\d{2}", " ", t)
    return t


def _extract_lots(text: str, action: str) -> Optional[int]:
    cleaned = _strip_dates_times(text)
    if action in ("CLOSE",):
        m = re.search(r"(?:平掉|平仓|减仓|平)\s*%s\s*手" % NUM_TOKEN, cleaned)
        if m:
            return cn_int(m.group(1))
        m = re.search(r"%s\s*手里面平掉?\s*%s\s*手" % (NUM_TOKEN, NUM_TOKEN), cleaned)
        if m:
            return cn_int(m.group(2))
    m = re.search(r"%s\s*手" % NUM_TOKEN, cleaned)
    if m:
        return cn_int(m.group(1))
    return None


def _extract_price(text: str, action: str) -> Optional[float]:
    cleaned = _strip_dates_times(text)
    cleaned = re.sub(r"%s\s*手" % NUM_TOKEN, " ", cleaned)
    if action == "ADJUST_STOP":
        m = re.search(r"(?:调到|调整到|改到|改为|设到|设在|放到|放在|移动(?:到|至)?|上移到?|下移到?|止损(?:价)?(?:为|到|在)?)\s*([0-9]+(?:\.[0-9]+)?)", cleaned)
        if m:
            return float(m.group(1))
    m = re.search(r"(?:价格|价位|成交价|成交价格|开仓价|开仓价格|平仓价|平仓价格|均价|@|以|在)\s*([0-9]+(?:\.[0-9]+)?)", cleaned)
    if m:
        return float(m.group(1))
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(?:元|块)?\s*(?:价格|价位|开仓|平仓|成交)", cleaned)
    if m:
        return float(m.group(1))
    nums = re.findall(r"[0-9]+(?:\.[0-9]+)?", cleaned)
    if len(nums) == 1:
        return float(nums[0])
    # prefer a number with decimal or larger than plausible lot count
    if nums:
        cand = [float(x) for x in nums if float(x) >= 10 or "." in x]
        if len(cand) == 1:
            return cand[0]
    return None


def _extract_trade_time(text: str, now: Optional[datetime] = None) -> str:
    now = now or C.now()
    base = now
    if "前天" in text:
        base = now - timedelta(days=2)
    elif "昨天" in text or "昨日" in text:
        base = now - timedelta(days=1)
    d_m = re.search(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})日?", text)
    t_m = re.search(r"(\d{1,2}):(\d{2})", text)
    if d_m:
        y, mo, d = int(d_m.group(1)), int(d_m.group(2)), int(d_m.group(3))
        hh = int(t_m.group(1)) if t_m else now.hour
        mm = int(t_m.group(2)) if t_m else now.minute
        dt = datetime(y, mo, d, hh, mm, tzinfo=C.CN_TZ)
    elif t_m:
        dt = base.replace(hour=int(t_m.group(1)), minute=int(t_m.group(2)), second=0, microsecond=0)
    else:
        dt = base
    return dt.strftime("%Y-%m-%dT%H:%M:%S+08:00")


def parse_trade_message(
    text: str,
    positions: Optional[List[Dict[str, Any]]] = None,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    raw = (text or "").strip()
    norm = _normalize(raw)
    pmap = C.product_map()
    action = _detect_action(norm)
    base: Dict[str, Any] = {
        "raw_text": raw, "action": action, "symbol": None, "root": None, "contract": None,
        "direction": None, "lots": None, "price": None, "stop_loss": None, "take_profit": None,
        "trade_time": None, "trade_date": None, "missing": [], "question": None,
        "target_position_id": None, "ok": False,
    }
    if action == "UNKNOWN":
        base["question"] = "未识别交易指令。请说明品种、方向、手数与价格，例如：我在 3800 价格开了 2 手 RB 多单。"
        return base
    if action in ("QUERY_POSITIONS", "QUERY_EQUITY"):
        base["ok"] = True
        return base

    positions = positions or []
    sym = _detect_symbol(norm, pmap)
    direction = _detect_direction(norm)
    lots = _extract_lots(norm, action)
    price = _extract_price(norm, action)
    trade_time = _extract_trade_time(norm, now)
    base["trade_time"] = trade_time
    base["trade_date"] = trade_time[:10]

    missing: List[str] = []

    if action in ("OPEN", "ADD"):
        if action == "ADD" and (not sym["root"] or not direction):
            cand = _match_positions(positions, sym["root"], direction)
            if len(cand) == 1:
                pos = cand[0]
                if not sym["root"]:
                    sym = {"root": pos.get("root") or U.root_from_symbol(pos.get("symbol", "")),
                           "contract": pos.get("contract") or pos.get("symbol"), "ambiguous": False}
                if not direction:
                    direction = str(pos.get("direction") or "").upper() or None
        if not sym["root"]:
            missing.append("品种")
        if not direction:
            missing.append("方向(多/空)")
        if lots is None or lots <= 0:
            missing.append("手数")
        if price is None or price <= 0:
            missing.append("成交价格")
        base.update({"root": sym["root"], "symbol": sym["root"] or sym["contract"], "contract": sym["contract"],
                     "direction": direction, "lots": lots, "price": price})
    elif action in ("CLOSE", "ADJUST_STOP"):
        target = _match_positions(positions, sym["root"], direction)
        if sym["root"]:
            if target is None:
                base["question"] = "未找到 %s 的未平仓持仓，请核对品种或先查看持仓。" % sym["root"]
                return base
        else:
            if len(positions) == 0:
                base["question"] = "当前没有未平仓持仓，无法执行。"
                return base
            if len(target or []) == 1:
                target = target
            elif len(target or []) > 1:
                base["question"] = "存在多个匹配持仓，请说明要操作的品种与方向（多/空）。"
                return base
            elif len(positions) == 1:
                target = positions
            else:
                base["question"] = "请说明要操作的品种和方向（多/空）。"
                return base
        if not target:
            base["question"] = "未找到匹配的未平仓持仓，请核对品种/方向。"
            return base
        pos = target[0]
        base.update({
            "root": pos.get("root"), "symbol": pos.get("symbol"), "contract": pos.get("contract") or pos.get("symbol"),
            "direction": pos.get("direction"), "target_position_id": pos.get("id"),
        })
        if action == "ADJUST_STOP":
            if price is None or price <= 0:
                missing.append("新的止损价格")
            base["stop_loss"] = price
            base["price"] = None
        else:
            if direction and pos.get("direction") != direction:
                base["question"] = "方向与持仓不一致：持仓为 %s，请确认平仓方向。" % pos.get("direction")
                return base
            if price is None or price <= 0:
                missing.append("平仓价格")
            if lots is not None:
                if lots <= 0:
                    missing.append("有效手数")
                elif lots > int(pos.get("lots") or 0):
                    base["question"] = "平仓手数 %d 超过持仓 %d 手，请确认。" % (lots, int(pos.get("lots") or 0))
                    return base
            base.update({"direction": pos.get("direction"), "lots": lots, "price": price})
    else:
        base["question"] = "未识别交易指令。"
        return base

    base["missing"] = missing
    if missing:
        base["question"] = "请补充：%s。" % "、".join(missing)
        base["ok"] = False
        return base
    base["ok"] = True
    return base


def _match_positions(positions: List[Dict[str, Any]], root: Optional[str], direction: Optional[str]) -> Optional[List[Dict[str, Any]]]:
    out = []
    for p in positions:
        if str(p.get("status", "OPEN")).upper() != "OPEN":
            continue
        if root and (p.get("root") or U.root_from_symbol(p.get("symbol", ""))).upper() != root:
            continue
        if direction and str(p.get("direction", "")).upper() != direction:
            continue
        out.append(p)
    return out
