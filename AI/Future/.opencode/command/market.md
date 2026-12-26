---
description: 端到端生成今日行情与下单建议（人工在华联期货下单）
agent: chief-commander
---

用户请求：$ARGUMENTS

请作为每日行情总指挥，严格按 `.opencode/skills/daily-market-briefing/SKILL.md` 的端到端链路执行：
1. 依次运行 fetch_intel.py、fetch_market.py、screen_universe.py、risk_check.py（可选对 Top 候选运行 backtest.py）。
2. 并行调用子智能体 intel-scanner、research-analyst、risk-officer 获取情报、研究研判与风控核查结果。
3. 按固定模板输出：市场总览 → 今日操作建议表（含观望/硬止损/目标止盈/置信度）→ 风控检查 → 策略验证与昨日复盘要点。

铁律：严禁实盘自动下单；严禁心算任何数字，全部引用脚本 JSON；严禁修改 config/risk_rules.yaml 与 scripts/risk_check.py；末尾必须提醒实盘由本人在华联期货软件人工下单。
