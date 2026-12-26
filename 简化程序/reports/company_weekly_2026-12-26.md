# AITC weekly 复盘报告 2026-12-26

## 预测账本（前向）
- 累计预测：2，已交易：1，被否决：0，待评价：2
- 命中：0，未命中：0
- 说明：样本不足时标记为证据不足，不因一两次亏损判定策略失效

## 账户
- 权益：9999634.63，可用：9769686.27，保证金：229948.36
- 持仓数：1，订单数：1，对账：通过

## Agent 运行与费用
| Agent | 运行次数 | 输入 Tokens | 输出 Tokens | 费用(元) | 平均耗时(ms) |
|---|---|---|---|---|---|
| strategy | 2 | 0 | 0 | 0.0 | 0 |
| redteam | 2 | 0 | 0 | 0.0 | 0 |
| market | 2 | 0 | 0 | 0.0 | 0 |
| intel | 2 | 0 | 0 | 0.0 | 0 |
| ceo | 2 | 0 | 0 | 0.0 | 0 |
| ops | 1 | 0 | 0 | 0.0 | 0 |

## 复盘 Agent 输出
```json
{"attribution":{"by_instrument":{},"by_market_state":{},"by_strategy":{}},"confidence":0.5,"improvement_proposals":["接入真实行情与现货/库存数据源","扩充前向观察样本后评估策略降级阈值"],"lessons":["样本量不足，暂不做策略失效判断","继续观察预测账本前向表现"],"prediction_accuracy":{},"strategy_health_notes":["D 策略样本外优势不稳定，需持续前向验证"],"summary":"模拟权益 None，可用 None，保证金占用 None；当日预测 0 条。"}
```
