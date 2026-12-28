---
name: futures-daily-advice
description: 用户问「今天行情怎么样」「给我下单建议」或需要每日期货建议卡片时使用。按确定性流水线生成/读取卡片，禁止 AI 自行计算或编造价格、手数、止损。
---

# 每日期货下单建议卡片

项目根目录：`/Users/yongqiang/TowerClaw/gemini`（所有命令在此目录运行，Python 用 `.venv/bin/python`）。

## 步骤

1. 先读取最近一份复盘（若存在）：`data/reviews/` 下最新日期的 md 文件，提取「次日注意事项」。
2. 判断当前时段：日盘前/盘中用 `morning`，夜盘前（约 20:00 后）用 `night`：
   ```bash
   .venv/bin/python scripts/run_pipeline.py morning   # 或 night
   ```
   若用户明确要求演练/测试，使用 `.venv/bin/python scripts/run_pipeline.py dryrun --source demo`。
3. 读取并**原样呈现** `data/snapshots/latest_cards.md`：
   - 开仓建议（每个品种的手数、止损、止盈、保证金、风险%、理由、风险提示）
   - 风控否决记录
   - 当前持仓管理
   - 市场情报摘要（含数据缺口说明）
4. 若日报是 `DEMO` 来源，必须在开头醒目标注「DEMO 模拟数据，仅流程测试，禁止实盘」。
5. 可补充简短文字归纳，但**不得改动任何数值**，不得新增脚本未给出的品种/价位/手数。
6. 提醒：请人工核对后在华联期货软件下单；如需记账，可让用户回填成交。

## 异常处理

- 流水线某步失败：报告失败步骤与错误信息，不要绕过风控或手工拼凑卡片。
- 非交易日脚本会输出 `[SKIP]`：如实告知用户今日休市。
- 无通过风控的信号：明确说「今日无建议开仓，观望」，不要为了有输出而降低标准。
- 缺天勤账号：提示用户在本地 `.env` 填 `TQ_USER` / `TQ_PASS`（不要索要明文）。
