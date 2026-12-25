/* TowerClaw V1.1 · 风控与策略验证 */
function pageVerify() {
  const tab = state.tabs.verify;
  const items = [['risk', '风控中心'], ['backtest', '策略回测'], ['predict', 'AI 预测评估'], ['data', '数据质量']];
  let body = '';
  if (tab === 'risk') body = verifyRiskBody();
  else if (tab === 'backtest') body = verifyBacktestBody();
  else if (tab === 'predict') body = verifyPredictBody();
  else body = verifyDataBody();
  return `<div class="toolbar" style="margin-bottom:12px">${segTabs(items, tab, 'verify')}<div class="grow"></div>${mockTag}</div>${body}`;
}

function verifyRiskBody() {
  const cfg = state.config, expo = currentExposure(), acc = accountSummary(), positions = state.positions || [];
  const rules = computeRules();
  const rulesHtml = rules.map((r) => `<div class="rule-row"><div class="rule-main"><span class="dot ${r.status === 'warn' ? 'dot-warn' : 'dot-ok'}"></span><span>${r.name}</span></div>
    <div style="display:flex;align-items:center;gap:10px"><div><div class="rule-cur">${r.cur}</div><div class="rule-lim">限额 ${r.lim}</div></div><span class="pill ${r.status === 'warn' ? 'pill-warn' : 'pill-ok'}">${r.status === 'warn' ? '预警' : '正常'}</span></div></div>`).join('');
  const sectors = ['黑色', '能化', '农产品', '有色', '金融'];
  const expoRows = ['黑色', '能化', '农产品', '有色'].map((k) => { const val = (expo.bySector[k] || 0) / cfg.equity * 100; return `<div class="expo-row"><div class="expo-k">${k}</div><div class="bar ${k === '黑色' ? 'up' : k === '能化' ? 'down' : ''}"><i style="width:${Math.min(100, val * 1.5)}%"></i></div><div class="expo-v">${val.toFixed(1)}%</div></div>`; }).join('');
  const cash = Math.max(0, 100 - expo.totalMargin / cfg.equity * 100);
  const marginPct = expo.totalMargin / cfg.equity * 100;
  const longCount = positions.filter((p) => p.dir === 'long').length, shortCount = positions.length - longCount;
  const alerts = ALERTS.map((a) => `<div class="event-item"><div class="et">${a.t}</div><div class="em"><div class="en" style="font-weight:500;font-size:12px;line-height:1.5"><span class="dot ${a.lv === 'danger' ? 'dot-danger' : a.lv === 'warn' ? 'dot-warn' : 'dot-ok'}" style="margin-right:6px"></span>${a.msg}</div></div></div>`).join('');
  return `
  ${state.emergency ? `<div class="banner banner-danger" style="margin-bottom:14px"><span class="bi">■</span><span><b>已触发人工紧急停止</b>：停止新开仓并进入风控模式，现有持仓保留但禁止加仓。原型为前端持久化开关，正式版须由后端风控网关强制执行。</span></div>` : ''}
  <div class="banner banner-warn" style="margin-bottom:14px"><span class="bi">!</span><span>风控数值均由当前持仓、交易记录与参数实时计算（模拟数据）；正式版由独立后端风控网关执行，AI 不可绕过。</span></div>
  <div class="stats-grid">
    <div class="stat"><div class="stat-label">保证金占用</div><div class="stat-value">${marginPct.toFixed(1)}%</div><div class="stat-foot">上限 ${cfg.maxMarginPct}% · ${marginPct <= cfg.maxMarginPct ? '正常' : '超限'}</div></div>
    <div class="stat"><div class="stat-label">当日已实现盈亏</div><div class="stat-value ${acc.todayPnl >= 0 ? 'up' : 'down'}">${signed(acc.todayPnl, 0)}</div><div class="stat-foot">当日最大亏损限额 −¥${fmt(cfg.equity * 0.02, 0)}</div></div>
    <div class="stat"><div class="stat-label">累计最大回撤</div><div class="stat-value down">−${acc.mdd.toFixed(1)}%</div><div class="stat-foot">上限 −8% · 由资金曲线计算</div></div>
    <div class="stat"><div class="stat-label">持仓合约 / 总手</div><div class="stat-value">${expo.contracts}<span class="muted" style="font-size:13px;font-weight:500"> / ${cfg.maxContracts} 个</span></div><div class="stat-foot">总手 ${expo.totalLots}/${cfg.maxTotalLots} · 单品种 ≤ ${cfg.maxSingleLots}</div></div>
  </div>
  <div class="grid-12">
    <div class="card c7"><div class="card-head"><div class="card-title">${icon('verify', 14)} 风控规则清单</div><div class="card-sub">确定性程序执行 · 随参数与持仓实时更新</div></div><div class="card-body">${rulesHtml}</div></div>
    <div class="card c5"><div class="card-head"><div class="card-title">${icon('scan', 14)} 当前风险敞口</div><div class="card-sub">按板块 / 方向</div></div>
      <div class="card-body"><div class="card-sub" style="margin-bottom:6px">板块保证金敞口（占权益）</div>${expoRows}
        <div class="expo-row"><div class="expo-k">现金</div><div class="bar"><i style="width:${cash}%;background:#33455f"></i></div><div class="expo-v">${cash.toFixed(1)}%</div></div>
        <hr class="sep"/><div class="card-sub" style="margin-bottom:8px">方向分布</div>
        <div style="display:flex;gap:10px"><div class="metric" style="flex:1"><div class="k">多头</div><div class="v up">${longCount} 笔</div><div class="s">${positions.filter((p) => p.dir === 'long').map((p) => p.code).join(' / ')}</div></div><div class="metric" style="flex:1"><div class="k">空头</div><div class="v down">${shortCount} 笔</div><div class="s">${positions.filter((p) => p.dir === 'short').map((p) => p.code).join(' / ')}</div></div></div>
        <hr class="sep"/><div class="card-sub" style="margin-bottom:6px">人工控制</div>
        <button class="btn btn-danger btn-block btn-lg" data-action="stop-open">■ 人工紧急停止</button>
        ${state.emergency ? `<button class="btn btn-block" style="margin-top:8px" data-action="restore-emergency">确认恢复交易（需人工）</button>` : ''}
        <div class="card-sub" style="margin-top:6px;text-align:center">持久化状态（原型 localStorage）；正式版由后端风控网关执行，含权限与审批</div>
      </div></div>
    <div class="card c12"><div class="card-head"><div class="card-title">${icon('news', 14)} 风险告警</div><div class="card-sub">实时 / 定时</div></div><div class="card-body">${alerts}</div></div>
  </div>`;
}

