---
name: futures-ledger
description: 用户说「我在 XXXX 价格开了 2 手 XX 多单，帮我记账」、平仓或查询模拟盘持仓/权益时使用。通过 ledger.py 记账，AI 不自行计算盈亏。
---

# 模拟盘/人工成交账本

项目根目录：`/Users/yongqiang/TowerClaw/gemini`。

## 用法

- 自然语言记账（开仓/平仓自动识别）：
  ```bash
  .venv/bin/python scripts/ledger.py add "我在 3850 价格开了 2 手 RB2705 多单，帮我记账"
  .venv/bin/python scripts/ledger.py add "以 3900 平掉 2 手 RB2705 多单"
  ```
- 固定模板：
  ```bash
  .venv/bin/python scripts/ledger.py add "OPEN|symbol=RB2705|direction=long|lots=2|price=3850|stop=3805|target=3935"
  .venv/bin/python scripts/ledger.py add "CLOSE|symbol=RB2705|lots=2|price=3900|direction=long"
  ```
- 结构化参数：
  ```bash
  .venv/bin/python scripts/ledger.py open --symbol rb2705 --direction long --lots 2 --price 3850 --stop 3805 --target 3935
  .venv/bin/python scripts/ledger.py close --symbol rb2705 --price 3900
  ```
- 查询持仓与权益：
  ```bash
  .venv/bin/python scripts/ledger.py status
  .venv/bin/python scripts/ledger.py --json status
  ```

## 规则

1. 直接运行脚本，把脚本输出的 JSON/结果如实反馈给用户（持仓号、手数、止损、盈亏、账户权益）。
2. 脚本返回 `warnings`（如未提供止损）时必须原样提醒用户补充。
3. 禁止 AI 自行心算盈亏或修改账本；平仓盈亏以脚本输出为准。
4. 开仓时若用户未给止损/止盈，脚本会尝试读取最近通过风控的建议卡片；若仍缺失需提醒用户。
5. 若解析失败，请用户按固定模板或 `--symbol/--direction/--lots/--price` 格式重述。
