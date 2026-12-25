"""Mock dataset for V1.5 API demo. ALL data is simulation only (not real market data)."""
from __future__ import annotations

from typing import Dict, List

from backend.core.models import Fundamental, GlobalQuote, Instrument, NewsItem, Position, Trade

CONTRACT_MAP = {
    "RB": "RB2705", "CU": "CU2702", "I": "I2705", "SC": "SC2702", "JM": "JM2705",
    "SA": "SA2705", "MA": "MA2705", "M": "M2705", "AU": "AU2702", "AG": "AG2702",
    "J": "J2705", "TA": "TA2705", "P": "P2705", "HC": "HC2705", "SR": "SR2705",
    "AL": "AL2702", "FG": "FG2705", "Y": "Y2705", "ZN": "ZN2702", "CF": "CF2705",
    "RU": "RU2705", "NI": "NI2702", "IF": "IF2701", "AP": "AP2705", "LH": "LH2705",
    "T": "T2703",
}
TICK_MAP = {
    "RB": 1, "CU": 10, "I": 0.5, "SC": 0.1, "JM": 0.5, "SA": 1, "MA": 1, "M": 1,
    "AU": 0.02, "AG": 1, "J": 0.5, "TA": 2, "P": 2, "HC": 1, "SR": 1, "AL": 5,
    "FG": 1, "Y": 2, "ZN": 5, "CF": 5, "RU": 5, "NI": 10, "IF": 0.2, "AP": 1,
    "LH": 5, "T": 0.005,
}


def _trend(code: str, score: int) -> int:
    h = 2166136261
    for ch in code:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return max(30, min(98, score + (h % 25) - 12))


# code, name, exchange, sector, price, chg_pct, score, signal_dir, mult, margin_rate, tags
_RAW = [
    ("RB", "螺纹钢", "上期所", "黑色", 3524, 1.82, 86, "long", 10, 0.10, ["趋势启动", "放量突破"]),
    ("CU", "沪铜", "上期所", "有色", 74230, 0.94, 82, "long", 5, 0.10, ["趋势延续", "增仓上行"]),
    ("I", "铁矿石", "大商所", "黑色", 798.5, 2.31, 79, "long", 100, 0.12, ["放量突破"]),
    ("SC", "原油", "上期能源", "能化", 546.2, -1.64, 78, "short", 1000, 0.10, ["趋势延续"]),
    ("JM", "焦煤", "大商所", "黑色", 1348, 1.12, 75, "long", 60, 0.12, ["趋势启动"]),
    ("SA", "纯碱", "郑商所", "能化", 1426, -1.08, 73, "short", 20, 0.12, ["趋势延续", "增仓下行"]),
    ("MA", "甲醇", "郑商所", "能化", 2487, -0.83, 71, "short", 10, 0.10, ["趋势延续"]),
    ("M", "豆粕", "大商所", "农产品", 3021, 0.61, 70, "long", 10, 0.08, ["趋势启动"]),
    ("AU", "沪金", "上期所", "贵金属", 618.4, 0.56, 69, "long", 1000, 0.08, ["趋势延续"]),
    ("AG", "沪银", "上期所", "贵金属", 7812, 0.37, 67, "long", 15, 0.09, ["震荡偏强"]),
    ("J", "焦炭", "大商所", "黑色", 2015, 0.90, 66, "long", 100, 0.12, ["趋势启动"]),
    ("TA", "PTA", "郑商所", "能化", 5186, -0.74, 65, "short", 5, 0.10, ["趋势延续"]),
    ("P", "棕榈油", "大商所", "农产品", 9246, 1.05, 64, "long", 10, 0.09, ["放量突破"]),
    ("HC", "热卷", "上期所", "黑色", 3688, 1.24, 63, "long", 10, 0.10, ["趋势延续"]),
    ("SR", "白糖", "郑商所", "农产品", 6104, 0.28, 62, "long", 10, 0.09, ["震荡偏强"]),
    ("AL", "沪铝", "上期所", "有色", 20480, 0.42, 61, "long", 5, 0.10, ["趋势启动"]),
    ("FG", "玻璃", "郑商所", "能化", 1284, -0.93, 60, "short", 20, 0.12, ["趋势延续"]),
    ("Y", "豆油", "大商所", "农产品", 7922, 0.66, 59, "long", 10, 0.09, ["趋势启动"]),
    ("ZN", "沪锌", "上期所", "有色", 25130, -0.35, 57, "short", 5, 0.10, ["震荡偏弱"]),
    ("CF", "棉花", "郑商所", "农产品", 14265, 0.21, 56, "long", 5, 0.09, ["震荡偏强"]),
    ("RU", "橡胶", "上期所", "能化", 17480, 0.88, 55, "long", 10, 0.10, ["趋势启动"]),
    ("NI", "沪镍", "上期所", "有色", 127600, -0.67, 54, "short", 1, 0.12, ["高风险"]),
    ("IF", "沪深300", "中金所", "金融", 3982.4, 0.52, 53, "long", 300, 0.12, ["震荡"]),
    ("AP", "苹果", "郑商所", "农产品", 7860, -0.44, 51, "short", 10, 0.10, ["高风险"]),
    ("LH", "生猪", "大商所", "农产品", 13920, -0.52, 49, "short", 16, 0.12, ["高风险"]),
    ("T", "十债", "中金所", "金融", 106.35, -0.08, 48, "short", 10000, 0.02, ["高风险"]),
]


