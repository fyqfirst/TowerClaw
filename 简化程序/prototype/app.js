/* AITC V3.2 — 高保真原型交互（纯静态，无外部依赖） */
(function () {
  "use strict";

  const ICONS = {
    dashboard: '<svg viewBox="0 0 24 24"><path d="M3 3h8v8H3V3Zm10 0h8v5h-8V3ZM3 13h8v8H3v-8Zm10-3h8v11h-8V10Z"/></svg>',
    org: '<svg viewBox="0 0 24 24"><path d="M12 2a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM4 14a3 3 0 1 0 0 6 3 3 0 0 0 0-6Zm16 0a3 3 0 1 0 0 6 3 3 0 0 0 0-6Zm-8 2a3 3 0 1 0 0 6 3 3 0 0 0 0-6Z"/></svg>',
    decision: '<svg viewBox="0 0 24 24"><path d="M12 2 4 5v6c0 5 3.4 9.4 8 11 4.6-1.6 8-6 8-11V5l-8-3Zm-1 13-3-3 1.4-1.4L11 12.2l4.6-4.6L17 9l-6 6Z"/></svg>',
    paper: '<svg viewBox="0 0 24 24"><path d="M4 4h16v3H4V4Zm0 5h16v11a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V9Zm4 3v5h8v-5H8Z"/></svg>',
    risk: '<svg viewBox="0 0 24 24"><path d="M12 2 4 5v6c0 5 3.4 9.4 8 11 4.6-1.6 8-6 8-11V5l-8-3Zm1 6h-2v6h2V8Zm0 8h-2v2h2v-2Z"/></svg>'
  };

  const NAV = [
    { id: "dashboard", label: "总览驾驶舱", sub: "OVERVIEW", icon: ICONS.dashboard,
      title: "总览驾驶舱", desc: "全球情报 · 全品种扫描 · 模拟交易状态" },
    { id: "org", label: "AI 组织中心", sub: "AI ORG", icon: ICONS.org,
      title: "AI 组织中心", desc: "CEO + 5 专业 Agent · 任务队列 · 预算" },
    { id: "decision", label: "交易决策中心", sub: "DECISION", icon: ICONS.decision,
      title: "交易决策中心", desc: "独立研究 · 反方审查 · CEO 结论 · 证据链" },
    { id: "paper", label: "模拟交易中心", sub: "PAPER", icon: ICONS.paper,
      title: "模拟交易中心", desc: "账户 · 订单状态机 · 成交 · 持仓" },
    { id: "risk", label: "风控中心", sub: "RISK", icon: ICONS.risk,
      title: "风控中心", desc: "硬风控 · 隔离状态 · 降级 · 审计" }
  ];

  const YUAN = (n) => "¥" + Number(n).toLocaleString("zh-CN");

  const DATA = {
    account: {
      initial: 1000000, equity: 1012480, available: 742300, margin: 270180,
      todayPnl: 3260, totalReturn: 1.248
    },
    breadth: { up: 34, down: 41, flat: 9, total: 84 },
    sectors: [
      { name: "有色", value: 1.8 },
      { name: "贵金属", value: 1.2 },
      { name: "金融期货", value: 0.2 },
      { name: "能源化工", value: 0.4 },
      { name: "黑色", value: -0.6 },
      { name: "农产品", value: -0.9 }
    ],
    agents: [
      { id: "intel", name: "情报研究", role: "01 · INTEL", status: "运行中", color: "amber",
        task: "采集夜盘外盘与早间资讯，标注发布/可用时间", tokens: "12.4k", cost: "¥0.9", score: "—", model: "低成本" },
      { id: "market", name: "市场分析", role: "02 · MARKET", status: "完成", color: "green",
        task: "沪铜 / 螺纹钢 / 沪金 多周期结构分析", tokens: "38.2k", cost: "¥2.6", score: "88", model: "高推理" },
      { id: "strategy", name: "量化策略", role: "03 · STRATEGY", status: "完成", color: "green",
        task: "唐奇安突破 vs AI 过滤，样本外对照", tokens: "31.0k", cost: "¥2.3", score: "84", model: "高推理" },
      { id: "redteam", name: "反方研究", role: "04 · RED TEAM", status: "审查中", color: "amber",
        task: "对沪铜多头逻辑提出反面证据与失效条件", tokens: "19.8k", cost: "¥1.7", score: "—", model: "高推理" },
      { id: "ops", name: "交易运营复盘", role: "05 · OPS", status: "空闲", color: "gray",
        task: "等待日终数据，准备复盘与预测账本评价", tokens: "4.1k", cost: "¥0.2", score: "—", model: "低成本" }
    ],
    tasks: [
      { id: "T-26012", kind: "全品种扫描", agent: "Python", status: "完成", color: "green", dur: "1.8s" },
      { id: "T-26013", kind: "重点品种研究", agent: "市场分析", status: "完成", color: "green", dur: "42s" },
      { id: "T-26014", kind: "反方审查", agent: "反方研究", status: "运行中", color: "amber", dur: "—" },
      { id: "T-26015", kind: "策略对照回测", agent: "量化策略", status: "完成", color: "green", dur: "3m10s" },
      { id: "T-26016", kind: "模拟订单核对", agent: "程序", status: "完成", color: "green", dur: "0.4s" }
    ],
    budgets: [
      { name: "模型 API", spent: 214, total: 600, fill: "blue" },
      { name: "数据行情", spent: 128, total: 250, fill: "amber" },
      { name: "运行基础设施", spent: 0, total: 100, fill: "green" },
      { name: "应急预留", spent: 0, total: 50, fill: "blue" }
    ],
    alerts: [
      { tag: "amber", text: "保证金占用 26.7%，接近 30% 硬上限", sub: "风控引擎 · 14:30" },
      { tag: "blue", text: "CU2602 进入反方审查，暂缓模拟新开仓", sub: "CEO · 14:32" },
      { tag: "amber", text: "海外库存数据修订（v2），已追加新快照", sub: "数据引擎 · 13:58" }
    ],
    opportunities: [
      {
        id: "cu", name: "沪铜", code: "CU2602", exchange: "SHFE", sector: "有色", score: 82,
        direction: "偏多", status: "反方有条件放行", statusColor: "green", updated: "12-26 14:32",
        fields: {
          "方向": "做多（模拟）", "入场区间": "74,800 – 75,100",
          "止损条件": "跌破 74,200 或库存连续两周累积", "目标区间": "76,800 / 78,000",
          "计划持仓周期": "3–5 个交易日", "仓位建议": "≤ 权益 0.5%（2 手）",
          "置信度": "0.68", "市场状态": "趋势偏强"
        },
        opinions: [
          { role: "情报研究", sub: "INTEL", side: "中性偏多", color: "blue", conf: "0.60",
            text: "LME 库存连续两周下降，美元指数走弱；国内现货升水扩大。已标注 2 项数据缺口（进口窗口、冶炼利润）。" },
          { role: "市场分析", sub: "MARKET", side: "看多", color: "red", conf: "0.66",
            text: "日线站上 20/60 均线，4 小时回撤不破前低，量价仓同步走强。市场状态：趋势偏强。" },
          { role: "量化策略", sub: "STRATEGY", side: "有条件通过", color: "amber", conf: "0.62",
            text: "唐奇安突破样本外 +6.4%，AI 过滤后回撤下降；当前信号未触发追高条件，等待回撤入场。" },
          { role: "反方研究", sub: "RED TEAM", side: "有条件放行", color: "green", conf: "0.58",
            text: "反对追涨：若库存去化放缓或美元反弹，多头逻辑失效。要求回落至区间下沿入场，并以 74,200 为止损。" },
          { role: "CEO", sub: "DECISION", side: "做多 · 模拟", color: "purple", conf: "0.68",
            text: "证据强弱中等，采纳反方条件；登记预测后进入模拟交易，仓位 ≤ 0.5% 权益。" }
        ],
        evidence: [
          { claim: "LME 铜库存连续两周下降", source: "LME 每日库存", as_of: "2026-12-26 08:00" },
          { claim: "沪铜现货升水扩大", source: "SMM 现货报价", as_of: "2026-12-26 11:30" },
          { claim: "美元指数走弱", source: "ICE DXY", as_of: "2026-12-26 06:00" },
          { claim: "日线站上 20/60 均线", source: "行情数据 v20261226", as_of: "2026-12-26 15:00" },
          { claim: "唐奇安突破样本外 +6.4%（扣成本）", source: "回测批次 BT-0087", as_of: "2026-12-26" }
        ],
        redteam: {
          verdict: "有条件放行",
          text: "多头逻辑成立但入场位置不佳。必须满足：① 回撤至 74,800–75,100；② 库存未连续两周累积；③ 止损 74,200。任一条件破坏即否决。"
        },
        noTrade: null
      },
      {
        id: "rb", name: "螺纹钢", code: "RB2605", exchange: "SHFE", sector: "黑色", score: 71,
        direction: "偏空", status: "CEO：不交易（观望）", statusColor: "amber", updated: "12-26 14:28",
        fields: {
          "方向": "观望（不交易）", "入场区间": "—",
          "止损条件": "—", "目标区间": "—",
          "计划持仓周期": "—", "仓位建议": "0（不交易）",
          "置信度": "0.41", "市场状态": "震荡偏弱"
        },
        opinions: [
          { role: "情报研究", sub: "INTEL", side: "中性", color: "gray", conf: "0.52",
            text: "社会库存仍小幅去化，炉料成本下移；钢厂利润处于低位。" },
          { role: "市场分析", sub: "MARKET", side: "看空", color: "green", conf: "0.55",
            text: "日线跌破通道下沿，反弹缩量，持仓下降，结构偏弱。" },
          { role: "量化策略", sub: "STRATEGY", side: "通过", color: "amber", conf: "0.50",
            text: "唐奇安空头样本外有效，但信号已部分兑现，当前入场盈亏比不足。" },
          { role: "反方研究", sub: "RED TEAM", side: "否决 / 暂缓", color: "red", conf: "0.57",
            text: "去库仍在持续且空头拥挤；与黑色板块强弱排序存在冲突，建议暂缓。" },
          { role: "CEO", sub: "DECISION", side: "观望 · 不交易", color: "gray", conf: "0.41",
            text: "证据冲突且盈亏比不佳，放弃本次机会并登记未交易记录。" }
        ],
        evidence: [
          { claim: "螺纹钢日线跌破通道下沿", source: "行情数据 v20261226", as_of: "2026-12-26 15:00" },
          { claim: "钢厂利润低位", source: "产业链周报", as_of: "2026-12-25" },
          { claim: "社会库存仍小幅去化", source: "Mysteel 周度库存", as_of: "2026-12-25" }
        ],
        redteam: { verdict: "否决 / 暂缓", text: "去库与价格结构矛盾，空头拥挤度上升；要求补充基差与钢厂检修数据后再评估。" },
        noTrade: "不交易理由：基本面去库与价格结构矛盾，反方提出有效反证；当前价位入场盈亏比 < 1.5，选择观望并登记未交易机会。"
      },
      {
        id: "au", name: "沪金", code: "AU2606", exchange: "SHFE", sector: "贵金属", score: 64,
        direction: "待定", status: "观察", statusColor: "gray", updated: "12-26 14:10",
        fields: {
          "方向": "观察（不交易）", "入场区间": "等待区间突破",
          "止损条件": "—", "目标区间": "—",
          "计划持仓周期": "—", "仓位建议": "0（观察）",
          "置信度": "0.35", "市场状态": "高位震荡"
        },
        opinions: [
          { role: "情报研究", sub: "INTEL", side: "偏多", color: "red", conf: "0.55",
            text: "央行购金与降息预期支撑，实际利率下行。" },
          { role: "市场分析", sub: "MARKET", side: "待定", color: "gray", conf: "0.40",
            text: "高位震荡，方向未明，等待区间突破确认。" },
          { role: "量化策略", sub: "STRATEGY", side: "不适用", color: "gray", conf: "—",
            text: "当前无策略信号触发。" },
          { role: "反方研究", sub: "RED TEAM", side: "暂缓", color: "amber", conf: "0.48",
            text: "高位追多风险收益比不足，事件驱动不确定性高。" },
          { role: "CEO", sub: "DECISION", side: "观察 · 不交易", color: "gray", conf: "0.35",
            text: "证据不足，等待价格与持仓确认，登记观察预测。" }
        ],
        evidence: [
          { claim: "实际利率下行", source: "美债 TIPS", as_of: "2026-12-26 06:00" },
          { claim: "央行购金持续", source: "WGC 月度数据", as_of: "2026-12-20" },
          { claim: "价格处于高位区间震荡", source: "行情数据 v20261226", as_of: "2026-12-26 15:00" }
        ],
        redteam: { verdict: "暂缓", text: "事件驱动不确定性高，区间未突破前不具备趋势波段入场条件。" },
        noTrade: "不交易理由：市场状态为高位震荡，策略无信号；反方认为事件风险高，选择观察并记录前向预测。"
      }
    ],
    orders: [
      { id: "P-20261226-001", contract: "CU2602", side: "买开", qty: 2, price: "74,920", status: "全部成交", color: "green", time: "14:21:08" },
      { id: "P-20261226-002", contract: "RB2605", side: "卖开", qty: 10, price: "3,312", status: "已撤销", color: "gray", time: "14:22:40" },
      { id: "P-20261226-003", contract: "M2605", side: "买开", qty: 8, price: "2,986", status: "全部成交", color: "green", time: "14:31:55" },
      { id: "P-20261226-004", contract: "AU2606", side: "买开", qty: 1, price: "—", status: "失败", color: "red", time: "14:35:12" }
    ],
    positions: [
      { contract: "CU2602", dir: "多", qty: 2, avg: "74,860", last: "75,320", pnl: 4600, pct: "+0.61%" },
      { contract: "RB2605", dir: "空", qty: 0, avg: "—", last: "3,298", pnl: 0, pct: "—" },
      { contract: "M2605", dir: "多", qty: 8, avg: "2,986", last: "2,982", pnl: -320, pct: "-0.13%" }
    ],
    equityCurve: [
      1000000, 1000600, 999400, 1001800, 1003200, 1002700, 1005400, 1006900, 1006100,
      1008800, 1010200, 1009600, 1011400, 1013800, 1012900, 1015200, 1014400, 1016100,
      1015800, 1018400, 1017200, 1019800, 1021500, 1020800, 1019600, 1021200, 1018900,
      1016400, 1013800, 1012480
    ],
    riskGauges: [
      { name: "单笔风险", val: 0.32, max: 0.5, unit: "%", state: "ok", note: "上限 0.5% 权益" },
      { name: "总在险风险", val: 2.1, max: 4, unit: "%", state: "ok", note: "上限 4% 权益" },
      { name: "单一板块风险", val: 1.4, max: 2, unit: "%", state: "ok", note: "上限 2% 权益" },
      { name: "保证金占用", val: 26.7, max: 30, unit: "%", state: "warn", note: "上限 30%，接近阈值" },
      { name: "当日亏损", val: 0.0, max: 2, unit: "%", state: "ok", note: "达 2% 停止新开仓" },
      { name: "策略回撤", val: 3.2, max: 10, unit: "%", state: "ok", note: "达 10% 暂停策略" }
    ],
    isolation: [
      { text: "实盘凭据", sub: "未配置", cls: "ok", ic: "✓" },
      { text: "实盘下单网关", sub: "未安装", cls: "ok", ic: "✓" },
      { text: "模拟环境标识", sub: "env = paper", cls: "lock", ic: "●" },
      { text: "Agent 写权限", sub: "仅提交意图", cls: "ok", ic: "✓" },
      { text: "审计链", sub: "append-only 正常", cls: "ok", ic: "✓" },
      { text: "日终对账", sub: "一致 · 14:35", cls: "ok", ic: "✓" }
    ],
    audit: [
      { ts: "14:35:02", actor: "program", action: "日终对账", target: "通过 · 差异 0" },
      { ts: "14:32:10", actor: "ceo", action: "创建决策草稿", target: "CU2602" },
      { ts: "14:31:55", actor: "program", action: "模拟成交回报", target: "P-20261226-003" },
      { ts: "14:25:12", actor: "agent", action: "反方提交反证", target: "RB2605" },
      { ts: "14:21:08", actor: "program", action: "硬风控通过", target: "CU2602" },
      { ts: "14:20:41", actor: "ceo", action: "登记预测", target: "PRED-0012" },
      { ts: "14:18:03", actor: "user", action: "下达指令", target: "全品种扫描" }
    ]
  };

  const state = { page: "dashboard", opp: "cu" };

  /* ---------- helpers ---------- */
  function pill(text, color) {
    return '<span class="pill ' + color + '"><i></i>' + text + '</span>';
  }

  function delta(text, cls) {
    return '<span class="' + cls + ' mono">' + text + '</span>';
  }

  function equitySvg(points) {
    const w = 640, h = 180, pad = 14;
    const min = Math.min.apply(null, points) * 0.999;
    const max = Math.max.apply(null, points) * 1.001;
    const span = (max - min) || 1;
    const pts = points.map(function (v, i) {
      const x = pad + i * (w - 2 * pad) / (points.length - 1);
      const y = pad + (1 - (v - min) / span) * (h - 2 * pad);
      return [x, y];
    });
    const line = pts.map(function (p) { return p[0].toFixed(1) + "," + p[1].toFixed(1); }).join(" ");
    const area = pad + "," + (h - pad) + " " + line + " " + (w - pad) + "," + (h - pad);
    const last = pts[pts.length - 1];
    return '<svg class="equity-svg" viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="none">' +
      '<defs><linearGradient id="eqg" x1="0" y1="0" x2="0" y2="1">' +
      '<stop offset="0" stop-color="#4c8dff" stop-opacity="0.30"/>' +
      '<stop offset="1" stop-color="#4c8dff" stop-opacity="0"/>' +
      '</linearGradient></defs>' +
      '<polygon points="' + area + '" fill="url(#eqg)"/>' +
      '<polyline points="' + line + '" fill="none" stroke="#4c8dff" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>' +
      '<circle cx="' + last[0].toFixed(1) + '" cy="' + last[1].toFixed(1) + '" r="3.5" fill="#9cc0ff" stroke="#0c1119" stroke-width="2"/>' +
      '</svg>';
  }

  function sectorRows() {
    const maxAbs = 2;
    return DATA.sectors.map(function (s) {
      const pct = Math.min(Math.abs(s.value) / maxAbs, 1) * 50;
      const fill = s.value >= 0
        ? '<div class="sector-fill pos" style="width:' + pct + '%"></div>'
        : '<div class="sector-fill neg" style="width:' + pct + '%"></div>';
      const cls = s.value >= 0 ? "up" : "down";
      const sign = s.value > 0 ? "+" : "";
      return '<div class="sector-row"><span class="name">' + s.name + '</span>' +
        '<div class="sector-track"><div class="sector-mid"></div>' + fill + '</div>' +
        '<span class="val ' + cls + '">' + sign + s.value.toFixed(1) + '%</span></div>';
    }).join("");
  }

  function agentStatusDot(color) {
    const map = { green: "var(--down)", amber: "var(--amber)", gray: "var(--dim)", red: "var(--up)", blue: "var(--accent)" };
    return '<span class="st" style="background:' + (map[color] || map.gray) + '"></span>';
  }

  function agentStrip() {
    return DATA.agents.concat([{ name: "CEO", status: "决策中", color: "blue" }]).map(function (a) {
      return '<div class="agent-pill">' + agentStatusDot(a.color) +
        '<span class="nm">' + a.name + '</span>' +
        '<span class="ck">' + (a.status || "") + '</span></div>';
    }).join("");
  }

  /* ---------- page: dashboard ---------- */
  function renderDashboard() {
    const acc = DATA.account;
    const b = DATA.breadth;
    const cu = DATA.opportunities[0];

    const kpis =
      '<div class="grid kpi-grid">' +
        kpi("模拟权益", YUAN(acc.equity), '<span class="up mono">+1.25%</span><span>累计</span>') +
        kpi("今日盈亏", "+" + YUAN(acc.todayPnl), '<span class="up mono">+0.32%</span><span>日收益</span>') +
        kpi("持仓", "3 <small>个</small>", '<span class="muted">保证金占用</span><span class="mono">26.7%</span>') +
        kpi("风险状态", "正常", '<span class="amber">1 项阈值接近</span>') +
        kpi("本月预算", "342 <small>/ 1000</small>", '<span class="muted">模型 214 · 数据 128</span>') +
      '</div>';

    const marketCard =
      '<div class="card">' +
        '<div class="card-h"><div class="t">市场概览 · 国内期货</div><div class="meta">全品种 84 · 日线收盘</div></div>' +
        '<div class="muted" style="font-size:11px;margin-bottom:9px">涨跌分布（上涨 / 平盘 / 下跌）</div>' +
        '<div class="breadth">' +
          '<span class="up mono">上涨 ' + b.up + '</span>' +
          '<div class="breadth-bar">' +
            '<span style="flex:' + b.up + ';background:linear-gradient(90deg,#d64545,#f47a7a)"></span>' +
            '<span style="flex:' + b.flat + ';background:#3a475c"></span>' +
            '<span style="flex:' + b.down + ';background:linear-gradient(90deg,#2bbf7f,#1a9c66)"></span>' +
          '</div>' +
          '<span class="down mono right">下跌 ' + b.down + '</span>' +
        '</div>' +
        '<div style="height:1px;background:var(--line);margin:16px 0"></div>' +
        '<div class="muted" style="font-size:11px;margin-bottom:11px">板块强弱（日内加权涨跌）</div>' +
        '<div class="sector-list">' + sectorRows() + '</div>' +
      '</div>';

    const decisionCard =
      '<div class="card">' +
        '<div class="card-h"><div class="t">今日 CEO 决策</div><div class="meta">14:32 更新</div></div>' +
        '<div class="decision-banner">' +
          '<div class="ic">A</div>' +
          '<div><div class="tt">重点机会：' + cu.name + ' ' + cu.code + ' · 偏多（模拟）</div>' +
          '<div class="ss">反方有条件放行 · 置信度 0.68 · 等待回落至 74,800–75,100 入场，仓位 ≤ 0.5% 权益。</div></div>' +
        '</div>' +
        '<div class="alert-list">' +
          DATA.alerts.map(function (a) {
            return '<div class="alert-item"><span class="tag ' + a.tag + '">' + (a.tag === "amber" ? "关注" : "提示") + '</span>' +
              '<div>' + a.text + '<small>' + a.sub + '</small></div></div>';
          }).join("") +
        '</div>' +
      '</div>';

    const oppTable =
      '<div class="card">' +
        '<div class="card-h"><div class="t">今日机会扫描</div><div class="meta">Python 全品种扫描 → AI 仅研究候选</div></div>' +
        '<div class="tbl-wrap"><table>' +
          '<thead><tr><th>品种 / 合约</th><th>板块</th><th class="num">评分</th><th>方向</th><th>状态</th><th class="num">置信度</th><th>更新时间</th></tr></thead><tbody>' +
          DATA.opportunities.map(function (o) {
            return '<tr class="opp-row" data-opp="' + o.id + '">' +
              '<td><b>' + o.name + '</b> <span class="mono muted">' + o.code + '</span></td>' +
              '<td>' + o.sector + '</td>' +
              '<td class="num">' + o.score + '</td>' +
              '<td>' + o.direction + '</td>' +
              '<td>' + pill(o.status, o.statusColor) + '</td>' +
              '<td class="num">' + (o.fields["置信度"] || "—") + '</td>' +
              '<td class="mono muted">' + o.updated + '</td></tr>';
          }).join("") +
          '</tbody></table></div>' +
      '</div>';

    const bottom =
      '<div class="grid two-col-even">' +
        '<div class="card">' +
          '<div class="card-h"><div class="t">Agent 工作状态</div><div class="meta">1 CEO + 5 专业 Agent</div></div>' +
          '<div class="agent-strip">' + agentStrip() + '</div>' +
          '<div class="muted" style="font-size:11px;margin-top:12px">常规扫描与风控由 Python 完成；无候选机会时不调用研究 Agent。</div>' +
        '</div>' +
        '<div class="card">' +
          '<div class="card-h"><div class="t">风控与隔离摘要</div><div class="meta">PAPER · 实盘禁用</div></div>' +
          '<div class="alert-list">' +
            '<div class="alert-item"><span class="tag blue">隔离</span><div>实盘凭据未配置 · 下单网关未安装 · 模拟环境标识 paper</div></div>' +
            '<div class="alert-item"><span class="tag amber">阈值</span><div>保证金占用 26.7% / 30%，接近硬上限<small>超过后程序自动拒绝新开仓</small></div></div>' +
            '<div class="alert-item"><span class="tag amber">降级</span><div>当前无降级；数据、对账、审计链均正常</div></div>' +
          '</div>' +
        '</div>' +
      '</div>';

    return kpis + '<div class="grid two-col">' + marketCard + decisionCard + '</div>' + oppTable + bottom;
  }

  function kpi(label, val, sub) {
    return '<div class="card kpi"><div class="k-label">' + label + '</div>' +
      '<div class="k-val">' + val + '</div><div class="k-sub">' + sub + '</div></div>';
  }

  /* ---------- page: org ---------- */
  function renderOrg() {
    const ceo =
      '<div class="card">' +
        '<div class="card-h"><div class="t">CEO · 总指挥</div><div class="meta">Codex 主 Agent · 唯一日常入口</div></div>' +
        '<div class="ceo-card">' +
          '<div class="ceo-avatar">CEO</div>' +
          '<div class="ceo-info"><div class="nm">AITC CEO</div>' +
            '<div class="ds">当前任务：汇总沪铜研究结论，等待反方审查完成 → 形成模拟交易决策</div></div>' +
          '<div class="ceo-stats">' +
            '<div class="ceo-stat"><div class="v">' + pill("决策汇总中", "blue") + '</div><div class="l">当前状态</div></div>' +
            '<div class="ceo-stat"><div class="v mono">6</div><div class="l">在线 Agent</div></div>' +
            '<div class="ceo-stat"><div class="v mono">21</div><div class="l">今日任务</div></div>' +
            '<div class="ceo-stat"><div class="v mono">¥18.4</div><div class="l">今日模型费用</div></div>' +
            '<div class="ceo-stat"><div class="v">' + pill("1000 元/月", "green") + '</div><div class="l">预算口径（全含）</div></div>' +
          '</div>' +
        '</div>' +
      '</div>';

    const agentCards = '<div class="agent-grid">' + DATA.agents.map(function (a) {
      return '<div class="card agent-card">' +
        '<div class="ac-top"><div><div class="ac-name">' + a.name + '</div><div class="ac-role">' + a.role + '</div></div>' +
        pill(a.status, a.color) + '</div>' +
        '<div class="ac-task">' + a.task + '</div>' +
        '<div class="ac-foot"><span>Tokens <b>' + a.tokens + '</b></span><span>费用 <b>' + a.cost + '</b></span><span>模型 <b>' + a.model + '</b></span></div>' +
      '</div>';
    }).join("") + '</div>';

    const taskTable =
      '<div class="card">' +
        '<div class="card-h"><div class="t">任务队列</div><div class="meta">持久化 · 幂等 · 可恢复</div></div>' +
        '<div class="tbl-wrap"><table><thead><tr><th>任务</th><th>类型</th><th>执行者</th><th>状态</th><th class="num">耗时</th></tr></thead><tbody>' +
        DATA.tasks.map(function (t) {
          return '<tr><td class="mono muted">' + t.id + '</td><td>' + t.kind + '</td><td>' + t.agent + '</td>' +
            '<td>' + pill(t.status, t.color) + '</td><td class="num">' + t.dur + '</td></tr>';
        }).join("") +
        '</tbody></table></div>' +
      '</div>';

    const budgetCard =
      '<div class="card">' +
        '<div class="card-h"><div class="t">本月预算（全含 1,000 元）</div><div class="meta">已用 342 · 34%</div></div>' +
        '<div class="gauge-list">' +
        DATA.budgets.map(function (b) {
          const pct = Math.round(b.spent / b.total * 100);
          return '<div class="gauge"><div class="g-top"><span>' + b.name + '</span>' +
            '<span class="gv"><b>' + b.spent + '</b> / ' + b.total + ' 元 · ' + pct + '%</span></div>' +
            '<div class="bar"><div class="bar-fill ' + b.fill + '" style="width:' + pct + '%"></div></div></div>';
        }).join("") +
        '</div>' +
        '<div class="muted" style="font-size:11px;margin-top:14px">80% 压缩非核心研究 · 100% 停止非必要 AI，保留程序化监控与对账。</div>' +
      '</div>';

    return ceo + agentCards + '<div class="grid two-col">' + taskTable + budgetCard + '</div>';
  }

  /* ---------- page: decision ---------- */
  function renderDecision() {
    const list = '<div class="card">' +
      '<div class="card-h"><div class="t">候选机会</div><div class="meta">3 个 · 点击查看</div></div>' +
      '<div class="opp-list">' +
      DATA.opportunities.map(function (o) {
        const active = o.id === state.opp ? " active" : "";
        return '<div class="opp-card' + active + '" data-opp="' + o.id + '">' +
          '<div class="oc-top"><span class="oc-name">' + o.name + '</span>' + pill(o.status, o.statusColor) + '</div>' +
          '<div class="oc-sub"><span>' + o.code + '</span><span>' + o.sector + '</span><span>' + o.direction + '</span></div>' +
          '<div class="oc-score"><span>评分 ' + o.score + '</span><div class="bar"><div class="bar-fill blue" style="width:' + o.score + '%"></div></div></div>' +
        '</div>';
      }).join("") +
      '</div></div>';

    return '<div class="decision-layout">' + list +
      '<div class="card" id="opp-detail">' + renderOppDetail() + '</div></div>';
  }

  function renderOppDetail() {
    const o = DATA.opportunities.filter(function (x) { return x.id === state.opp; })[0] || DATA.opportunities[0];
    const fieldsHtml = Object.entries(o.fields).map(function (kv) {
      const isMono = /置信度|周期|仓位/.test(kv[0]);
      return '<div class="field"><div class="f-l">' + kv[0] + '</div><div class="f-v' + (isMono ? " mono" : "") + '">' + kv[1] + '</div></div>';
    }).join("");

    const opinionsHtml = o.opinions.map(function (op) {
      return '<div class="opinion">' +
        '<div class="op-role">' + op.role + '<small>' + op.sub + '</small></div>' +
        '<div class="op-body">' + op.text + '</div>' +
        '<div class="op-side">' + pill(op.side, op.color) + '<div class="muted mono" style="font-size:10px;text-align:right;margin-top:4px">' + (op.conf && op.conf !== "—" ? "置信 " + op.conf : "") + '</div></div>' +
      '</div>';
    }).join("");

    const evidenceHtml = o.evidence.map(function (e) {
      return '<div class="evidence"><div class="ev-claim">' + e.claim + '</div>' +
        '<div class="ev-src">' + e.source + ' · ' + e.as_of + '</div></div>';
    }).join("");

    const notradeHtml = o.noTrade ? '<div class="notrade" style="margin-top:14px"><b>' + o.noTrade.split("：")[0] + '：</b>' + o.noTrade.split("：").slice(1).join("：") + '</div>' : "";

    return '<div class="detail-head">' +
        '<div><div class="dh-name">' + o.name + ' <span class="mono muted" style="font-size:13px">' + o.code + '</span></div>' +
        '<div class="dh-sub">' + o.exchange + ' · ' + o.sector + ' · 评分 ' + o.score + ' · 更新 ' + o.updated + '</div></div>' +
        '<div>' + pill(o.direction, o.direction === "偏多" ? "red" : o.direction === "偏空" ? "green" : "gray") + ' ' + pill(o.status, o.statusColor) + '</div>' +
      '</div>' +
      '<div class="fields-grid">' + fieldsHtml + '</div>' +
      '<div class="muted" style="font-size:11px;margin:0 0 8px">独立意见（先独立结论，再有限交叉质询）</div>' +
      '<div class="opinions">' + opinionsHtml + '</div>' +
      '<div class="card" style="padding:12px 14px;background:rgba(245,165,36,0.055);border-color:rgba(245,165,36,0.22);margin-bottom:14px">' +
        '<div style="font-size:11px;color:#f7b95f;margin-bottom:4px">反方审查结论：' + o.redteam.verdict + '</div>' +
        '<div style="font-size:12px;color:#d9c29a;line-height:1.55">' + o.redteam.text + '</div>' +
      '</div>' +
      '<div class="muted" style="font-size:11px;margin:0 0 8px">证据链（事实与 AI 结论分表保存）</div>' +
      '<div class="evidence-list">' + evidenceHtml + '</div>' +
      notradeHtml;
  }

  /* ---------- page: paper ---------- */
  function renderPaper() {
    const acc = DATA.account;
    const acctGrid = '<div class="account-grid">' +
      acct("账户权益", YUAN(acc.equity), "up") +
      acct("可用资金", YUAN(acc.available), "") +
      acct("保证金占用", YUAN(acc.margin), "") +
      acct("今日盈亏", "+" + YUAN(acc.todayPnl), "up") +
      acct("累计收益率", "+" + acc.totalReturn.toFixed(2) + "%", "up") +
    '</div>';

    const equityCard =
      '<div class="card">' +
        '<div class="card-h"><div class="t">资金曲线</div><div class="meta">初始 1,000,000 · 模拟账户</div></div>' +
        equitySvg(DATA.equityCurve) +
      '</div>';

    const ordersCard =
      '<div class="card">' +
        '<div class="card-h"><div class="t">订单（状态机）</div><div class="meta">幂等键 · 断线恢复 · 可核对</div></div>' +
        '<div class="fsm" style="margin-bottom:12px">' +
          '<span class="node">待提交</span><span class="arr">→</span>' +
          '<span class="node">已提交</span><span class="arr">→</span>' +
          '<span class="node">部分成交</span><span class="arr">→</span>' +
          '<span class="node active">全部成交</span>' +
          '<span class="arr">|</span><span class="node">撤销中</span><span class="arr">→</span>' +
          '<span class="node">已撤销</span><span class="arr">|</span><span class="node">失败</span>' +
        '</div>' +
        '<div class="tbl-wrap"><table><thead><tr><th>订单号</th><th>合约</th><th>方向</th><th class="num">数量</th><th class="num">价格</th><th>状态</th><th>时间</th></tr></thead><tbody>' +
        DATA.orders.map(function (od) {
          return '<tr><td class="mono muted">' + od.id + '</td><td class="mono">' + od.contract + '</td><td>' + od.side + '</td>' +
            '<td class="num">' + od.qty + '</td><td class="num">' + od.price + '</td>' +
            '<td>' + pill(od.status, od.color) + '</td><td class="mono muted">' + od.time + '</td></tr>';
        }).join("") +
        '</tbody></table></div>' +
      '</div>';

    const positionsCard =
      '<div class="card">' +
        '<div class="card-h"><div class="t">模拟持仓</div><div class="meta">真实可交易合约 · 连续合约仅研究</div></div>' +
        '<div class="tbl-wrap"><table><thead><tr><th>合约</th><th>方向</th><th class="num">手数</th><th class="num">均价</th><th class="num">最新</th><th class="num">浮动盈亏</th><th class="num">收益率</th></tr></thead><tbody>' +
        DATA.positions.map(function (p) {
          const cls = p.pnl > 0 ? "up" : p.pnl < 0 ? "down" : "muted";
          const sign = p.pnl > 0 ? "+" : "";
          return '<tr><td class="mono">' + p.contract + '</td><td>' + p.dir + '</td><td class="num">' + p.qty + '</td>' +
            '<td class="num">' + p.avg + '</td><td class="num">' + p.last + '</td>' +
            '<td class="num ' + cls + '">' + (p.pnl === 0 ? "—" : sign + YUAN(p.pnl)) + '</td>' +
            '<td class="num ' + cls + '">' + p.pct + '</td></tr>';
        }).join("") +
        '</tbody></table></div>' +
        '<div class="muted" style="font-size:11px;margin-top:12px">订单/成交/持仓/资金每日对账；不一致即暂停新开仓，恢复后先核对一致性。</div>' +
      '</div>';

    return acctGrid + equityCard + ordersCard + positionsCard;
  }

  function acct(label, val, cls) {
    return '<div class="card acct"><div class="l">' + label + '</div><div class="v ' + (cls || "") + '">' + val + '</div></div>';
  }

  /* ---------- page: risk ---------- */
  function renderRisk() {
    const gauges = '<div class="card">' +
      '<div class="card-h"><div class="t">硬风控阈值</div><div class="meta">程序引擎 · Agent 无权绕过</div></div>' +
      '<div class="gauge-list">' +
      DATA.riskGauges.map(function (g) {
        const pct = Math.min(g.val / g.max * 100, 100);
        const fill = g.state === "warn" ? "amber" : pct > 75 ? "amber" : "green";
        return '<div class="gauge"><div class="g-top"><span>' + g.name + '</span>' +
          '<span class="gv"><b>' + g.val.toFixed(1) + g.unit + '</b> / ' + g.max + g.unit + '</span></div>' +
          '<div class="bar"><div class="bar-fill ' + fill + '" style="width:' + pct + '%"></div></div>' +
          '<div class="g-note">' + g.note + '</div></div>';
      }).join("") +
      '</div></div>';

    const iso = '<div class="card">' +
      '<div class="card-h"><div class="t">安全隔离状态</div><div class="meta">实盘禁用 · 硬性</div></div>' +
      '<div class="iso-grid">' +
      DATA.isolation.map(function (i) {
        return '<div class="iso-item"><div class="ic ' + i.cls + '">' + i.ic + '</div>' +
          '<div>' + i.text + '<small>' + i.sub + '</small></div></div>';
      }).join("") +
      '</div>' +
      '<div class="alert-list" style="margin-top:14px">' +
        '<div class="alert-item"><span class="tag blue">降级</span><div>行情延迟 / 订单状态不确定 / 风控异常 / 预算耗尽 → 暂停新开仓，保留持仓监控</div></div>' +
        '<div class="alert-item"><span class="tag amber">阈值</span><div>保证金占用 26.7% / 30%，接近硬上限<small>达到上限后程序自动拒绝新开仓</small></div></div>' +
      '</div>' +
    '</div>';

    const audit = '<div class="card">' +
      '<div class="card-h"><div class="t">审计日志（append-only）</div><div class="meta">不可修改 · 不可删除</div></div>' +
      '<div class="tbl-wrap"><table><thead><tr><th>时间</th><th>操作者</th><th>动作</th><th>对象</th></tr></thead><tbody>' +
      DATA.audit.map(function (a) {
        return '<tr><td class="mono muted">' + a.ts + '</td>' +
          '<td><span class="audit-actor ' + a.actor + '">' + a.actor + '</span></td>' +
          '<td>' + a.action + '</td><td class="mono muted">' + a.target + '</td></tr>';
      }).join("") +
      '</tbody></table></div>' +
    '</div>';

    return '<div class="grid two-col">' + gauges + iso + '</div>' + audit;
  }

  /* ---------- router ---------- */
  function renderNav() {
    const nav = document.getElementById("nav");
    nav.innerHTML = NAV.map(function (n) {
      return '<div class="nav-item' + (state.page === n.id ? " active" : "") + '" data-page="' + n.id + '">' +
        n.icon + '<div class="nav-txt"><b>' + n.label + '</b><small>' + n.sub + '</small></div></div>';
    }).join("");

    const mnav = document.getElementById("mobileNav");
    mnav.innerHTML = NAV.map(function (n) {
      return '<div class="m-item' + (state.page === n.id ? " active" : "") + '" data-page="' + n.id + '">' +
        n.icon + '<span>' + n.label.replace("中心", "").replace("AI 组织", "组织") + '</span></div>';
    }).join("");
  }

  function render() {
    const meta = NAV.filter(function (n) { return n.id === state.page; })[0];
    document.getElementById("page-title").textContent = meta.title;
    document.getElementById("page-sub").textContent = meta.desc;
    renderNav();

    const view = document.getElementById("view");
    let html = "";
    if (state.page === "dashboard") html = renderDashboard();
    else if (state.page === "org") html = renderOrg();
    else if (state.page === "decision") html = renderDecision();
    else if (state.page === "paper") html = renderPaper();
    else html = renderRisk();
    view.innerHTML = html;
    bind();
  }

  function bind() {
    document.querySelectorAll("[data-page]").forEach(function (el) {
      el.addEventListener("click", function () {
        state.page = el.getAttribute("data-page");
        state.opp = "cu";
        render();
        window.scrollTo({ top: 0, behavior: "smooth" });
      });
    });

    document.querySelectorAll("[data-opp]").forEach(function (el) {
      el.addEventListener("click", function () {
        const id = el.getAttribute("data-opp");
        if (state.page === "dashboard") {
          state.page = "decision";
          state.opp = id;
          render();
          window.scrollTo({ top: 0, behavior: "smooth" });
          return;
        }
        state.opp = id;
        render();
      });
    });
  }

  render();
})();
