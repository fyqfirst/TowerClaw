/* TowerClaw V1.1 · 交易计划与模拟交易 */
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
  const p = planFor(v), cfg = state.config, isLong = v.dir === 'long';
  const chips = ['RB', 'CU', 'I', 'SC', 'SA', 'M', 'AU', 'JM'].map((c) => `<button class="chip ${v.code === c ? 'active' : ''}" data-action="plan-variety" data-code="${c}">${byCode[c].name} ${c}</button>`).join('');
  const entryTxt = `${isLong ? '有效突破 / 回踩企稳' : '有效跌破 / 反抽承压'}确认，触发价 ${fmtPrice(p.entry)} 附近`;
  const stopTxt = `${isLong ? '跌破' : '站上'} ${fmtPrice(p.stop)}（止损距离 ${cfg.stopPct}% · 结构位失效）`;
  const takeTxt = `第一目标 ${fmtPrice(p.target1)} 减半仓，其余移动止损`;
  const b = p.binding;
  const constraints = [
    ['单笔风险', p.riskLots, `风险预算 ¥${fmt(p.riskBudget, 0)} ÷ 单手总风险 ¥${fmt(p.riskPerLot, 0)}（止损 ¥${fmt(p.riskPerLotPrice, 0)} + 成本 ¥${fmt(p.costPerLot, 0)}）`],
    ['保证金', p.marginLots, `权益 ${cfg.maxMarginPct}% 上限 ¥${fmt(cfg.equity * cfg.maxMarginPct / 100, 0)} ÷ 一手保证金 ¥${fmt(p.marginPerLot, 0)}`],
    ['板块集中度', p.concLots, `${v.sector}敞口 ¥${fmt(p.sectorUsed, 0)} / 上限 ¥${fmt(p.sectorCap, 0)}，剩余 ¥${fmt(p.sectorRemain, 0)}`],
    ['持仓数量', p.posLots, `上限 ${cfg.maxPositions} 手 − 当前 ${currentExposure().count} 手`]
  ];
  const cRows = constraints.map(([n, lots, s]) => `<div class="check-item"><div class="check-ico ${lots >= 1 ? 'check-ok' : 'check-bad'}">${Math.max(0, lots)}</div><div class="check-main"><div class="cn">${n}约束 → 最多 ${Math.max(0, lots)} 手${n === b ? ' <span class="tag amber">约束瓶颈</span>' : ''}</div><div class="cs">${s}</div></div></div>`).join('');
  const checks = [
    { ok: p.pass, n: '最终建议手数', s: `min(风险, 保证金, 集中度, 持仓数) = ${p.finalLots} 手（瓶颈：${b}）`, v: p.pass ? p.finalLots + ' 手' : '0 手' },
    { ok: p.totalMargin <= cfg.equity * cfg.maxMarginPct / 100, n: '总保证金占用', s: `${p.finalLots} 手 × ¥${fmt(p.marginPerLot, 0)} = ¥${fmt(p.totalMargin, 0)} / 上限 ¥${fmt(cfg.equity * cfg.maxMarginPct / 100, 0)}`, v: (p.totalMargin / cfg.equity * 100).toFixed(1) + '%' },
    { ok: p.totalRisk <= p.riskBudget, n: '总止损风险', s: `${p.finalLots} 手 × ¥${fmt(p.riskPerLot, 0)} = ¥${fmt(p.totalRisk, 0)} / 预算 ¥${fmt(p.riskBudget, 0)}`, v: (p.totalRisk / cfg.equity * 100).toFixed(2) + '%' },
    { ok: true, n: '合约规则', s: `${v.contract} · 乘数 ${v.mult} · 保证金率 ${(v.marginRate * 100).toFixed(0)}% + 券商缓冲 ${(cfg.brokerBuffer * 100).toFixed(0)}%`, v: '模拟校验' },
    { ok: true, n: '交割月 / 换月 / 交易时段', s: `${v.contract} 参数为模拟；正式版按交易所日历与规则表校验`, v: '模拟' }
  ].map((c) => `<div class="check-item"><div class="check-ico ${c.ok ? 'check-ok' : 'check-bad'}">${c.ok ? '✓' : '✕'}</div><div class="check-main"><div class="cn">${c.n}</div><div class="cs">${c.s}</div></div><div class="check-val ${c.ok ? '' : 'up'}">${c.v}</div></div>`).join('');

  return `
  <div class="toolbar" style="margin-bottom:12px"><span class="card-sub">品种</span><div class="chips">${chips}</div></div>
  <div class="card" style="margin-bottom:14px"><div class="card-body" style="padding:12px 14px">
    <div class="card-sub" style="margin-bottom:8px">仓位引擎参数（可配置 · 修改后实时重算）</div>
    <div class="cfg-grid">${cfgInput('equity', '账户权益', 1000, '元', 1000)}${cfgInput('riskBudgetPct', '单笔风险预算', 0.1, '%', 0.1)}${cfgInput('stopPct', '止损距离', 0.1, '%', 0.2)}${cfgInput('maxMarginPct', '最大保证金占用', 5, '%', 5)}${cfgInput('brokerBuffer', '券商保证金缓冲', 0.01, '', 0)}</div>
    <div class="card-sub" style="margin-top:8px">初始资金 1–5 万可调；参数同时驱动风控中心与所有品种的计划计算。保证金按“交易所率 + 券商缓冲”计。</div>
  </div></div>

  <div class="grid-12">
    <div class="card c8"><div class="card-head"><div class="card-title">${icon('trade', 14)} ${v.name} · 条件式交易计划</div><div>${dirPill(v.dir)} <span class="pill ${p.pass ? 'pill-ok' : 'pill-danger'}">${p.pass ? '风控通过' : '风控拦截'}</span>${mockTag}</div></div>
      <div class="card-body"><div class="plan-rows">
        <div class="plan-row"><div class="plan-k">交易方向</div><div class="plan-v">${isLong ? '条件式做多' : '条件式做空'} <span class="tag">${v.contract}</span><span class="tag">日线 · 3–10 天</span></div></div>
        <div class="plan-row"><div class="plan-k">入场条件</div><div class="plan-v">${entryTxt}</div></div>
        <div class="plan-row"><div class="plan-k">止损条件</div><div class="plan-v">${stopTxt}</div></div>
        <div class="plan-row"><div class="plan-k">止盈策略</div><div class="plan-v">${takeTxt}</div></div>
        <div class="plan-row"><div class="plan-k">仓位计算</div><div class="plan-v">
          合约乘数 ${v.mult} · 合约价值 ¥${fmt(p.contractValue, 0)} · 保证金率 ${(v.marginRate * 100).toFixed(0)}% + 缓冲 ${(cfg.brokerBuffer * 100).toFixed(0)}%<br/>
          一手保证金 ¥${fmt(p.marginPerLot, 0)} · 止损距离 ${cfg.stopPct}% → 价格风险 ¥${fmt(p.riskPerLotPrice, 0)} + 成本 ¥${fmt(p.costPerLot, 0)} = 单手总风险 ¥${fmt(p.riskPerLot, 0)}<br/>
          <b class="${p.pass ? 'accent' : 'up'}">建议手数：${p.pass ? p.finalLots + ' 手（总保证金 ¥' + fmt(p.totalMargin, 0) + '，总风险 ¥' + fmt(p.totalRisk, 0) + '，瓶颈：' + b + '）' : '0 手 · 最小一手即超出资金/风险承受，直接排除，仅保留观察'}</b>
        </div></div>
        <div class="plan-row"><div class="plan-k">主要风险</div><div class="plan-v">${isLong ? '假突破、重大数据发布（今晚 21:30 PCE）、美元走强' : '假跌破、空头回补、政策与地缘扰动'}</div></div>
        <div class="plan-row"><div class="plan-k">当前操作</div><div class="plan-v"><span class="pill ${p.pass ? 'pill-warn' : 'pill-danger'}">${p.pass ? '观察，等待条件触发' : '不参与（资金匹配不足）'}</span></div></div>
      </div>
      <div style="display:flex;gap:8px;margin-top:14px">
        <button class="btn btn-primary" data-action="add-watch" data-code="${v.code}" ${p.pass && !state.emergency ? '' : 'disabled'}>加入观察池</button>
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
        <div class="tl-item done"><div class="tl-t">多维研判 + 反向验证完成</div><div class="tl-s">结论：${analysisFor(v).conclusion} · 置信度 ${analysisFor(v).confidence}</div></div>
        <div class="tl-item now"><div class="tl-t">等待入场条件触发</div><div class="tl-s">${p.pass ? '条件满足后自动生成模拟委托并写入模拟盘' : '已被风控排除，进入观察名单，不生成委托'}</div></div>
        <div class="tl-item"><div class="tl-t">入场 · 设置止损 / 止盈</div><div class="tl-s">成交后按计划写入止损与分批止盈</div></div>
        <div class="tl-item"><div class="tl-t">跟踪 · 复盘 · 归因</div><div class="tl-s">收盘后统计表现，纳入策略有效性评估</div></div>
      </div></div></div>
  </div>`;
}

