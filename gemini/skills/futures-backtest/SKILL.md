---
name: futures-backtest
description: 用户要求「回测」「验证策略胜率/盈亏比/回撤」时使用。运行 backtest.py 并引用结果，AI 不得自行计算指标。
---

# 策略历史回测

项目根目录：`/Users/yongqiang/TowerClaw/gemini`。

## 步骤

1. 运行回测：
   ```bash
   .venv/bin/python scripts/backtest.py                      # settings.backtest.products 默认品种，2 年
   .venv/bin/python scripts/backtest.py --products rb,cu,au --years 2
   .venv/bin/python scripts/backtest.py --source demo        # 网络不可用时的流程演练
   ```
2. 读取 `data/snapshots/latest_backtest.json`，汇报：
   - aggregate: 交易数、胜率、盈亏比(PF)、平均收益、平均/最差最大回撤
   - 各品种明细表（trades/win_rate_pct/profit_factor/return_pct/max_drawdown_pct）
   - `methodology` 与 `source`：若 `is_demo=true` 必须醒目标注「DEMO 合成数据，不代表真实表现」；说明回测为各品种独立回测、组合级回撤未建模
3. 不要根据回测结果自动修改策略或风控参数；如需调参只能由人工决定并写入 settings（风控参数须重新锁定）。
