"""Shared fixtures for V1.5 engine tests. All values are mock/simulation data."""
from __future__ import annotations

from typing import Dict, List

from backend.core.config import Config
from backend.core.models import (
    Fundamental,
    GlobalQuote,
    Instrument,
    NewsItem,
    Position,
    Trade,
)


def instruments() -> Dict[str, Instrument]:
    data = [
        Instrument("RB", "螺纹钢", "上期所", "黑色", 3524, 1.82, 86, "long", 10, 0.10, "RB2705", tick=1, trend=88, volume=24.0),
        Instrument("CU", "沪铜", "上期所", "有色", 74230, 0.94, 82, "long", 5, 0.10, "CU2702", tick=10, trend=84, volume=15.0),
        Instrument("I", "铁矿石", "大商所", "黑色", 798.5, 2.31, 79, "long", 100, 0.12, "I2705", tick=0.5, trend=80, volume=30.0),
        Instrument("SC", "原油", "上期能源", "能化", 546.2, -1.64, 78, "short", 1000, 0.10, "SC2702", tick=0.1, trend=46, volume=20.0),
        Instrument("SA", "纯碱", "郑商所", "能化", 1426, -1.08, 73, "short", 20, 0.12, "SA2705", tick=1, trend=44, volume=18.0),
        Instrument("M", "豆粕", "大商所", "农产品", 3021, 0.61, 70, "long", 10, 0.08, "M2705", tick=1, trend=66, volume=12.0),
        Instrument("AU", "沪金", "上期所", "贵金属", 618.4, 0.56, 69, "long", 1000, 0.08, "AU2702", tick=0.02, trend=64, volume=9.0),
        Instrument("HC", "热卷", "上期所", "黑色", 3688, 1.24, 63, "long", 10, 0.10, "HC2705", tick=1, trend=60, volume=16.0),
        Instrument("IF", "沪深300", "中金所", "金融", 3982.4, 0.52, 53, "long", 300, 0.12, "IF2701", tick=0.2, trend=50, volume=8.0),
    ]
    return {x.code: x for x in data}


def positions() -> List[Position]:
    return [
        Position("RB", "RB2705", "螺纹钢", "long", 1, 3480, 3524, 10, 3418),
        Position("M", "M2705", "豆粕", "long", 1, 2990, 3021, 10, 2936),
        Position("SA", "SA2705", "纯碱", "short", 1, 1450, 1426, 20, 1476),
        Position("HC", "HC2705", "热卷", "long", 1, 3650, 3688, 10, 3584),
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
    # ends at 53460 (50000 + realized 1850 + floating 1610)
    return [50000, 50500, 49800, 51000, 51500, 53200, 53460]


def fundamentals() -> Dict[str, Fundamental]:
    return {
        "CU": Fundamental(18.4, "万吨", "连续三周去库", 1, "升水", "+320 元/吨", "86%", "偏紧"),
        "RB": Fundamental(412, "万吨", "去库放缓", 1, "贴水", "−40 元/吨", "78%", "中性"),
        "I": Fundamental(1.42, "亿吨", "港口去库", 1, "升水", "+18 元/吨", "81%", "偏紧"),
        "SC": Fundamental(0.52, "亿桶", "小幅累库", -1, "贴水", "−6 元/桶", "—", "偏松"),
        "SA": Fundamental(168, "万吨", "持续累库", -1, "贴水", "−25 元/吨", "82%", "偏松"),
        "M": Fundamental(96, "万吨", "去库", 1, "升水", "+45 元/吨", "—", "偏紧"),
        "AU": Fundamental(0.12, "万吨", "—", 0, "升水", "+2.1 元/克", "—", "中性"),
    }


flow: Dict[str, float] = {
    "CU": 6.8, "RB": 4.2, "I": 5.1, "SC": -3.9, "SA": -4.4, "M": 2.1,
    "AU": 1.8, "HC": 2.4, "IF": 0.7,
}


def news() -> List[NewsItem]:
    return [
        NewsItem(["CU", "AL"], "down", "中"),
        NewsItem(["CU"], "up", "中"),
        NewsItem(["CU", "AU", "AG", "IF"], "down", "高"),
        NewsItem(["RB", "I", "J", "HC"], "up", "高"),
        NewsItem(["SC", "P", "MA", "TA"], "up", "中"),
        NewsItem(["M", "Y", "P"], "down", "中"),
        NewsItem(["SC", "TA", "MA"], "up", "中"),
    ]


def globals_() -> List[GlobalQuote]:
    return [
        GlobalQuote("LME-CU", "国际期货", 0.88, "CU"),
        GlobalQuote("COMEX-CU", "国际期货", 0.74, "CU"),
        GlobalQuote("WTI", "国际期货", -1.42, "SC"),
        GlobalQuote("DXY", "外汇", 0.31, "CU"),
        GlobalQuote("US10Y", "债券", 0.90, "IF"),
    ]


def config() -> Config:
    return Config()