function verifyBacktestBody() {
  const b = BACKTEST;
  const metricCards = b.metrics.map(([k, v]) => `<div class="metric"><div class="k">${k}</div><div class="v">${v}</div></div>`).join('');
  const rows = (arr) => arr.map(([k, v]) => `<div class="kv-row"><span class="kv-k">${k}</span><span class="kv-v">${v}</span></div>`).join('');
  return `
  <div class="banner banner-warn" style="margin-bottom:14px"><span class="bi">!</span><span><b>基础回测框架（V1 提前）</b>：当前结果为合成行情上的模拟回测，用于演示流程与数据结构，不构成策略有效性结论。</span></div>
  <div class="grid-12">
    <div class="card c5"><div class="card-head"><div class="card-title">${icon('verify', 14)} 回测配置</div><div class="card-sub">历史行情回放 · 样本内外测试</div></div>
      <div class="card-body">
        <div class="kv-row"><span class="kv-k">品种</span><span class="kv-v">${b.config.breed}</span></div>
        <div class="kv-row"><span class="kv-k">周期</span><span class="kv-v">${b.config.tf}</span></div>
        <div class="kv-row"><span class="kv-k">策略</span><span class="kv-v">${b.config.strategy}</span></div>
        <div class="kv-row"><span class="kv-k">样本内</span><span class="kv-v">${b.config.inSample}</span></div>
        <div class="kv-row"><span class="kv-k">样本外</span><span class="kv-v">${b.config.outSample}</span></div>
        <div class="kv-row"><span class="kv-k">手续费 / 滑点</span><span class="kv-v">${b.config.fee} / ${b.config.slip}</span></div>
        <div class="kv-row"><span class="kv-k">换月处理</span><span class="kv-v">${b.config.roll}</span></div>
        <div class="kv-row"><span class="kv-k">数据</span><span class="kv-v amber">${b.config.data}</span></div>
        <button class="btn btn-primary btn-block" style="margin-top:12px" data-action="run-backtest">运行模拟回测</button>
      </div></div>
    <div class="card c7"><div class="card-head"><div class="card-title">${icon('verify', 14)} 回测结果（样本内 + 样本外）</div><div class="card-sub">费用与换月已计入</div></div>
      <div class="card-body"><div class="metric-grid" style="grid-template-columns:repeat(4,1fr)">${metricCards}</div>
        <hr class="sep"/>
        <div style="display:flex;gap:14px"><div style="flex:1"><div class="card-title" style="font-size:12px;margin-bottom:4px">样本内</div>${rows(b.inSample)}</div><div style="flex:1"><div class="card-title" style="font-size:12px;margin-bottom:4px">样本外</div>${rows(b.outSample)}</div></div>
        <div class="banner banner-info" style="margin-top:12px"><span class="bi">i</span><span>样本外表现弱于样本内，说明策略可能过拟合；正式版需做参数敏感性分析与滚动验证。</span></div>
      </div></div>
    <div class="card c7"><div class="card-head"><div class="card-title">${icon('trade', 14)} 模拟回测资金曲线</div><div class="card-sub">合成数据</div></div><div class="card-body">${equitySVG(null, 760, 200)}</div></div>
    <div class="card c5"><div class="card-head"><div class="card-title">${icon('verify', 14)} 防未来数据泄漏</div><div class="card-sub">回测硬性要求</div></div>
      <div class="card-body">${b.guards.map((g) => `<div class="check-item"><div class="check-ico check-ok">✓</div><div class="check-main"><div class="cn">${g}</div></div></div>`).join('')}
        <div class="banner banner-info" style="margin-top:10px"><span class="bi">i</span><span>回测只能使用当时已公开且系统可获得的信息，不能用后来公布的数据解释过去的交易。</span></div></div></div>
  </div>`;
}

