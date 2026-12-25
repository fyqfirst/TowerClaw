/* TowerClaw V1.1 · shell, router, events, boot */
const NAV = [
  { section: '研究', items: [['cockpit', '市场驾驶舱', 'cockpit'], ['scan', '全市场扫描', 'scan'], ['research', '品种研究中心', 'research'], ['ai', 'AI 综合研判中心', 'ai']] },
  { section: '信息', items: [['news', '全球资讯与事件', 'news']] },
  { section: '交易与验证', items: [['trade', '交易计划与模拟交易', 'trade'], ['verify', '风控与策略验证', 'verify']] },
  { section: '系统', items: [['admin', '系统管理中心', 'admin']] }
];
const PAGE_RENDER = {
  cockpit: pageCockpit, scan: pageScan, research: pageResearch, news: pageNews,
  ai: pageAI, trade: pageTrade, verify: pageVerify, admin: pageAdmin
};

function buildShell() {
  const navHtml = NAV.map((g) => `<div class="nav-label">${g.section}</div>${g.items.map(([p, label, ic]) => `<button class="nav-item" data-action="nav" data-page="${p}">${icon(ic)}<span>${label}</span></button>`).join('')}`).join('');
  document.getElementById('app').innerHTML = `
  <div class="app">
    <aside class="sidebar">
      <div class="brand"><div class="brand-mark">${icon('research', 18)}</div><div><div class="brand-name">TowerClaw</div><div class="brand-sub">AI Futures Terminal · V1.5</div></div></div>
      <nav class="nav">${navHtml}</nav>
      <div class="sidebar-foot">
        <div class="sys-card">
          <div class="sys-row"><span class="dot dot-ok" id="sys-dot"></span> <span id="sys-text">系统运行中</span></div>
          <div class="sys-meta">数据 14:32:05 · 模拟（延迟 &lt; 1s）</div>
          <div class="sys-meta">AI 成本 ¥1.84 / 日限 ¥5</div>
        </div>
        <div class="disclaimer">原型 V1.1 · 全部行情 / 资讯 / 分析 / 交易均为模拟数据，不构成投资建议。信号需充分验证，止损不保证成交。</div>
      </div>
    </aside>
    <div class="main">
      <header class="topbar">
        <div class="topbar-left"><h1 id="page-title">市场驾驶舱</h1><span class="crumb" id="page-crumb"></span></div>
        <div class="topbar-right">
          <div class="tb-pill" id="mkt-pill"><span class="dot dot-live"></span> 日盘交易中（模拟）</div>
          <div class="tb-item">数据 <b id="tb-data">14:32:05</b></div>
          <div class="tb-item">AI <b>¥1.84</b>/日限¥5</div>
          <div class="tb-clock" id="clock">2026-12-25 14:32:10</div>
          <div class="avatar">Y</div>
        </div>
      </header>
      <div class="mockbar">⚠ 原型 V1.5 · 本页全部行情 / 资讯 / 分析 / 交易均为<b>模拟数据</b>，非真实市场信息，不构成投资建议；数据来源、来源机构与时间均为示例，未接入真实模型 API 与交易接口。</div>
      <main class="content" id="content"></main>
    </div>
  </div>`;
}

function marketStatus(d) {
  const day = d.getDay();
  if (day === 0 || day === 6) return { text: '休市（周末）', live: false };
  const m = d.getHours() * 60 + d.getMinutes();
  const inR = (a, b) => m >= a && m < b;
  if (inR(9 * 60, 10 * 60 + 15) || inR(10 * 60 + 30, 11 * 60 + 30) || inR(13 * 60 + 30, 15 * 60)) return { text: '日盘交易中', live: true };
  if (inR(21 * 60, 23 * 60)) return { text: '夜盘交易中', live: true };
  return { text: '非交易时段', live: false };
}

function updateStatus() {
  const dot = document.getElementById('sys-dot'), txt = document.getElementById('sys-text');
  if (dot) { dot.className = 'dot ' + (state.emergency ? 'dot-danger' : 'dot-ok'); txt.textContent = state.emergency ? '已紧急停止' : '系统运行中'; }
}

