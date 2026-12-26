---
name: research-analysis
description: 专业研究研判（专业研究 初筛 候选 Top 8 screen_universe 回测 backtest 均线 ATR 布林带 持仓量）。当需要全市场初筛漏斗、候选品种技术指标研判与策略验证时使用。
---

# 专业研究研判（research-analysis）

## 何时使用
- 需要从全市场 79 个商品期货主力合约中筛出 Top 8 候选。
- 用户问“今天哪些品种有机会 / 趋势如何 / 帮我看技术面”。
- 每日行情总指挥汇报的「今日操作建议表」与「策略验证」环节。

## 执行步骤
1. 数据准备（如 `data/snapshots/market_latest.json` 不存在或已过期）：
   ```bash
   .venv/bin/python scripts/fetch_market.py
   ```
2. 初筛漏斗（流动性 / 临近交割剔除 → 均线趋势 / 布林带 / ATR / 持仓量异动评分 → Top 8）：
   ```bash
   .venv/bin/python scripts/screen_universe.py
   # 可选：--as-of 2026-12-24 只在历史日线切片上计算（用于复盘/回测）
   ```
   输出：`data/snapshots/screen_latest.json`（及 `screen_<as_of>.json`）。
3. 策略验证（趋势/突破回测）：
   ```bash
   .venv/bin/python scripts/backtest.py --symbols RB0,I0,AU0
   ```
   输出：`data/backtests/backtest_latest.json`（胜率、盈亏比、最大回撤、逐笔交易）。
4. 研报输出（全部数字直接引用 JSON）：
   - **初筛漏斗**：`funnel` 的 total_products / data_insufficient / filtered_liquidity / filtered_delivery / passed_filters / output_count 及主要 `filter_reasons`。
   - **Top 8 候选表**：rank / symbol / name / exchange / sector / direction_cn / confidence / score / trend / close / atr14 / atr_pct / volume_ratio_20d / oi_change_5d_pct / momentum_5d_pct / boll_pctb / breakout_up / breakout_down / levels.entry_ref / levels.stop_ref / levels.target_ref / levels.rr_ratio / main_contract / days_to_delivery。
   - **评分构成**：直接引用每个候选的 `score_components`。
   - **策略验证**：引用 `backtest_latest.json` 的 `combined` 与 `per_symbol[].metrics`（trades、win_rate_pct、payoff_ratio、profit_factor、max_drawdown_pct）；若回测无交易或失败，明确说明。
   - **研究结论**：3-5 条，只能基于上述 JSON 字段（趋势排列/突破/量仓配合/置信度）。

## 铁律
- 严禁大模型心算均线、ATR、布林带、保证金、手数、胜率、盈亏比、回撤；所有数字必须来自脚本 JSON。
- 本技能不给出建议手数（由 `risk_check.py` 根据 ATR 硬止损与硬风控反推）。
- 严禁修改 `config/risk_rules.yaml` 与 `scripts/risk_check.py`。
- 数据缺失/脚本失败必须明确写“数据缺失/失败”，不得猜测。
- 可委派给子智能体 `research-analyst` 执行。
