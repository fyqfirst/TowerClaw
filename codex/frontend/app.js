/* TowerClaw V2.0 workbench - dependency-free SPA (10 pages) */
(function () {
  'use strict';

  const PAGES = [
    { key: 'assistant', label: 'AI交易助手', crumb: 'Hermes 唯一日常入口 · 行情问答 · 交易建议 · 人工记账' },
    { key: 'global', label: '全球市场', crumb: '国内五大交易所 · 海外联动 · 宏观 · 资讯' },
    { key: 'scan', label: '全市场扫描', crumb: '活跃品种 · Top 5–8 · 涨跌幅 · 成交量 · 持仓量' },
    { key: 'research', label: '策略研究', crumb: '日线 · 60m · 15m · 5m 多周期技术分析' },
    { key: 'decision', label: '交易决策', crumb: '多空建议 · 入场 · 止损 · 目标 · 建议手数 · 失效条件' },
    { key: 'risk', label: '风险中心', crumb: '单笔风险 · 总风险 · 保证金 · 板块集中度 · 熔断' },
    { key: 'portfolio', label: '投资组合', crumb: '资金权益 · 持仓 · 可用资金 · 风险敞口' },
    { key: 'ledger', label: '交易账本', crumb: '人工成交登记 · 持仓变化 · 平仓 · 手续费 · 盈亏' },
    { key: 'review', label: '每日复盘', crumb: '每日总结 · 信号准确性 · 策略表现 · 改进建议' },
    { key: 'system', label: '系统监控', crumb: '数据源 · Python 服务 · 定时任务 · 数据库 · 审计' }
  ];

  const state = {
    page: 'assistant',
    param: null,
    sessionId: localStorage.getItem('hermes_session') || ('web-' + Math.random().toString(36).slice(2, 10)),
    dashboard: null
  };
  localStorage.setItem('hermes_session', state.sessionId);

  const $ = (id) => document.getElementById(id);
  const content = () => $('content');

  function esc(s) {
    if (s === null || s === undefined) return '';
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function fmt(x, nd) {
    if (x === null || x === undefined || isNaN(Number(x))) return '—';
    return Number(x).toFixed(nd === undefined ? 2 : nd);
  }
  function pct(x, nd) {
    if (x === null || x === undefined || isNaN(Number(x))) return '—';
    const v = Number(x);
    return (v > 0 ? '+' : '') + v.toFixed(nd === undefined ? 2 : nd) + '%';
  }
  function cls(x) {
    const v = Number(x || 0);
    return v > 0 ? 'up' : v < 0 ? 'down' : 'flat';
  }
  function dirLabel(d) { return d === 'LONG' ? '偏多' : d === 'SHORT' ? '偏空' : '震荡'; }
  function dirFull(d) { return d === 'LONG' ? '做多' : d === 'SHORT' ? '做空' : '观望'; }
  function verdictPill(v) {
    if (v === 'APPROVED') return '<span class="pill pill-ok">通过风控</span>';
    if (v === 'REJECTED') return '<span class="pill pill-danger">风控拒绝</span>';
    if (v === 'WATCH') return '<span class="pill pill-warn">观望</span>';
    return '<span class="pill">' + esc(v || '—') + '</span>';
  }
  function statusPill(s) {
    if (s === 'ok') return '<span class="pill pill-ok">正常</span>';
    if (s === 'stale') return '<span class="pill pill-warn">过期</span>';
    if (s === 'missing') return '<span class="pill pill-danger">缺失</span>';
    if (s === 'degraded') return '<span class="pill pill-warn">降级</span>';
    return '<span class="pill">' + esc(s || '—') + '</span>';
  }
  function newId() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return 'msg-' + Date.now() + '-' + Math.random().toString(36).slice(2, 8);
  }

  async function api(path, opts) {
    const res = await fetch(path, Object.assign({ headers: { 'Content-Type': 'application/json' } }, opts || {}));
    let data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (!res.ok) throw new Error((data && data.detail) || ('HTTP ' + res.status));
    return data;
  }
  function loading(text) { return '<div class="empty"><span class="spinner"></span> ' + esc(text || '加载中…') + '</div>'; }
  function errorBox(e) { return '<div class="banner banner-danger">加载失败：' + esc(e.message || e) + '</div>'; }

  function mdToHtml(md) {
    const text = esc(md || '');
    const lines = text.split('\n');
    let html = '';
    let i = 0;
    let inList = false;
    const flushList = () => { if (inList) { html += '</ul>'; inList = false; } };
    const inline = (s) => s
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
      .replace(/`([^`]+)`/g, '<code>$1</code>');
    while (i < lines.length) {
      const line = lines[i];
      if (line.trim().startsWith('|') && i + 1 < lines.length && /^\s*\|[\s\-:|]+\|\s*$/.test(lines[i + 1])) {
        flushList();
        const rows = [];
        while (i < lines.length && lines[i].trim().startsWith('|')) {
          if (!/^\s*\|[\s\-:|]+\|\s*$/.test(lines[i])) {
            rows.push(lines[i].trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => inline(c.trim())));
          }
          i++;
        }
        html += '<table><thead><tr>' + rows[0].map(c => '<th>' + c + '</th>').join('') + '</tr></thead><tbody>' +
          rows.slice(1).map(r => '<tr>' + r.map(c => '<td>' + c + '</td>').join('') + '</tr>').join('') + '</tbody></table>';
        continue;
      }
      if (/^\s*[-*]\s+/.test(line)) {
        if (!inList) { html += '<ul>'; inList = true; }
        html += '<li>' + inline(line.replace(/^\s*[-*]\s+/, '')) + '</li>';
        i++; continue;
      }
      flushList();
      if (/^###\s+/.test(line)) html += '<h3>' + inline(line.replace(/^###\s+/, '')) + '</h3>';
      else if (/^##\s+/.test(line)) html += '<h2>' + inline(line.replace(/^##\s+/, '')) + '</h2>';
      else if (/^#\s+/.test(line)) html += '<h1>' + inline(line.replace(/^#\s+/, '')) + '</h1>';
      else if (/^>\s?/.test(line)) html += '<blockquote>' + inline(line.replace(/^>\s?/, '')) + '</blockquote>';
      else if (line.trim() === '---') html += '<hr style="border:0;border-top:1px solid #1e2937;margin:8px 0">';
      else if (line.trim() !== '') html += '<div>' + inline(line) + '</div>';
      i++;
    }
    flushList();
    return html;
  }

  function table(headers, rows, rightCols) {
    rightCols = rightCols || [];
    let h = '<div class="table-wrap"><table><thead><tr>' + headers.map((x, idx) => '<th' + (rightCols.includes(idx) ? ' class="right"' : '') + '>' + esc(x) + '</th>').join('') + '</tr></thead><tbody>';
    if (!rows.length) h += '<tr><td colspan="' + headers.length + '" class="muted">无记录</td></tr>';
    rows.forEach(r => {
      h += '<tr>' + r.map((c, idx) => '<td' + (rightCols.includes(idx) ? ' class="right"' : '') + '>' + c + '</td>').join('') + '</tr>';
    });
    return h + '</tbody></table></div>';
  }

  function candlestick(series) {
    if (!series || !series.length) return '<div class="muted small">无数据</div>';
    const w = 320, h = 128, padX = 4, padTop = 8, padBot = 6;
    const highs = series.map(p => Number(p.h)).filter(v => !isNaN(v));
    const lows = series.map(p => Number(p.l)).filter(v => !isNaN(v));
    if (!highs.length || !lows.length) return '<div class="muted small">无数据</div>';
    const max = Math.max.apply(null, highs), min = Math.min.apply(null, lows);
    const span = (max - min) || 1;
    const step = series.length > 1 ? (w - padX * 2) / (series.length - 1) : 0;
    const bw = Math.max(1.2, Math.min(7, step * 0.62));
    const y = (v) => padTop + (h - padTop - padBot) * (1 - (v - min) / span);
    let svg = '<svg class="kline" viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="none">';
    series.forEach((p, i) => {
      const o = Number(p.o), c = Number(p.c), hi = Number(p.h), lo = Number(p.l);
      if (isNaN(o) || isNaN(c) || isNaN(hi) || isNaN(lo)) return;
      const x = series.length > 1 ? padX + i * step : w / 2;
      const up = c >= o;
      const col = up ? '#37d0a4' : '#f05d5e';
      svg += '<line x1="' + x.toFixed(1) + '" y1="' + y(hi).toFixed(1) + '" x2="' + x.toFixed(1) + '" y2="' + y(lo).toFixed(1) + '" stroke="' + col + '" stroke-width="1"/>';
      const top = Math.min(y(o), y(c));
      const bh = Math.max(1, Math.abs(y(o) - y(c)));
      svg += '<rect x="' + (x - bw / 2).toFixed(1) + '" y="' + top.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + bh.toFixed(1) + '" fill="' + col + '"/>';
    });
    svg += '</svg>';
    return svg;
  }

  function sparkline(series) {
    if (!series || !series.length) return '<div class="muted small">无数据</div>';
    const vals = series.map(p => Number(p.c)).filter(v => !isNaN(v));
    if (!vals.length) return '<div class="muted small">无数据</div>';
    const min = Math.min.apply(null, vals), max = Math.max.apply(null, vals);
    const w = 300, h = 54, pad = 4;
    const span = (max - min) || 1;
    const pts = vals.map((v, i) => {
      const x = pad + (w - pad * 2) * (vals.length === 1 ? 0.5 : i / (vals.length - 1));
      const y = h - pad - (h - pad * 2) * ((v - min) / span);
      return x.toFixed(1) + ',' + y.toFixed(1);
    }).join(' ');
    const up = vals[vals.length - 1] >= vals[0];
    const color = up ? '#37d0a4' : '#f05d5e';
    return '<svg class="spark" viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="none"><polyline fill="none" stroke="' + color + '" stroke-width="1.6" points="' + pts + '"/></svg>';
  }

  /* ---------------- header ---------------- */
  function renderNav() {
    $('nav').innerHTML = PAGES.map((p, idx) =>
      '<button class="nav-item' + (p.key === state.page ? ' active' : '') + '" data-page="' + p.key + '">' +
      '<span class="idx">' + String(idx + 1).padStart(2, '0') + '</span><span>' + esc(p.label) + '</span></button>'
    ).join('');
    Array.prototype.forEach.call($('nav').querySelectorAll('.nav-item'), btn => {
      btn.addEventListener('click', () => { location.hash = '#/' + btn.dataset.page; });
    });
  }

  async function refreshStats() {
    try {
      const d = await api('/api/dashboard');
      state.dashboard = d;
      const m = d.market || {};
      const cm = $('chip-market');
      cm.textContent = '行情 ' + ((m.session && m.session.label) || '—') + ' · ' + (m.data_status || '—');
      cm.className = 'chip ' + (m.data_status === 'ok' ? 'ok' : 'bad');
      const acct = d.account || {};
      $('chip-equity').textContent = '权益 ' + fmt(acct.equity, 0);
      const pnl = $('chip-pnl');
      const ps = d.pnl_split || {};
      const manNet = ((ps.manual || {}).realized_pnl_net);
      const papNet = ((ps.paper || {}).realized_pnl_net);
      pnl.textContent = '人工申报 ' + fmt(manNet, 2) + ' · 建议模拟 ' + fmt(papNet, 2);
      pnl.className = 'chip';
      pnl.title = '分账口径：manual=人工申报成交账本；paper=交易建议模拟表现，两者不混算';
      $('chip-pos').textContent = '持仓 ' + (acct.open_positions || 0) + ' 笔';
      const h = d.health || {};
      const warn = (h.warnings || []);
      $('side-health').innerHTML = '<div><span class="pill ' + (h.status === 'ok' ? 'pill-ok' : 'pill-warn') + '">' + esc(h.status || '—') + '</span> v' + esc(h.version || '') + '</div>' +
        '<div>数据：' + esc(m.data_status || '—') + ' · 最新日线 ' + esc(m.latest_daily_date || '—') + '</div>' +
        '<div>风控校验：' + esc((h.risk_rules || {}).integrity || '—') + '</div>' +
        '<div>模型：' + esc((h.llm || {}).model || '—') + ((h.llm || {}).degraded ? '（降级）' : '') + '</div>' +
        (warn.length ? '<div class="down small">' + esc(warn[0]) + '</div>' : '');
    } catch (e) {
      $('side-health').textContent = 'API 未连接：' + (e.message || e);
    }
  }

  /* ---------------- page: assistant ---------------- */
  async function renderAssistant() {
    const c = content();
    c.innerHTML =
      '<div class="chat-layout">' +
      '<div class="card chat-card">' +
      '<div class="chat-head"><div><b>Hermes 对话窗口</b> <span class="card-sub">唯一日常入口</span></div><span class="tag">Session ' + esc(state.sessionId) + '</span></div>' +
      '<div class="chat-log" id="chat-log">' + loading('加载对话…') + '</div>' +
      '<div class="chat-input"><textarea id="chat-input" placeholder="例如：今天行情怎么样？给我下单建议。 / 我在 3500 价格开了 2 手 RB 多单，帮我记账。"></textarea><button id="chat-send" class="btn primary">发送</button></div>' +
      '</div>' +
      '<div>' +
      '<div class="card mb12" id="assistant-account"><div class="card-title">账户与行情状态</div><div class="muted small"><span class="spinner"></span> 加载…</div></div>' +
      '<div class="card mb12"><div class="card-title">一句话示例 <span class="card-sub">点击填入</span></div><div class="quick" id="quick-btns">' +
      ['今天行情怎么样？给我下单建议。', '帮我查看现在持仓情况。', '我的账户权益和盈亏怎么样？', '查看昨天复盘', '系统健康状态'].map(q => '<button class="btn" data-q="' + esc(q) + '">' + esc(q) + '</button>').join('') +
      '</div></div>' +
      '<div class="card mb12"><div class="card-title">人工记账示例 <span class="card-sub">支持加仓/部分平仓/改止损</span></div>' +
      '<div class="quick">' +
      ['我在 3500 价格开了 2 手 RB 多单，帮我记账。', '我刚才又加仓了1手，价格3520', '2手里面平掉1手，价格3550', '我的 RB 多单止损已经调整到 3480', '把 RB 的多单全部平掉，价格 3600'].map(q => '<button class="btn" data-q="' + esc(q) + '">' + esc(q) + '</button>').join('') +
      '</div></div>' +
      '<div class="card"><div class="card-title">使用规则</div><div class="small muted" style="line-height:1.8">' +
      '<div>· 行情缺失/风控未通过时，系统明确输出观望。</div>' +
      '<div>· 所有价格、手数、风控、盈亏均由 Python 确定性服务计算。</div>' +
      '<div>· 人工申报成交（manual_declared）与建议模拟表现分账统计。</div>' +
      '<div>· 系统不含任何自动下单功能，实盘由本人人工下单。</div>' +
      '</div></div>' +
      '</div></div>';

    const log = $('chat-log');
    const input = $('chat-input');
    const sendBtn = $('chat-send');
    try {
      const h = await api('/api/hermes/history?session_id=' + encodeURIComponent(state.sessionId) + '&limit=60');
      log.innerHTML = '';
      if (!h.items.length) {
        log.innerHTML = '<div class="msg assistant"><div class="muted">你好，我是 Hermes。可以直接问我行情与下单建议，或报告人工成交让我记账。</div></div>';
      } else {
        h.items.forEach(m => appendMsg(m.role, m.content));
      }
      log.scrollTop = log.scrollHeight;
    } catch (e) { log.innerHTML = errorBox(e); }

    function appendMsg(role, text) {
      const div = document.createElement('div');
      div.className = 'msg ' + (role === 'user' ? 'user' : 'assistant');
      div.innerHTML = role === 'user' ? '<pre>' + esc(text) + '</pre>' : mdToHtml(text);
      log.appendChild(div);
      log.scrollTop = log.scrollHeight;
      return div;
    }

    async function send(text) {
      text = (text || '').trim();
      if (!text) return;
      input.value = '';
      appendMsg('user', text);
      const pending = document.createElement('div');
      pending.className = 'msg assistant';
      pending.innerHTML = '<span class="spinner"></span> Hermes 正在调度服务…';
      log.appendChild(pending);
      log.scrollTop = log.scrollHeight;
      sendBtn.disabled = true;
      try {
        const res = await api('/api/hermes/chat', { method: 'POST', body: JSON.stringify({ session_id: state.sessionId, message: text, client_msg_id: newId() }) });
        pending.innerHTML = mdToHtml(res.reply);
        log.scrollTop = log.scrollHeight;
        refreshStats();
      } catch (e) {
        pending.innerHTML = errorBox(e);
      } finally {
        sendBtn.disabled = false;
        input.focus();
      }
    }
    sendBtn.addEventListener('click', () => send(input.value));
    input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(input.value); } });
    Array.prototype.forEach.call(document.querySelectorAll('#quick-btns [data-q], .quick [data-q]'), b => {
      b.addEventListener('click', () => { input.value = b.dataset.q; input.focus(); });
    });

    (async function fillAssistantAccount() {
      try {
        const d = await api('/api/dashboard');
        const el = $('assistant-account');
        if (!el) return;
        const m = d.market || {};
        const ps = d.pnl_split || {};
        const man = ps.manual || {}, pap = ps.paper || {};
        const h = d.health || {};
        const acct = d.account || {};
        el.innerHTML = '<div class="card-title">账户与行情状态 <span class="card-sub">分账口径</span></div>' +
          kv('市场状态', esc(((m.session || {}).label) || '—') + ' · 数据 ' + esc(m.data_status || '—') + ' · 最新日线 ' + esc(m.latest_daily_date || '—')) +
          kv('系统健康', '<span class="pill ' + (h.status === 'ok' ? 'pill-ok' : 'pill-warn') + '">' + esc(h.status || '—') + '</span>') +
          kv('人工申报已实现(净)', fmt(man.realized_pnl_net, 2) + ' 元') +
          kv('人工申报未实现', fmt(man.unrealized_pnl, 2) + ' 元') +
          kv('建议模拟表现', fmt(pap.realized_pnl_net, 2) + ' 元（paper）') +
          kv('当前持仓', (acct.open_positions || 0) + ' 笔') +
          kv('账户权益', fmt(acct.equity, 2) + ' 元');
      } catch (e) {
        const el = $('assistant-account');
        if (el) el.innerHTML = errorBox(e);
      }
    })();
  }

  /* ---------------- page: global ---------------- */
  async function renderGlobal() {
    const c = content();
    c.innerHTML = loading('读取全球市场…');
    try {
      const d = await api('/api/market/overview');
      const dom = d.domestic || {};
      const sources = (d.sources || []).map(s => '<span class="tag">' + esc(s.name) + ' · ' + esc(s.kind) + ' · ' + esc(s.as_of || '—') + ' · ' + esc(s.status) + '</span>').join(' ');
      const g = d.global || {};
      const banner = d.ready_for_advice
        ? '<div class="banner banner-ok">行情与情报数据可用于生成交易建议。数据来源与时间戳如下，不做实时伪装。</div>'
        : '<div class="banner banner-warn">数据状态：' + esc(d.data_status) + '；暂不可生成新建议：' + esc((d.not_ready_reasons || []).join('；')) + '</div>';
      c.innerHTML = banner +
        '<div class="row mb12"><button class="btn" id="refresh-market">刷新国内行情</button><button class="btn" id="refresh-intel">刷新外盘/资讯/宏观</button><span class="card-sub" id="refresh-note"></span></div>' +
        '<div class="card mb12"><div class="card-title">数据源与时间戳 <span class="card-sub">交易日 ' + esc(d.trading_date) + ' · 最新日线 ' + esc(d.latest_daily_date || '—') + ' · ' + esc((d.session || {}).label) + '</span></div>' + sources + (d.warnings && d.warnings.length ? '<div class="banner banner-warn mt8">' + esc(d.warnings.join('；')) + '</div>' : '') + '</div>' +
        '<div class="grid g4 mb12">' +
        '<div class="card"><div class="stat-label">覆盖品种</div><div class="stat-value">' + fmt(dom.total, 0) + '</div><div class="stat-foot">国内五大交易所商品期货</div></div>' +
        '<div class="card"><div class="stat-label">上涨 / 下跌 / 平盘</div><div class="stat-value"><span class="up">' + fmt(dom.up, 0) + '</span> / <span class="down">' + fmt(dom.down, 0) + '</span> / ' + fmt(dom.flat, 0) + '</div><div class="stat-foot">基于最新日线相对前收</div></div>' +
        '<div class="card"><div class="stat-label">平均涨跌</div><div class="stat-value ' + cls(dom.avg_change_pct) + '">' + pct(dom.avg_change_pct) + '</div><div class="stat-foot">全市场等权平均</div></div>' +
        '<div class="card"><div class="stat-label">外盘联动 / 资讯 / 宏观</div><div class="stat-value">' + ((g.items || []).length) + ' / ' + ((d.news || []).length) + ' / ' + ((d.macro_events || []).length) + '</div><div class="stat-foot">来源与时间见上方</div></div>' +
        '</div>' +
        '<div class="grid g2 mb12">' +
        '<div class="card"><div class="card-title">板块强弱</div>' + table(['板块', '品种数', '上涨', '下跌', '平均涨跌'], (dom.by_sector || []).map(s => [esc(s.sector), s.count, s.up, s.down, '<span class="' + cls(s.avg_change_pct) + '">' + pct(s.avg_change_pct) + '</span>']), [4]) + '</div>' +
        '<div class="card"><div class="card-title">涨跌榜</div>' + table(['方向', '品种', '最新价', '涨跌'], [
          ...(dom.top_gainers || []).map(x => ['<span class="up">涨</span>', esc(x.name), fmt(x.last, 2), '<span class="up">' + pct(x.change_pct) + '</span>']),
          ...(dom.top_losers || []).map(x => ['<span class="down">跌</span>', esc(x.name), fmt(x.last, 2), '<span class="down">' + pct(x.change_pct) + '</span>'])
        ], [2, 3]) + '</div>' +
        '</div>' +
        '<div class="grid g2 mb12">' +
        '<div class="card"><div class="card-title">外盘联动 <span class="card-sub">' + esc(g.as_of || '缺失') + '</span></div>' + table(['品种', '最新', '涨跌'], (g.items || []).map(x => [esc(x.name), fmt(x.last, 3), '<span class="' + cls(x.change_pct) + '">' + pct(x.change_pct) + '</span>']), [1, 2]) + '</div>' +
        '<div class="card"><div class="card-title">宏观事件</div>' + table(['日期', '时间', '地区', '事件', '重要性'], (d.macro_events || []).map(m => [esc(m.date), esc(m.time), esc(m.region), esc(m.event), m.importance])) + '</div>' +
        '</div>' +
        '<div class="card"><div class="card-title">国内商品资讯 <span class="card-sub">来源 SHMET</span></div>' + table(['时间', '标题', '来源'], (d.news || []).map(n => [esc(n.time), esc(n.title) + '<div class="muted small">' + esc(n.summary || '') + '</div>', esc(n.source)])) + '</div>';

      $('refresh-market').addEventListener('click', async () => {
        $('refresh-note').textContent = '正在刷新国内行情（全市场日线，约需数十秒）…';
        try { const r = await api('/api/market/refresh', { method: 'POST', body: JSON.stringify({ periods: ['daily'] }) }); $('refresh-note').textContent = '已刷新：成功 ' + r.symbols_ok + ' / 失败 ' + r.symbols_failed + '，最新日线 ' + r.latest_daily_date; refreshStats(); renderGlobal(); }
        catch (e) { $('refresh-note').textContent = '刷新失败：' + e.message; }
      });
      $('refresh-intel').addEventListener('click', async () => {
        $('refresh-note').textContent = '正在刷新外盘/资讯/宏观…';
        try { const r = await api('/api/intel/refresh', { method: 'POST' }); $('refresh-note').textContent = '情报刷新完成（ok=' + r.ok + '）'; refreshStats(); renderGlobal(); }
        catch (e) { $('refresh-note').textContent = '刷新失败：' + e.message; }
      });
    } catch (e) { c.innerHTML = errorBox(e); }
  }

  /* ---------------- page: scan ---------------- */
  async function renderScan() {
    const c = content();
    c.innerHTML = loading('全市场扫描…');
    try {
      const d = await api('/api/scan');
      const f = d.funnel || {};
      const rows = (d.candidates || []).map(x => [
        '<b>' + esc(x.root) + '</b>', esc(x.name), esc(x.contract || x.symbol), esc(x.sector),
        fmt(x.close, 2), '<span class="' + cls(x.change_pct) + '">' + pct(x.change_pct) + '</span>',
        fmt(x.volume, 0), fmt(x.open_interest, 0),
        '<span class="' + cls(x.score) + '">' + fmt(x.score, 1) + '</span>',
        '<span class="pill ' + (x.trend === 'LONG' ? 'pill-ok' : x.trend === 'SHORT' ? 'pill-danger' : '') + '">' + dirLabel(x.trend) + '</span>',
        esc(x.opportunity), fmt(x.volume_ratio_20d, 2), pct(x.oi_change_5d_pct),
        fmt(x.rsi14, 1), fmt(x.atr14, 2), fmt(x.stop_ref, 2), fmt(x.target_ref, 2), esc(x.as_of), esc(x.source)
      ]);
      c.innerHTML =
        '<div class="grid g4 mb12">' +
        '<div class="card"><div class="stat-label">全市场品种</div><div class="stat-value">' + fmt(f.total, 0) + '</div><div class="stat-foot">五大交易所商品期货</div></div>' +
        '<div class="card"><div class="stat-label">通过初筛</div><div class="stat-value">' + fmt(f.evaluated, 0) + '</div><div class="stat-foot">流动性/交割过滤后</div></div>' +
        '<div class="card"><div class="stat-label">输出候选</div><div class="stat-value">' + (d.candidates || []).length + '</div><div class="stat-foot">Top ' + fmt(f.top_n, 0) + '</div></div>' +
        '<div class="card"><div class="stat-label">数据截止</div><div class="stat-value" style="font-size:15px">' + esc(d.as_of || '—') + '</div><div class="stat-foot">' + esc((d.generated_at || '').slice(0, 19)) + '</div></div>' +
        '</div>' +
        (d.as_of ? '' : '<div class="banner banner-warn">暂无行情数据，请先在「全球市场」刷新行情。</div>') +
        '<div class="card"><div class="card-title">全市场扫描结果 <span class="card-sub">按方向评分绝对值排序 · 数据来自本地行情数据库</span></div>' +
        table(['品种', '名称', '合约', '板块', '最新价', '涨跌幅', '成交量', '持仓量', '评分', '趋势', '机会', '量比', '5日持仓变化', 'RSI14', 'ATR14', '止损参考', '目标参考', '行情时间', '数据源'], rows, [4, 5, 6, 7, 8, 11, 12, 13, 14, 15, 16]) + '</div>';
    } catch (e) { c.innerHTML = errorBox(e); }
  }

  /* ---------------- page: research ---------------- */
  async function renderResearch(root) {
    const c = content();
    c.innerHTML = loading('加载品种研究…');
    try {
      const meta = await api('/api/meta');
      const roots = Object.keys(meta.products || {}).sort();
      const cur = (root || state.param || 'RB').toUpperCase();
      const d = await api('/api/research/' + encodeURIComponent(cur));
      const tfOrder = ['daily', '60m', '15m', '5m'];
      const tfCards = tfOrder.map(tf => {
        const t = (d.timeframes || {})[tf] || {};
        return '<div class="card"><div class="card-title">' + esc(tf) + ' <span class="card-sub">' + esc(t.last_time || '无数据') + '</span></div>' +
          '<div class="grid g3" style="gap:6px">' +
          '<div><div class="stat-label">收盘</div><div class="mono">' + fmt(t.last_close, 3) + '</div></div>' +
          '<div><div class="stat-label">趋势</div><div>' + dirLabel(t.trend) + '</div></div>' +
          '<div><div class="stat-label">K线数</div><div class="mono">' + fmt(t.bars, 0) + '</div></div>' +
          '<div><div class="stat-label">SMA5</div><div class="mono">' + fmt(t.sma5, 3) + '</div></div>' +
          '<div><div class="stat-label">SMA20</div><div class="mono">' + fmt(t.sma20, 3) + '</div></div>' +
          '<div><div class="stat-label">ATR14</div><div class="mono">' + fmt(t.atr14, 3) + '</div></div>' +
          '</div>' + candlestick(t.series) + '<div class="muted small">来源：' + esc(t.source || '缺失') + ' · 展示最近 60 根</div></div>';
      }).join('');
      const q = d.quote || {};
      c.innerHTML =
        '<div class="card mb12"><div class="row"><label class="muted">品种</label>' +
        '<select id="research-select" class="select-mini"><option value="">选择品种…</option>' + roots.map(r => '<option value="' + r + '"' + (r === cur ? ' selected' : '') + '>' + r + ' ' + esc(meta.products[r].name) + ' · ' + esc(meta.products[r].exchange) + '</option>').join('') + '</select>' +
        '<button class="btn" id="research-refresh">抓取该品种多周期数据</button><span class="card-sub" id="research-note"></span></div>' +
        '<div class="grid g4 mt12">' +
        '<div><div class="stat-label">最新价</div><div class="stat-value">' + fmt(q.last, 3) + '</div><div class="stat-foot ' + cls(q.change_pct) + '">' + pct(q.change_pct) + '</div></div>' +
        '<div><div class="stat-label">合约 / 交易所</div><div class="stat-value" style="font-size:15px">' + esc(d.meta.exchange) + ' · ' + esc(d.meta.name) + '</div><div class="stat-foot">合约乘数 ' + esc((d.spec || {}).multiplier) + ' · 最小变动 ' + esc((d.spec || {}).tick_size) + ' · 保证金率 ' + esc((d.spec || {}).margin_rate) + '</div></div>' +
        '<div><div class="stat-label">成交量 / 持仓量</div><div class="stat-value" style="font-size:15px">' + fmt(q.volume, 0) + ' / ' + fmt(q.open_interest, 0) + '</div><div class="stat-foot">日线最新</div></div>' +
        '<div><div class="stat-label">行情时间 / 来源</div><div class="stat-value" style="font-size:14px">' + esc(q.datetime || '—') + '</div><div class="stat-foot">' + esc(q.source || '缺失') + '</div></div>' +
        '</div></div>' +
        '<div class="grid g2">' + tfCards + '</div>';
      $('research-select').addEventListener('change', (e) => { if (e.target.value) location.hash = '#/research/' + e.target.value; });
      $('research-refresh').addEventListener('click', async () => {
        $('research-note').textContent = '正在抓取 ' + cur + ' 多周期数据…';
        try {
          const r = await api('/api/market/refresh', { method: 'POST', body: JSON.stringify({ roots: [cur], periods: ['daily', '60m', '15m', '5m'] }) });
          $('research-note').textContent = '完成：写入 ' + r.rows_written + ' 行';
          renderResearch(cur);
        } catch (e) { $('research-note').textContent = '失败：' + e.message; }
      });
    } catch (e) { c.innerHTML = errorBox(e); }
  }

  /* ---------------- page: decision ---------------- */
  async function renderDecision() {
    const c = content();
    c.innerHTML = loading('读取交易决策…');
    try {
      const d = await api('/api/advice');
      const snap = d.advice;
      const signals = d.signals || [];
      const forDate = snap && snap.for_date ? snap.for_date : (signals[0] ? signals[0].trade_date : '—');
      const shown = signals.filter(s => s.trade_date === forDate);
      const cards = shown.map(s => signalCard(s)).join('');
      let summaryHtml = '';
      if (snap && snap.summary) {
        const sm = snap.summary;
        summaryHtml = '<div class="grid g4 mb12">' +
          '<div class="card"><div class="stat-label">交易日</div><div class="stat-value" style="font-size:16px">' + esc(snap.for_date) + '</div><div class="stat-foot">' + esc((snap.overview || {}).data_status || '') + '</div></div>' +
          '<div class="card"><div class="stat-label">通过风控</div><div class="stat-value up">' + fmt(sm.approved, 0) + '</div><div class="stat-foot">可关注机会</div></div>' +
          '<div class="card"><div class="stat-label">观望 / 拒绝</div><div class="stat-value">' + fmt(sm.watch, 0) + ' / ' + fmt(sm.rejected, 0) + '</div><div class="stat-foot">不符合条件或风控拦截</div></div>' +
          '<div class="card"><div class="stat-label">最值得关注</div><div class="stat-value" style="font-size:15px">' + esc(sm.top_pick || '无') + '</div><div class="stat-foot">按评分选择</div></div>' +
          '</div>';
      }
      c.innerHTML =
        '<div class="row mb12"><button class="btn primary" id="generate-advice">生成最新交易建议</button><span class="card-sub">点击后运行：行情校验 → 全市场扫描 → 多周期反向校验 → Python 硬风控 → Signal ID</span></div>' +
        '<div id="advice-note"></div>' + summaryHtml +
        (snap && snap.ready === false ? '<div class="banner banner-warn">' + esc(snap.message || '行情异常，当前观望') + '</div>' : '') +
        (cards || '<div class="empty">暂无交易建议。点击上方按钮生成，或先在「全球市场」刷新行情与情报。</div>');

      $('generate-advice').addEventListener('click', async () => {
        $('advice-note').innerHTML = '<div class="banner"><span class="spinner"></span> 正在生成交易建议…</div>';
        try { await api('/api/advice/generate', { method: 'POST' }); refreshStats(); renderDecision(); }
        catch (e) { $('advice-note').innerHTML = errorBox(e); }
      });
      Array.prototype.forEach.call(c.querySelectorAll('.cancel-signal'), btn => {
        btn.addEventListener('click', async () => {
          btn.disabled = true;
          try {
            await api('/api/signals/' + encodeURIComponent(btn.dataset.sig) + '/cancel', { method: 'POST' });
            refreshStats();
            renderDecision();
          } catch (e) { alert('撤销失败：' + (e.message || e)); btn.disabled = false; }
        });
      });
    } catch (e) { c.innerHTML = errorBox(e); }
  }

  function signalCard(r) {
    const inv = (r.invalidations || []).map(x => '<li>' + esc(x) + '</li>').join('');
    const reasons = (r.reasons || []).map(x => '<li>' + esc(x) + '</li>').join('');
    return '<div class="signal-card">' +
      '<div class="signal-head"><div class="signal-title">' + esc(r.root) + ' ' + esc(r.name || '') + ' · ' + esc(r.contract || r.symbol) + ' <span class="tag">' + esc(r.signal_id) + '</span></div><div>' + verdictPill(r.verdict) + ' <span class="pill">' + dirFull(r.direction) + '</span>' + (r.status ? ' <span class="pill ' + (r.status === 'ACTIVE' ? 'pill-info' : r.status === 'TRIGGERED' ? 'pill-ok' : r.status === 'CANCELLED' ? 'pill-danger' : '') + '">' + esc(r.status) + '</span>' : '') + (r.status === 'ACTIVE' ? ' <button class="btn cancel-signal" style="padding:3px 8px" data-sig="' + esc(r.signal_id) + '">撤销</button>' : '') + '</div></div>' +
      '<div class="card-grid">' +
      '<div>' + kv('当前价格', fmt(r.price, 4) + ' <span class="muted small">(' + esc(r.price_time || '—') + ' · ' + esc(r.price_source || '—') + ')</span>') +
      kv('入场条件/区间', fmt(r.entry_low, 4) + ' ~ ' + fmt(r.entry_high, 4) + '（参考 ' + fmt(r.entry, 4) + '）') +
      kv('止损价格', fmt(r.hard_stop, 4)) + kv('目标价格', fmt(r.target, 4)) +
      kv('建议手数', r.lots) + kv('风险金额', fmt(r.risk_amount, 2) + ' 元（' + fmt(r.risk_pct, 3) + '%）') +
      kv('保证金要求', fmt(r.margin_required, 2) + ' 元') + '</div>' +
      '<div>' + kv('策略名称', esc(r.strategy || '—')) + kv('置信度', esc(r.confidence || '—')) +
      kv('评分 / ATR14', fmt(r.score, 2) + ' / ' + fmt(r.atr14, 3)) +
      kv('盈亏比', fmt(r.rr_ratio, 2)) + kv('数据状态', esc(r.data_status || '—')) +
      kv('状态', esc(r.status || '—')) + kv('失效时间', esc(r.expires_at || '—')) + '</div>' +
      '</div>' +
      '<div class="mt8"><b>交易逻辑</b><div class="muted small mt8">' + esc(r.logic || '—') + '</div></div>' +
      '<div class="grid g2 mt8"><div><b>失效条件</b><ul class="small muted">' + inv + '</ul></div><div><b>风控说明</b><ul class="small muted">' + reasons + '</ul></div></div>' +
      '</div>';
  }
  function kv(k, v) { return '<div class="kv"><k>' + esc(k) + '</k><span class="mono">' + v + '</span></div>'; }

  /* ---------------- page: risk ---------------- */
  async function renderRisk() {
    const c = content();
    c.innerHTML = loading('读取风险数据…');
    try {
      const d = await api('/api/risk');
      const a = d.account || {};
      const t = d.thresholds || {};
      const integ = d.integrity || {};
      const posRows = (a.positions || []).map(p => [
        p.id, esc(p.symbol), dirFull(p.direction), p.lots, fmt(p.entry_price, 3), fmt(p.stop_loss, 3),
        fmt(p.last_price, 3), '<span class="' + cls(p.unrealized_pnl) + '">' + fmt(p.unrealized_pnl, 2) + '</span>',
        fmt(p.margin_used, 2), esc(p.sector || '—'), esc(p.source || '—')
      ]);
      const recRows = ((d.advice_risk || {}).decisions || []).map(x => [esc(x.symbol || x.root), esc(x.verdict), esc((x.reasons || []).join('；'))]);
      const corr = d.sector_correlation || {};
      let corrHtml = '';
      if ((corr.sectors || []).length) {
        const head = '<tr><th></th>' + corr.sectors.map(s => '<th>' + esc(s) + '</th>').join('') + '</tr>';
        const body = (corr.matrix || []).map((row, i) => '<tr><th class="muted">' + esc(corr.sectors[i]) + '</th>' + row.map(v => {
          if (v === null || v === undefined) return '<td>—</td>';
          const a = Math.min(1, Math.abs(Number(v)));
          const bg = Number(v) >= 0 ? 'rgba(55,208,164,' + (a * 0.42).toFixed(2) + ')' : 'rgba(240,93,94,' + (a * 0.42).toFixed(2) + ')';
          return '<td style="background:' + bg + '">' + fmt(v, 2) + '</td>';
        }).join('') + '</tr>').join('');
        corrHtml = '<div class="card mb12"><div class="card-title">板块相关性矩阵 <span class="card-sub">最近 ' + esc(corr.lookback) + ' 个交易日收益 Pearson 相关系数（绿色正相关 / 红色负相关）</span></div><div class="table-wrap"><table class="corr-table">' + head + body + '</table></div></div>';
      }
      c.innerHTML =
        (integ.status === 'ok'
          ? '<div class="banner banner-ok">硬风控规则完整性校验通过（risk_rules.yaml 未被修改）。AI 无法绕过或修改阈值。</div>'
          : '<div class="banner banner-danger">风控规则完整性校验异常：' + esc(integ.status) + ' —— 所有新建议已被拦截。</div>') +
        '<div class="grid g5 mb12">' +
        '<div class="card"><div class="stat-label">账户权益</div><div class="stat-value">' + fmt(a.equity, 0) + '</div><div class="stat-foot">初始 ' + fmt(a.initial_equity, 0) + '</div></div>' +
        '<div class="card"><div class="stat-label">当日回撤</div><div class="stat-value ' + (Number(a.day_drawdown_pct || 0) >= t.daily_drawdown_circuit_pct ? 'down' : '') + '">' + fmt(a.day_drawdown_pct, 3) + '%</div><div class="stat-foot">熔断阈值 ' + esc(t.daily_drawdown_circuit_pct) + '%</div></div>' +
        '<div class="card"><div class="stat-label">已用保证金</div><div class="stat-value">' + fmt(a.used_margin, 0) + '</div><div class="stat-foot">上限 ' + fmt(a.equity * (t.max_total_margin_pct || 0) / 100, 0) + '（' + esc(t.max_total_margin_pct) + '%）</div></div>' +
        '<div class="card"><div class="stat-label">单笔风险预算</div><div class="stat-value">' + fmt(a.equity * (t.max_risk_per_trade_pct || 0) / 100, 0) + '</div><div class="stat-foot">单笔上限 ' + esc(t.max_risk_per_trade_pct) + '%</div></div>' +
        '<div class="card"><div class="stat-label">当前持仓 / 未实现</div><div class="stat-value" style="font-size:16px">' + fmt(a.open_positions, 0) + ' 笔</div><div class="stat-foot ' + cls(a.unrealized_pnl) + '">' + fmt(a.unrealized_pnl, 2) + ' 元</div></div>' +
        '</div>' +
        '<div class="grid g2 mb12">' +
        '<div class="card"><div class="card-title">硬风控阈值</div>' +
        kv('单笔风险上限', esc(t.max_risk_per_trade_pct) + '%') + kv('总保证金上限', esc(t.max_total_margin_pct) + '%') +
        kv('单板块最多品种', esc(t.max_symbols_per_sector)) + kv('单日回撤熔断', esc(t.daily_drawdown_circuit_pct) + '%') +
        kv('流动性门槛', '成交量 ≥ ' + esc((t.liquidity || {}).min_daily_volume) + ' · 持仓量 ≥ ' + esc((t.liquidity || {}).min_open_interest)) +
        kv('交割过滤', '距交割不足 ' + esc((t.liquidity || {}).delivery_filter_days) + ' 天剔除') +
        kv('ATR 止损/目标', esc((t.stops || {}).atr_stop_multiple) + '× / ' + esc((t.stops || {}).atr_target_multiple) + '×') +
        '</div>' +
        '<div class="card"><div class="card-title">账本分账与风险</div>' +
        kv('paper 账本（建议模拟）', '权益 ' + fmt((a.books || {}).paper && a.books.paper.equity, 2) + ' · 已实现净 ' + fmt((a.books || {}).paper && a.books.paper.realized_pnl_net, 2)) +
        kv('manual 账本（人工申报）', '权益 ' + fmt((a.books || {}).manual && a.books.manual.equity, 2) + ' · 已实现净 ' + fmt((a.books || {}).manual && a.books.manual.realized_pnl_net, 2)) +
        kv('已实现盈亏（净）', fmt(a.realized_pnl_net, 2) + ' 元') + kv('手续费', fmt(a.fees, 2) + ' 元') +
        kv('当日实现盈亏', fmt(a.day_pnl, 2) + ' 元') + kv('含未实现权益', fmt(a.equity_including_unrealized, 2) + ' 元') +
        '</div></div>' +
        corrHtml +
        '<div class="card mb12"><div class="card-title">当前持仓风险敞口</div>' + table(['#', '合约', '方向', '手数', '开仓价', '止损', '现价', '未实现盈亏', '保证金', '板块', '来源'], posRows, [3, 4, 5, 6, 7, 8]) + '</div>' +
        (recRows.length ? '<div class="card"><div class="card-title">最近建议风控结论</div>' + table(['品种', '结论', '原因'], recRows) + '</div>' : '');
    } catch (e) { c.innerHTML = errorBox(e); }
  }

  /* ---------------- page: portfolio ---------------- */
  async function renderPortfolio() {
    const c = content();
    c.innerHTML = loading('读取投资组合…');
    try {
      const d = await api('/api/portfolio');
      const a = d.account || {};
      const rows = (d.positions || []).map(p => [
        p.id, esc(p.symbol), esc(p.root), dirFull(p.direction), p.lots, fmt(p.entry_price, 3),
        fmt(p.stop_loss, 3), fmt(p.last_price, 3), '<span class="' + cls(p.unrealized_pnl) + '">' + fmt(p.unrealized_pnl, 2) + '</span>',
        fmt(p.margin_used, 2), fmt(p.price_time || '—'), esc(p.source)
      ]);
      const usage = a.equity ? (a.used_margin / a.equity * 100) : 0;
      c.innerHTML =
        '<div class="grid g5 mb12">' +
        '<div class="card"><div class="stat-label">账户权益</div><div class="stat-value">' + fmt(a.equity, 0) + '</div><div class="stat-foot">初始 ' + fmt(a.initial_equity, 0) + '</div></div>' +
        '<div class="card"><div class="stat-label">含未实现权益</div><div class="stat-value">' + fmt(a.equity_including_unrealized, 0) + '</div><div class="stat-foot">权益 + 未实现</div></div>' +
        '<div class="card"><div class="stat-label">已实现盈亏（净）</div><div class="stat-value ' + cls(a.realized_pnl_net) + '">' + fmt(a.realized_pnl_net, 2) + '</div><div class="stat-foot">手续费 ' + fmt(a.fees, 2) + '</div></div>' +
        '<div class="card"><div class="stat-label">未实现盈亏</div><div class="stat-value ' + cls(a.unrealized_pnl) + '">' + fmt(a.unrealized_pnl, 2) + '</div><div class="stat-foot">当前开放持仓</div></div>' +
        '<div class="card"><div class="stat-label">保证金占用</div><div class="stat-value">' + fmt(a.used_margin, 0) + '</div><div class="stat-foot">' + usage.toFixed(2) + '%</div><div class="bar mt8"><span style="width:' + Math.min(100, usage).toFixed(1) + '%"></span></div></div>' +
        '</div>' +
        '<div class="grid g2 mb12">' +
        '<div class="card"><div class="card-title">分账统计 <span class="card-sub">人工申报 vs 建议模拟</span></div>' +
        table(['账本', '已实现（毛）', '手续费', '已实现（净）', '权益'], ['paper', 'manual', 'real'].map(b => {
          const x = (a.books || {})[b] || {};
          return [b, fmt(x.realized_pnl_gross, 2), fmt(x.fees, 2), fmt(x.realized_pnl_net, 2), fmt(x.equity, 2)];
        }), [1, 2, 3, 4]) + '</div>' +
        '<div class="card"><div class="card-title">资金与风险</div>' +
        kv('当日实现盈亏', fmt(a.day_pnl, 2) + ' 元') + kv('当日回撤', fmt(a.day_drawdown_pct, 3) + '%') +
        kv('持仓数量', fmt(a.open_positions, 0) + ' 笔') + kv('可用保证金（按 40% 上限粗算）', fmt(Math.max(0, a.equity * 0.4 - a.used_margin), 2) + ' 元') +
        '<div class="muted small mt8">口径：manual = 人工申报成交账本；paper = 交易建议模拟表现。两者不混算。</div></div>' +
        '</div>' +
        '<div class="card"><div class="card-title">当前持仓</div>' + table(['#', '合约', '品种', '方向', '手数', '开仓价', '止损', '现价', '未实现盈亏', '保证金', '价格时间', '成交来源'], rows, [4, 5, 6, 7, 8, 9]) + '</div>';
    } catch (e) { c.innerHTML = errorBox(e); }
  }

  /* ---------------- page: ledger ---------------- */
  async function renderLedger() {
    const c = content();
    c.innerHTML = loading('读取交易账本…');
    try {
      const d = await api('/api/ledger');
      const events = (d.events || []).map(e => [
        esc(e.event_id), esc(e.event_type), esc(e.root), dirFull(e.direction), e.lots === null ? '—' : e.lots,
        fmt(e.price, 3), fmt(e.fee, 2), '<span class="' + cls(e.realized_pnl) + '">' + fmt(e.realized_pnl, 2) + '</span>',
        esc(e.trade_time), esc(e.source), esc(e.signal_id || '—')
      ]);
      c.innerHTML =
        '<div class="card mb12"><div class="card-title">人工成交登记 <span class="card-sub">自然语言 → trade_parser → ledger（人工申报成交 manual_declared）</span></div>' +
        '<div class="row"><input id="manual-input" class="grow" placeholder="例如：我在 3500 价格开了 2 手 RB 多单，帮我记账。" /><button class="btn primary" id="manual-send">登记</button></div>' +
        '<div id="manual-result" class="mt8"></div></div>' +
        '<div class="card mb12"><div class="card-title">交易事件（审计追溯）</div>' + table(['事件ID', '类型', '品种', '方向', '手数', '价格', '手续费', '已实现盈亏', '时间', '来源', 'Signal'], events, [4, 5, 6, 7]) + '</div>' +
        '<div class="card"><div class="card-title">全部持仓记录</div>' + table(['#', '合约', '方向', '手数', '开仓价', '止损', '状态', '平仓价', '盈亏', '开仓时间', '平仓时间', '来源'], (d.positions_all || []).map(p => [
          p.id, esc(p.symbol), dirFull(p.direction), p.lots, fmt(p.entry_price, 3), fmt(p.stop_loss, 3),
          '<span class="pill ' + (p.status === 'OPEN' ? 'pill-ok' : '') + '">' + esc(p.status) + '</span>',
          fmt(p.exit_price, 3), fmt(p.pnl, 2), esc(p.opened_at || ''), esc(p.closed_at || '—'), esc(p.source)
        ]), [3, 4, 5, 7, 8]) + '</div>';

      $('manual-send').addEventListener('click', async () => {
        const text = $('manual-input').value.trim();
        if (!text) return;
        $('manual-result').innerHTML = '<div class="banner"><span class="spinner"></span> 解析并记账…</div>';
        try {
          const r = await api('/api/ledger/manual', { method: 'POST', body: JSON.stringify({ message: text, client_msg_id: newId() }) });
          let html;
          if (!r.ok) html = '<div class="banner banner-warn">' + esc(r.question || r.error || '未记录') + '</div>';
          else if (r.duplicate) html = '<div class="banner banner-warn">重复消息，未重复记账（' + esc(r.event_id) + '）</div>';
          else html = '<div class="banner banner-ok">已记录 ' + esc(r.event_id) + ' · ' + esc(r.event_type) + ' · ' + esc(r.root) + ' ' + esc(r.lots || '') + ' 手 · 手续费 ' + fmt(r.fee, 2) + ' 元</div>';
          const box = $('manual-result');
          if (box) box.innerHTML = html;
          refreshStats();
          // 仅在确实入账后刷新列表；追问/重复/失败时保留提示和输入，避免被整页重绘冲掉
          if (r.ok && !r.duplicate) {
            setTimeout(async () => {
              await renderLedger();
              const b = $('manual-result');
              if (b) b.innerHTML = html;
            }, 900);
          }
        } catch (e) { const b = $('manual-result'); if (b) b.innerHTML = errorBox(e); }
      });
    } catch (e) { c.innerHTML = errorBox(e); }
  }

  /* ---------------- page: review ---------------- */
  async function renderReview() {
    const c = content();
    c.innerHTML = loading('读取每日复盘…');
    try {
      const list = await api('/api/reviews');
      const items = list.items || [];
      const dates = items.map(r => r.trade_date);
      const selected = state.param || dates[0] || null;
      let detail = null;
      if (selected) { try { detail = await api('/api/reviews/' + encodeURIComponent(selected)); } catch (e) { detail = null; } }
      let detailHtml = '<div class="empty">暂无复盘记录。收盘后可自动生成，或点击上方按钮立即运行。</div>';
      if (detail) {
        const sp = detail.signal_performance || {};
        const man = detail.manual_trading || {};
        detailHtml =
          '<div class="grid g4 mb12">' +
          '<div class="card"><div class="stat-label">建议数（通过/观望/拒绝）</div><div class="stat-value" style="font-size:16px">' + fmt(sp.total_suggestions, 0) + ' (' + fmt(sp.approved, 0) + '/' + fmt(sp.watch, 0) + '/' + fmt(sp.rejected, 0) + ')</div><div class="stat-foot">paper 口径</div></div>' +
          '<div class="card"><div class="stat-label">建议模拟盈亏</div><div class="stat-value ' + cls(sp.total_pnl) + '">' + fmt(sp.total_pnl, 2) + '</div><div class="stat-foot">胜率 ' + fmt(sp.win_rate_pct, 2) + '% · 触发 ' + fmt(sp.filled, 0) + ' 笔</div></div>' +
          '<div class="card"><div class="stat-label">人工已实现（净）</div><div class="stat-value ' + cls(man.realized_pnl_net) + '">' + fmt(man.realized_pnl_net, 2) + '</div><div class="stat-foot">毛 ' + fmt(man.realized_pnl_gross, 2) + ' · 手续费 ' + fmt(man.fees, 2) + '</div></div>' +
          '<div class="card"><div class="stat-label">人工未实现</div><div class="stat-value ' + cls(man.unrealized_pnl) + '">' + fmt(man.unrealized_pnl, 2) + '</div><div class="stat-foot">未平仓 ' + (man.open_positions || []).length + ' 笔</div></div>' +
          '</div>' +
          '<div class="grid g2 mb12">' +
          '<div class="card"><div class="card-title">市场总结</div>' +
          '<div class="small muted">上涨 ' + fmt((detail.market_summary || {}).up, 0) + ' / 下跌 ' + fmt((detail.market_summary || {}).down, 0) + ' · 有行情品种 ' + fmt((detail.market_summary || {}).bars_count, 0) + '</div>' +
          '<div class="small mt8">' + ((detail.market_summary || {}).top_gainers || []).map(x => '<span class="tag">' + esc(x.symbol) + ' ' + pct(x.change_pct) + '</span>').join(' ') + '</div>' +
          '<div class="small mt8">' + ((detail.market_summary || {}).top_losers || []).map(x => '<span class="tag">' + esc(x.symbol) + ' ' + pct(x.change_pct) + '</span>').join(' ') + '</div>' +
          '</div>' +
          '<div class="card"><div class="card-title">账户权益（复盘日）</div>' +
          kv('权益', fmt((detail.account || {}).equity, 2) + ' 元') + kv('当日实现盈亏', fmt((detail.account || {}).day_pnl, 2) + ' 元') +
          kv('当日回撤', fmt((detail.account || {}).day_drawdown_pct, 3) + '%') + kv('已用保证金', fmt((detail.account || {}).used_margin, 2) + ' 元') +
          kv('paper 权益', fmt(((detail.account || {}).books || {}).paper && detail.account.books.paper.equity, 2)) +
          kv('manual 权益', fmt(((detail.account || {}).books || {}).manual && detail.account.books.manual.equity, 2)) +
          '</div></div>' +
          '<div class="card mb12"><div class="card-title">信号表现（建议模拟）</div>' + table(['Signal', '品种', '方向', '结论', '入场', '止损', '目标', '手数', '结果', '出场', '模拟盈亏', 'R'], (detail.signals || []).map(s => [
            esc(s.signal_id), esc(s.symbol), dirFull(s.direction), verdictPill(s.verdict), fmt(s.entry, 3), fmt(s.hard_stop, 3), fmt(s.target, 3), s.lots,
            esc(s.outcome), fmt(s.exit_price, 3), fmt(s.pnl, 2), fmt(s.r_multiple, 2)
          ]), [4, 5, 6, 7, 9, 10, 11]) + '</div>' +
          '<div class="card mb12"><div class="card-title">人工申报成交</div>' + table(['事件', '类型', '品种', '方向', '手数', '价格', '手续费', '已实现盈亏', '时间'], (man.events || []).map(e => [
            esc(e.event_id), esc(e.event_type), esc(e.root), dirFull(e.direction), e.lots === null ? '—' : e.lots, fmt(e.price, 3), fmt(e.fee, 2), fmt(e.realized_pnl, 2), esc(e.trade_time)
          ]), [4, 5, 6, 7]) +
          ((man.price_comparison || []).length ? '<h3>AI 建议价 vs 实际成交价</h3>' + table(['品种', 'Signal', '建议入场', '实际成交', '偏差', '偏差%'], man.price_comparison.map(x => [esc(x.root), esc(x.signal_id), fmt(x.signal_entry, 3), fmt(x.actual_price, 3), fmt(x.diff, 3), pct(x.diff_pct, 3)]), [2, 3, 4, 5]) : '') + '</div>' +
          '<div class="grid g2"><div class="card"><div class="card-title">错误分析</div>' + ((detail.error_analysis || []).length ? '<ul class="small muted">' + detail.error_analysis.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul>' : '<div class="muted">无</div>') + '</div>' +
          '<div class="card"><div class="card-title">改进建议</div><ul class="small muted">' + (detail.improvements || []).map(x => '<li>' + esc(x) + '</li>').join('') + '</ul></div></div>' +
          '<div class="card mt12"><div class="card-title">AI 复盘解读 <span class="card-sub">模型仅做文字解读，不参与任何数字计算</span></div>' +
          (detail.ai_narrative ? '<div class="small" style="line-height:1.8">' + esc(detail.ai_narrative) + '</div>' : '<div class="muted small">模型未配置或已降级，本复盘为确定性摘要。</div>') + '</div>';
      }
      c.innerHTML =
        '<div class="row mb12"><select id="review-select" class="select-mini">' + (dates.length ? dates.map(dt => '<option value="' + dt + '"' + (dt === selected ? ' selected' : '') + '>' + dt + '</option>').join('') : '<option>暂无</option>') + '</select>' +
        '<button class="btn primary" id="run-review">运行当日复盘</button><span class="card-sub" id="review-note">复盘文件写入 data/reviews/YYYY/MM/YYYY-MM-DD.{md,json}；已实现/未实现/成本/模拟表现分开统计</span></div>' +
        detailHtml;
      if ($('review-select')) $('review-select').addEventListener('change', (e) => { location.hash = '#/review/' + e.target.value; });
      $('run-review').addEventListener('click', async () => {
        $('review-note').textContent = '正在运行复盘…';
        try { const r = await api('/api/reviews/run', { method: 'POST', body: JSON.stringify({}) }); $('review-note').textContent = '复盘完成：' + r.date + ' → ' + r.md_path; renderReview(); }
        catch (e) { $('review-note').textContent = '失败：' + e.message; }
      });
    } catch (e) { c.innerHTML = errorBox(e); }
  }

  /* ---------------- page: system ---------------- */
  async function renderSystem() {
    const c = content();
    c.innerHTML = loading('读取系统监控…');
    try {
      const d = await api('/api/system');
      const h = d.health || {};
      const m = h.market || {};
      const jobs = (d.jobs || []).map(j => [
        esc(j.job_id), esc(j.run_key || '—'), esc(j.started_at || '—'), esc(j.finished_at || '—'),
        j.ok === null || j.ok === undefined ? '<span class="pill pill-warn">进行中/中断</span>' : (j.ok ? '<span class="pill pill-ok">成功</span>' : '<span class="pill pill-danger">失败</span>'),
        esc(j.error || '')
      ]);
      const auditRows = (d.audit || []).map(a => [esc(a.ts), esc(a.actor), esc(a.action), esc(a.target), '<span class="tag">' + esc((a.hash || '').slice(0, 12)) + '</span>']);
      const schedRows = (d.schedule || []).map(x => [
        esc(x.label) + ' <span class="tag">' + esc(x.job_id) + '</span>', esc(x.time) + ' 工作日', esc(x.next_run || '—'),
        x.last_run ? ((x.last_run.ok ? '<span class="pill pill-ok">成功</span> ' : '<span class="pill pill-danger">失败</span> ') + esc((x.last_run.finished_at || '').slice(0, 19))) : '<span class="pill">尚无记录</span>'
      ]);
      const svcRows = ((d.services || {}).services || []).map(s => [esc(s.name), '<span class="pill pill-ok">' + esc(s.status) + '</span>', esc(s.role)]);
      c.innerHTML =
        '<div class="grid g4 mb12">' +
        '<div class="card"><div class="stat-label">系统状态</div><div class="stat-value" style="font-size:16px">' + statusPill(h.status) + '</div><div class="stat-foot">v' + esc(h.version) + ' · ' + esc(h.generated_at || '') + '</div></div>' +
        '<div class="card"><div class="stat-label">行情/情报</div><div class="stat-value" style="font-size:16px">' + statusPill(m.data_status) + '</div><div class="stat-foot">最新日线 ' + esc(m.latest_daily_date || '—') + ' · 可用于建议 ' + esc(String(m.ready_for_advice)) + '</div></div>' +
        '<div class="card"><div class="stat-label">风控规则 / 审计链</div><div class="stat-value" style="font-size:16px">' + esc((h.risk_rules || {}).integrity) + ' / ' + (d.audit_chain && d.audit_chain.ok ? 'OK' : '异常') + '</div><div class="stat-foot">记录 ' + (d.audit_chain && d.audit_chain.count || 0) + ' 条</div></div>' +
        '<div class="card"><div class="stat-label">数据库</div><div class="stat-value" style="font-size:14px">' + fmt((h.database || {}).bars, 0) + ' K线</div><div class="stat-foot">信号 ' + fmt((h.database || {}).signals, 0) + ' · 事件 ' + fmt((h.database || {}).trade_events, 0) + '</div></div>' +
        '</div>' +
        (h.warnings && h.warnings.length ? '<div class="banner banner-warn">' + h.warnings.map(w => '<div>' + esc(w) + '</div>').join('') + '</div>' : '<div class="banner banner-ok">系统运行正常。</div>') +
        '<div class="row mb12"><button class="btn" id="sys-market">刷新国内行情</button><button class="btn" id="sys-intel">刷新情报</button><button class="btn" id="sys-backup">立即备份数据库</button><span class="card-sub" id="sys-note"></span></div>' +
        '<div class="grid g2 mb12">' +
        '<div class="card"><div class="card-title">计划任务 <span class="card-sub">工作日 Asia/Shanghai · launchd 托管</span></div>' + table(['任务', '时间', '下次计划', '最近运行'], schedRows) + '</div>' +
        '<div class="card"><div class="card-title">Python 服务与 Agent 状态</div>' + table(['服务', '状态', '职责'], svcRows) +
        '<div class="muted small mt8">Python ' + esc((d.services || {}).python || '') + ' · PID ' + esc((d.services || {}).pid || '') + ' · 平台 ' + esc((d.services || {}).platform || '') + '</div></div>' +
        '</div>' +
        '<div class="card mb12"><div class="card-title">数据源与时间戳</div>' + table(['来源', '类型', '时间', '状态'], ((m.sources) || []).map(s => [esc(s.name), esc(s.kind), esc(s.as_of || '—'), statusPill(s.status)])) + '</div>' +
        '<div class="card mb12"><div class="card-title">定时任务记录 <span class="card-sub">premarket / postclose / night</span></div>' + table(['Job', 'Run Key', '开始', '结束', '结果', '错误'], jobs) + '</div>' +
        '<div class="grid g2"><div class="card"><div class="card-title">配置与模型</div>' +
        kv('数据根', '<span class="tag">' + esc((d.config || {}).data_root) + '</span>') +
        kv('数据库', '<span class="tag">' + esc((d.config || {}).db_path) + '</span>') +
        kv('LLM 模型', esc(((d.config || {}).llm || {}).model) + (d.config.llm.degraded ? '（降级）' : '')) +
        kv('LLM 接口', '<span class="tag">' + esc((d.config || {}).llm.base_url) + '</span>') +
        '</div>' +
        '<div class="card"><div class="card-title">最近审计日志</div>' + table(['时间', '操作者', '动作', '目标', '哈希'], auditRows.slice(0, 10)) + '</div></div>';
      $('sys-market').addEventListener('click', async () => {
        $('sys-note').textContent = '刷新国内行情中…';
        try { const r = await api('/api/market/refresh', { method: 'POST', body: JSON.stringify({ periods: ['daily'] }) }); $('sys-note').textContent = '成功 ' + r.symbols_ok + ' / 失败 ' + r.symbols_failed; refreshStats(); renderSystem(); }
        catch (e) { $('sys-note').textContent = '失败：' + e.message; }
      });
      $('sys-intel').addEventListener('click', async () => {
        $('sys-note').textContent = '刷新情报中…';
        try { const r = await api('/api/intel/refresh', { method: 'POST' }); $('sys-note').textContent = '完成 ok=' + r.ok; refreshStats(); renderSystem(); }
        catch (e) { $('sys-note').textContent = '失败：' + e.message; }
      });
      $('sys-backup').addEventListener('click', async () => {
        $('sys-note').textContent = '备份中…';
        try { const r = await api('/api/system/backup', { method: 'POST' }); $('sys-note').textContent = r.ok ? ('已备份：' + r.path) : ('失败：' + (r.error || '')); }
        catch (e) { $('sys-note').textContent = '失败：' + e.message; }
      });
    } catch (e) { c.innerHTML = errorBox(e); }
  }

  /* ---------------- router ---------------- */
  function route() {
    const raw = location.hash.replace(/^#\/?/, '');
    const parts = raw.split('/').map(decodeURIComponent);
    const key = parts[0] || 'assistant';
    const page = PAGES.find(p => p.key === key) || PAGES[0];
    state.page = page.key;
    state.param = parts[1] || null;
    $('page-title').textContent = page.label;
    $('page-crumb').textContent = page.crumb;
    renderNav();
    const map = {
      assistant: () => renderAssistant(),
      global: () => renderGlobal(),
      scan: () => renderScan(),
      research: () => renderResearch(state.param),
      decision: () => renderDecision(),
      risk: () => renderRisk(),
      portfolio: () => renderPortfolio(),
      ledger: () => renderLedger(),
      review: () => renderReview(),
      system: () => renderSystem()
    };
    (map[page.key] || map.assistant)();
    refreshStats();
  }

  function tickClock() {
    const d = new Date();
    const p = (n) => String(n).padStart(2, '0');
    $('clock').textContent = d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds());
  }

  window.addEventListener('hashchange', route);
  tickClock();
  setInterval(tickClock, 1000);
  setInterval(refreshStats, 30000);
  if (!location.hash) location.hash = '#/assistant';
  route();
})();
