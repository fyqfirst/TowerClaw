/* TowerClaw V1.1 · 系统管理中心 */
function pageAdmin() {
  const tab = state.tabs.admin;
  const items = [['sources', '数据源'], ['models', '模型与 Agent'], ['tasks', '任务调度'], ['cost', '成本与日志'], ['config', '参数设置']];
  let body = '';
  if (tab === 'sources') body = adminSources();
  else if (tab === 'models') body = adminModels();
  else if (tab === 'tasks') body = adminTasks();
  else if (tab === 'cost') body = adminCost();
  else body = adminConfig();
  return `<div class="toolbar" style="margin-bottom:12px">${segTabs(items, tab, 'admin')}<div class="grow"></div>${mockTag}</div>${body}`;
}

function adminSources() {
  const rows = DATA_SOURCES.map((s) => { const st = s.status === '正常' ? 'pill-ok' : s.status === '模拟' ? 'pill-warn' : 'pill-neutral'; return `<tr><td class="l">${s.name}</td><td class="c"><span class="tag">${s.type}</span></td><td class="c"><span class="pill ${st}">${s.status}</span></td><td class="c">${s.delay}</td><td class="c">${s.cover}</td><td class="l muted">${s.updated}</td><td class="c">${s.conf}</td></tr>`; }).join('');
  return `<div class="card"><div class="card-head"><div class="card-title">${icon('admin', 14)} 数据源接入</div><div class="card-sub">V1 计划：国内行情取 CTP（实盘账户行情 + 仿真/SimNow），基本面带免费交易所口径</div></div>
    <div class="card-body tight"><table class="table"><thead><tr><th class="l">数据源</th><th class="c">类型</th><th class="c">状态</th><th class="c">延迟</th><th class="c">覆盖</th><th class="l">最后更新</th><th class="c">可信度</th></tr></thead><tbody>${rows}</tbody></table>
      <div class="card-sub" style="padding:10px 8px 4px">所有数据带来源 / 数据时间 / 更新 / 状态 / 类型 / 可信度 属性（见「风控与策略验证 → 数据质量」）。</div></div></div>`;
}

function adminModels() {
  const models = [
    ['deepseek-chat', '轻量模型', '新闻去重 / 分类 / 摘要、一般任务', '低'],
    ['deepseek-reasoner（R1）', '推理模型', '综合研判 / 反向验证 / 研究报告 / 复盘归因', '中']
  ];
  const mRows = models.map(([n, type, role, cost]) => `<tr><td class="l"><b>${n}</b></td><td class="c"><span class="tag accent">${type}</span></td><td class="l">${role}</td><td class="c">${cost}</td></tr>`).join('');
  const agents = [
    ['行情分析', '程序（指标计算）', '角色化呈现，不单独调模型'],
    ['资金分析', '程序（量仓计算）', '角色化呈现'],
    ['基本面分析', '程序 + 免费库存口径', '角色化呈现'],
    ['国际资讯', 'deepseek-chat 摘要', '仅重点品种 / 新闻'],
    ['宏观分析', '程序 + 资讯摘要', '角色化呈现'],
    ['跨市场分析', '程序（比价 / 相关）', '角色化呈现'],
    ['综合研判', 'deepseek-reasoner', '4 个关键 LLM 节点之一'],
    ['反向验证', 'deepseek-reasoner', '4 个关键 LLM 节点之一'],
    ['风险控制', '确定性程序', 'AI 不可绕过'],
    ['交易计划 / 复盘', '程序 + deepseek-reasoner', '复盘归因节点']
  ];
  const aRows = agents.map(([n, m, note]) => `<tr><td class="l"><b>${n}</b></td><td class="l">${m}</td><td class="l muted">${note}</td></tr>`).join('');
  return `<div class="grid-12">
    <div class="card c5"><div class="card-head"><div class="card-title">${icon('ai', 14)} 模型接入</div><div class="card-sub">可替换抽象层 · DeepSeek 优先</div></div>
      <div class="card-body tight"><table class="table"><thead><tr><th class="l">模型</th><th class="c">类型</th><th class="l">用途</th><th class="c">Token</th></tr></thead><tbody>${mRows}</tbody></table>
      <div class="banner banner-warn" style="margin:10px 8px"><span class="bi">!</span><span>原型未接入真实模型 API：当前 AI 研判为规则推演演示（证据驱动、无随机结论）；正式版在独立后端接入 DeepSeek，前端不保存密钥。</span></div>
      <div class="banner banner-info" style="margin:10px 8px"><span class="bi">i</span><span>方案为“精简流水线 + 4 个关键 LLM 节点”，界面保留多分析师角色化呈现，不逐个调用模型以控制成本。</span></div></div></div>
    <div class="card c7"><div class="card-head"><div class="card-title">${icon('ai', 14)} Agent 角色与执行方式</div><div class="card-sub">程序负责确定性计算，AI 负责理解与推理</div></div>
      <div class="card-body tight"><table class="table"><thead><tr><th class="l">角色</th><th class="l">执行方式</th><th class="l">说明</th></tr></thead><tbody>${aRows}</tbody></table></div></div>
  </div>`;
}

