---
name: futures-intel
description: 用户问「外盘怎么样」「宏观/政策/消息面」或需要期货情报摘要时使用。运行 fetch_intel.py，抓不到的数据如实标注 N/A，禁止编造新闻。
---

# 全球情报与行业扫描

项目根目录：`/Users/yongqiang/TowerClaw/gemini`。

## 步骤

1. 刷新行情（如当日尚未更新）：
   ```bash
   .venv/bin/python scripts/fetch_market.py
   ```
2. 运行情报采集：
   ```bash
   .venv/bin/python scripts/fetch_intel.py
   ```
3. 读取 `data/snapshots/latest_intel.json`，向用户汇报：
   - 市场涨跌家数、领涨/领跌品种、板块表现（来自本地行情确定性统计）
   - 自动抓取的新闻条目（若可用）
   - `unavailable` 数组：明确告知哪些数据源不可用（网络受限/接口变更），**不得编造**
   - `manual_notes`：引用 `config/intel_manual.md` 中的人工情报（如有）
4. 若用户提供了新的宏观/外盘/库存信息，可建议写入 `config/intel_manual.md`，并在下次生成卡片时自动纳入。
5. 情报只能作为文字背景，**不得**据此改动风控参数、手数、止损或绕过初筛漏斗。

## 子智能体

可委派 `agents/intel-scanner.md` 做情报整理，但仍须遵守「不编造、缺失标 N/A」。
