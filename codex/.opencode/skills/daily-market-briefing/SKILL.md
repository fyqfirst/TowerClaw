---
name: daily-market-briefing
description: 每日行情与下单建议、人工成交记账、复盘查询。用户说“今天行情怎么样？给我下单建议”“帮我记账”“查看持仓/复盘”时使用。
---

# Hermes 日常调度（TowerClaw V2.0）

统一调用 gateway，不要自己拼数字：

```bash
.venv/bin/python -m futures_ai.hermes_gateway --chat "<用户原话>"
```

- 行情/建议：gateway → `trade_advisor.generate_trade_recommendations()`（自动读取行情、情报、持仓、昨日复盘）
- 人工记账：gateway → `trade_parser.parse_trade_message()` → `ledger.record_manual_trade()`（幂等/审计）
- 持仓、权益、复盘、健康：gateway 对应查询
- 输出模板与风控口径以 gateway 返回的 `reply` 为准；不得改写任何数字。
- 实盘由本人人工下单；系统不包含自动下单。