def instruments() -> Dict[str, Instrument]:
    out: Dict[str, Instrument] = {}
    for code, name, ex, sector, price, chg, score, sdir, mult, mr, tags in _RAW:
        out[code] = Instrument(
            code=code, name=name, exchange=ex, sector=sector, price=price,
            chg_pct=chg, score=score, signal_dir=sdir, mult=mult, margin_rate=mr,
            contract=CONTRACT_MAP.get(code, code + "2705"), tick=TICK_MAP.get(code, 1.0),
            trend=_trend(code, score), volume=10.0, tags=list(tags), is_main=True,
        )
    return out


def fundamentals() -> Dict[str, Fundamental]:
    return {
        "CU": Fundamental(18.4, "万吨", "连续三周去库", 1, "升水", "+320 元/吨", "86%", "偏紧"),
        "RB": Fundamental(412, "万吨", "去库放缓", 1, "贴水", "−40 元/吨", "78%", "中性"),
        "I": Fundamental(1.42, "亿吨", "港口去库", 1, "升水", "+18 元/吨", "81%", "偏紧"),
        "SC": Fundamental(0.52, "亿桶", "小幅累库", -1, "贴水", "−6 元/桶", "—", "偏松"),
        "SA": Fundamental(168, "万吨", "持续累库", -1, "贴水", "−25 元/吨", "82%", "偏松"),
        "M": Fundamental(96, "万吨", "去库", 1, "升水", "+45 元/吨", "—", "偏紧"),
        "AU": Fundamental(0.12, "万吨", "—", 0, "升水", "+2.1 元/克", "—", "中性"),
        "P": Fundamental(62, "万吨", "去库", 1, "升水", "+80 元/吨", "—", "偏紧"),
    }


flow: Dict[str, float] = {
    "CU": 6.8, "RB": 4.2, "I": 5.1, "SC": -3.9, "SA": -4.4, "MA": -2.6, "M": 2.1,
    "AU": 1.8, "AG": 1.2, "P": 3.0, "HC": 2.4, "J": 3.1, "JM": 2.8, "TA": -1.9,
    "SR": 0.9, "AL": 1.5, "FG": -2.2, "Y": 1.1, "ZN": -1.3, "CF": 0.4, "RU": 1.0,
    "NI": -1.8, "IF": 0.7, "AP": -1.0, "LH": -1.5, "T": -0.3,
}

