/* TowerClaw V1.1 · 全市场扫描 */
function pageScan() {
  const views = [['all', '全部'], ['long', '多头排行'], ['short', '空头排行'], ['start', '趋势启动'], ['cont', '趋势延续'], ['highrisk', '高风险'], ['changed', '变化品种'], ['events', '未来事件']];
  const viewBar = views.map(([k, n]) => `<button class="${state.scannerView === k ? 'active' : ''}" data-action="scanner-view" data-view="${k}">${n}</button>`).join('');
  const sectors = ['全部', '黑色', '有色', '能化', '农产品', '贵金属', '金融'];
  const sectorChips = sectors.map((s) => `<button class="chip ${state.scannerSector === s ? 'active' : ''}" data-action="scanner-sector" data-sector="${s}">${s}</button>`).join('');

  if (state.scannerView === 'events') {
    const rows = EVENTS.map((e) => `<tr><td class="l"><div class="vname"><span class="code">事件</span><span class="nm">${e.name}</span></div></td><td class="l muted">${e.time}</td><td>${impactHtml(e.impact)}</td><td class="l">${e.codes.map((c) => `<span class="tag">${c}</span>`).join(' ')}</td><td class="l muted">${e.note}</td></tr>`).join('');
    return scanShell(viewBar, sectorChips, `<table class="table"><thead><tr><th class="l">事件</th><th class="l">时间</th><th>影响</th><th class="l">潜在影响品种</th><th class="l">关注点</th></tr></thead><tbody>${rows}</tbody></table>`, '未来重要事件与潜在影响品种 · 模拟数据');
  }

  let list = V.slice();
  if (state.scannerView === 'long') list = list.filter((v) => v.dir === 'long');
  else if (state.scannerView === 'short') list = list.filter((v) => v.dir === 'short');
  else if (state.scannerView === 'start') list = list.filter((v) => v.tags.includes('趋势启动'));
  else if (state.scannerView === 'cont') list = list.filter((v) => v.tags.includes('趋势延续'));
  else if (state.scannerView === 'highrisk') list = list.filter((v) => v.tags.includes('高风险') || v.score < 52);
  else if (state.scannerView === 'changed') list = list.filter((v) => Math.abs(v.chgPct) >= 1);
  if (state.scannerSector !== '全部') list = list.filter((v) => v.sector === state.scannerSector);
  if (state.query.trim()) { const q = state.query.trim().toLowerCase(); list = list.filter((v) => v.code.toLowerCase().includes(q) || v.name.includes(state.query.trim())); }
  const s = state.sort;
  list.sort((a, b) => { const ka = s.key === 'chg' ? a.chgPct : s.key === 'oiChg' ? a.oiChg : a[s.key], kb = s.key === 'chg' ? b.chgPct : s.key === 'oiChg' ? b.oiChg : b[s.key]; return (ka - kb) * s.dir; });
  const arrow = (k) => s.key === k ? `<span class="arrow">${s.dir === -1 ? '▼' : '▲'}</span>` : '';
  const th = (k, label) => `<th class="sortable ${s.key === k ? 'sorted' : ''}" data-action="sort" data-key="${k}">${label}${arrow(k)}</th>`;
  const rows = list.map((v) => `<tr class="clickable" data-action="open-variety" data-code="${v.code}">
    <td class="l"><div class="vname"><span class="code">${v.code}</span><div><div class="nm">${v.name}</div><div class="ex">${v.ex} · ${v.contract}</div></div></div></td>
    <td class="l"><span class="tag">${v.sector}</span></td>
    <td class="num">${fmtPrice(v.price)}</td><td class="num ${v.chgPct >= 0 ? 'up' : 'down'}">${pctStr(v.chgPct)}</td>
    <td>${scoreBar(v.trend, v.dir, 46)}</td><td>${scoreBar(v.score, v.dir, 52)}</td><td class="c">${dirPill(v.dir)}</td>
    <td class="num ${v.oiChg >= 0 ? 'up' : 'down'}">${pctStr(v.oiChg)}</td><td class="num">${v.vol} 万</td>
    <td class="l">${v.tags.slice(0, 2).map(tagHtml).join(' ')}</td><td class="c"><span class="muted">研究 →</span></td></tr>`).join('');

  return scanShell(viewBar, sectorChips + `<div class="grow"></div><input id="scan-search" class="input" placeholder="搜索品种 / 代码…" value="${esc(state.query)}" style="width:180px"/>`,
    `<table class="table"><thead><tr><th class="l">品种</th><th class="l">板块</th>${th('price', '最新价')}${th('chg', '涨跌幅')}${th('trend', '趋势强度')}${th('score', '机会评分')}<th class="c">方向</th>${th('oiChg', '持仓变化')}<th class="num">成交量</th><th class="l">信号</th><th class="c">操作</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="11" class="c muted" style="padding:30px">没有匹配的品种</td></tr>`}</tbody></table>`,
    `共 ${list.length} 个品种 · 点击表头排序 · 点击行进入品种研究中心 · 全部为模拟数据`);
}
function scanShell(viewBar, filters, body, foot) {
  return `<div class="card" style="margin-bottom:14px"><div class="card-body" style="padding:12px 14px"><div class="toolbar" style="margin-bottom:10px"><div class="seg wrap">${viewBar}</div></div><div class="toolbar">${filters}</div></div></div>
    <div class="card"><div class="card-body tight">${body}<div class="card-sub" style="padding:10px 8px 4px">${foot}</div></div></div>`;
}
