# 国内商品期货全品种多智能体 AI 交易系统（MVP）

## 铁律（任何 agent / skill / 脚本都不得违反）

1. **严禁实盘自动下单**。本仓库不包含任何下单 API。所有真实委托由账户持有人本人在华联期货软件人工完成；系统只输出研究建议。
2. **严禁大模型心算**任何均线、ATR、保证金、建议手数、胜率、盈亏比、回撤。所有数字必须来自 `scripts/*.py` 输出的 JSON（`data/snapshots/*.json`、`data/reviews/*.md` 等），LLM 只做引用、排版、解读。
3. **严禁自动修改** `config/risk_rules.yaml`（硬风控阈值）与 `scripts/risk_check.py` 的风控逻辑/阈值。这两个文件已在 `.opencode/opencode.json` 中设置为 edit deny，并由 `config/risk_rules.sha256` 校验。
4. 覆盖范围：SHFE / DCE / CZCE / INE / GFEX 五大交易所全部活跃商品期货主力合约（79 个品种，不含 CFFEX 金融期货）；风格：日内短线 + 波段趋势。
5. 若脚本失败或数据缺失，必须明确说明“数据缺失/失败”，不得猜测价格、指标或手数。

## 目录

- `config/risk_rules.yaml`：硬风控阈值（初始权益 100 万、单笔风险 1.5%、总保证金 40%、单板块 2 品种、流动性门槛、交割过滤 15 天、单日回撤熔断 3%）。
- `config/sectors.json`：五大交易所 79 个商品品种的板块分类（贵金属/有色/黑色/能化/农产品/新能源）。
- `config/contract_specs.json`：合约乘数、最小变动价位、默认保证金率。
- `config/hualian_account.example.yaml`：华联期货只读账号占位符（`live_trading: false`）。
- `config/hermes_cron.yaml`：Hermes Cron 三班次配置（默认 `enabled: false`，需人工确认后启用）。
- `scripts/`：确定性 Python 脚本，全部 stdout 输出 JSON。
  - `fetch_market.py`：拉取全市场主力连续日线/60m/15m + 成交量/持仓量 → `data/trading.db`。
  - `fetch_intel.py`：外盘联动品种 + 国内商品新闻 + 宏观事件 → `data/snapshots/intel_latest.json`。
  - `screen_universe.py`：初筛漏斗（流动性/临近交割）→ 指标评分 → Top 8 → `data/snapshots/screen_latest.json`。
  - `risk_check.py`：硬风控 + 按 ATR 硬止损反推建议手数 → `data/snapshots/risk_check_latest.json`，并写入 `suggestions` 表。
  - `backtest.py`：`--symbols` 趋势/突破回测 → 胜率、盈亏比、最大回撤。
  - `ledger.py`：模拟/实盘手工台账：`equity` / `positions` / `orders` / `open` / `close` / `suggestions`。
  - `daily_review.py`：对比当日建议与实际走势、更新模拟盈亏、生成 `data/reviews/review_YYYY-MM-DD.md`。
  - `run_cron_job.py`：Cron 任务链执行器（`premarket` / `postclose` / `night`）。
- `data/`：`trading.db`、`snapshots/`、`reviews/`、`backtests/`、`logs/`。

## 常用命令（在工作目录下）

```bash
.venv/bin/python scripts/fetch_intel.py
.venv/bin/python scripts/fetch_market.py
.venv/bin/python scripts/screen_universe.py
.venv/bin/python scripts/risk_check.py
.venv/bin/python scripts/backtest.py --symbols RB0,I0,AU0
.venv/bin/python scripts/ledger.py equity
.venv/bin/python scripts/daily_review.py
```

## 每日调用链路

用户说“今天行情怎么样？给我下单建议。”时：
1. `fetch_intel.py` + `fetch_market.py` + `screen_universe.py`
2. `risk_check.py`（硬风控与建议手数）
3. 多智能体协作：`intel-scanner`（全球情报扫描）、`research-analyst`（专业研究研判）、`risk-officer`（风控核查）
4. 由 `chief-commander` / `daily-market-briefing` 技能按固定模板输出：市场总览 → 今日操作建议表（含观望/硬止损/目标止盈/置信度）→ 风控检查 → 策略验证与昨日复盘要点
5. 输出末尾必须提醒：**实盘请本人在华联期货软件人工下单**。

## 多智能体/技能/Cron

- Skills：`.opencode/skills/global-intel-scan`、`research-analysis`、`daily-market-briefing`
- Subagents：`.opencode/agents/intel-scanner.md`、`research-analyst.md`、`risk-officer.md`；主指挥：`chief-commander.md`
- Commands：`/market`（端到端行情与下单建议）、`/review`（收盘复盘）
- Cron：`config/hermes_cron.yaml`（工作日 08:30 / 15:15 / 20:30，默认未启用）