# Minimal news items for analysis (codes / direction / impact)
_ANALYSIS_NEWS = [
    (["CU", "AL"], "down", "中"), (["CU"], "up", "中"), (["CU", "AU", "AG", "IF"], "down", "高"),
    (["RB", "I", "J", "HC"], "up", "高"), (["SC", "P", "MA", "TA"], "up", "中"),
    (["M", "Y", "P"], "down", "中"), (["SC", "TA", "MA"], "up", "中"),
    (["P", "Y"], "up", "中"), (["RB", "I", "SA"], "flat", "中"),
]


def news_items() -> List[NewsItem]:
    return [NewsItem(codes=c, direction=d, impact=i) for c, d, i in _ANALYSIS_NEWS]


# Full-ish news feed for /api/news (all example sources; mock)
NEWS_FEED = [
    {"id": 1, "t": "14:20", "date": "12-25", "src": "示例·海外通讯社", "region": "海外", "cat": "产业", "kind": "事实", "title": "智利铜矿工会达成薪资协议，供应扰动担忧缓解", "sum": "Codelco 与工会达成初步协议，罢工风险下降，海外铜价短线承压。", "codes": ["CU", "AL"], "dir": "down", "impact": "中", "horizon": "1–3 天", "conf": 92, "merged": 3},
    {"id": 2, "t": "13:45", "date": "12-25", "src": "示例·交易所公告", "region": "国内", "cat": "数据", "kind": "事实", "title": "交易所铜库存连续三周下降，单周去库 1.2 万吨", "sum": "交易所库存降至 4.8 万吨，现货升水走强，支撑铜价。", "codes": ["CU"], "dir": "up", "impact": "中", "horizon": "1–2 周", "conf": 98, "merged": 1},
    {"id": 3, "t": "11:30", "date": "12-25", "src": "示例·财经媒体", "region": "国内", "cat": "宏观", "kind": "事实", "title": "国内 11 月 PMI 超预期回升，黑色系情绪回暖", "sum": "制造业 PMI 重回扩张区间，基建需求预期改善，利好黑色系。", "codes": ["RB", "I", "J", "HC"], "dir": "up", "impact": "高", "horizon": "3–10 天", "conf": 95, "merged": 2},
    {"id": 4, "t": "10:15", "date": "12-25", "src": "示例·海外通讯社", "region": "海外", "cat": "宏观", "kind": "事实", "title": "美联储会议纪要偏鹰，美元指数走强", "sum": "纪要显示降息节奏或放缓，美元反弹，压制有色与贵金属。", "codes": ["CU", "AU", "AG", "IF"], "dir": "down", "impact": "高", "horizon": "1–2 周", "conf": 93, "merged": 4},
    {"id": 5, "t": "09:50", "date": "12-25", "src": "示例·产业机构", "region": "海外", "cat": "产业", "kind": "市场预期", "title": "市场预期 OPEC+ 将维持减产，油价短线反弹", "sum": "减产执行率维持高位，市场预期原油反弹带动能化情绪修复。", "codes": ["SC", "P", "MA", "TA"], "dir": "up", "impact": "中", "horizon": "3–10 天", "conf": 84, "merged": 1},
    {"id": 6, "t": "09:20", "date": "12-25", "src": "示例·国际机构", "region": "海外", "cat": "数据", "kind": "事实", "title": "机构下调美豆出口预估，CBOT 大豆收跌", "sum": "出口预期下调，豆类承压，拖累豆粕、豆油。", "codes": ["M", "Y", "P"], "dir": "down", "impact": "中", "horizon": "1–2 周", "conf": 94, "merged": 1},
    {"id": 7, "t": "08:40", "date": "12-25", "src": "示例·行业资讯", "region": "海外", "cat": "地缘", "kind": "传闻", "title": "红海航运扰动升级，欧线运价上行", "sum": "航线绕行推升运费，能化及集运成本抬升；消息尚待进一步确认。", "codes": ["SC", "TA", "MA"], "dir": "up", "impact": "中", "horizon": "1–3 天", "conf": 55, "merged": 2},
    {"id": 8, "t": "08:10", "date": "12-25", "src": "示例·交易所公告", "region": "国内", "cat": "产业", "kind": "AI 推断", "title": "部分产区干旱，机构推测新榨季白糖产量或下调", "sum": "主产区降雨偏少，AI 推断短期偏多，但缺乏官方产量确认。", "codes": ["SR"], "dir": "up", "impact": "低", "horizon": "2–4 周", "conf": 68, "merged": 1},
    {"id": 9, "t": "07:55", "date": "12-25", "src": "示例·交易所公告", "region": "国内", "cat": "政策", "kind": "事实", "title": "交易所调整螺纹钢部分合约保证金比例", "sum": "临近交割月合约保证金比例上调，短期资金成本上升。", "codes": ["RB", "HC"], "dir": "down", "impact": "低", "horizon": "1 周", "conf": 99, "merged": 1},
    {"id": 10, "t": "07:30", "date": "12-25", "src": "示例·海外通讯社", "region": "海外", "cat": "政策", "kind": "市场预期", "title": "市场预期印尼将提高棕榈油出口关税", "sum": "出口关税上调预期推升棕榈油价格，关注政策落地节奏。", "codes": ["P", "Y"], "dir": "up", "impact": "中", "horizon": "2–4 周", "conf": 72, "merged": 1},
    {"id": 11, "t": "07:00", "date": "12-25", "src": "示例·统计部门", "region": "国内", "cat": "数据", "kind": "事实", "title": "今日 09:30 将公布 11 月 CPI / PPI 数据", "sum": "市场预期 PPI 降幅收窄，关注对黑色、能化的情绪影响。", "codes": ["RB", "I", "SA"], "dir": "flat", "impact": "中", "horizon": "事件日", "conf": 99, "merged": 1},
]