function verifyPredictBody() {
  const verified = PREDICTIONS.filter((p) => p.status === '已验证');
  const correct = verified.filter((p) => p.correct).length;
  const pending = PREDICTIONS.filter((p) => p.status === '评估中').length;
  const rows = PREDICTIONS.map((p) => `<tr>
    <td class="l muted">${p.date}</td>
    <td class="l"><div class="vname"><span class="code">${p.code}</span><span class="nm">${p.name}</span></div></td>
    <td class="c">${dirPill(p.dir)}</td><td class="c">${p.horizon}</td><td class="c"><span class="tag">${p.conf}</span></td>
    <td class="num">${fmtPrice(p.entry)}</td><td class="num">${p.actual === null ? '—' : fmtPrice(p.actual)}</td>
    <td class="c">${p.status === '已验证' ? (p.correct ? '<span class="pill pill-ok">有效</span>' : '<span class="pill pill-danger">偏差</span>') : '<span class="pill pill-neutral">评估中</span>'}</td>
    <td class="l muted">${p.note}</td></tr>`).join('');
  return `
  <div class="banner banner-warn" style="margin-bottom:14px"><span class="bi">!</span><span><b>AI 预测效果评估（模拟记录）</b>：系统每次给出判断都会保存当时的结论、数据快照、置信度与失效条件，之后对照真实结果统计有效性。样本量很小，仅供流程与数据结构演示。</span></div>
  <div class="stats-grid">
    <div class="stat"><div class="stat-label">已验证预测</div><div class="stat-value">${verified.length}</div><div class="stat-foot">评估中 ${pending} 条</div></div>
    <div class="stat"><div class="stat-label">方向准确率</div><div class="stat-value">${(correct / verified.length * 100).toFixed(1)}%</div><div class="stat-foot">${correct} / ${verified.length}（模拟）</div></div>
    <div class="stat"><div class="stat-label">样本量</div><div class="stat-value">${PREDICTIONS.length}</div><div class="stat-foot">样本过少，暂不用于参数调整</div></div>
    <div class="stat"><div class="stat-label">记录机制</div><div class="stat-value" style="font-size:16px">快照 + 失效条件</div><div class="stat-foot">可追溯、可比对</div></div>
  </div>
  <div class="card"><div class="card-head"><div class="card-title">${icon('ai', 14)} 预测记录与实际对照</div><div class="card-sub">每次判断留痕 · 结束后复盘</div></div>
    <div class="card-body tight"><table class="table"><thead><tr><th class="l">日期</th><th class="l">品种</th><th class="c">方向</th><th class="c">周期</th><th class="c">置信度</th><th>预测时价格</th><th>实际价格</th><th class="c">结果</th><th class="l">说明</th></tr></thead><tbody>${rows}</tbody></table>
    <div class="card-sub" style="padding:10px 8px 4px">准确率只统计已验证样本；待样本积累后再用于评估 AI 研究能力与策略有效性。</div></div></div>`;
}

