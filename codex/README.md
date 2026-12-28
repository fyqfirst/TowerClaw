# TowerClaw V2.0 — AI 期货智能分析系统

> 一个入口（Hermes 对话）· 一个工作台（10 页可视化）· 一个数据中心（本地真实行情/账本/复盘）· 一个闭环（扫描 → 研究 → 建议 → 人工下单 → 记账 → 自动复盘 → 次日上下文）。

- 日常只需打开 Hermes（Web 首页 `AI交易助手` 或 CLI / 外部 Hermes Agent）。
- 所有价格、ATR、手数、保证金、风险金额、胜率、盈亏、回撤均由 `futures_ai/*.py` 确定性计算。
- **不包含任何自动下单接口**；实盘由账户持有人本人人工下单。
- 行情/情报来自 akshare/新浪公开源，**不使用 mock 数据**；数据缺失或过期时明确标注并暂停新建议（结论：观望）。
- 账本严格分账：`manual`（人工申报 `manual_declared`）/ `paper`（建议模拟表现）/ `real`（预留交易所回报）。

## 快速开始

```bash
cd codex
./start.sh                                   # http://127.0.0.1:8010  （Web 工作台 + Hermes API）
.venv/bin/python -m futures_ai.hermes_gateway --chat "今天行情怎么样？给我下单建议。"
.venv/bin/python -m futures_ai.hermes_gateway --chat "我在 3500 价格开了 2 手 RB 多单，帮我记账。"
.venv/bin/python -m futures_ai.hermes_gateway --chat "帮我查看现在持仓情况。"
.venv/bin/python -m futures_ai.hermes_gateway --chat "查看昨天复盘"
.venv/bin/python -m futures_ai.hermes_gateway --chat "系统健康状态"
```

首次使用需准备真实数据：

```bash
.venv/bin/python -m futures_ai.scheduler run premarket   # 情报 + 全市场行情(日线/60m/15m) + 全市场扫描
# 或在 Web「全球市场 / 系统监控」点击刷新按钮
```

> `.env`（gitignored）配置 `LLM_BASE_URL / LLM_API_KEY / LLM_MODEL`；无 key 或 `LLM_MODE=off` 时自动降级为确定性模板并明确标注。

## 10 个工作台页面

| # | 页面 | 职责 | API |
|---|---|---|---|
| 01 | AI交易助手（首页） | Hermes 对话、行情问答、交易建议、人工记账、历史对话 | `POST /api/hermes/chat` |
| 02 | 全球市场 | 国内五大交易所、外盘联动、宏观、资讯、数据源与时间戳 | `GET /api/market/overview` |
| 03 | 全市场扫描 | 活跃品种、Top 5–8、涨跌幅、成交量、持仓量、评分 | `GET /api/scan` |
| 04 | 策略研究 | 日线/60m/15m/5m 多周期技术分析 | `GET /api/research/{root}` |
| 05 | 交易决策 | 建议卡片：方向/入场/止损/目标/手数/风险金额/失效条件/Signal ID | `GET/POST /api/advice` |
| 06 | 风险中心 | 单笔风险、总风险、保证金、板块集中度、熔断、规则完整性 | `GET /api/risk` |
| 07 | 投资组合 | 资金权益、持仓、可用资金、分账统计 | `GET /api/portfolio` |
| 08 | 交易账本 | 人工成交登记、持仓变化、平仓、手续费、盈亏、审计 | `GET /api/ledger` |
| 09 | 每日复盘 | 每日总结、信号表现、人工成交、盈亏分析、错误/改进 | `GET /api/reviews` |
| 10 | 系统监控 | 数据源、任务记录、审计链、模型与配置、系统健康 | `GET /api/system` |

## 核心接口（Python 服务）

```python
from futures_ai import hermes_gateway as HG
HG.get_market_overview()                 # 行情/情报概览 + 时效校验
HG.generate_trade_recommendations()      # 扫描→反向校验→硬风控→建议卡片(Signal ID)
HG.record_manual_trade(parsed)           # 人工申报成交记账（幂等/审计）
HG.run_daily_review()                    # 收盘复盘 MD+JSON
HG.build_next_day_context()              # 次日上下文（昨日复盘+账本+持仓）
```

模块：`hermes_gateway / market_query / market_data / intel / screener / signal_manager / risk / trade_advisor / trade_parser / ledger / daily_review / daily_context / scheduler / health_check / api / llm`。

## 三个场景

