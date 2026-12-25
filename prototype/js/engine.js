/* TowerClaw V1.1 · position engine + risk rules + AI analysis model */
function currentExposure() {
  let totalMargin = 0; const bySector = {};
  POSITIONS.forEach((p) => {
    const v = byCode[p.code];
    const m = p.price * v.mult * (v.marginRate + state.config.brokerBuffer);
    bySector[v.sector] = (bySector[v.sector] || 0) + m; totalMargin += m;
  });
  return { totalMargin, bySector, count: POSITIONS.length };
}
const posPnl = (p) => (p.dir === 'long' ? (p.price - p.open) : (p.open - p.price)) * p.mult * p.lots;
const posRisk = (p) => Math.abs(p.open - p.stop) * p.mult * p.lots;

function planFor(v) {
  const cfg = state.config, isLong = v.dir === 'long';
  const entry = v.price, stopPct = cfg.stopPct / 100;
  const stop = entry * (isLong ? 1 - stopPct : 1 + stopPct);
  const stopDist = Math.abs(entry - stop);
  const contractValue = entry * v.mult;
  const riskPerLotPrice = stopDist * v.mult;
  const costPerLot = contractValue * (cfg.feeRate + cfg.slippageRate);
  const riskPerLot = riskPerLotPrice + costPerLot;
  const marginPerLot = contractValue * (v.marginRate + cfg.brokerBuffer);
  const riskBudget = cfg.equity * cfg.riskBudgetPct / 100;
  const expo = currentExposure();
  const sectorUsed = expo.bySector[v.sector] || 0;
  const sectorCap = cfg.equity * cfg.sectorCapPct / 100;
  const sectorRemain = Math.max(0, sectorCap - sectorUsed);
  const riskLots = Math.floor(riskBudget / riskPerLot);
  const marginLots = Math.floor(cfg.equity * cfg.maxMarginPct / 100 / marginPerLot);
  const concLots = Math.floor(sectorRemain / marginPerLot);
  const posLots = Math.max(0, cfg.maxPositions - expo.count);
  const cands = [['单笔风险', riskLots], ['保证金', marginLots], ['板块集中度', concLots], ['持仓数量', posLots]];
  let binding = '—', min = Infinity;
  cands.forEach(([n, l]) => { if (l < min) { min = l; binding = n; } });
  const finalLots = Math.max(0, Math.min(riskLots, marginLots, concLots, posLots));
  const totalMargin = finalLots * marginPerLot, totalRisk = finalLots * riskPerLot;
  const target1 = entry * (isLong ? 1 + stopPct * 1.6 : 1 - stopPct * 1.6);
  return { entry, stop, stopDist, stopPct: cfg.stopPct, contractValue, riskPerLotPrice, costPerLot, riskPerLot, marginPerLot, riskBudget, riskLots, marginLots, concLots, posLots, finalLots, binding, totalMargin, totalRisk, marginRatio: totalMargin / cfg.equity, riskRatio: totalRisk / cfg.equity, target1, pass: finalLots >= 1, sectorUsed, sectorCap, sectorRemain };
}

function computeRules() {
  const cfg = state.config, expo = currentExposure();
  const marginPct = expo.totalMargin / cfg.equity * 100;
  const maxTradeRisk = Math.max(...POSITIONS.map(posRisk));
  let maxSector = 0, maxSectorName = '—';
  Object.keys(expo.bySector).forEach((k) => { const pct = expo.bySector[k] / cfg.equity * 100; if (pct > maxSector) { maxSector = pct; maxSectorName = k; } });
  const riskBudget = cfg.equity * cfg.riskBudgetPct / 100;
  const dayLimit = cfg.equity * 0.02;
  return [
    { name: '单笔最大亏损', cur: '¥' + fmt(maxTradeRisk, 0), lim: '≤ ¥' + fmt(riskBudget, 0), status: maxTradeRisk <= riskBudget ? 'ok' : 'warn' },
    { name: '当日最大亏损', cur: '+¥1,240', lim: '≥ −¥' + fmt(dayLimit, 0), status: 'ok' },
    { name: '累计最大回撤', cur: '−1.8%', lim: '≥ −8%', status: 'ok' },
    { name: '最大持仓数量', cur: expo.count + ' 手', lim: '≤ ' + cfg.maxPositions + ' 手', status: expo.count <= cfg.maxPositions ? 'ok' : 'warn' },
    { name: '保证金占用', cur: marginPct.toFixed(1) + '%', lim: '≤ ' + cfg.maxMarginPct + '%', status: marginPct <= cfg.maxMarginPct ? 'ok' : 'warn' },
    { name: '板块同向集中度', cur: maxSectorName + ' ' + maxSector.toFixed(1) + '%', lim: '≤ ' + cfg.sectorCapPct + '%', status: maxSector <= cfg.sectorCapPct ? 'ok' : 'warn' },
    { name: '连续亏损暂停', cur: '0 次', lim: '3 次暂停', status: 'ok' },
    { name: '最小一手风险校验', cur: '已启用', lim: '超限则排除', status: 'ok' },
    { name: '行情异常禁开仓', cur: '数据正常', lim: '异常即禁新开', status: 'ok' },
    { name: '人工紧急停止', cur: state.emergency ? '已触发' : '待命', lim: '随时可用', status: state.emergency ? 'warn' : 'ok' }
  ];
}