function render(preserveScroll) {
  const c = document.getElementById('content');
  const st = c ? c.scrollTop : 0;
  document.querySelectorAll('.nav-item').forEach((n) => n.classList.toggle('active', n.dataset.page === state.page));
  const p = PAGES[state.page] || PAGES.cockpit;
  const ti = document.getElementById('page-title'), cr = document.getElementById('page-crumb');
  if (ti) ti.textContent = p.title; if (cr) cr.textContent = p.crumb;
  if (c) {
    const fn = PAGE_RENDER[state.page];
    c.innerHTML = fn ? fn() : '';
    if (preserveScroll) c.scrollTop = st;
  }
  updateStatus();
  try {
    let code = '';
    if (state.page === 'research') code = state.variety;
    else if (state.page === 'ai') code = state.aiVariety;
    else if (state.page === 'trade') code = state.planVariety;
    history.replaceState(null, '', '#/' + state.page + (code ? '/' + code : ''));
  } catch (_) { }
}

const TAB_KEYS = { trade: ['plan', 'watch', 'paper', 'review'], verify: ['risk', 'backtest', 'predict', 'data'], admin: ['sources', 'models', 'tasks', 'cost', 'config'], research: ['行情技术', '资金持仓', '基本面', '产业链', '内外盘联动', '资讯', '研判'] };
function applyHash() {
  const h = (location.hash || '').replace(/^#\/?/, '');
  if (!h) return;
  let dec = h; try { dec = decodeURIComponent(h); } catch (_) { }
  const parts = dec.split('/');
  if (parts[0] && PAGES[parts[0]]) state.page = parts[0];
  if (parts[1]) {
    if (byCode[parts[1]]) { state.variety = parts[1]; state.aiVariety = parts[1]; state.planVariety = parts[1]; }
    if (state.tabs[state.page] !== undefined && TAB_KEYS[state.page] && TAB_KEYS[state.page].indexOf(parts[1]) >= 0) state.tabs[state.page] = parts[1];
  }
}

function toast(msg, type) {
  const root = document.getElementById('toast-root');
  const el = document.createElement('div');
  el.className = 'toast ' + (type || '');
  el.innerHTML = `<span class="ti"></span><span>${msg}</span>`;
  root.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transform = 'translateY(8px)'; el.style.transition = '.2s'; setTimeout(() => el.remove(), 220); }, 2600);
}
function openModal() {
  const root = document.getElementById('modal-root');
  root.innerHTML = `<div class="modal-backdrop" data-action="stop-cancel"><div class="modal" onclick="event.stopPropagation()">
    <div class="modal-ico">${icon('verify', 22)}</div>
    <div class="modal-title">确认人工紧急停止？</div>
    <div class="modal-text">触发后系统将<b>立即停止新开仓</b>并进入风控模式，现有持仓保留但禁止加仓。该操作需人工确认后恢复。</div>
    <div class="modal-actions"><button class="btn" data-action="stop-cancel">取消</button><button class="btn btn-danger" data-action="stop-confirm">确认停止</button></div>
  </div></div>`;
  root.classList.add('open');
}
function closeModal() { const root = document.getElementById('modal-root'); root.classList.remove('open'); root.innerHTML = ''; }

