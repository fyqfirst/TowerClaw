#!/usr/bin/env python3
"""一次真实数据跑通流程（终端脚本）。

流程：加载本地 .env -> 刷新真实主连行情（东方财富公开接口）-> 打印真实价格 ->
      对指定品种运行证据驱动研判与统一交易计划 -> 可选调用 DeepSeek 生成报告。

用法：
  python3 scripts/real_pass.py --codes CU,RB,SC,AU
  python3 scripts/real_pass.py --codes CU --report CU
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend.env import load_dotenv  # noqa: E402
load_dotenv()

from backend.ai.service import AiService  # noqa: E402
from backend.services.state import AppState  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(ROOT, "backend", "towerclaw.db"))
    ap.add_argument("--codes", default="CU,RB,SC,AU")
    ap.add_argument("--report", default="", help="生成 DeepSeek 研究简报的品种代码（可选）")
    args = ap.parse_args()

    state = AppState(args.db)
    print("== 1) 刷新真实行情（东方财富公开接口 · 主连） ==")
    summary = state.refresh_market()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if not summary.get("ok"):
        print("刷新失败（保留原价格）。请检查网络 / 接口可用性。")
        return 1

    print("\n== 2) 真实价格 + AI 研判 + 统一交易计划 ==")
    for code in [c.strip().upper() for c in args.codes.split(",") if c.strip()]:
        inst = state.instrument(code)
        an = state.analysis(code)
        pr = state.plan(code)
        print("\n[%s %s] 价格=%.2f  涨跌=%+.2f%%  合约=%s" % (
            code, inst.name, inst.price, inst.chg_pct, inst.contract))
        print("  AI: 多头 %s / 空头 %s  方向=%s  结论=%s  置信度=%s  充分性=%s" % (
            an["long_score"], an["short_score"], an["direction"],
            an["conclusion"], an["confidence"], an["sufficiency"]))
        print("  计划: 通过=%s 建议手数=%s 瓶颈=%s 入场=%s 止损=%s 目标1=%s 盈亏比=%.2f" % (
            pr["passed"], pr["final_lots"], pr["binding"],
            pr["plan"]["entry"], pr["plan"]["stop"], pr["plan"]["target1"], pr["plan"]["rr"]))
        print("  说明: 价格/涨跌幅/风险计算已用真实行情；评分/基本面/资讯/全球仍为模拟示例。")

    if args.report:
        print("\n== 3) DeepSeek 研究简报（%s） ==" % args.report.upper())
        ai = AiService(state)
        r = ai.generate_report(args.report)
        print("source=%s model=%s tokens=%s cost=%s error=%s" % (
            r["source"], r["model"], r["tokens"], r["cost"], r["error"]))
        print(r["content"][:800])
        if len(r["content"]) > 800:
            print("...（完整报告已保存至后端 reports 表）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
