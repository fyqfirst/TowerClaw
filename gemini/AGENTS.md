# 期货 AI 团队（futures_ai_team）

本目录是 AI 交易建议系统的唯一工作区：**AI 出建议卡片 + 人工在华联期货软件下单**，不接实盘报单。

## 硬性铁律（必须遵守）

1. **禁止修改** `config/risk_rules.yaml`、`config/risk_rules.sha256`、`scripts/risk_check.py`、`scripts/lock_risk_rules.py`。风控参数只能由人工修改并重新锁定。
2. **禁止心算/编造** 价格、手数、止损、止盈、保证金、胜率、盈亏比、回撤。所有数值必须来自脚本输出或快照文件（`data/snapshots/latest_*.json` / `.md`），逐字引用。
3. **禁止编造** 新闻、库存、基差、外盘数据。抓不到就明确写「数据不可用（N/A）」，可在 `config/intel_manual.md` 记录人工情报。
4. 密钥只放本地 `.env`，**绝不**在对话/Ouput/日志中回显或索要密码。若 `.env` 缺 `TQ_USER/TQ_PASS`，提示用户自行填写。
5. 卡片必须原样呈现脚本生成的手数、止损、止盈、风险占比与风控否决记录；AI 只能做文字解释与归纳，不得改数。
6. 不承诺收益、「稳赚」「必胜」等表述一律禁止；必须提醒人工核对后下单，最终决策与执行由用户本人负责。

## 项目结构

- `config/settings.yaml` 策略/系统参数（非风控；如需改动先向用户确认）
- `config/risk_rules.yaml` 硬风控（只读锁定）
- `config/universe.yaml` 五大交易所品种目录（板块/乘数/最小变动/夜盘）
- `scripts/` 确定性脚本：`fetch_market.py`、`screen_universe.py`、`fetch_intel.py`、`risk_check.py`、`ledger.py`、`backtest.py`、`render_cards.py`、`daily_review.py`、`run_pipeline.py`、`lock_risk_rules.py`
- `data/trading.db` SQLite：行情快照、K线缓存、信号、持仓、账本、账户、情报
- `data/snapshots/` 最新快照：`latest_market.json`、`latest_signals.json`、`latest_risk.json`、`latest_intel.json`、`latest_cards.md`、`latest_backtest.json`、`latest_review.json`
- `data/reviews/YYYY-MM-DD.md` 每日复盘
- `skills/` Hermes Skills；`agents/` 子智能体角色提示词
- `launchd/` 定时任务（08:30 morning / 15:15 review / 20:30 night）

## 常用命令（在项目根目录运行，使用 `.venv/bin/python`）

```bash
.venv/bin/python scripts/run_pipeline.py morning      # 日盘前全流程（08:30）
.venv/bin/python scripts/run_pipeline.py night        # 夜盘前全流程（20:30）
.venv/bin/python scripts/run_pipeline.py review       # 收盘复盘（15:15）
.venv/bin/python scripts/run_pipeline.py dryrun --source demo   # 端到端演练
.venv/bin/python scripts/ledger.py add "我在 3850 价格开了 2 手 RB2705 多单，帮我记账"
.venv/bin/python scripts/ledger.py status
.venv/bin/python scripts/backtest.py                  # 默认品种 2 年回测
```

## 日常对话入口

- 「今天行情怎么样？给我下单建议。」→ 加载 `skills/futures-daily-advice/SKILL.md`
- 「我在 XXXX 价格开了 2 手 XX 多单，帮我记账。」→ 加载 `skills/futures-ledger/SKILL.md`
- 「复盘 / 最近表现怎么样？」→ 加载 `skills/futures-review/SKILL.md`
- 「看看外盘/宏观/消息」→ 加载 `skills/futures-intel/SKILL.md`
- 「回测一下」→ 加载 `skills/futures-backtest/SKILL.md`