def globals_() -> List[GlobalQuote]:
    return [
        GlobalQuote("LME-CU", "国际期货", 0.88, "CU"),
        GlobalQuote("HG", "国际期货", 0.74, "CU"),
        GlobalQuote("CL", "国际期货", -1.42, "SC"),
        GlobalQuote("ZS", "国际期货", -0.61, "M"),
        GlobalQuote("GC", "国际期货", 0.42, "AU"),
        GlobalQuote("DXY", "外汇", 0.31, "CU"),
        GlobalQuote("USD/CNH", "外汇", 0.12, "CU"),
        GlobalQuote("US10Y", "债券", 0.90, "IF"),
        GlobalQuote("SPX", "股指", 0.26, "IF"),
        GlobalQuote("IF", "股指", 0.52, "IF"),
    ]


def global_feed() -> List[dict]:
    meta = {
        "LME-CU": ("国际期货", "LME 3M 铜", 9685, "USD/吨", "3M 连续"),
        "HG": ("国际期货", "COMEX 铜", 4.42, "USD/磅", "主力"),
        "CL": ("国际期货", "WTI 原油", 70.3, "USD/桶", "主力"),
        "ZS": ("国际期货", "CBOT 大豆", 1024, "美分/蒲", "主力"),
        "GC": ("国际期货", "COMEX 黄金", 2684, "USD/盎司", "主力"),
        "DXY": ("外汇", "美元指数", 106.8, "指数", "—"),
        "USD/CNH": ("外汇", "离岸人民币", 7.284, "CNY", "即期"),
        "US10Y": ("债券", "美债 10Y 收益率", 4.42, "%", "收益率"),
        "SPX": ("股指", "标普 500", 5982, "点", "指数"),
        "IF": ("股指", "沪深 300", 3982.4, "CNY 点", "指数"),
    }
    rows = []
    for g in globals_():
        grp, name, price, ccy, unit = meta[g.code]
        rows.append({"code": g.code, "group": grp, "name": name, "price": price,
                     "chg_pct": g.chg_pct, "link": g.link, "ccy": ccy, "unit": unit})
    return rows


def positions() -> List[Position]:
    return [
        Position("RB", "RB2705", "螺纹钢", "long", 1, 3480, 3524, 10, 3418),
        Position("M", "M2705", "豆粕", "long", 1, 2990, 3021, 10, 2936),
        Position("SA", "SA2705", "纯碱", "short", 1, 1450, 1426, 20, 1476),
        Position("HC", "HC2705", "热卷", "long", 1, 3650, 3688, 10, 3584),
    ]


