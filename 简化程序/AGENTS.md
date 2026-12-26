# AITC 会话使用说明（给 Codex / 会话助手）

本目录是 AITC V3.2 智能体组织（1 CEO + 5 专业 Agent + 确定性引擎 + 模拟交易）。
用户在**会话中自然语言下达任务**时，由会话助手调用本目录 CLI 执行，不需要手动切换 Agent。

## 常用自然语言 → 执行动作

| 用户说 | 执行命令 |
|---|---|
| 让 CEO 分析今天市场 / 运行今天的每日流程 | `python3 -m aitc cycle --mode live`（无 Key 用 `--mode stub`） |
| 只扫描全品种 / 找今天的机会 | `python3 -m aitc scan` |
| 同步真实行情（免费新浪源） | `python3 -m aitc sync`（可加 `--instrument J`） |
| 生成周复盘 / 月复盘 | `python3 -m aitc review --kind weekly` 或 `--kind monthly` |
| 验证策略 / 看四组对比 | `python3 -m aitc validate --instrument CU` |
| 查看当前模拟持仓/预算/风控/审计 | `python3 -m aitc status` |
| 做安全隔离自检 | `python3 -m aitc safety` |
| 打开左侧看板工作台 | `bash scripts/start.sh` → http://127.0.0.1:8020 |

可选参数：`--date YYYY-MM-DD` 指定交易日；`--mode live|stub`（默认 auto：有 `DEEPSEEK_API_KEY` 用 live，否则 stub）。

## 执行后必须向用户汇报

1. 结论：进入模拟交易 / 观望 / 不交易（附不交易理由）。
2. 风控：硬风控是否通过、单笔/总在险/保证金占用。
3. 成本：本次模型费用与月度预算状态。
4. 报告路径：`reports/company_daily_<date>.md`、`reports/company_weekly_<date>.md`。
5. 若出现降级/异常：明确说明并建议下一步。

## 硬性边界（会话助手不可违反）

- 仅模拟交易（`env=paper`）；不得配置真实账户凭据、不得调用/新增实盘下单接口。
- 不得绕过或修改程序硬风控、审计账本、历史预测记录。
- 不得伪造行情/资讯/回测结果；数据不足时允许并鼓励输出“观望/不交易”。
- 模型预算：总额 1000 元/月（模型 600）；会话助手不得一次性批量触发大量 live 调用。

## 运行依赖

- AITC 工作台服务：`bash scripts/start.sh`（默认 8020，`PORT` 可改）。
- 根项目 TowerClaw 左侧菜单「AI 组织 → AI 智能体团队」通过 `/api/aitc/*` 代理读取 8020 服务。
- 模型 Key：根目录 `.env` 的 `DEEPSEEK_API_KEY`（不写入代码/前端）。