function verifyDataBody() {
  const rows = DATA_SOURCES.map((s) => { const st = s.status === '正常' ? 'pill-ok' : s.status === '模拟' ? 'pill-warn' : 'pill-neutral'; return `<tr>
    <td class="l">${s.name}</td><td class="c"><span class="tag">${s.type}</span></td><td class="c"><span class="pill ${st}">${s.status}</span></td>
    <td class="c">${s.delay}</td><td class="c">${s.cover}</td><td class="l muted">${s.updated}</td><td class="c">${s.conf}</td></tr>`; }).join('');
  const checks = [['来源', '每条重要数据记录来源机构'], ['时间', '原始发布时间 / 采集时间 / 交易时间'], ['状态', '正常 / 延迟 / 缺失 / 异常'], ['类型', '实时 / 历史 / 估算 / 模拟'], ['可信度', '来源可靠性与数据质量评价'], ['修订', '数据是否经修订及版本'], ['关联', '关联品种与事件'], ['原文', '原始数据或原文链接']];
  return `
  <div class="grid-12">
    <div class="card c8"><div class="card-head"><div class="card-title">${icon('verify', 14)} 数据源健康度</div><div class="card-sub">行情 · 资讯 · 基本面 · 宏观</div></div>
      <div class="card-body tight"><table class="table"><thead><tr><th class="l">数据源</th><th class="c">类型</th><th class="c">状态</th><th class="c">延迟</th><th class="c">覆盖</th><th class="l">最后更新</th><th class="c">可信度</th></tr></thead><tbody>${rows}</tbody></table>
        <div class="chips" style="padding:10px 8px 2px"><span class="tag amber">模拟</span><span class="tag">已连接</span><span class="tag">正常</span><span class="tag">延迟</span><span class="tag">部分缺失</span><span class="tag">异常</span><span class="tag">未接入</span><span class="tag">断开</span></div>
        <div class="card-sub" style="padding:4px 8px 4px">状态口径：区分“接口连接”与“数据有效”。原型全部为模拟数据；正式版接入 CTP 行情、交易所公开口径、资讯源与 DeepSeek，并持续监控质量。</div>
        <div class="banner banner-info" style="margin:8px 8px 4px"><span class="bi">i</span><span>合约主数据：主力合约示例已按 2026-12 之后月份更新（如 RB2705 / CU2702 / I2705）；健康检查与换月由合约主数据动态维护。</span></div></div></div>
    <div class="card c4"><div class="card-head"><div class="card-title">${icon('verify', 14)} 数据治理字段</div><div class="card-sub">每条重要数据的统一属性</div></div>
      <div class="card-body">${checks.map(([k, v]) => `<div class="kv-row"><span class="kv-k">${k}</span><span class="kv-v" style="font-weight:500;text-align:right;max-width:70%">${v}</span></div>`).join('')}
        <div class="banner banner-info" style="margin-top:10px"><span class="bi">i</span><span>同时需解决国内外时区、节假日、夜盘、换月与计价单位差异。</span></div></div></div>
  </div>`;
}