function onClick(e) {
  const t = e.target.closest('[data-action]');
  if (!t) return;
  const a = t.dataset.action;
  if (a === 'nav') { state.page = t.dataset.page; render(); }
  else if (a === 'open-variety') { state.variety = t.dataset.code; state.page = 'research'; render(); }
  else if (a === 'goto') {
    const p = t.dataset.page, c = t.dataset.code, tab = t.dataset.tab;
    if (c) { if (p === 'ai') state.aiVariety = c; if (p === 'trade') state.planVariety = c; if (p === 'research') state.variety = c; }
    if (tab && state.tabs[p] !== undefined) state.tabs[p] = tab;
    state.page = p; render();
  }
  else if (a === 'tab') { state.tabs[t.dataset.page] = t.dataset.tab; render(); }
  else if (a === 'scanner-view') { state.scannerView = t.dataset.view; render(); }
  else if (a === 'scanner-sector') { state.scannerSector = t.dataset.sector; render(); }
  else if (a === 'sort') { const k = t.dataset.key; if (state.sort.key === k) state.sort.dir *= -1; else { state.sort.key = k; state.sort.dir = -1; } render(); }
  else if (a === 'research-tf') { state.researchTf = t.dataset.tf; render(); }
  else if (a === 'research-variety') { state.variety = t.dataset.code; render(); }
  else if (a === 'ai-variety') { state.aiVariety = t.dataset.code; render(); }
  else if (a === 'plan-variety') { state.planVariety = t.dataset.code; render(); }
  else if (a === 'news-filter') { state.newsFilter = t.dataset.f; render(); }
  else if (a === 'go-plan') { state.tabs.trade = 'plan'; state.page = 'trade'; render(); }
  else if (a === 'report') {
    const v = byCode[t.dataset.code] || byCode.CU;
    toast(`已生成《${v.name} ${v.code}》研究简报并保存（原型演示，deepseek-reasoner）`, 'ok');
  }
  else if (a === 'add-watch') {
    if (state.emergency) { toast('已紧急停止，禁止新开仓', 'danger'); return; }
    const v = byCode[t.dataset.code], p = planFor(v), ai = analysisFor(v);
    if (!p.pass) { toast('风控拦截：该品种不满足资金 / 风险约束，无法加入观察池', 'danger'); return; }
    if (ai.direction === 'neutral') { toast('AI 研判为中性 / 无法判断，暂不建议加入观察池', 'warn'); return; }
    if (state.watchlist.find((w) => w.code === v.code)) { toast(`${v.name} ${v.code} 已在观察池中`, 'warn'); return; }
    state.watchlist.push({ code: v.code, entry: p.entry, stop: p.stop, target: p.target1, lots: p.finalLots, status: '观察中' });
    audit('加入观察池', `${v.name} ${v.code} · ${p.finalLots} 手 · 触发 ${fmtPrice(p.entry)} / 止损 ${fmtPrice(p.stop)}`);
    savePersist();
    toast(`${v.name} ${v.code} 已加入观察池（${p.finalLots} 手，生成“待撮合”演示委托）`, 'ok');
    render();
  }
  else if (a === 'watch-order') {
    if (state.emergency) { toast('已紧急停止，禁止新开仓', 'danger'); return; }
    const w = state.watchlist[+t.dataset.idx]; if (!w) return;
    const v = byCode[w.code];
    state.orders.unshift({ time: '14:35', code: w.code, name: v.name, dir: v.dir === 'long' ? 'buy' : 'sell', type: '条件单', lots: w.lots, price: w.entry, status: '待撮合', note: '由观察池生成（演示委托 · 待撮合）', fee: 0 });
    state.watchlist.splice(+t.dataset.idx, 1);
    audit('生成演示委托', `${v.name} ${v.code} · ${w.lots} 手 · 待撮合`);
    savePersist();
    toast(`已为 ${v.name} ${v.code} 生成“待撮合”演示委托 ${w.lots} 手（需运行演示撮合）`, 'ok');
    state.tabs.trade = 'paper'; state.page = 'trade'; render();
  }
  else if (a === 'run-sim') {
    if (state.emergency) { toast('已紧急停止，禁止撮合新开仓', 'danger'); return; }
    let filled = 0;
    state.orders.forEach((o) => {
      if (o.status !== '待撮合') return;
      const v = byCode[o.code], cfg = state.config, isBuy = o.dir === 'buy';
      const pf = planFor(v);
      if (!pf.pass || o.lots > pf.finalLots) { o.status = '被风控拦截'; o.note = '撮合前风控复核：' + pf.binding + '约束不足'; filled++; return; }
      const slip = v.price * cfg.slippageRate * (isBuy ? 1 : -1);
      const fill = roundToTick(o.price + slip, v.tick);
      const fee = Math.round(fill * v.mult * o.lots * cfg.feeRate);
      const stop = roundToTick(fill * (isBuy ? 1 - cfg.stopPct / 100 : 1 + cfg.stopPct / 100), v.tick);
      if (state.emergency) { return; }
      o.status = '已成交'; o.price = fill; o.fee = fee; o.note = '演示撮合成交（含滑点）';
      state.positions.push({ code: v.code, contract: v.contract, name: v.name, dir: isBuy ? 'long' : 'short', lots: o.lots, open: fill, price: v.price, mult: v.mult, stop: stop });
      filled++;
    });
    if (filled) { audit('演示撮合', `处理 ${filled} 笔委托（本地模拟规则）`); toast(`演示撮合完成：处理 ${filled} 笔（本地模拟规则，非真实撮合）`, 'ok'); }
    else toast('没有待撮合委托', 'warn');
    savePersist(); render();
  }
  else if (a === 'check-stops') {
    if (state.emergency) { toast('已紧急停止，暂不支持自动止损检查', 'danger'); return; }
    let closed = 0; const remain = [];
    (state.positions || []).forEach((p) => {
      const v = byCode[p.code];
      const hit = p.dir === 'long' ? p.price <= p.stop : p.price >= p.stop;
      if (hit) {
        const exit = p.stop, pnl = (p.dir === 'long' ? exit - p.open : p.open - exit) * p.mult * p.lots;
        state.trades.push({ date: '12-25', code: p.code, name: p.name, dir: p.dir, lots: p.lots, open: p.open, close: exit, pnl: Math.round(pnl) });
        closed++;
      } else remain.push(p);
    });
    state.positions = remain;
    if (closed) { audit('止损检查', `${closed} 笔触发止损并平仓（演示）`); toast(`止损检查：${closed} 笔触发并平仓（演示）`, 'warn'); }
    else toast('止损检查完成：无持仓触发（当前模拟价未触及止损）', 'ok');
    savePersist(); render();
  }
  else if (a === 'cancel-order') {
    const o = state.orders[+t.dataset.idx];
    if (o && (o.status === '待撮合' || o.status === '监控中')) { o.status = '已撤单'; o.note = '人工撤单'; audit('撤单', `${o.name} ${o.code}`); savePersist(); toast('已撤单', 'ok'); render(); }
  }
  else if (a === 'open-link') { toast('原型：原文链接为示意，真实版本将跳转来源并保留采集快照', 'warn'); }
  else if (a === 'run-backtest') { toast('模拟回测完成（合成数据）：样本内 / 样本外结果已展示', 'ok'); }
  else if (a === 'stop-open') { openModal(); }
  else if (a === 'stop-confirm') { state.emergency = true; closeModal(); audit('人工紧急停止', '触发并持久化，停止新开仓'); savePersist(); toast('已触发人工紧急停止：停止新开仓并进入风控模式（原型持久化；正式版由后端强制执行）', 'danger'); render(); }
  else if (a === 'restore-emergency') { state.emergency = false; audit('恢复交易', '人工确认恢复'); savePersist(); toast('已恢复交易（需人工确认）', 'ok'); render(); }
  else if (a === 'stop-cancel') { closeModal(); }
}
function onInput(e) {
  const t = e.target;
  if (!t) return;
  if (t.id === 'scan-search') {
    state.query = t.value; const pos = t.selectionStart; render(true);
    const el = document.getElementById('scan-search'); if (el) { el.focus(); try { el.setSelectionRange(pos, pos); } catch (_) { } }
  } else if (t.dataset && t.dataset.cfg) {
    const key = t.dataset.cfg, val = parseFloat(t.value);
    const chk = validateConfigKey(key, val);
    if (!chk.ok) { toast('参数无效：' + chk.msg, 'danger'); render(true); return; }
    const prev = state.config[key];
    if (prev === val) { render(true); return; }
    state.config[key] = val;
    audit('修改参数', key + ': ' + prev + ' → ' + val);
    savePersist();
    render(true);
    const el = document.querySelector('[data-cfg="' + key + '"]');
    if (el) { el.focus(); try { el.setSelectionRange(el.value.length, el.value.length); } catch (_) { } }
  }
}

function boot() {
  loadPersist();
  applyHash();
  buildShell();
  render();
  document.addEventListener('click', onClick);
  document.addEventListener('input', onInput);
  window.addEventListener('hashchange', () => { applyHash(); render(); });
  (function tick() {
    const base = new Date(2026, 11, 25, 14, 32, 10).getTime(), start = Date.now(), pad = (n) => String(n).padStart(2, '0');
    function upd() {
      const d = new Date(base + (Date.now() - start));
      const s = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
      const clk = document.getElementById('clock'); if (clk) clk.textContent = s;
      const td = document.getElementById('tb-data'); if (td) td.textContent = `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
      const pill = document.getElementById('mkt-pill');
      if (pill) {
        if (state.emergency) pill.innerHTML = '<span class="dot dot-danger"></span> 已紧急停止（模拟）';
        else { const ms = marketStatus(d); pill.innerHTML = `<span class="dot ${ms.live ? 'dot-live' : 'dot-warn'}"></span> ${ms.text}（模拟）`; }
      }
    }
    upd(); setInterval(upd, 1000);
  })();
}
boot();
