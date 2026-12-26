---
description: 收盘复盘：对比当日建议与实际走势并生成 Markdown 复盘
agent: chief-commander
---

请执行收盘复盘（用户补充：$ARGUMENTS）：
1. 运行 `.venv/bin/python scripts/daily_review.py`（可带 `--date YYYY-MM-DD`）。
2. 读取生成的 `data/reviews/review_<date>.md` 与 JSON 输出，汇总：当日建议/成交/止盈止损/收盘平仓统计、胜率、盈亏比、模拟盈亏、模拟权益、回撤、复盘要点。
3. 所有数字必须直接引用脚本输出，禁止心算；如当日无建议记录则明确说明。
4. 末尾提醒：实盘请本人在华联期货软件人工下单。