function adminTasks() {
  const tasks = [
    ['国内开盘前', '汇总海外市场、隔夜新闻、重要事件', '运行', '08:30'],
    ['开盘前研究', '生成今日重点观察品种与风险提示', '运行', '08:50'],
    ['交易时段', '更新行情、扫描异动、触发条件预警', '定时快照', '每 1–5 分钟'],
    ['午间休市', '更新上午分析、检查机会变化', '运行', '11:35'],
    ['国内收盘后', '全市场复盘、更新趋势与候选名单', '运行', '15:10'],
    ['夜盘前', '关注海外变化、事件与夜盘风险', '运行', '20:45'],
    ['每日结束', '汇总信号表现、模拟交易、错误归因', '运行', '23:10'],
    ['每周 / 每月', '策略有效性、数据质量、模型表现审查', '计划', '周末 / 月末']
  ];
  const rows = tasks.map(([t, d, st, tm]) => `<tr><td class="l"><b>${t}</b></td><td class="l">${d}</td><td class="c"><span class="pill ${st === '运行' ? 'pill-ok' : st === '定时快照' ? 'pill-accent' : 'pill-neutral'}">${st}</span></td><td class="l muted">${tm}</td></tr>`).join('');
  return `<div class="card"><div class="card-head"><div class="card-title">${icon('admin', 14)} 每日任务调度</div><div class="card-sub">实际运行时间按交易所交易日历与品种时段自动调整</div></div>
    <div class="card-body tight"><table class="table"><thead><tr><th class="l">时间节点</th><th class="l">系统自动任务</th><th class="c">状态</th><th class="l">触发</th></tr></thead><tbody>${rows}</tbody></table>
      <div class="card-sub" style="padding:10px 8px 4px">原型展示调度结构；正式版需处理夜盘归属下一交易日、节假日与换月。</div></div></div>`;
}

function adminCost() {
  const breakdown = [
    ['资讯去重 / 分类 / 摘要', 'deepseek-chat', '¥0.42', '12 次'],
    ['重点品种综合研判', 'deepseek-reasoner', '¥0.86', '3 次'],
    ['反向验证', 'deepseek-reasoner', '¥0.38', '3 次'],
    ['研究报告 / 复盘', 'deepseek-reasoner', '¥0.18', '2 次']
  ];
  const rows = breakdown.map(([a, m, c, n]) => `<tr><td class="l">${a}</td><td class="l muted">${m}</td><td class="num">${c}</td><td class="c">${n}</td></tr>`).join('');
  const logs = [
    ['14:32:05', '行情快照刷新（26 主力）', 'OK'], ['14:20:11', '资讯去重：合并 4 条同源（美联储纪要）', 'OK'],
    ['13:58:40', 'CU 反向验证完成：支持原判断（置信度中高）', 'OK'], ['13:58:12', 'CU 综合研判完成', 'OK'],
    ['11:02:33', '模拟委托成交：SA2605 空 1 手', 'OK'], ['09:45:20', '风控拦截：I2605 市价开仓（单手风险超预算）', 'WARN']
  ];
  const logRows = logs.map(([t, m, lv]) => `<div class="news-compact"><span class="tm">${t}</span><span class="t">${m}</span><span class="tag ${lv === 'WARN' ? 'amber' : ''}">${lv}</span></div>`).join('');
  return `<div class="grid-12">
    <div class="card c7"><div class="card-head"><div class="card-title">${icon('admin', 14)} Token 成本</div><div class="card-sub">按节点记录 · 费用上限保护</div></div>
      <div class="card-body"><div class="stats-grid" style="grid-template-columns:repeat(3,1fr);margin-bottom:12px">
        <div class="stat"><div class="stat-label">今日已用（模拟）</div><div class="stat-value sm">¥1.84</div><div class="stat-foot">日限 ¥5.00</div></div>
        <div class="stat"><div class="stat-label">本月已用（模拟）</div><div class="stat-value sm">¥28.60</div><div class="stat-foot">月限 ¥100.00</div></div>
        <div class="stat"><div class="stat-label">超限策略</div><div class="stat-value" style="font-size:16px">降级为程序</div><div class="stat-foot">不调 AI</div></div>
      </div>
      <table class="table"><thead><tr><th class="l">节点</th><th class="l">模型</th><th>费用</th><th class="c">次数</th></tr></thead><tbody>${rows}</tbody></table></div></div>
    <div class="card c5"><div class="card-head"><div class="card-title">${icon('admin', 14)} 最近日志</div><div class="card-sub">任务 / 风控 / 撮合（模拟）</div></div><div class="card-body">${logRows}</div></div>
    <div class="card c12"><div class="card-head"><div class="card-title">${icon('verify', 14)} 操作审计（参数 / 紧急停止 / 观察池 / 委托）</div><div class="card-sub">原型本地持久化 · 正式版写入后端审计</div></div>
      <div class="card-body">${(state.auditLog && state.auditLog.length) ? state.auditLog.slice(0, 20).map((l) => `<div class="news-compact"><span class="tm">${l.time}</span><span class="t"><span class="tag accent">${l.action}</span> ${l.detail}</span></div>`).join('') : '<div class="card-sub">暂无操作记录。调整参数、加入观察池、生成委托、紧急停止等操作会记录在此。</div>'}</div></div>
  </div>`;
}