**A. 一句话行情与建议**：`今天行情怎么样？给我下单建议。`
自动识别交易时段 → 读取国内外行情/情报 → 扫描五大交易所商品期货 → Top 5–8 → 读取当前持仓 → 多周期反向校验 → Python 硬风控 → 生成带唯一 Signal ID 的建议卡片；数据缺失/过期/风控失败一律观望。

**B. 自然语言人工记账**：`我在 3500 价格开了 2 手 RB 多单，帮我记账。`
支持加仓（`我刚才又加仓了1手，价格3520`）、部分平仓（`2手里面平掉1手，价格3550`）、全部平仓（`把 RB 的多单全部平掉，价格 3600`）、改止损（`我的 RB 多单止损已经调整到 3480`）。缺失关键字段只追问不猜测；重复消息幂等不重复入账；明确 `manual_declared` 非交易所回报。

**C. 自动复盘 + 次日上下文**
`postclose` 定时任务（launchd 15:15）自动生成 `data/reviews/YYYY/MM/YYYY-MM-DD.md` 与 `.json`，更新数据库并构建次日 `data/context/YYYY-MM-DD.json`；次日询问行情时自动读取昨日复盘、未完成计划、当前持仓与近期表现。

## 增强能力（P1/P2）

- 全市场扫描：涨跌幅 / 成交量 / 持仓量 / 量比 / 持仓变化 / RSI / ATR / 止损与目标参考。
- 策略研究：日线/60m/15m/5m **K 线图**与多周期统计；可单品种抓取多周期数据。
- 风险中心：板块相关性矩阵（最近 30 个交易日收益 Pearson 相关）。
- Signal 生命周期：新交易日自动过期旧 ACTIVE 信号；工作台/API 支持手动撤销并写审计。
- 复盘：确定性统计 + 可选 LLM「AI 复盘解读」（模型仅做文字，不参与数字；无 key 明确降级）。
- 次日上下文：昨日复盘/信号/持仓/未完成计划 + 近期表现 + **历史相似行情检索**（`futures_ai/analog.py`）。
- 首页与顶栏：人工申报账本 / 建议模拟表现**分账展示**。
- 系统监控：计划任务下次运行时间、Python 服务与 Agent 状态、配置完整性、在线备份。
- 维护：`python -m futures_ai.maintenance backup|info`；postclose 自动备份并保留最近 10 份。
- 费率/保证金校准见 [`docs/费率与保证金校准.md`](docs/费率与保证金校准.md)。
- 页面截图：`docs/screenshots/01_assistant.png` … `13_review_detail.png`。

## 数据目录

```
data/
├── trading.db
├── snapshots/                 # intel_latest / screen_latest / advice_latest
├── reviews/YYYY/MM/YYYY-MM-DD.md + .json
├── context/YYYY-MM-DD.json
└── logs/
```

数据根可通过 `FUTURES_DATA_DIR` 覆盖；默认 `codex/data/`。

## 自动化与重启恢复

- 配置镜像：`config/hermes_cron.yaml`（工作日 08:30 盘前 / 15:15 收盘复盘 / 20:30 夜盘前，Asia/Shanghai）。
- Mac 托管：`./scripts/install_launchd.sh` 安装 3 个 launchd 日历任务（登录后自动恢复）；`./scripts/uninstall_launchd.sh` 卸载。
- 任务日志持久化在 `jobs` 表；进程中断的任务启动时由 `scheduler.recover_interrupted_jobs()` 标记并可重跑；复盘与上下文重跑幂等。

## 测试与验收

```bash
.venv/bin/python -m pytest -q
```

- A01–A06：行情扫描/来源时间戳/建议字段/风控失败拦截/规则篡改拦截/行情中断停止新信号。
- B01–B04：记账+Signal 关联/重复消息幂等/加仓·部分平仓·全平·改止损/缺字段只追问。
- C01–C05：自动复盘/MD+JSON 路径/成交手续费持仓一致/次日读取昨日复盘/重启恢复与幂等。
- 另有 API 冒烟测试、P1/P2 特性测试（扫描字段、相关性、信号撤销/过期、LLM 降级、历史相似行情、备份、抓取失败、并发重复记账、系统监控/备份接口）——当前 **24 passed**。

## 安全红线

- 唯一硬风控参数：`config/risk_rules.yaml`（sha256 校验，`futures_ai/risk.py` 读取；AI 不可修改/绕过）。
- 所有账本写入经 `ledger.py`，写审计链 `audit_log`；重复成交消息不重复入账。
- `.opencode/opencode.json` 对 `config/risk_rules.yaml`、`config/risk_rules.sha256`、`futures_ai/risk.py` 设置 edit deny。
- 系统不包含任何实盘下单接口。
