/* TowerClaw V1.5 · 交易计划与模拟交易（统一计划 · 动态账户 · 演示撮合） */
function pageTrade() {
  const tab = state.tabs.trade;
  const items = [['plan', '交易计划'], ['watch', '观察池'], ['paper', '模拟交易'], ['review', '交易复盘']];
  let body = '';
  if (tab === 'plan') body = tradePlanBody();
  else if (tab === 'watch') body = tradeWatchBody();
  else if (tab === 'paper') body = tradePaperBody();
  else body = tradeReviewBody();
  return `<div class="toolbar" style="margin-bottom:12px">${segTabs(items, tab, 'trade')}<div class="grow"></div>${mockTag}</div>${body}`;
}

function tradePlanBody() {
  const v = byCode[state.planVariety] || byCode.RB;
  const p = planFor(v), cfg = state.config, isLong = p.dir === 'long', expo = currentExposure();
  const ai = analysisFor(v);
  const chips = ['RB', 'CU', 'I', 'SC', 'SA', 'M', 'AU', 'JM'].map((c) => `<button class="chip ${v.code === c ? 'active' : ''}" data-action="plan-variety" data-code="${c}">${byCode[c].name} ${c}</button>`).join('');
  const b = p.binding;
  const constraints = [
    ['单笔风险', p.riskLots, `风险预算 ¥${fmt(p.riskBudget, 0)} ÷ 单手总风险 ¥${fmt(p.riskPerLot, 0)}（价格风险 ¥${fmt(p.riskPerLotPrice, 0)} + 成本 ¥${fmt(p.costPerLot, 0)}）`],
    ['可用保证金', p.marginLots, `可用额度 ¥${fmt(p.availMargin, 0)}（上限 ¥${fmt(p.maxMarginAmt, 0)} − 已占用 ¥${fmt(expo.totalMargin, 0)}）÷ 一手保证金 ¥${fmt(p.marginPerLot, 0)}`],
    ['板块集中度', p.concLots, `${v.sector}敞口 ¥${fmt(p.sectorUsed, 0)} / 上限 ¥${fmt(p.sectorCap, 0)}，剩余 ¥${fmt(p.sectorRemain, 0)}`],
    ['持仓数量', p.posLots, `合约 ${expo.contracts}/${cfg.maxContracts} · 总手 ${expo.totalLots}/${cfg.maxTotalLots} · 单品种剩余 ${p.singleLeft} 手`]
  ];
  const cRows = constraints.map(([n, lots, s]) => `<div class="check-item"><div class="check-ico ${lots >= 1 ? 'check-ok' : 'check-bad'}">${Math.max(0, lots)}</div><div class="check-main"><div class="cn">${n}约束 → 最多 ${Math.max(0, lots)} 手${n === b ? ' <span class="tag amber">约束瓶颈</span>' : ''}</div><div class="cs">${s}</div></div></div>`).join('');
  const checks = [
    { ok: p.pass, n: '最终建议手数', s: `min(风险, 可用保证金, 集中度, 持仓数) = ${p.finalLots} 手（瓶颈：${b}）`, v: p.pass ? p.finalLots + ' 手' : '0 手' },
    { ok: p.totalMargin <= p.maxMarginAmt, n: '总保证金占用', s: `${p.finalLots} 手 × ¥${fmt(p.marginPerLot, 0)} = ¥${fmt(p.totalMargin, 0)} / 上限 ¥${fmt(p.maxMarginAmt, 0)}`, v: (p.totalMargin / cfg.equity * 100).toFixed(1) + '%' },
    { ok: p.totalRisk <= p.riskBudget, n: '总止损风险', s: `${p.finalLots} 手 × ¥${fmt(p.riskPerLot, 0)} = ¥${fmt(p.totalRisk, 0)} / 预算 ¥${fmt(p.riskBudget, 0)}`, v: (p.totalRisk / cfg.equity * 100).toFixed(2) + '%' },
    { ok: true, n: '合约规则', s: `${v.contract} · 乘数 ${v.mult} · 最小变动 ${v.tick} · 保证金率 ${(v.marginRate * 100).toFixed(0)}% + 券商缓冲 ${(cfg.brokerBuffer * 100).toFixed(0)}%`, v: '模拟' },
    { ok: true, n: '交割月 / 换月 / 时段', s: `${v.contract} 最后交易日 ${contractInfo(v).lastTrade}；交易日历与时段为模拟`, v: '模拟' }
  ].map((c) => `<div class="check-item"><div class="check-ico ${c.ok ? 'check-ok' : 'check-bad'}">${c.ok ? '✓' : '✕'}</div><div class="check-main"><div class="cn">${c.n}</div><div class="cs">${c.s}</div></div><div class="check-val ${c.ok ? '' : 'up'}">${c.v}</div></div>`).join('');

  return `
  <div class="toolbar" style="margin-bottom:12px"><span class="card-sub">品种</span><div class="chips">${chips}</div></div>
  <div class="card" style="margin-bottom:14px"><div class="card-body" style="padding:12px 14px">
    <div class="card-sub" style="margin-bottom:8px">仓位引擎参数（可配置 · 校验后实时重算）</div>
    <div class="cfg-grid">${cfgInput('equity', '账户权益', 1000, '元', 1000)}${cfgInput('riskBudgetPct', '单笔风险预算', 0.1, '%', 0.1)}${cfgInput('stopPct', '止损距离', 0.1, '%', 0.2)}${cfgInput('maxMarginPct', '最大保证金占用', 5, '%', 5)}${cfgInput('brokerBuffer', '券商保证金缓冲', 0.01, '', 0)}</div>
    <div class="card-sub" style="margin-top:8px">资金 1–5 万可调；参数越界会被拒绝并提示。保证金 = 上限 − 已占用；持仓按合约数 / 总手数 / 单品种手数分别约束。</div>
  </div></div>

  ${ai.conclusion === '无法判断（数据不足）' || ai.direction === 'neutral' ? `<div class="banner banner-warn" style="margin-bottom:14px"><span class="bi">!</span><span>AI 研判当前为「${ai.conclusion}」，方向不明确；以下计划仅按量化初筛展示，建议保持观察、不执行。</span></div>` : (ai.mismatch ? `<div class="banner banner-warn" style="margin-bottom:14px"><span class="bi">!</span><span>AI 研判方向（${ai.direction === 'long' ? '多头' : '空头'}）与量化初筛方向（${v.dir === 'long' ? '多头' : '空头'}）不一致，建议仅观察。</span></div>` : '')}

  <div class="grid-12">
    <div class="card c8"><div class="card-head"><div class="card-title">${icon('trade', 14)} ${v.name} · 统一交易计划（${p.version}）</div><div>${dirPill(p.dir)} <span class="pill ${p.pass ? 'pill-ok' : 'pill-danger'}">${p.pass ? '风控通过' : '风控拦截'}</span>${mockTag}</div></div>
      <div class="card-body"><div class="plan-rows">
        <div class="plan-row"><div class="plan-k">研究方向</div><div class="plan-v">${isLong ? '条件式做多' : '条件式做空'} <span class="tag">${v.contract}</span><span class="tag">日线 · 最长持仓 ${p.maxHoldDays} 天</span></div></div>
        <div class="plan-row"><div class="plan-k">计划入场价</div><div class="plan-v">${fmtPrice(p.entry)} 附近（有效${isLong ? '突破 / 回踩企稳' : '跌破 / 反抽承压'}确认）</div></div>
        <div class="plan-row"><div class="plan-k">结构失效 / 止损</div><div class="plan-v">${isLong ? '跌破' : '站上'} <b>${fmtPrice(p.stop)}</b>（${p.stopMethod} · 距入场 ${(p.stopPct).toFixed(1)}%，已按最小变动 ${v.tick} 取整）</div></div>
        <div class="plan-row"><div class="plan-k">止盈目标</div><div class="plan-v">T1 <b>${fmtPrice(p.target1)}</b>（减半仓）· T2 <b>${fmtPrice(p.target2)}</b>（移动止损）</div></div>
        <div class="plan-row"><div class="plan-k">预估盈亏比</div><div class="plan-v">${p.rr.toFixed(2)} : 1（不含成本；计入成本后略低）· 成本 ¥${fmt(p.costPerLot, 0)}/手</div></div>
        <div class="plan-row"><div class="plan-k">仓位计算</div><div class="plan-v">
          合约乘数 ${v.mult} · 合约价值 ¥${fmt(p.contractValue, 0)} · 保证金率 ${(v.marginRate * 100).toFixed(0)}% + 缓冲 ${(cfg.brokerBuffer * 100).toFixed(0)}%<br/>
          一手保证金 ¥${fmt(p.marginPerLot, 0)} · 单手价格风险 ¥${fmt(p.riskPerLotPrice, 0)} + 成本 ¥${fmt(p.costPerLot, 0)} = 单手总风险 ¥${fmt(p.riskPerLot, 0)}<br/>
          <b class="${p.pass ? 'accent' : 'up'}">建议手数：${p.pass ? p.finalLots + ' 手（总保证金 ¥' + fmt(p.totalMargin, 0) + '，总风险 ¥' + fmt(p.totalRisk, 0) + '，瓶颈：' + b + '）' : '0 手 · 最小一手即超出资金 / 风险承受，直接排除，仅保留观察'}</b>
        </div></div>
        <div class="plan-row"><div class="plan-k">主要风险</div><div class="plan-v">${isLong ? '假突破、重大数据发布（今晚 21:30 PCE）、美元走强' : '假跌破、空头回补、政策与地缘扰动'}</div></div>
        <div class="plan-row"><div class="plan-k">当前操作</div><div class="plan-v"><span class="pill ${p.pass ? 'pill-warn' : 'pill-danger'}">${p.pass ? '观察，等待条件触发' : '不参与（资金匹配不足）'}</span></div></div>
      </div>
      <div style="display:flex;gap:8px;margin-top:14px">
        <button class="btn btn-primary" data-action="add-watch" data-code="${v.code}" ${p.pass && !state.emergency && ai.direction !== 'neutral' ? '' : 'disabled'}>加入观察池</button>
        <button class="btn" data-action="report" data-code="${v.code}">导出交易计划</button>
        <button class="btn" data-action="goto" data-page="ai" data-code="${v.code}">查看反向验证</button>
      </div></div></div>

    <div class="card c4"><div class="card-head"><div class="card-title">${icon('verify', 14)} 仓位约束（取最小值）</div><div class="card-sub">程序强制执行 · 不可绕过</div></div>
      <div class="card-body">${cRows}<hr class="sep"/>${checks}
        <hr class="sep"/>
        ${p.pass ? `<div class="banner banner-ok"><span class="bi">✓</span><span>风控通过：按最终手数计算的总保证金与总风险均在限额内，可按条件触发进入模拟盘。</span></div>` : `<div class="banner banner-danger"><span class="bi">!</span><span>风控拦截：约束瓶颈为「${b}」，最小一手无法满足资金 / 风险约束，${v.name}（${v.code}）已自动排除，仅保留观察。</span></div>`}
      </div></div>

    <div class="card c12"><div class="card-head"><div class="card-title">${icon('scan', 14)} 触发条件跟踪</div><div class="card-sub">条件触发式，不预测、不追单</div></div>
      <div class="card-body"><div class="timeline">
        <div class="tl-item done"><div class="tl-t">量化初筛通过</div><div class="tl-s">趋势强度 ${v.trend} · 评分 ${v.score} · 流动性达标</div></div>
        <div class="tl-item done"><div class="tl-t">多维研判 + 反向验证完成</div><div class="tl-s">结论：${ai.conclusion} · 置信度 ${ai.confidence} · 方向 ${ai.direction === 'long' ? '多头' : ai.direction === 'short' ? '空头' : '中性'}</div></div>
        <div class="tl-item now"><div class="tl-t">等待入场条件触发</div><div class="tl-s">${p.pass ? '条件满足后生成演示委托，进入模拟撮合（非自动成交）' : '已被风控排除，进入观察名单，不生成委托'}</div></div>
        <div class="tl-item"><div class="tl-t">入场 · 设置止损 / 止盈</div><div class="tl-s">成交后写入统一止损 ${fmtPrice(p.stop)} 与分批止盈</div></div>
        <div class="tl-item"><div class="tl-t">跟踪 · 复盘 · 归因</div><div class="tl-s">收盘后统计表现，纳入策略有效性评估</div></div>
      </div></div></div>
  </div>`;
}

