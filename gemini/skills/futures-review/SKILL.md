---
name: futures-review
description: 用户要求「收盘复盘」「最近表现怎么样」「胜率/盈亏比/回撤」时使用。读取每日复盘与回测脚本结果，不编造数据。
---

# 每日复盘与绩效查看

项目根目录：`/Users/yongqiang/TowerClaw/gemini`。

## 步骤

1. 生成/更新今日复盘：
   ```bash
   .venv/bin/python scripts/daily_review.py
   ```
   或走完整收盘流程（会先刷新行情，非交易日自动跳过）：
   ```bash
   .venv/bin/python scripts/run_pipeline.py review
   ```
2. 读取 `data/reviews/YYYY-MM-DD.md`（今日日期），原样呈现关键数据：
   - 账户权益、已实现/浮动盈亏、保证金占用
   - 当日已平仓交易、当前持仓
   - 当日信号与风控统计（通过/否决原因）
   - 历史胜率、盈亏比(PF)
   - 情报摘要与数据缺口
   - 次日注意事项
3. 若用户问长期策略表现，运行回测并引用结果：
   ```bash
   .venv/bin/python scripts/backtest.py
   ```
   读取 `data/snapshots/latest_backtest.json` 的 aggregate 字段；若来源为 demo 必须注明「DEMO 合成数据，不代表真实表现」。
4. 禁止 AI 自行计算或美化收益；所有数字引用脚本/文件。禁止承诺未来收益。