def orders() -> List[dict]:
    return [
        {"time": "14:12", "code": "RB", "name": "螺纹钢", "dir": "buy", "type": "条件单", "lots": 1, "price": 3518, "status": "已触发", "note": "回调企稳入场", "fee": 7},
        {"time": "13:55", "code": "CU", "name": "沪铜", "dir": "buy", "type": "条件单", "lots": 1, "price": 73750, "status": "监控中", "note": "等待回踩确认", "fee": 0},
        {"time": "11:02", "code": "SA", "name": "纯碱", "dir": "sell", "type": "限价", "lots": 1, "price": 1450, "status": "已成交", "note": "破位做空", "fee": 8},
        {"time": "10:30", "code": "SC", "name": "原油", "dir": "sell", "type": "条件单", "lots": 1, "price": 551.0, "status": "已撤销", "note": "资金不足自动拦截", "fee": 0},
        {"time": "09:45", "code": "I", "name": "铁矿石", "dir": "buy", "type": "市价", "lots": 1, "price": 798.5, "status": "被风控拦截", "note": "单手风险超预算", "fee": 0},
    ]


def trades() -> List[Trade]:
    return [
        Trade("12-25", "RB", "螺纹钢", "long", 1, 3440, 3502, 620),
        Trade("12-25", "MA", "甲醇", "short", 1, 2530, 2487, 430),
        Trade("12-24", "M", "豆粕", "long", 1, 2960, 2931, -290),
        Trade("12-23", "SA", "纯碱", "short", 1, 1408, 1432, -480),
        Trade("12-22", "P", "棕榈油", "long", 1, 9080, 9205, 1250),
        Trade("12-20", "SR", "白糖", "long", 1, 6060, 6110, 500),
        Trade("12-19", "HC", "热卷", "long", 1, 3620, 3602, -180),
    ]


def equity_curve() -> List[float]:
    return [50000, 50500, 49800, 51000, 51500, 53200, 53460]


def predictions() -> List[dict]:
    return [
        {"date": "12-24", "code": "CU", "name": "沪铜", "dir": "long", "horizon": "3–10 天", "conf": "中高", "entry": 73500, "actual": 74230, "status": "已验证", "correct": True, "note": "回踩未破，延续上行"},
        {"date": "12-22", "code": "RB", "name": "螺纹钢", "dir": "long", "horizon": "3–10 天", "conf": "中高", "entry": 3440, "actual": 3524, "status": "已验证", "correct": True, "note": "突破确认，趋势启动"},
        {"date": "12-20", "code": "SA", "name": "纯碱", "dir": "short", "horizon": "3–10 天", "conf": "中", "entry": 1440, "actual": 1426, "status": "已验证", "correct": True, "note": "破位下行"},
        {"date": "12-18", "code": "M", "name": "豆粕", "dir": "long", "horizon": "3–10 天", "conf": "中", "entry": 2995, "actual": 3021, "status": "已验证", "correct": True, "note": "温和上行"},
        {"date": "12-17", "code": "MA", "name": "甲醇", "dir": "long", "horizon": "3–10 天", "conf": "中", "entry": 2520, "actual": 2487, "status": "已验证", "correct": False, "note": "判断偏差，已止损"},
        {"date": "12-15", "code": "P", "name": "棕榈油", "dir": "long", "horizon": "3–10 天", "conf": "中", "entry": 9080, "actual": 9246, "status": "已验证", "correct": True, "note": "政策预期推动"},
        {"date": "12-25", "code": "CU", "name": "沪铜", "dir": "long", "horizon": "3–10 天", "conf": "中高", "entry": 74230, "actual": None, "status": "评估中", "correct": None, "note": "预测快照已保存"},
        {"date": "12-25", "code": "RB", "name": "螺纹钢", "dir": "long", "horizon": "3–10 天", "conf": "中高", "entry": 3524, "actual": None, "status": "评估中", "correct": None, "note": "预测快照已保存"},
    ]


