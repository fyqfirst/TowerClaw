/* TowerClaw V1.1 · 市场驾驶舱 */
function pageCockpit() {
  const longs = V.filter((v) => v.dir === 'long').slice().sort((a, b) => b.score - a.score).slice(0, 5);
  const shorts = V.filter((v) => v.dir === 'short').slice().sort((a, b) => b.score - a.score).slice(0, 5);
  const rankRow = (v, i) => `<div class="rank-item" data-action="open-variety" data-code="${v.code}">
    <div class="rank-num ${i < 3 ? 'top' : ''}">${i + 1}</div>
    <div class="rank-main"><div class="rank-name">${v.name}<span class="code">${v.code}</span></div>
      <div class="rank-meta"><span>${v.sector}</span><span class="${v.chgPct >= 0 ? 'up' : 'down'}">${pctStr(v.chgPct)}</span><span>${v.tags[0]}</span></div></div>
    <div class="rank-score"><b class="${v.dir === 'long' ? 'up' : 'down'}">${v.score}</b><div class="bar ${v.dir === 'long' ? 'up' : 'down'}"><i style="width:${v.score}%"></i></div></div></div>`;

  const sectors = ['黑色', '有色', '能化', '农产品', '贵金属', '金融'];
  const sectorRow = sectors.map((s) => { const arr = V.filter((v) => v.sector === s), avg = Math.round(arr.reduce((a, b) => a + b.trend, 0) / arr.length), netLong = arr.filter((v) => v.dir === 'long').length >= arr.filter((v) => v.dir === 'short').length; return `<div class="sector-chip"><span class="nm">${s}</span><b class="${netLong ? 'up' : 'down'}">${avg}</b><span class="muted">趋势</span></div>`; }).join('');
  const heat = V.slice().sort((a, b) => b.score - a.score).map((v) => `<div class="heat-tile" style="${heatStyle(v)}" data-action="open-variety" data-code="${v.code}"><div class="hc">${v.code}</div><div><div class="hs">${v.score}</div><div class="hd">${v.dir === 'long' ? '多' : '空'} · ${v.trend}</div></div></div>`).join('');

  const gRows = GLOBAL.map((g) => `<tr><td class="l"><span class="tag">${g.g}</span> <span class="nm">${g.name}</span><div class="ex">${g.ccy} · ${g.unit} · 模拟</div></td><td class="l muted">${g.code}</td><td class="num">${fmtPrice(g.price)}<div class="ex">${g.ccy}</div></td><td class="num ${g.chgPct >= 0 ? 'up' : 'down'}">${pctStr(g.chgPct)}</td><td class="c"><span class="tag">→ ${g.link}</span></td></tr>`).join('');
  const linkRows = LINKAGE.slice(0, 4).map((l) => `<div class="linkage-row"><div class="lk-name">${l.pair}</div><div class="lk-meta"><span>比价 ${l.ratio}</span><span>相关 ${l.corr}</span><span>${l.lead}</span></div></div>`).join('');
  const events = EVENTS.map((e) => `<div class="event-item"><div class="et">${e.time}</div><div class="em"><div class="en">${e.name}</div><div class="ec">${impactHtml(e.impact)}${e.codes.map((c) => `<span class="tag">${c}</span>`).join('')}</div><div class="card-sub" style="margin-top:4px">${e.note}</div></div></div>`).join('');
  const anomalies = V.filter((v) => Math.abs(v.chgPct) >= 1).sort((a, b) => Math.abs(b.chgPct) - Math.abs(a.chgPct)).slice(0, 6).map((v) => `<div class="rank-item" data-action="open-variety" data-code="${v.code}"><div class="rank-main"><div class="rank-name">${v.name}<span class="code">${v.code}</span>${v.tags.map(tagHtml).join('')}</div><div class="rank-meta"><span>${v.sector}</span><span>量 ${v.vol} 万</span><span>持仓 ${pctStr(v.oiChg)}</span></div></div><div class="rank-score"><b class="${v.chgPct >= 0 ? 'up' : 'down'}">${pctStr(v.chgPct)}</b></div></div>`).join('');
  const alerts = ALERTS.slice(0, 3).map((a) => `<div class="event-item"><div class="et">${a.t}</div><div class="em"><div class="en" style="font-weight:500;font-size:12px;line-height:1.5"><span class="dot ${a.lv === 'danger' ? 'dot-danger' : a.lv === 'warn' ? 'dot-warn' : 'dot-ok'}" style="margin-right:6px"></span>${a.msg}</div></div></div>`).join('');

  return `
  ${state.emergency ? `<div class="banner banner-danger" style="margin-bottom:14px"><span class="bi">■</span><span><b>已触发人工紧急停止</b>：停止新开仓并进入风控模式。请到「风控与策略验证 → 风控中心」确认后手动恢复。</span></div>` : ''}
  <div class="card daily-summary" style="margin-bottom:14px"><div class="card-body">
    <div class="ds-head"><div class="card-title">${icon('ai', 14)} AI 每日市场总结 <span class="meta-badge">AI 生成 · 模拟</span></div><div class="card-sub">模型 deepseek-reasoner · 数据快照 2026-12-25 08:45（模拟）· 生成 08:50</div></div>
    <ul class="ds-list">
      <li><b>海外</b>美联储纪要偏鹰、美元指数走强，有色与贵金属承压；LME 铜高位震荡、外盘领先。</li>
      <li><b>国内</b>11 月 PMI 回升，黑色系情绪回暖；螺纹钢、铁矿石放量突破，趋势启动。</li>
      <li><b>能化</b>OPEC+ 维持减产支撑油价，但 SC 内盘偏弱、趋势延续；甲醇 / 纯碱维持空头结构。</li>
      <li><b>风险</b>今晚 21:30 美国 PCE、周六 02:00 FOMC，建议控制隔夜仓位；黑色多头集中度需关注。</li>
    </ul>
    <div class="meta-row"><span>来源：系统自动汇总（模拟行情 / 资讯）</span><span>数据时间：2026-12-25 08:45</span><span>状态：正常（模拟）</span><span class="meta-badge">模拟</span></div>
  </div></div>

  <div class="stats-grid">
    <div class="stat"><div class="stat-label">扫描品种</div><div class="stat-value">26</div><div class="stat-foot">主力合约 · 合约池 68</div></div>
    <div class="stat"><div class="stat-label">候选机会</div><div class="stat-value">12</div><div class="stat-delta up">↑ 2 较昨日</div></div>
    <div class="stat"><div class="stat-label">重点关注（观察池）</div><div class="stat-value">${5 + state.watchlist.length}</div><div class="stat-foot">条件式计划</div></div>
    <div class="stat"><div class="stat-label">全市场趋势强度</div><div class="stat-value"><span class="up">76</span><span class="muted" style="font-size:13px;font-weight:500"> / 100</span></div><div class="stat-delta up">中性偏多 · 日线</div></div>
  </div>

  <div class="grid-12">
    <div class="card c7"><div class="card-head"><div class="card-title">${icon('ai', 14)} AI 机会排行榜</div><div class="card-sub">全品种评分 · 多空分列 · <span style="color:var(--accent)">点击查看</span></div></div>
      <div class="card-body"><div class="rank-cols"><div><div class="rank-col-title"><span class="pill pill-up">多头机会</span></div>${longs.map(rankRow).join('')}</div><div><div class="rank-col-title"><span class="pill pill-down">空头机会</span></div>${shorts.map(rankRow).join('')}</div></div></div></div>

    <div class="card c5"><div class="card-head"><div class="card-title">${icon('news', 14)} 全球市场联动</div><div class="card-sub">国内 · 国际 · 外汇 · 债券 · 股指</div></div>
      <div class="card-body tight"><table class="table"><thead><tr><th class="l">市场 / 品种</th><th class="l">代码</th><th>最新</th><th>涨跌</th><th class="c">关联内盘</th></tr></thead><tbody>${gRows}</tbody></table>
        <div style="padding:10px 8px 4px">${linkRows}</div>
        <div class="card-sub" style="padding:0 8px 6px">比价 / 相关性含汇率与税费折算，均为模拟示意；不同交易所合约规格、计价与时段不同，不能直接比较。</div>
      </div></div>

    <div class="card c7"><div class="card-head"><div class="card-title">${icon('scan', 14)} 全市场趋势热力图</div><div class="card-sub">日线 · 颜色越深趋势越强</div></div>
      <div class="card-body"><div class="sector-row">${sectorRow}</div><div class="heat-grid">${heat}</div><div class="heat-legend"><span><i class="sw" style="background:rgba(239,83,80,.45)"></i>多头趋势</span><span><i class="sw" style="background:rgba(34,181,115,.45)"></i>空头趋势</span><span style="margin-left:auto">数值 = 机会评分</span></div></div></div>

    <div class="card c5"><div class="card-head"><div class="card-title">${icon('scan', 14)} 异动与热点</div><div class="card-sub">|涨跌幅| ≥ 1% · 按幅度排序</div></div><div class="card-body">${anomalies}</div></div>

    <div class="card c7"><div class="card-head"><div class="card-title">${icon('news', 14)} 全球事件与预警</div><div class="card-sub">海外联动 · 数据发布 · 事件驱动</div></div><div class="card-body">${events}</div></div>

    <div class="card c5"><div class="card-head"><div class="card-title">${icon('verify', 14)} 实时风险提示</div><div class="card-sub">风控独立于机会评分</div></div><div class="card-body">${alerts}</div></div>
  </div>`;
}
