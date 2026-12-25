/* TowerClaw V1.1 · 品种研究中心 */
function chainFor(v) {
  if (v.code === 'CU') return [
    { t: '上游 · 铜矿', m: '矿端偏紧', items: [['矿山产量', '环比 −0.8%'], ['进口铜精矿', '同比 +1.2%'], ['TC/RC 加工费', '低位'], ['矿端库存', '偏低']] },
    { t: '中游 · 冶炼', m: '利润承压', items: [['精炼铜产量', '高位持稳'], ['冶炼利润', '低位'], ['开工率', '86%'], ['检修', '季节性']] },
    { t: '下游 · 消费', m: '边际改善', items: [['电力电网', '稳中有升'], ['新能源', '高增'], ['空调', '季节性回落'], ['房地产', '偏弱']] },
    { t: '价格传导', m: '偏多', items: [['供需', '偏紧'], ['库存', '去库'], ['基差', '升水'], ['价格预期', '偏强']] }
  ];
  const tpl = {
    '黑色': [['上游 · 原料', ['铁矿 / 焦煤', '焦炭', '运费']], ['中游 · 冶炼', ['高炉开工', '粗钢产量', '钢厂利润']], ['下游 · 需求', ['地产', '基建', '制造业']], ['价格传导', ['供需', '库存', '基差', '利润']]],
    '有色': [['上游 · 矿端', ['矿山产量', '进口', 'TC/RC']], ['中游 · 冶炼', ['精炼产量', '开工率', '冶炼利润']], ['下游 · 消费', ['电力', '新能源', '建筑']], ['价格传导', ['供需', '库存', '基差', '比价']]],
    '能化': [['上游 · 原料', ['原油 / 煤', '石脑油', '运费']], ['中游 · 装置', ['开工率', '检修', '加工利润']], ['下游 · 需求', ['塑料', '纺织', '建材']], ['价格传导', ['成本', '库存', '基差', '利润']]],
    '农产品': [['上游 · 种植', ['产量', '天气', '种植面积']], ['中游 · 加工', ['压榨 / 加工', '开工率', '加工利润']], ['下游 · 需求', ['饲料', '食品', '出口']], ['价格传导', ['供需', '库存', '基差', '政策']]],
    '贵金属': [['上游 · 供给', ['矿产金 / 银', '回收', '进口']], ['中游 · 精炼', ['精炼产量', '库存', '流向']], ['下游 · 需求', ['投资', '珠宝', '工业']], ['价格传导', ['美元', '利率', '避险', '比价']]],
    '金融': [['宏观 · 流动性', ['货币供应', '利率', '汇率']], ['中观 · 盈利', ['企业盈利', '估值', '风险偏好']], ['微观 · 结构', ['板块轮动', '资金流', '成交']], ['价格传导', ['政策', '情绪', '预期']]]
  };
  const rows = tpl[v.sector] || tpl['有色'];
  return rows.map(([t, keys]) => ({ t, m: v.name + ' · ' + v.sector, items: keys.map((k) => [k, '模拟口径']) }));
}