/* ===== AI analysis (5-layer research model) ===== */
const CURATED = {
  CU: {
    dims: { '技术': 90, '资金': 86, '基本面': 80, '资讯': 72, '宏观': 66, '跨市场': 76 },
    longScore: 82, shortScore: 34, confidence: '中高', conclusion: '支持原判断',
    conclusionNote: '宏观与资讯维度偏弱，置信度由「高」下调至「中高」；建议等待回踩确认后再执行。',
    sufficiency: '充分',
    rationale: {
      '技术': '日线 MA5/10/20 多头排列；突破 73,800；量能放大 1.8×。',
      '资金': '持仓 3 日 +6.8%，价涨仓增；需防成交集中度过热。',
      '基本面': '交易所库存三周连降；现货升水走强；TC/RC 低位。',
      '资讯': '海外矿端扰动仍在；美元偏强形成部分压制。',
      '宏观': '美联储纪要偏鹰，美元反弹，风险偏好中性偏弱。',
      '跨市场': 'COMEX / LME 同向上行；沪伦比回落，外盘领先。'
    },
    analysts: [
      { k: '行情分析', s: 90, t: '日线突破 73,800 关键阻力，MA5/10/20 多头排列，量能同步放大；60 分钟回踩不破，结构偏多。' },
      { k: '资金分析', s: 86, t: '持仓量连续 3 日增加 6.8%，价涨仓增，资金偏多；需防短线成交集中度过热。' },
      { k: '基本面', s: 80, t: '交易所铜库存连续三周去库，现货升水走强；冶炼加工费低位，供应端偏紧。' },
      { k: '国际资讯', s: 72, t: '智利矿山薪资谈判反复，海外铜价同步走强；美元偏强形成部分压制。' },
      { k: '宏观分析', s: 66, t: '美联储纪要偏鹰、美元指数反弹，风险偏好中性偏弱，对有色形成扰动。' },
      { k: '跨市场', s: 76, t: 'COMEX / LME 铜同步上行，沪伦比值回落、外盘领先；需防利好提前透支。' }
    ],
    pairs: [
      ['价格突破关键阻力', '是否存在假突破？需回踩不破 73,500 确认，跌破则突破失败。'],
      ['成交量明显放大', '是否只是短期事件刺激？关注事件消退后量能能否维持。'],
      ['持仓量增加', '能否确认资金方向？增仓上行为多，但需排除套保盘。'],
      ['库存持续下降', '是否存在库存转移或数据滞后？需交叉验证社会库存与保税区库存。'],
      ['海外市场同步上涨', '是否已提前透支利好？关注伦铜高位是否滞涨。'],
      ['产业需求改善', '是否存在宏观经济恶化风险？关注美元指数与 PMI 走势。']
    ],
    evidence: [
      { t: '上期所铜库存周报', src: '交易所公开数据', when: '12-24', strength: '强', status: '正常（模拟）' },
      { t: 'LME 3M 铜价与升贴水', src: '海外行情（模拟）', when: '12-25', strength: '中', status: '模拟' },
      { t: '现货铜升水报价', src: '产业链公开口径', when: '12-25', strength: '中', status: '正常（模拟）' },
      { t: '美联储会议纪要', src: '宏观资讯', when: '12-24', strength: '弱', status: '正常（模拟）' }
    ],
    invalidations: ['日线跌破 73,500（结构失效）', '交易所库存连续两周回升', '美元指数突破 108 且伦铜高位滞涨', '出现系统性宏观风险事件']
  }
};
function analysisFor(v) {
  const c = CURATED[v.code];
  if (c) return c;
  const r = rngFor(v.code + '|an'), base = v.score;
  const mk = () => Math.round(clamp(base + (r() * 36 - 18), 26, 96));
  const dims = { '技术': mk(), '资金': mk(), '基本面': mk(), '资讯': mk(), '宏观': mk(), '跨市场': mk() };
  const isLong = v.dir === 'long', side = isLong ? '多头' : '空头';
  const ls = isLong ? v.score : Math.round(clamp((100 - v.score) * 0.42 + r() * 14, 14, 46));
  const ss = isLong ? Math.round(clamp((100 - v.score) * 0.42 + r() * 14, 14, 46)) : v.score;
  const weak = Math.min(...Object.values(dims)) < 58;
  const inval = isLong
    ? [`日线跌破 ${fmtPrice(v.price * 0.982)}（结构失效）`, '库存由去库转为累库', '美元大幅走强且外盘滞涨', '出现系统性宏观风险事件']
    : [`日线站上 ${fmtPrice(v.price * 1.018)}（结构失效）`, '库存由累库转为去库', '外盘强势反弹且内盘跟涨', '出现产业政策或供给端突发利好'];
  return {
    dims, longScore: ls, shortScore: ss,
    confidence: weak ? '中' : (base >= 78 ? '中高' : '中'),
    conclusion: weak ? '降低置信度' : '支持原判断',
    conclusionNote: weak ? '部分维度证据偏弱，置信度下调，等待更多确认信号再执行。' : '多维证据基本一致，结构清晰，按条件式计划观察触发。',
    sufficiency: weak ? '部分不足' : '基本充分',
    rationale: {
      '技术': `趋势强度 ${v.trend}，${isLong ? '均线多头排列，关注前高突破' : '均线空头排列，关注前低跌破'}。`,
      '资金': `持仓变化 ${pctStr(v.oiChg)}，成交 ${v.vol} 万手，${v.oiChg >= 0 ? '资金偏多' : '资金偏空'}。`,
      '基本面': `${v.name}交易所库存处于季节性${isLong ? '去库' : '累库'}阶段，供需边际${isLong ? '改善' : '走弱'}。`,
      '资讯': `海外同类品种信息面${isLong ? '偏强' : '偏弱'}，影响以中短期为主。`,
      '宏观': '美元与利率路径带来扰动，风险偏好中性。',
      '跨市场': `内外盘${isLong ? '联动向上' : '联动向下'}，需防背离修复。`
    },
    analysts: [
      { k: '行情分析', s: dims['技术'], t: `日线维持${side}格局，趋势强度 ${v.trend}，关键位清晰。` },
      { k: '资金分析', s: dims['资金'], t: `持仓变化 ${pctStr(v.oiChg)}，量仓配合${v.oiChg >= 0 ? '偏多' : '偏空'}。` },
      { k: '基本面', s: dims['基本面'], t: `${v.name}交易所口径库存与仓单呈${isLong ? '去库' : '累库'}，供需边际${isLong ? '改善' : '走弱'}。` },
      { k: '国际资讯', s: dims['资讯'], t: `海外联动与消息面${isLong ? '偏强' : '偏弱'}，需跟踪事件兑现。` },
      { k: '宏观分析', s: dims['宏观'], t: '美元与利率路径带来扰动，风险偏好中性。' },
      { k: '跨市场', s: dims['跨市场'], t: `内外盘${isLong ? '联动向上' : '联动向下'}，关注比价与背离修复。` }
    ],
    pairs: [
      [`${isLong ? '价格突破关键阻力' : '价格跌破关键支撑'}`, `${isLong ? '是否存在假突破？需回踩确认' : '是否存在假跌破？需反抽确认'}，失效则原判断作废。`],
      ['成交与持仓同步变化', '是趋势资金还是短期事件刺激？关注量仓能否持续。'],
      ['现货 / 库存信号', '是否存在数据滞后或统计口径差异？需交叉验证。'],
      ['跨市场联动', '是否已提前透支利好 / 利空？关注外盘是否滞涨或止跌。'],
      ['产业链利润与需求', '是否与宏观走弱相冲突？关注下游开工与订单。'],
      ['事件与政策扰动', '是否存在突发政策、关税或地缘变动改变逻辑？']
    ],
    evidence: [
      { t: `${v.name}交易所库存 / 仓单`, src: '交易所公开数据', when: '12-24', strength: '中', status: '正常（模拟）' },
      { t: `${v.contract} 行情与持仓`, src: '国内行情（模拟）', when: '12-25', strength: '中', status: '模拟' },
      { t: `${v.name}现货 / 基差`, src: '产业链公开口径', when: '12-25', strength: '中', status: '正常（模拟）' },
      { t: '宏观与海外资讯', src: '全球资讯中心', when: '12-24', strength: '弱', status: '模拟' }
    ],
    invalidations: inval
  };
}