function tradeWatchBody() {
  const wl = state.watchlist;
  if (!wl.length) {
    return `<div class="card"><div class="card-body" style="text-align:center;padding:34px">
      <div class="card-title" style="justify-content:center;margin-bottom:8px">${icon('trade', 14)} 观察池为空</div>
      <div class="card-sub" style="max-width:520px;margin:0 auto 14px;line-height:1.6">观察池记录候选品种及触发条件（持久化到 localStorage）。到「交易计划」选择风控通过且方向明确的品种，点击「加入观察池」。</div>
      <button class="btn btn-primary" data-action="go-plan">前往交易计划</button></div></div>`;
  }
  const rows = wl.map((w, i) => { const v = byCode[w.code]; return `<tr>
    <td class="l"><div class="vname"><span class="code">${v.code}</span><div><div class="nm">${v.name}</div><div class="ex">${v.contract}</div></div></div></td>
    <td class="c">${dirPill(v.dir)}</td><td class="num">${fmtPrice(w.entry)}</td><td class="num">${fmtPrice(w.stop)}</td><td class="num">${fmtPrice(w.target)}</td>
    <td class="num">${w.lots} 手</td><td class="c"><span class="pill pill-warn">${w.status || '观察中'}</span></td>
    <td class="c"><button class="btn" data-action="watch-order" data-idx="${i}" ${state.emergency ? 'disabled' : ''}>生成演示委托</button></td></tr>`; }).join('');
  return `<div class="card"><div class="card-head"><div class="card-title">${icon('trade', 14)} 机会观察池</div><div class="card-sub">记录候选品种与触发条件 · 生成“待撮合”演示委托</div></div>
    <div class="card-body tight"><table class="table"><thead><tr><th class="l">品种</th><th class="c">方向</th><th>触发价</th><th>失效/止损</th><th>目标</th><th>手数</th><th class="c">状态</th><th class="c">操作</th></tr></thead><tbody>${rows}</tbody></table>
    <div class="card-sub" style="padding:10px 8px 4px">“生成演示委托”只创建待撮合委托，不会自动成交；需到「模拟交易」运行演示撮合。正式版由后端条件监控与撮合引擎执行。</div></div></div>`;
}