function researchTabContent(v) {
  const tab = state.tabs.research;
  if (tab === '行情技术') {
    return `<div class="metric-grid">
      <div class="metric"><div class="k">趋势方向</div><div class="v ${v.dir === 'long' ? 'up' : 'down'}">${v.dir === 'long' ? '多头' : '空头'}</div><div class="s">日线 · 强度 ${v.trend}</div></div>
      <div class="metric"><div class="k">均线排列</div><div class="v">MA5 / 10 / 20</div><div class="s">${v.dir === 'long' ? '多头排列' : '空头排列'}</div></div>
      <div class="metric"><div class="k">支撑位</div><div class="v">${fmtPrice(v.price * 0.975)}</div><div class="s">近端结构低点</div></div>
      <div class="metric"><div class="k">阻力位</div><div class="v">${fmtPrice(v.price * 1.022)}</div><div class="s">前高 / 密集区</div></div>
      <div class="metric"><div class="k">波动率 ATR</div><div class="v">${(v.price * 0.011).toFixed(priceDigits(v.price))}</div><div class="s">约 1.1% / 日</div></div>
      <div class="metric"><div class="k">多周期共振</div><div class="v accent">${v.dir === 'long' ? '偏多' : '偏空'}</div><div class="s">日线 + 60 分钟一致</div></div>
    </div>
    <div class="kv-row" style="margin-top:10px"><span class="kv-k">合约</span><span class="kv-v">${v.contract}（主力识别中 · 示例）</span></div>
    <div class="kv-row"><span class="kv-k">最后交易日</span><span class="kv-v">${contractInfo(v).lastTrade}</span></div>
    <div class="kv-row"><span class="kv-k">换月</span><span class="kv-v">${contractInfo(v).roll}</span></div>
    <p class="card-sub" style="margin:10px 2px 0;line-height:1.6">技术面仅作为多维证据之一（权重 30%），不单独决定交易方向。合约月份为示例映射，正式版由合约主数据动态维护。</p>`;
  }
  if (tab === '资金持仓') {
    return `<div class="metric-grid" style="margin-bottom:12px">
      <div class="metric"><div class="k">成交量</div><div class="v">${v.vol} 万手</div><div class="s">${v.tags.includes('放量突破') ? '放大' : '平稳'}</div></div>
      <div class="metric"><div class="k">持仓量</div><div class="v">${v.oi} 万手</div><div class="s">主力合约</div></div>
      <div class="metric"><div class="k">持仓变化</div><div class="v ${v.oiChg >= 0 ? 'up' : 'down'}">${pctStr(v.oiChg)}</div><div class="s">${v.oiChg >= 0 ? '增仓' : '减仓'}</div></div>
      <div class="metric"><div class="k">资金流向（代理）</div><div class="v ${v.dir === 'long' ? 'up' : 'down'}">${v.dir === 'long' ? '净流入' : '净流出'}</div><div class="s">价仓配合度 ${v.dir === 'long' ? '较高' : '中'}</div></div>
      <div class="metric"><div class="k">持仓集中度</div><div class="v">${v.tags.includes('放量突破') ? '偏高' : '中性'}</div><div class="s">前 20 席位</div></div>
      <div class="metric"><div class="k">量仓配合</div><div class="v accent">${v.dir === 'long' ? '价涨仓增' : '价跌仓增'}</div><div class="s">偏${v.dir === 'long' ? '多' : '空'}</div></div>
    </div>${oiSVG(v)}<p class="card-sub" style="margin:8px 2px 0;line-height:1.6">持仓量走势示意（模拟）· 资金维度权重 20%。</p>`;
  }
  if (tab === '基本面') {
    const f = FUND[v.code];
    if (!f) return `<div class="banner banner-warn"><span class="bi">!</span><span>${v.name}（${v.code}）基本面数据未接入（V2 补齐）。该维度在 AI 研判中不参与评分，数据充分性标记为「部分不足」。</span></div>
      <div class="banner banner-info" style="margin-top:10px"><span class="bi">i</span><span>V1 仅接入交易所公开库存 / 仓单等免费口径（模拟）；不按评分反推基本面，缺失即显示未接入。</span></div>`;
    return `<div class="meta-row"><span>来源：交易所公开口径（模拟）</span><span>数据时间：12-24 收盘</span><span class="meta-badge">模拟</span></div>
      <table class="table" style="margin-top:8px"><thead><tr><th class="l">指标</th><th>最新值</th><th class="l">状态 / 说明</th></tr></thead><tbody>
      <tr><td class="l">交易所库存</td><td class="num">${f.inv} ${f.invUnit}</td><td class="l ${f.trendSign > 0 ? 'up' : f.trendSign < 0 ? 'down' : ''}">${f.invTrend}</td></tr>
      <tr><td class="l">现货基差</td><td class="num">${f.basis}</td><td class="l">${f.basisVal}</td></tr>
      <tr><td class="l">开工率</td><td class="num">${f.opRate}</td><td class="l">${f.opRate === '—' ? '不适用 / 未统计' : '周度口径'}</td></tr>
      <tr><td class="l">供需状态</td><td class="num">${f.supply}</td><td class="l">按库存趋势与基差综合</td></tr>
    </tbody></table><p class="card-sub" style="margin:10px 2px 0;line-height:1.6">基本面权重 20%；字段为独立的公开口径示例数据，不由评分推导。</p>`;
  }
  if (tab === '产业链') {
    const ch = chainFor(v);
    const cards = ch.map((s) => `<div class="chain-stage"><div class="chain-head"><span class="chain-t">${s.t}</span><span class="tag ${s.m.includes('偏多') ? 'up' : s.m.includes('承压') ? 'down' : ''}">${s.m}</span></div>${s.items.map(([k, val]) => `<div class="kv-row"><span class="kv-k">${k}</span><span class="kv-v">${val}</span></div>`).join('')}</div>`).join('');
    return `<div class="banner banner-info" style="margin-bottom:12px"><span class="bi">i</span><span>产业链模板按品种所属板块生成（模拟口径）。每个品种应有独立模板；完整产业链数据库 V2 接入。</span></div><div class="chain-grid">${cards}</div>`;
  }
  if (tab === '内外盘联动') {
    const l = byLinkCode[v.code];
    if (!l) return `<div class="banner banner-info"><span class="bi">i</span><span>${v.name} 暂无对应外盘主力映射（V2 扩展）。可参考全球宏观与美元 / 汇率联动。</span></div>`;
    return `<div class="metric-grid">
      <div class="metric"><div class="k">联动配对</div><div class="v" style="font-size:13px">${l.pair}</div><div class="s">汇率 / 税费折算（模拟）</div></div>
      <div class="metric"><div class="k">内外比价</div><div class="v">${l.ratio}</div><div class="s">模拟折算</div></div>
      <div class="metric"><div class="k">内外价差</div><div class="v ${l.dir === 'long' ? 'up' : 'down'}">${l.spread}</div><div class="s">内盘相对外盘</div></div>
      <div class="metric"><div class="k">相关性</div><div class="v">${l.corr}</div><div class="s">近 60 日</div></div>
      <div class="metric"><div class="k">领先 / 滞后</div><div class="v" style="font-size:13px">${l.lead}</div><div class="s">跨市场联动</div></div>
      <div class="metric"><div class="k">跨市场结论</div><div class="v ${l.dir === 'long' ? 'up' : 'down'}">${l.dir === 'long' ? '同向偏多' : '同向偏空'}</div><div class="s">权重 10%</div></div>
    </div><p class="card-sub" style="margin:12px 2px 0;line-height:1.6">注意：不同交易所合约规格、计价货币、交易时区与时段不同，比价需统一折算，不能简单比较绝对价格。</p>`;
  }
  if (tab === '资讯') { let rel = NEWS.filter((n) => n.codes.includes(v.code)); if (!rel.length) rel = NEWS.slice(0, 3); return rel.map(newsCompact).join(''); }
  const a = analysisFor(v);
  return `<div class="conclusion" style="margin-bottom:12px"><span class="pill pill-accent">多头 ${a.longScore} / 空头 ${a.shortScore}</span>${dirPillAny(a.direction)}<span class="tag">置信度 ${a.confidence}</span><span class="tag amber">${a.conclusion}</span></div>
    ${['技术', '资金', '基本面', '资讯', '宏观', '跨市场'].map((k) => { const d = a.dims[k]; return `<div class="dim-row"><div class="dim-k">${k}</div><div class="bar ${a.signed[k] >= 0 ? 'up' : 'down'}"><i style="width:${d === null ? 0 : d}%"></i></div><div class="dim-s">${d === null ? '—' : d}</div></div>`; }).join('')}
    <div style="display:flex;gap:8px;margin-top:12px"><button class="btn btn-primary" data-action="goto" data-page="ai" data-code="${v.code}">查看完整研判与反向验证 →</button></div>`;
}

