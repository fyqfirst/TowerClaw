---
description: 端到端生成今日行情与下单建议
agent: hermes-commander
---

用户请求：$ARGUMENTS

执行：`.venv/bin/python -m futures_ai.hermes_gateway --chat "今天行情怎么样？给我下单建议。"`

只允许引用 gateway 返回 JSON / reply 中的数据；缺失或风控不通过必须输出观望；末尾提醒人工下单。