function tradePaperBody() {
  const acc = accountSummary(), expo = currentExposure();
  const posRows = (state.positions || []).map((p) => { const pnl = posPnl(p), pnlPct = pnl / (p.open * p.mult * p.lots) * 100; return `<tr>
    <td class="l"><div class="vname"><span class="code">${p.code}</span><div><div class="nm">${p.name}</div><div class="ex">${p.contract}</div></div></div></td>
    <td class="c">${dirPill(p.dir)}</td><td class="num">${p.lots}</td><td class="num">${fmtPrice(p.open)}</td><td class="num">${fmtPrice(p.price)}</td>
    <td class="num ${pnl >= 0 ? 'up' : 'down'}">${signed(pnl, 0)}</td><td class="num ${pnlPct >= 0 ? 'up' : 'down'}">${pctStr(pnlPct)}</td><td class="num">${fmtPrice(p.stop)}</td><td class="c"><span class="pill pill-neutral">持有中</span></td></tr>`; }).join('');
  const orders = state.orders || [];
  const orderRows = orders.map((o, i) => { const st = (o.status === '已成交' || o.status === '已触发' || o.status === '已生成') ? 'pill-ok' : o.status === '待撮合' || o.status === '监控中' ? 'pill-accent' : o.status === '被风控拦截' ? 'pill-danger' : 'pill-neutral'; const canCancel = o.status === '待撮合' || o.status === '监控中'; return `<tr>
    <td class="l muted">${o.time}</td><td class="l"><div class="vname"><span class="code">${o.code}</span><span class="nm">${o.name}</span></div></td>
    <td class="c"><span class="pill ${o.dir === 'buy' ? 'pill-up' : 'pill-down'}">${o.dir === 'buy' ? '买入' : '卖出'}</span></td><td class="c">${o.type}</td><td class="num">${o.lots}</td><td class="num">${fmtPrice(o.price)}</td>
    <td class="num">¥${fmt(o.fee || 0, 0)}</td><td class="c"><span class="pill ${st}">${o.status}</span></td><td class="l muted">${o.note}</td>
    <td class="c">${canCancel ? `<button class="btn" data-action="cancel-order" data-idx="${i}">撤单</button>` : '<span class="muted">—</span>'}</td></tr>`; }).join('');
  const tradeRows = (state.trades || []).map((t) => `<tr><td class="l muted">${t.date || ''}</td><td class="l"><div class="vname"><span class="code">${t.code}</span><span class="nm">${t.name}</span></div></td><td class="c">${dirPill(t.dir)}</td><td class="num">${t.lots}</td><td class="num">${fmtPrice(t.open)}</td><td class="num">${fmtPrice(t.close)}</td><td class="num ${t.pnl >= 0 ? 'up' : 'down'}">${signed(t.pnl, 0)}</td></tr>`).join('');
  return `
  ${state.emergency ? `<div class="banner banner-danger" style="margin-bottom:14px"><span class="bi">■</span><span>已紧急停止：禁止生成新委托与演示撮合；可在「风控与策略验证 → 风控中心」人工恢复。</span></div>` : ''}
  <div class="stats-grid six">
    <div class="stat"><div class="stat-label">总权益（动态）</div><div class="stat-value sm">¥${fmt(acc.equity, 0)}</div><div class="stat-delta ${acc.equity >= acc.initial ? 'up' : 'down'}">${pctStr((acc.equity - acc.initial) / acc.initial * 100)}</div></div>
    <div class="stat"><div class="stat-label">今日已实现盈亏</div><div class="stat-value sm ${acc.todayPnl >= 0 ? 'up' : 'down'}">${signed(acc.todayPnl, 0).replace('+', '+¥').replace('−', '−¥')}</div><div class="stat-foot">由交易记录计算</div></div>
    <div class="stat"><div class="stat-label">胜率</div><div class="stat-value sm">${acc.winRate.toFixed(1)}%</div><div class="stat-foot">${acc.wins} 胜 / ${acc.losses} 负</div></div>
    <div class="stat"><div class="stat-label">盈亏比</div><div class="stat-value sm">${acc.plRatio.toFixed(2)}</div><div class="stat-foot">平均盈利 / 平均亏损</div></div>
    <div class="stat"><div class="stat-label">最大回撤</div><div class="stat-value sm down">−${acc.mdd.toFixed(1)}%</div><div class="stat-foot">由资金曲线计算</div></div>
    <div class="stat"><div class="stat-label">保证金占用</div><div class="stat-value sm">${(expo.totalMargin / state.config.equity * 100).toFixed(1)}%</div><div class="stat-foot">可用 ¥${fmt(Math.max(0, state.config.equity - expo.totalMargin), 0)}</div></div>
  </div>
  <div class="grid-12">
    <div class="card c8"><div class="card-head"><div class="card-title">${icon('trade', 14)} 资金曲线 ${mockTag}</div><div class="card-sub">初始 ¥50,000 · 已实现 ¥${fmt(acc.realized, 0)} · 浮动 ¥${fmt(acc.floating, 0)}</div></div><div class="card-body">${equitySVG()}</div></div>
    <div class="card c4"><div class="card-head"><div class="card-title">${icon('verify', 14)} 演示撮合引擎</div><div class="card-sub">非自动成交 · 本地演示规则</div></div>
      <div class="card-body"><div class="banner banner-info" style="margin-bottom:10px"><span class="bi">i</span><span>按“触发价 + 滑点”撮合，收取手续费并更新持仓 / 资金；支持撤单与止损止盈检查（模拟规则）。</span></div>
        <button class="btn btn-primary btn-block" style="margin-bottom:8px" data-action="run-sim" ${state.emergency ? 'disabled' : ''}>运行演示撮合（待撮合委托）</button>
        <button class="btn btn-block" style="margin-bottom:10px" data-action="check-stops" ${state.emergency ? 'disabled' : ''}>检查止损 / 止盈（当前价）</button>
        <div class="kv-row"><span class="kv-k">待撮合委托</span><span class="kv-v">${orders.filter((o) => o.status === '待撮合').length} 笔</span></div>
        <div class="kv-row"><span class="kv-k">持仓合约 / 总手</span><span class="kv-v">${expo.contracts} 个 / ${expo.totalLots} 手</span></div>
        <div class="kv-row"><span class="kv-k">浮盈合计</span><span class="kv-v ${acc.floating >= 0 ? 'up' : 'down'}">${signed(acc.floating, 0)}</span></div>
        <div class="kv-row"><span class="kv-k">风控状态</span><span class="kv-v"><span class="pill ${state.emergency ? 'pill-danger' : 'pill-ok'}">${state.emergency ? '紧急停止' : '正常'}</span></span></div>
      </div></div>
    <div class="card c12"><div class="card-head"><div class="card-title">${icon('trade', 14)} 当前持仓</div><div class="card-sub">随撮合 / 止损止盈动态更新</div></div>
      <div class="card-body tight"><table class="table"><thead><tr><th class="l">品种</th><th class="c">方向</th><th>手数</th><th>开仓价</th><th>现价</th><th>浮动盈亏</th><th>收益率</th><th>止损价</th><th class="c">状态</th></tr></thead><tbody>${posRows || '<tr><td colspan="9" class="c muted" style="padding:24px">暂无持仓</td></tr>'}</tbody></table></div></div>
    <div class="card c8"><div class="card-head"><div class="card-title">${icon('scan', 14)} 委托 / 条件单（状态机）</div><div class="card-sub">待撮合 → 已成交 / 已撤单 / 被风控拦截</div></div>
      <div class="card-body tight"><table class="table"><thead><tr><th class="l">时间</th><th class="l">品种</th><th class="c">方向</th><th class="c">类型</th><th>手数</th><th>价格</th><th>手续费</th><th class="c">状态</th><th class="l">备注</th><th class="c">操作</th></tr></thead><tbody>${orderRows}</tbody></table></div></div>
    <div class="card c4"><div class="card-head"><div class="card-title">${icon('trade', 14)} 已平仓交易</div><div class="card-sub">含当日平仓记录</div></div>
      <div class="card-body tight"><table class="table"><thead><tr><th class="l">日期</th><th class="l">品种</th><th class="c">方向</th><th>手数</th><th>开仓</th><th>平仓</th><th>盈亏</th></tr></thead><tbody>${tradeRows}</tbody></table></div></div>
  </div>`;
}