EVENTS = [
    {"time": "今日 21:30", "name": "美国 11 月 PCE 物价指数", "impact": "高", "codes": ["AU", "CU", "IF", "T"], "note": "关注美元与利率路径"},
    {"time": "明日 09:30", "name": "中国 11 月 CPI / PPI", "impact": "中", "codes": ["RB", "I", "SA"], "note": "关注 PPI 降幅是否收窄"},
    {"time": "周六 02:00", "name": "美联储 FOMC 利率决议", "impact": "高", "codes": ["AU", "CU", "IF", "T"], "note": "点阵图与措辞变化"},
    {"time": "12-27", "name": "EIA 原油库存周报", "impact": "中", "codes": ["SC", "MA", "TA"], "note": "关注去库持续性"},
]

ALERTS = [
    {"lv": "info", "t": "14:00", "msg": "今晚 21:30 美国 PCE 数据公布，涉及 AU / CU / IF / T，建议控制隔夜仓位。"},
    {"lv": "info", "t": "11:02", "msg": "SA2705 空单成交，止损 1476，风险预算占用 ¥522。"},
    {"lv": "danger", "t": "09:45", "msg": "I2705 市价开仓被风控拦截：单手止损风险超单笔预算，且最小一手保证金过高。"},
    {"lv": "warn", "t": "09:10", "msg": "国际行情数据源为模拟 / 延迟状态，跨市场结论置信度已下调。"},
]

DATA_SOURCES = [
    {"name": "国内期货行情（CTP 接口规划 · 示例源）", "type": "行情", "status": "模拟", "delay": "< 1s（示例）", "cover": "26 主力", "updated": "14:32:05", "conf": "高（模拟）"},
    {"name": "国际期货行情（示例源）", "type": "行情", "status": "模拟", "delay": "延迟（示例）", "cover": "10 标的", "updated": "14:30:00", "conf": "中（模拟）"},
    {"name": "交易所库存 / 仓单（示例口径）", "type": "基本面", "status": "模拟", "delay": "日频（示例）", "cover": "8 品种", "updated": "12-24 收盘", "conf": "高（模拟）"},
    {"name": "全球资讯（示例内容）", "type": "资讯", "status": "模拟", "delay": "< 5min（示例）", "cover": "11 条", "updated": "14:20", "conf": "中（模拟）"},
    {"name": "宏观数据（示例源）", "type": "宏观", "status": "模拟", "delay": "日频（示例）", "cover": "—", "updated": "12-24", "conf": "中（模拟）"},
    {"name": "产业链付费数据", "type": "产业", "status": "未接入", "delay": "—", "cover": "V2", "updated": "—", "conf": "—"},
    {"name": "模型 API（DeepSeek）", "type": "AI", "status": "未接入", "delay": "—", "cover": "规则推演演示", "updated": "—", "conf": "—"},
]

BACKTEST = {
    "config": {"breed": "RB 螺纹钢", "tf": "日线", "strategy": "趋势突破 + 量仓确认", "inSample": "2021-01 ~ 2024-06", "outSample": "2024-07 ~ 2026-12", "fee": "0.01%", "slip": "0.01%", "roll": "主力连续（复权）", "data": "合成行情（模拟）"},
    "metrics": [["总收益", "+38.6%"], ["年化", "+11.2%"], ["胜率", "46.8%"], ["盈亏比", "2.1"], ["最大回撤", "−12.4%"], ["夏普", "1.32"], ["交易次数", "142"]],
    "inSample": [["收益", "+27.1%"], ["最大回撤", "−9.8%"], ["夏普", "1.41"]],
    "outSample": [["收益", "+11.5%"], ["最大回撤", "−12.4%"], ["夏普", "1.24"]],
    "guards": ["仅使用当时可获取数据（point-in-time）", "公告 / 数据按原始发布时间对齐", "主力换月使用复权连续合约", "不使用未来函数"],
}