function tradeWatchBody() {
  const wl = state.watchlist;
  if (!wl.length) {
    return `<div class="card"><div class="card-body" style="text-align:center;padding:34px">
      <div class="card-title" style="justify-content:center;margin-bottom:8px">${icon('trade', 14)} 观察池为空</div>
      <div class="card-sub" style="max-width:520px;margin:0 auto 14px;line-height:1.6">观察池用于自动记录候选品种及触发条件。到「交易计划」选择一个风控通过的品种，点击「加入观察池」。</div>
      <button class="btn btn-primary" data-action="go-plan">前往交易计划</button></div></div>`;
  }
  const rows = wl.map((w, i) => { const v = byCode[w.code]; return `<tr>
    <td class="l"><div class="vname"><span class="code">${v.code}</span><div><div class="nm">${v.name}</div><div class="ex">${v.contract}</div></div></div></td>
    <td class="c">${dirPill(v.dir)}</td><td class="num">${fmtPrice(w.entry)}</td><td class="num">${fmtPrice(w.stop)}</td><td class="num">${fmtPrice(w.target)}</td>
    <td class="num">${w.lots} 手</td><td class="c"><span class="pill pill-warn">观察中</span></td>
    <td class="c"><button class="btn" data-action="watch-order" data-idx="${i}" ${state.emergency ? 'disabled' : ''}>生成模拟委托</button></td></tr>`; }).join('');
  return `<div class="card"><div class="card-head"><div class="card-title">${icon('trade', 14)} 机会观察池</div><div class="card-sub">记录候选品种与触发条件 · 满足条件后生成模拟委托</div></div>
    <div class="card-body tight"><table class="table"><thead><tr><th class="l">品种</th><th class="c">方向</th><th>触发价</th><th>止损</th><th>目标</th><th>手数</th><th class="c">状态</th><th class="c">操作</th></tr></thead><tbody>${rows}</tbody></table>
    <div class="card-sub" style="padding:10px 8px 4px">观察池为本地会话状态（原型），刷新页面会重置；正式版写入数据库。</div></div></div>`;
}