function tradeReviewBody() {
  const rows = REVIEWS.map((r) => `<tr><td class="l muted">${r.date}</td><td class="l"><div class="vname"><span class="code">${r.code}</span><span class="nm">${byCode[r.code].name}</span></div></td>
    <td class="l">${r.reason}</td><td class="l"><span class="tag">${r.source}</span></td><td class="l">${r.dev}</td><td class="l ${r.result.includes('+') ? 'up' : 'down'}">${r.result}</td></tr>`).join('');
  const predRows = PREDICTIONS.slice(0, 5).map((p) => `<tr><td class="l muted">${p.date}</td><td class="l"><span class="code">${p.code}</span> ${p.name}</td><td class="c">${dirPill(p.dir)}</td><td class="c">${p.status === '已验证' ? (p.correct ? '<span class="pill pill-ok">有效</span>' : '<span class="pill pill-danger">偏差</span>') : '<span class="pill pill-neutral">评估中</span>'}</td><td class="l muted">${p.note}</td></tr>`).join('');
  const acc = accountSummary();
  return `<div class="grid-12">
    <div class="card c12"><div class="card-head"><div class="card-title">${icon('trade', 14)} 交易复盘（按笔）</div><div class="card-sub">交易理由 · 信号来源 · 执行偏差 · 结果</div></div>
      <div class="card-body tight"><table class="table"><thead><tr><th class="l">日期</th><th class="l">品种</th><th class="l">交易理由</th><th class="l">信号来源</th><th class="l">执行偏差</th><th class="l">结果</th></tr></thead><tbody>${rows}</tbody></table>
      <div class="card-sub" style="padding:10px 8px 4px">已实现合计 ${signed(acc.realized, 0)} · 交易 ${acc.tradeCount} 笔 · 累计连亏 ${acc.consecLoss} 次（动态计算）</div></div></div>
    <div class="card c7"><div class="card-head"><div class="card-title">${icon('ai', 14)} AI 预测 vs 实际</div><div class="card-sub">长期验证研究能力 · 模拟记录</div></div>
      <div class="card-body tight"><table class="table"><thead><tr><th class="l">日期</th><th class="l">品种</th><th class="c">预测</th><th class="c">结果</th><th class="l">说明</th></tr></thead><tbody>${predRows}</tbody></table>
      <div class="card-sub" style="padding:10px 8px 4px">完整预测验证见「风控与策略验证 → AI 预测评估」。</div></div></div>
    <div class="card c5"><div class="card-head"><div class="card-title">${icon('verify', 14)} 复盘要点</div></div>
      <div class="card-body"><div class="kv-row"><span class="kv-k">盈利单共性</span><span class="kv-v" style="font-weight:500;text-align:right">趋势启动 + 量仓确认</span></div>
        <div class="kv-row"><span class="kv-k">亏损单共性</span><span class="kv-v" style="font-weight:500;text-align:right">入场偏早 / 追单</span></div>
        <div class="kv-row"><span class="kv-k">主要执行偏差</span><span class="kv-v" style="font-weight:500;text-align:right">追空、跟随联动逻辑偏弱的品种</span></div>
        <div class="kv-row"><span class="kv-k">下一步改进</span><span class="kv-v" style="font-weight:500;text-align:right">严格执行条件触发，不追单</span></div>
        <div class="banner banner-info" style="margin-top:10px"><span class="bi">i</span><span>复盘为模拟数据，用于展示数据结构与流程；正式版由程序统计 + AI 归因生成。</span></div></div></div>
  </div>`;
}
