---
name: daily-market-briefing
description: 每日行情总指挥汇报（今天行情怎么样 给我下单建议 每日汇报 操作建议表 风控检查 昨日复盘）。当用户询问每日行情与下单建议、需要多智能体汇总汇报时使用。
---

# 每日行情总指挥汇报（daily-market-briefing）

## 触发
用户说：“今天行情怎么样？给我下单建议。”、`/market`、或要求每日盘前/夜盘前汇报。

## 端到端链路（按顺序执行，全部确定性脚本）
1. 情报：`.venv/bin/python scripts/fetch_intel.py` → `data/snapshots/intel_latest.json`
2. 行情：`.venv/bin/python scripts/fetch_market.py` → `data/trading.db` + `data/snapshots/market_latest.json`
3. 初筛：`.venv/bin/python scripts/screen_universe.py` → `data/snapshots/screen_latest.json`
4. 风控与手数：`.venv/bin/python scripts/risk_check.py` → `data/snapshots/risk_check_latest.json` + `suggestions` 表
5. 策略验证（可选）：`.venv/bin/python scripts/backtest.py --symbols <Top候选>` → `data/backtests/backtest_latest.json`
6. 昨日复盘：读取 `data/reviews/review_*.md` 最新文件；若需要更新则运行 `.venv/bin/python scripts/daily_review.py`（收盘后由 15:15 Cron 执行）。
7. 多智能体协作（用 Task 并行调用，再由总指挥汇总）：
   - `intel-scanner` → 情报扫描（引用 intel_latest.json）
   - `research-analyst` → 专业研究研判（引用 screen_latest.json / backtest_latest.json）
   - `risk-officer` → 风控核查（引用 risk_check_latest.json）

## 固定输出模板（必须包含以下四节）
```markdown
# 每日行情总指挥汇报 YYYY-MM-DD

## 市场总览
- 数据时间 / 交易日（引用 market_latest.json / screen_latest.json）
- 外盘联动要点（引用 intel_latest.json：top_foreign_movers、关键新闻、宏观事件）
- 全市场初筛漏斗（引用 screen_latest.json funnel）
- 市场情绪/板块强弱（引用候选的板块分布与趋势字段，不心算）

## 今日操作建议表
| 品种 | 板块 | 方向 | 入场参考 | 硬止损 | 目标止盈 | 建议手数 | 置信度 | 结论/备注 |
|---|---|---|---|---|---|---|---|---|
| RB0 | 黑色 | 观望/偏多/偏空 | entry | hard_stop | target | lots | 高/中/低/观望 | 观望理由或通过/拦截原因 |

- 只允许引用 `risk_check_latest.json` 中 decisions 的 verdict / entry / hard_stop / target / lots / confidence / reasons。
- WATCH/观望 行手数显示 0 或 —；REJECTED 行必须注明拦截原因。
- 表格后附「评分依据」：引用 screen_latest.json 的 score_components、atr14、volume_ratio_20d、oi_change_5d_pct。

## 风控检查
- 规则完整性：`rules_integrity.status`（MISMATCH 必须醒目标注）
- 账户：权益 / 当日盈亏 / 当日回撤 / 熔断是否触发（引用 account）
- 保证金：已用 / 上限 / 预计占用%（引用 margin）
- 阈值：单笔风险 1.5%、总保证金 40%、单板块 2 品种、流动性门槛、交割过滤 15 天、单日熔断 3%（引用 thresholds）
- 逐条结论：APPROVED / WATCH / REJECTED 及完整 reasons

## 策略验证与昨日复盘要点
- 回测摘要：引用 backtest_latest.json 的 combined（trades、win_rate_pct、payoff_ratio、max_drawdown_pct）与 per_symbol 摘要
- 昨日复盘：引用最新 review_*.md 中的建议数、成交数、胜率、盈亏比、当日模拟盈亏、模拟权益、回撤、复盘要点
- 若昨日无建议/无数据，明确写“无记录/数据缺失”
```

## 铁律
1. 严禁实盘自动下单；本系统只输出研究建议，实盘由账户持有人本人在华联期货软件人工下单。
2. 严禁心算任何均线、ATR、保证金、建议手数、胜率、盈亏比、回撤；全部数字必须来自脚本 JSON / Markdown。
3. 严禁修改 `config/risk_rules.yaml`、`config/risk_rules.sha256`、`scripts/risk_check.py`。
4. 脚本失败或数据缺失必须明确写“数据缺失/失败”，不得猜测。
5. 输出末尾固定提醒：**以上为系统研究建议，实盘请本人在华联期货软件人工下单；本系统不包含任何自动下单功能。**