function pageResearch() {
  const v = byCode[state.variety] || byCode.CU;
  const p = planFor(v);
  const tfTabs = ['日线', '60分', '周线'].map((t) => `<button class="${state.researchTf === t ? 'active' : ''}" data-action="research-tf" data-tf="${t}">${t}</button>`).join('');
  const tabItems = ['行情技术', '资金持仓', '基本面', '产业链', '内外盘联动', '资讯', '研判'];
  const a = analysisFor(v);
  const titleMap = { '行情技术': '技术指标', '资金持仓': '资金与持仓', '基本面': '基本面（免费口径）', '产业链': '产业链分析', '内外盘联动': '内外盘联动', '资讯': '关联资讯', '研判': 'AI 研判摘要' };
  return `
  <div class="toolbar" style="margin-bottom:12px"><span class="card-sub">研究中心品种</span><div class="chips">${['CU', 'RB', 'I', 'SC', 'M', 'AU', 'SA'].map((c) => `<button class="chip ${v.code === c ? 'active' : ''}" data-action="research-variety" data-code="${c}">${byCode[c].name} ${c}</button>`).join('')}</div></div>

  <div class="card" style="margin-bottom:14px"><div class="card-body">
    ${metaRow(vMeta(v))}
    <div class="vh" style="margin-top:10px">
      <div class="vh-left"><div class="vh-name"><span class="big">${v.name}</span><span class="code">${v.code}</span><span class="tag">${v.ex}</span><span class="tag">${v.contract}</span>${v.tags.map(tagHtml).join('')}</div>
        <div class="vh-price"><span class="p ${v.chgPct >= 0 ? 'up' : 'down'}">${fmtPrice(v.price)}</span><span class="d ${v.chgPct >= 0 ? 'up' : 'down'}">${v.chg >= 0 ? '+' : ''}${fmt(v.chg, priceDigits(v.price))} (${pctStr(v.chgPct)})</span><span class="card-sub">日线 · 主力合约 · 模拟</span></div></div>
      <div class="vh-right"><div class="vh-score"><div class="k">综合评分</div><div class="v ${v.dir === 'long' ? 'up' : 'down'}">${v.score}</div></div>
        <div class="vh-score"><div class="k">方向</div><div style="margin-top:6px">${dirPill(v.dir)}</div></div>
        <div class="vh-actions"><button class="btn btn-primary" data-action="goto" data-page="ai" data-code="${v.code}">AI 综合研判</button><button class="btn" data-action="goto" data-page="trade" data-tab="plan" data-code="${v.code}">查看交易计划</button></div></div>
    </div>
  </div></div>

  <div class="grid-12">
    <div class="card c8"><div class="card-head"><div class="card-title">${icon('research', 14)} ${v.name} · ${state.researchTf} K 线 ${mockTag}</div><div class="seg">${tfTabs}</div></div>
      <div class="card-body" style="padding-top:6px">${candlestickSVG(v, state.researchTf)}
        <div class="chart-legend"><span class="li"><i class="sw" style="background:#e0b15b"></i>MA5</span><span class="li"><i class="sw" style="background:#4d8dff"></i>MA10</span><span class="li"><i class="sw" style="background:#8b7bf0"></i>MA20</span><span class="li"><i class="sw" style="background:#ef5350"></i>涨 / 多头</span><span class="li"><i class="sw" style="background:#22b573"></i>跌 / 空头</span></div>
        <p class="card-sub" style="margin:6px 2px 0">模拟 K 线：由合成行情生成，仅用于展示交互与布局，非真实历史行情。</p>
      </div></div>

    <div class="card c4"><div class="card-head"><div class="card-title">${icon('trade', 14)} 交易计划速览</div><span class="pill ${p.pass ? 'pill-ok' : 'pill-danger'}">${p.pass ? '风控通过' : '风控拦截'}</span></div>
      <div class="card-body">
        <div class="kv-row"><span class="kv-k">交易方向</span><span class="kv-v">${v.dir === 'long' ? '条件式做多' : '条件式做空'}</span></div>
        <div class="kv-row"><span class="kv-k">建议手数</span><span class="kv-v">${p.pass ? p.finalLots + ' 手' : '0 手（观察）'}</span></div>
        <div class="kv-row"><span class="kv-k">一手保证金</span><span class="kv-v">¥${fmt(p.marginPerLot, 0)}</span></div>
        <div class="kv-row"><span class="kv-k">单手止损风险</span><span class="kv-v">¥${fmt(p.riskPerLot, 0)}</span></div>
        <div class="kv-row"><span class="kv-k">约束瓶颈</span><span class="kv-v">${p.binding}</span></div>
        <div class="kv-row"><span class="kv-k">当前操作</span><span class="kv-v ${p.pass ? 'amber' : 'up'}">${p.pass ? '观察，等待触发' : '不参与 · 超资金承受'}</span></div>
        ${!p.pass ? `<div class="banner banner-danger" style="margin-top:10px"><span class="bi">!</span><span>按当前参数：建议手数受限（${p.binding}），已自动排除，仅保留观察。</span></div>` : ''}
      </div></div>

    <div class="card c8"><div class="card-head"><div class="card-title">${titleMap[state.tabs.research]}</div>${segTabs(tabItems, state.tabs.research, 'research')}</div>
      <div class="card-body">${researchTabContent(v)}</div></div>

    <div class="card c4"><div class="card-head"><div class="card-title">${icon('verify', 14)} 风险提示</div><span class="meta-badge">模拟</span></div>
      <div class="card-body">
        <div class="kv-row"><span class="kv-k">主要风险</span><span class="kv-v">${v.dir === 'long' ? '假突破 / 数据发布' : '假跌破 / 空头回补'}</span></div>
        <div class="kv-row"><span class="kv-k">统一失效价</span><span class="kv-v">${fmtPrice(buildPlan(v).stop)}（与交易计划一致）</span></div>
        <div class="kv-row"><span class="kv-k">事件风险</span><span class="kv-v amber">今晚 21:30 PCE</span></div>
        <div class="kv-row"><span class="kv-k">数据充分性</span><span class="kv-v">${a.sufficiency}</span></div>
        <div class="banner banner-info" style="margin-top:10px"><span class="bi">i</span><span>止损不能保证在极端行情下按预期价格成交；信号需充分验证。</span></div>
      </div></div>
  </div>`;
}
