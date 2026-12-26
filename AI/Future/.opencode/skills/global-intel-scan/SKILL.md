---
name: global-intel-scan
description: 全球情报扫描（全球情报 外盘联动 商品新闻 宏观事件 fetch_intel intel_latest.json）。当需要扫描外盘关键品种、国内商品期货新闻摘要与宏观事件时使用。
---

# 全球情报扫描（global-intel-scan）

## 何时使用
- 每日早盘前（08:30）/ 夜盘前（20:30）情报扫描。
- 用户问“外盘怎么样 / 有什么商品新闻 / 今天有什么宏观事件”。
- 每日行情总指挥汇报的「市场总览」环节需要情报输入。

## 执行步骤
1. 在仓库根目录运行（只读数据）：
   ```bash
   .venv/bin/python scripts/fetch_intel.py
   ```
   脚本 stdout 为 JSON，并写入 `data/snapshots/intel_latest.json`。
2. 读取 `data/snapshots/intel_latest.json`，按以下结构输出（数字全部直接引用）：
   - **外盘联动**：来自 `foreign.items`，列出 名称 / 最新价 / 涨跌幅(%) / 关联内盘品种(`linked_products`)；异动排序直接使用 `top_foreign_movers`。
   - **国内商品新闻摘要**：来自 `news.items`（time、title、summary），最多 8 条，标注来源 SHMET。
   - **宏观事件**：来自 `macro_events.items`（date、time、region、event、importance、actual/forecast/previous）。
   - **数据质量**：`summary` 字段 + `foreign.errors` / `news.errors` / `macro_events.errors`；若 `ok=false` 必须写“数据缺失/失败”。

## 关联内盘品种（来自 JSON `linked_products`）
- 外盘棉花 CT → 棉花 CF / 棉纱 CY
- 外盘黄金 GC → 黄金 AU / 白银 AG
- 外盘白银 SI → 白银 AG
- 外盘原油 CL → 原油 SC / 燃油 FU / 低硫燃料油 LU / 沥青 BU / PTA TA / 甲醇 MA / 塑料 L / 聚丙烯 PP / PVC V / 乙二醇 EG / 苯乙烯 EB / 液化气 PG
- 外盘铜 HG → 铜 CU / 国际铜 BC / 铝 AL / 锌 ZN
- 外盘大豆 S → 豆一 A / 豆二 B / 豆粕 M
- 外盘天然气 NG → 液化气 PG / 塑料 L / 甲醇 MA / 尿素 UR
- 外盘豆油 BO → 豆油 Y / 棕榈油 P / 菜油 OI
- 外盘玉米 C → 玉米 C / 淀粉 CS / 生猪 LH / 鸡蛋 JD

## 铁律
- 禁止心算或二次加工任何涨跌幅、价格；只做引用与排版。
- 情报只用于研究参考，不直接构成下单指令；系统严禁实盘自动下单。
- 禁止修改 `config/risk_rules.yaml` 与 `scripts/risk_check.py`。
- 若脚本失败或字段缺失，明确写“数据缺失/失败”，不得编造。
- 可委派给子智能体 `intel-scanner` 执行。