function tradePaperBody() {
  const posRows = POSITIONS.map((p) => { const pnl = posPnl(p), pnlPct = pnl / (p.open * p.mult * p.lots) * 100; return `<tr>
    <td class="l"><div class="vname"><span class="code">${p.code}</span><div><div class="nm">${p.name}</div><div class="ex">${p.contract}</div></div></div></td>
    <td class="c">${dirPill(p.dir)}</td><td class="num">${p.lots}</td><td class="num">${fmtPrice(p.open)}</td><td class="num">${fmtPrice(p.price)}</td>
    <td class="num ${pnl >= 0 ? 'up' : 'down'}">${signed(pnl, 0)}</td><td class="num ${pnlPct >= 0 ? 'up' : 'down'}">${pctStr(pnlPct)}</td><td class="num">${fmtPrice(p.stop)}</td><td class="c"><span class="pill pill-neutral">持有中</span></td></tr>`; }).join('');
  const orders = state.orders;
  const orderRows = orders.map((o) => { const st = (o.status === '已成交' || o.status === '已触发' || o.status === '已生成') ? 'pill-ok' : o.status === '监控中' ? 'pill-accent' : o.status === '被风控拦截' ? 'pill-danger' : 'pill-neutral'; return `<tr>
    <td class="l muted">${o.time}</td><td class="l"><div class="vname"><span class="code">${o.code}</span><span class="nm">${o.name}</span></div></td>
    <td class="c"><span class="pill ${o.dir === 'buy' ? 'pill-up' : 'pill-down'}">${o.dir === 'buy' ? '买入' : '卖出'}</span></td><td class="c">${o.type}</td><td class="num">${o.lots}</td><td class="num">${fmtPrice(o.price)}</td>
    <td class="num">¥${fmt(o.fee || 0, 0)}</td><td class="c"><span class="pill ${st}">${o.status}</span></td><td class="l muted">${o.note}</td></tr>`; }).join('');
  const tradeRows = TRADES.map((t) => `<tr><td class="l"><div class="vname"><span class="code">${t.code}</span><span class="nm">${t.name}</span></div></td><td class="c">${dirPill(t.dir)}</td><td class="num">${t.lots}</td><td class="num">${fmtPrice(t.open)}</td><td class="num">${fmtPrice(t.close)}</td><td class="num ${t.pnl >= 0 ? 'up' : 'down'}">${signed(t.pnl, 0)}</td></tr>`).join('');
  const floatPnl = POSITIONS.reduce((a, p) => a + posPnl(p), 0);
  const expo = currentExposure();
  return `
  <div class="stats-grid six">
    <div class="stat"><div class="stat-label">总权益</div><div class="stat-value sm">¥${fmt(51742, 0)}</div><div class="stat-delta up">累计 +3.48%</div></div>
    <div class="stat"><div class="stat-label">今日盈亏</div><div class="stat-value sm up">+¥1,240</div><div class="stat-foot">已实现 + 浮动</div></div>
    <div class="stat"><div class="stat-label">胜率</div><div class="stat-value sm">57.1%</div><div class="stat-foot">4 胜 / 3 负</div></div>
    <div class="stat"><div class="stat-label">盈亏比</div><div class="stat-value sm">2.2</div><div class="stat-foot">平均盈利 / 平均亏损</div></div>
    <div class="stat"><div class="stat-label">最大回撤</div><div class="stat-value sm down">−3.4%</div><div class="stat-foot">历史峰值回落</div></div>
    <div class="stat"><div class="stat-label">保证金占用</div><div class="stat-value sm">${(expo.totalMargin / state.config.equity * 100).toFixed(1)}%</div><div class="stat-foot">可用 ¥${fmt(Math.max(0, state.config.equity - expo.totalMargin), 0)}</div></div>
  </div>
  <div class="grid-12">
    <div class="card c8"><div class="card-head"><div class="card-title">${icon('trade', 14)} 资金曲线 ${mockTag}</div><div class="card-sub">初始资金 ¥50,000 · 本地虚拟撮合 · 模拟</div></div><div class="card-body">${equitySVG()}</div></div>
    <div class="card c4"><div class="card-head"><div class="card-title">${icon('verify', 14)} 模拟盘说明</div></div>
      <div class="card-body"><div class="banner banner-info" style="margin-bottom:10px"><span class="bi">i</span><span>V1 采用本地虚拟撮合；交易接口已抽象，后续可无改动切换 CTP / SimNow 仿真与实盘。</span></div>
        <div class="kv-row"><span class="kv-k">当前持仓</span><span class="kv-v">${POSITIONS.length} 笔</span></div>
        <div class="kv-row"><span class="kv-k">浮盈合计</span><span class="kv-v up">+¥${fmt(floatPnl, 0)}</span></div>
        <div class="kv-row"><span class="kv-k">保证金占用</span><span class="kv-v">${(expo.totalMargin / state.config.equity * 100).toFixed(1)}%</span></div>
        <div class="kv-row"><span class="kv-k">风控状态</span><span class="kv-v"><span class="pill ${state.emergency ? 'pill-danger' : 'pill-ok'}">${state.emergency ? '紧急停止' : '正常'}</span></span></div>
      </div></div>
    <div class="card c12"><div class="card-head"><div class="card-title">${icon('trade', 14)} 当前持仓</div><div class="card-sub">本地虚拟撮合 · 逐笔风控</div></div>
      <div class="card-body tight"><table class="table"><thead><tr><th class="l">品种</th><th class="c">方向</th><th>手数</th><th>开仓价</th><th>现价</th><th>浮动盈亏</th><th>收益率</th><th>止损价</th><th class="c">状态</th></tr></thead><tbody>${posRows}</tbody></table></div></div>
    <div class="card c7"><div class="card-head"><div class="card-title">${icon('scan', 14)} 委托 / 条件单</div><div class="card-sub">含手续费 · 条件触发式执行</div></div>
      <div class="card-body tight"><table class="table"><thead><tr><th class="l">时间</th><th class="l">品种</th><th class="c">方向</th><th class="c">类型</th><th>手数</th><th>价格</th><th>手续费</th><th class="c">状态</th><th class="l">备注</th></tr></thead><tbody>${orderRows}</tbody></table></div></div>
    <div class="card c5"><div class="card-head"><div class="card-title">${icon('trade', 14)} 已平仓交易</div><div class="card-sub">用于绩效归因</div></div>
      <div class="card-body tight"><table class="table"><thead><tr><th class="l">品种</th><th class="c">方向</th><th>手数</th><th>开仓</th><th>平仓</th><th>盈亏</th></tr></thead><tbody>${tradeRows}</tbody></table></div></div>
  </div>`;
}

