/* TowerClaw V1.1 · shared UI components */
const dirPill = (dir, text) => `<span class="pill ${dir === 'long' ? 'pill-up' : 'pill-down'}">${text || (dir === 'long' ? '多头' : '空头')}</span>`;
const scoreBar = (score, dir, w) => `<div class="score-cell"><div class="bar ${dir === 'long' ? 'up' : 'down'}" style="width:${w || 52}px"><i style="width:${score}%"></i></div><b>${score}</b></div>`;
const tagHtml = (t) => `<span class="tag ${t === '趋势启动' ? 'up' : t === '放量突破' ? 'accent' : (t === '高风险' || t === '异动') ? 'amber' : ''}">${t}</span>`;
const impactHtml = (imp) => `<span class="tag ${imp === '高' ? 'up' : imp === '中' ? 'amber' : ''}">影响·${imp}</span>`;
const dirTag = (d) => d === 'up' ? '<span class="tag up">▲ 偏多</span>' : d === 'down' ? '<span class="tag down">▼ 偏空</span>' : '<span class="tag">— 中性</span>';
const kindTag = (k) => `<span class="tag ${k === '事实' ? 'accent' : k === '市场预期' ? 'amber' : k === '传闻' ? 'up' : ''}">${k}</span>`;
const metaRow = (m) => `<div class="meta-row"><span>来源：${m.source}</span><span>数据时间：${m.dataTime}</span><span>更新：${m.updatedAt}</span><span class="meta-badge">${m.type} · ${m.status}</span><span>可信度：${m.confidence}</span></div>`;
const mockTag = '<span class="meta-badge">模拟数据</span>';
function heatStyle(v) { const a = clamp(0.12 + (v.trend - 40) / 60 * 0.42, 0.1, 0.6).toFixed(2); return v.dir === 'long' ? `background:rgba(239,83,80,${a});border-color:rgba(239,83,80,.25)` : `background:rgba(34,181,115,${a});border-color:rgba(34,181,115,.25)`; }
function segTabs(items, active, page) {
  return `<div class="seg wrap">` + items.map((it) => { const k = Array.isArray(it) ? it[0] : it, label = Array.isArray(it) ? it[1] : it; return `<button class="${active === k ? 'active' : ''}" data-action="tab" data-page="${page}" data-tab="${k}">${label}</button>`; }).join('') + `</div>`;
}
function cfgInput(key, label, step, suffix, min) {
  const val = state.config[key];
  return `<label class="cfg-field"><span>${label}</span><span class="cfg-in"><input class="input" type="number" step="${step}" ${min !== undefined ? 'min="' + min + '"' : ''} value="${val}" data-cfg="${key}"/>${suffix ? `<i>${suffix}</i>` : ''}</span></label>`;
}
function newsItemHTML(n) {
  const codeTags = n.codes.map((c) => `<span class="tag">${c}</span>`).join('');
  const tr = n.track ? `<div class="news-track"><span>事件前 <b class="${n.track.pre >= 0 ? 'up' : 'down'}">${pctStr(n.track.pre)}</b></span><span>事件后 <b class="${n.track.post >= 0 ? 'up' : 'down'}">${pctStr(n.track.post)}</b></span><span>量能 <b>${n.track.vol}</b></span><span>持仓 <b>${n.track.oi}</b></span><span>持续 <b>${n.track.dur}</b></span><span>结论 <b>${n.track.verdict}</b></span></div>` : '';
  return `<div class="news-item">
    <div class="news-head"><span class="src">${n.src}</span><span>原始 ${n.orig}</span><span>采集 ${n.fetch}</span><span class="tag">${n.region}</span><span class="tag accent">${n.cat}</span>${kindTag(n.kind)}${n.repost ? '<span class="tag amber">转载</span>' : ''}${n.merged > 1 ? `<span class="tag">已合并 ${n.merged} 条同源</span>` : ''}</div>
    <div class="news-title">${n.title}</div>
    <div class="news-sum">${n.sum}</div>
    <div class="news-tags">${dirTag(n.dir)}${impactHtml(n.impact)}<span class="tag">可信度 ${n.conf}</span><span class="tag">${n.lang}</span>${codeTags}</div>
    ${tr}
    <div class="news-meta"><span>影响周期 <b>${n.horizon}</b></span><span>原文链接：<b>示意链接（原型）</b></span><span class="news-link" data-action="open-link" data-title="${esc(n.title)}">查看原文 ↗</span></div>
  </div>`;
}
function newsCompact(n) { return `<div class="news-compact"><span class="dot ${n.dir === 'up' ? 'dot-danger' : n.dir === 'down' ? 'dot-ok' : 'dot-warn'}"></span><span class="t">${n.title}</span><span class="tm">${n.t}</span></div>`; }