function adminConfig() {
  const cfg = state.config;
  return `<div class="grid-12">
    <div class="card c7"><div class="card-head"><div class="card-title">${icon('admin', 14)} 风险与仓位参数</div><div class="card-sub">修改后实时驱动交易计划与风控中心</div></div>
      <div class="card-body">
        <div class="cfg-grid">
          ${cfgInput('equity', '账户权益', 1000, '元', 1000)}
          ${cfgInput('riskBudgetPct', '单笔风险预算（占权益）', 0.1, '%', 0.1)}
          ${cfgInput('stopPct', '止损距离', 0.1, '%', 0.2)}
          ${cfgInput('maxMarginPct', '最大保证金占用', 5, '%', 5)}
          ${cfgInput('sectorCapPct', '单板块集中度上限', 5, '%', 5)}
          ${cfgInput('maxContracts', '最大持仓合约数', 1, '个', 1)}
          ${cfgInput('maxTotalLots', '最大总持仓手数', 1, '手', 1)}
          ${cfgInput('maxSingleLots', '单品种最大手数', 1, '手', 1)}
          ${cfgInput('brokerBuffer', '券商保证金缓冲', 0.01, '', 0)}
          ${cfgInput('feeRate', '手续费率（双边）', 0.0001, '', 0)}
          ${cfgInput('slippageRate', '滑点率（双边）', 0.0001, '', 0)}
        </div>
        <div class="banner banner-warn" style="margin-top:12px"><span class="bi">!</span><span>建议初始资金 1–5 万元；参数由人工设置并需独立测试与人工验收后用于真实资金。</span></div>
      </div></div>
    <div class="card c5"><div class="card-head"><div class="card-title">${icon('verify', 14)} 当前参数预览</div></div>
      <div class="card-body">
        <div class="kv-row"><span class="kv-k">账户权益</span><span class="kv-v">¥${fmt(cfg.equity, 0)}</span></div>
        <div class="kv-row"><span class="kv-k">单笔风险预算</span><span class="kv-v">¥${fmt(cfg.equity * cfg.riskBudgetPct / 100, 0)}</span></div>
        <div class="kv-row"><span class="kv-k">最大保证金占用</span><span class="kv-v">¥${fmt(cfg.equity * cfg.maxMarginPct / 100, 0)}</span></div>
        <div class="kv-row"><span class="kv-k">单板块上限</span><span class="kv-v">¥${fmt(cfg.equity * cfg.sectorCapPct / 100, 0)}</span></div>
        <div class="kv-row"><span class="kv-k">单边成本合计</span><span class="kv-v">${((cfg.feeRate + cfg.slippageRate) * 100).toFixed(3)}%</span></div>
        <div class="kv-row"><span class="kv-k">券商保证金缓冲</span><span class="kv-v">+${(cfg.brokerBuffer * 100).toFixed(1)}%</span></div>
        <div class="banner banner-info" style="margin-top:10px"><span class="bi">i</span><span>可用资金（权益 − 当前持仓保证金）：¥${fmt(Math.max(0, cfg.equity - currentExposure().totalMargin), 0)}</span></div>
      </div></div>
  </div>`;
}