function tradeReviewBody() {
  const rows = REVIEWS.map((r) => `<tr><td class="l muted">${r.date}</td><td class="l"><div class="vname"><span class="code">${r.code}</span><span class="nm">${byCode[r.code].name}</span></div></td>
    <td class="l">${r.reason}</td><td class="l"><span class="tag">${r.source}</span></td><td class="l">${r.dev}</td><td class="l ${r.result.includes('+') ? 'up' : 'down'}">${r.result}</td></tr>`).join('');
  const predRows = PREDICTIONS.slice(0, 5).map((p) => `<tr><td class="l muted">${p.date}</td><td class="l"><span class="code">${p.code}</span> ${p.name}</td><td class="c">${dirPill(p.dir)}</td><td class="c">${p.status === '已验证' ? (p.correct ? '<span class="pill pill-ok">有效</span>' : '<span class="pill pill-danger">偏差</span>') : '<span class="pill pill-neutral">评估中</span>'}</td><td class="l muted">${p.note}</td></tr>`).join('');
  return `<div class="grid-12">
    <div class="card c12"><div class="card-head"><div class="card-title">${icon('trade', 14)} 交易复盘（按笔）</div><div class="card-sub">交易理由 · 信号来源 · 执行偏差 · 结果</div></div>
      <div class="card-body tight"><table class="table"><thead><tr><th class="l">日期</th><th class="l">品种</th><th class="l">交易理由</th><th class="l">信号来源</th><th class="l">执行偏差</th><th class="l">结果</th></tr></thead><tbody>${rows}</tbody></table></div></div>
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
