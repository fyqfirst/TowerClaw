/* TowerClaw V1.5 · core engine: unified plan, exposure, account, risk rules, evidence-driven analysis */
/* --- contract & tick overrides (fix contract-month/time consistency) --- */
const CONTRACT_MAP = { RB: 'RB2705', CU: 'CU2702', I: 'I2705', SC: 'SC2702', JM: 'JM2705', SA: 'SA2705', MA: 'MA2705', M: 'M2705', AU: 'AU2702', AG: 'AG2702', J: 'J2705', TA: 'TA2705', P: 'P2705', HC: 'HC2705', SR: 'SR2705', AL: 'AL2702', FG: 'FG2705', Y: 'Y2705', ZN: 'ZN2702', CF: 'CF2705', RU: 'RU2705', NI: 'NI2702', IF: 'IF2701', AP: 'AP2705', LH: 'LH2705', T: 'T2703' };
const TICK_MAP = { RB: 1, CU: 10, I: 0.5, SC: 0.1, JM: 0.5, SA: 1, MA: 1, M: 1, AU: 0.02, AG: 1, J: 0.5, TA: 2, P: 2, HC: 1, SR: 1, AL: 5, FG: 1, Y: 2, ZN: 5, CF: 5, RU: 5, NI: 10, IF: 0.2, AP: 1, LH: 5, T: 0.005 };
V.forEach((v) => { if (CONTRACT_MAP[v.code]) v.contract = CONTRACT_MAP[v.code]; v.tick = TICK_MAP[v.code] || 1; v.isMain = true; });
function contractInfo(v) {
  const m = /^[A-Z]+(\d{2})(\d{2})$/.exec(v.contract);
  if (!m) return { lastTrade: '示例', roll: '示例' };
  const year = 2000 + parseInt(m[1], 10), month = parseInt(m[2], 10);
  const last = new Date(year, month, 0);
  const pad = (n) => String(n).padStart(2, '0');
  return { month: `${year}-${pad(month)}`, lastTrade: `${year}-${pad(month)}-${pad(Math.min(28, last.getDate()))}（示例）`, roll: '到期前一个月逐步移仓（示例）' };
}

/* --- objective mock fundamentals (NOT derived from score; missing => 未接入) --- */
const FUND = {
  CU: { inv: 18.4, invUnit: '万吨', invTrend: '连续三周去库', trendSign: 1, basis: '升水', basisVal: '+320 元/吨', opRate: '86%', supply: '偏紧' },
  RB: { inv: 412, invUnit: '万吨', invTrend: '去库放缓', trendSign: 1, basis: '贴水', basisVal: '−40 元/吨', opRate: '78%', supply: '中性' },
  I: { inv: 1.42, invUnit: '亿吨', invTrend: '港口去库', trendSign: 1, basis: '升水', basisVal: '+18 元/吨', opRate: '81%', supply: '偏紧' },
  SC: { inv: 0.52, invUnit: '亿桶', invTrend: '小幅累库', trendSign: -1, basis: '贴水', basisVal: '−6 元/桶', opRate: '—', supply: '偏松' },
  SA: { inv: 168, invUnit: '万吨', invTrend: '持续累库', trendSign: -1, basis: '贴水', basisVal: '−25 元/吨', opRate: '82%', supply: '偏松' },
  M: { inv: 96, invUnit: '万吨', invTrend: '去库', trendSign: 1, basis: '升水', basisVal: '+45 元/吨', opRate: '—', supply: '偏紧' },
  AU: { inv: 0.12, invUnit: '万吨', invTrend: '—', trendSign: 0, basis: '升水', basisVal: '+2.1 元/克', opRate: '—', supply: '中性' },
  P: { inv: 62, invUnit: '万吨', invTrend: '去库', trendSign: 1, basis: '升水', basisVal: '+80 元/吨', opRate: '—', supply: '偏紧' }
};
/* signed mock net-position-change (%) per variety (independent of preset direction) */
const FLOW = { CU: 6.8, RB: 4.2, I: 5.1, SC: -3.9, SA: -4.4, MA: -2.6, M: 2.1, AU: 1.8, AG: 1.2, P: 3.0, HC: 2.4, J: 3.1, JM: 2.8, TA: -1.9, SR: 0.9, AL: 1.5, FG: -2.2, Y: 1.1, ZN: -1.3, CF: 0.4, RU: 1.0, NI: -1.8, IF: 0.7, AP: -1.0, LH: -1.5, T: -0.3 };

/* --- persistence + audit (prototype uses localStorage; production must be backend) --- */
const LS_KEY = 'towerclaw_v15';
function nowStamp() { const d = new Date(), p = (n) => String(n).padStart(2, '0'); return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`; }
function loadPersist() {
  try {
    const raw = localStorage.getItem(LS_KEY); if (!raw) return;
    const d = JSON.parse(raw);
    if (d.config) { state.config = Object.assign({}, DEFAULT_CONFIG, d.config); delete state.config.maxPositions; }
    if (typeof d.emergency === 'boolean') state.emergency = d.emergency;
    if (Array.isArray(d.watchlist)) state.watchlist = d.watchlist;
    if (Array.isArray(d.auditLog)) state.auditLog = d.auditLog;
    if (Array.isArray(d.positions)) state.positions = d.positions;
    if (Array.isArray(d.orders)) state.orders = d.orders;
    if (Array.isArray(d.trades)) state.trades = d.trades;
  } catch (_) { }
}
function savePersist() { try { localStorage.setItem(LS_KEY, JSON.stringify({ config: state.config, emergency: state.emergency, watchlist: state.watchlist, auditLog: state.auditLog, positions: state.positions, orders: state.orders, trades: state.trades })); } catch (_) { } }
function audit(action, detail) { state.auditLog.unshift({ time: nowStamp(), action, detail }); state.auditLog = state.auditLog.slice(0, 60); savePersist(); }

/* --- config validation --- */
const CFG_RULES = {
  equity: [1000, 10000000, '账户权益必须大于 0（建议 1–5 万）'],
  riskBudgetPct: [0.1, 5, '单笔风险预算需在 0.1%–5%'],
  stopPct: [0.2, 10, '止损距离需在 0.2%–10%'],
  maxMarginPct: [5, 100, '最大保证金占用需在 5%–100%'],
  maxContracts: [1, 20, '最大持仓合约数需为 1–20 的整数'],
  maxTotalLots: [1, 40, '最大总持仓手数需为 1–40 的整数'],
  maxSingleLots: [1, 20, '单品种最大手数需为 1–20 的整数'],
  sectorCapPct: [5, 100, '板块集中度需在 5%–100%'],
  brokerBuffer: [0, 0.5, '券商保证金缓冲需在 0–50%'],
  feeRate: [0, 0.01, '手续费率需在 0–1%'],
  slippageRate: [0, 0.01, '滑点率需在 0–1%']
};
function validateConfigKey(key, val) {
  const r = CFG_RULES[key]; if (!r) return { ok: true };
  if (isNaN(val)) return { ok: false, msg: '请输入有效数字' };
  if ((key === 'maxContracts' || key === 'maxTotalLots' || key === 'maxSingleLots') && !Number.isInteger(val)) return { ok: false, msg: r[2] };
  if (val < r[0] || val > r[1]) return { ok: false, msg: r[2] };
  return { ok: true };
}

/* --- unified trade plan object --- */
function roundToTick(price, tick) { return Math.round(price / tick) * tick; }
function buildPlan(v, dirOverride) {
  const cfg = state.config;
  const dir = dirOverride || v.dir;
  const isLong = dir === 'long';
  const tick = v.tick || 1;
  const entry = roundToTick(v.price, tick);
  const stopPct = cfg.stopPct / 100;
  const stop = roundToTick(entry * (isLong ? 1 - stopPct : 1 + stopPct), tick);
  const target1 = roundToTick(entry * (isLong ? 1 + stopPct * 2 : 1 - stopPct * 2), tick);
  const target2 = roundToTick(entry * (isLong ? 1 + stopPct * 3 : 1 - stopPct * 3), tick);
  const risk = Math.abs(entry - stop);
  const rr = risk > 0 ? Math.abs(target1 - entry) / risk : 0;
  return { dir, entry, stop, target1, target2, stopMethod: '固定比例（' + cfg.stopPct + '%）· 结构位', rr, maxHoldDays: 10, version: 'plan-v1', tick, stopPct: cfg.stopPct };
}

/* --- exposure: positions are dynamic; lots vs contracts separated --- */
function currentExposure() {
  let totalMargin = 0, totalLots = 0; const bySector = {}, byCodeLot = {};
  (state.positions || []).forEach((p) => {
    const v = byCode[p.code];
    const m = p.price * v.mult * (v.marginRate + state.config.brokerBuffer) * p.lots;
    bySector[v.sector] = (bySector[v.sector] || 0) + m; totalMargin += m; totalLots += p.lots;
    byCodeLot[p.code] = (byCodeLot[p.code] || 0) + p.lots;
  });
  return { totalMargin, bySector, byCodeLot, contracts: (state.positions || []).length, totalLots };
}
const posPnl = (p) => (p.dir === 'long' ? (p.price - p.open) : (p.open - p.price)) * p.mult * p.lots;
const posRisk = (p) => Math.abs(p.open - p.stop) * p.mult * p.lots;

function accountSummary() {
  const positions = state.positions || [], trades = state.trades || [];
  const realized = trades.reduce((a, t) => a + t.pnl, 0);
  const floating = positions.reduce((a, p) => a + posPnl(p), 0);
  const initial = 50000;
  const equity = initial + realized + floating;
  const wins = trades.filter((t) => t.pnl > 0), losses = trades.filter((t) => t.pnl < 0);
  const winRate = trades.length ? wins.length / trades.length * 100 : 0;
  const avgWin = wins.length ? wins.reduce((a, t) => a + t.pnl, 0) / wins.length : 0;
  const avgLoss = losses.length ? Math.abs(losses.reduce((a, t) => a + t.pnl, 0) / losses.length) : 0;
  const plRatio = avgLoss ? avgWin / avgLoss : 0;
  let cur = 0, maxConsec = 0;
  trades.slice().sort((a, b) => String(a.date || '').localeCompare(String(b.date || ''))).forEach((t) => { if (t.pnl < 0) { cur++; maxConsec = Math.max(maxConsec, cur); } else cur = 0; });
  let peak = -Infinity, mdd = 0;
  EQUITY_PTS.forEach((x) => { if (x > peak) peak = x; const dd = (peak - x) / peak * 100; if (dd > mdd) mdd = dd; });
  const todayPnl = trades.filter((t) => t.date === '12-25').reduce((a, t) => a + t.pnl, 0);
  return { realized, floating, initial, equity, winRate, plRatio, mdd, consecLoss: maxConsec, todayPnl, tradeCount: trades.length, wins: wins.length, losses: losses.length };
}

function planFor(v) {
  const cfg = state.config, p = buildPlan(v), isLong = p.dir === 'long';
  const contractValue = p.entry * v.mult;
  const stopDist = Math.abs(p.entry - p.stop);
  const riskPerLotPrice = stopDist * v.mult;
  const costPerLot = contractValue * (cfg.feeRate + cfg.slippageRate);
  const riskPerLot = riskPerLotPrice + costPerLot;
  const marginPerLot = contractValue * (v.marginRate + cfg.brokerBuffer);
  const riskBudget = cfg.equity * cfg.riskBudgetPct / 100;
  const expo = currentExposure();
  const maxMarginAmt = cfg.equity * cfg.maxMarginPct / 100;
  const availMargin = Math.max(0, maxMarginAmt - expo.totalMargin); // FIX: deduct existing margin
  const sectorCap = cfg.equity * cfg.sectorCapPct / 100;
  const sectorUsed = expo.bySector[v.sector] || 0;
  const sectorRemain = Math.max(0, sectorCap - sectorUsed);
  const riskLots = Math.floor(riskBudget / riskPerLot);
  const marginLots = Math.floor(availMargin / marginPerLot);
  const concLots = Math.floor(sectorRemain / marginPerLot);
  const contractsLeft = Math.max(0, cfg.maxContracts - expo.contracts);
  const lotsLeft = Math.max(0, cfg.maxTotalLots - expo.totalLots);
  const singleUsed = expo.byCodeLot[v.code] || 0;
  const singleLeft = Math.max(0, cfg.maxSingleLots - singleUsed);
  const posLots = Math.min(contractsLeft, lotsLeft, singleLeft);
  const cands = [['单笔风险', riskLots], ['可用保证金', marginLots], ['板块集中度', concLots], ['持仓数量', posLots]];
  let binding = '—', min = Infinity;
  cands.forEach(([n, l]) => { if (l < min) { min = l; binding = n; } });
  const finalLots = Math.max(0, Math.min(riskLots, marginLots, concLots, posLots));
  const totalMargin = finalLots * marginPerLot, totalRisk = finalLots * riskPerLot;
  return Object.assign({}, p, {
    contractValue, stopDist, riskPerLotPrice, costPerLot, riskPerLot, marginPerLot, riskBudget,
    maxMarginAmt, availMargin, sectorCap, sectorUsed, sectorRemain,
    riskLots, marginLots, concLots, posLots, contractsLeft, lotsLeft, singleLeft,
    finalLots, binding, totalMargin, totalRisk,
    marginRatio: totalMargin / cfg.equity, riskRatio: totalRisk / cfg.equity,
    pass: finalLots >= 1
  });
}

function computeRules() {
  const cfg = state.config, expo = currentExposure(), acc = accountSummary();
  const marginPct = expo.totalMargin / cfg.equity * 100;
  const maxTradeRisk = (state.positions || []).length ? Math.max(...state.positions.map(posRisk)) : 0;
  const singleMax = Math.max(0, ...Object.values(expo.byCodeLot));
  let maxSector = 0, maxSectorName = '—';
  Object.keys(expo.bySector).forEach((k) => { const pct = expo.bySector[k] / cfg.equity * 100; if (pct > maxSector) { maxSector = pct; maxSectorName = k; } });
  const riskBudget = cfg.equity * cfg.riskBudgetPct / 100, dayLimit = cfg.equity * 0.02;
  return [
    { name: '单笔最大亏损', cur: '¥' + fmt(maxTradeRisk, 0), lim: '≤ ¥' + fmt(riskBudget, 0), status: maxTradeRisk <= riskBudget ? 'ok' : 'warn' },
    { name: '当日最大亏损', cur: (acc.todayPnl >= 0 ? '+' : '−') + '¥' + fmt(Math.abs(acc.todayPnl), 0), lim: '≥ −¥' + fmt(dayLimit, 0), status: acc.todayPnl >= -dayLimit ? 'ok' : 'warn' },
    { name: '累计最大回撤', cur: '−' + acc.mdd.toFixed(1) + '%', lim: '≥ −8%', status: acc.mdd <= 8 ? 'ok' : 'warn' },
    { name: '持仓合约数', cur: expo.contracts + ' 个', lim: '≤ ' + cfg.maxContracts, status: expo.contracts <= cfg.maxContracts ? 'ok' : 'warn' },
    { name: '持仓总手数', cur: expo.totalLots + ' 手', lim: '≤ ' + cfg.maxTotalLots + ' 手', status: expo.totalLots <= cfg.maxTotalLots ? 'ok' : 'warn' },
    { name: '单品种最大手数', cur: singleMax + ' 手', lim: '≤ ' + cfg.maxSingleLots + ' 手', status: singleMax <= cfg.maxSingleLots ? 'ok' : 'warn' },
    { name: '保证金占用', cur: marginPct.toFixed(1) + '%', lim: '≤ ' + cfg.maxMarginPct + '%', status: marginPct <= cfg.maxMarginPct ? 'ok' : 'warn' },
    { name: '板块同向集中度', cur: maxSectorName + ' ' + maxSector.toFixed(1) + '%', lim: '≤ ' + cfg.sectorCapPct + '%', status: maxSector <= cfg.sectorCapPct ? 'ok' : 'warn' },
    { name: '连续亏损暂停', cur: acc.consecLoss + ' 次', lim: '3 次暂停', status: acc.consecLoss < 3 ? 'ok' : 'warn' },
    { name: '最小一手风险校验', cur: '已启用', lim: '超限则排除', status: 'ok' },
    { name: '行情异常禁开仓', cur: '数据正常（模拟）', lim: '异常即禁新开', status: 'ok' },
    { name: '人工紧急停止', cur: state.emergency ? '已触发' : '待命', lim: '随时可用', status: state.emergency ? 'warn' : 'ok' }
  ];
}

/* ===== evidence-driven AI research model (deterministic, no preset direction, no rng) ===== */
const DIM_W = { '技术': 0.30, '资金': 0.20, '基本面': 0.20, '资讯': 0.10, '宏观': 0.10, '跨市场': 0.10 };
const DIM_Q = { '技术': '是否只是短期假突破 / 假跌破？需回踩或反抽确认。', '资金': '量仓能否确认资金方向？需排除套保与短线资金。', '基本面': '库存 / 基差是否滞后或口径不同？需交叉验证。', '资讯': '消息是否已被价格提前反映？关注兑现后量能与持仓。', '宏观': '美元与利率变化是否逆转当前逻辑？', '跨市场': '外盘领先 / 滞后关系是否改变？是否已透支？' };
const DIM_SRC = { '技术': '系统量化计算（模拟）', '资金': '系统量化计算（模拟）', '基本面': '交易所公开口径（模拟）', '资讯': '全球资讯（模拟）', '宏观': '全球宏观（模拟）', '跨市场': '全球行情（模拟）' };

function analysisFor(v) {
  const fund = FUND[v.code] || null;
  const flow = FLOW[v.code] !== undefined ? FLOW[v.code] : 0;
  const signed = {};
  signed['技术'] = clamp((v.trend - 50) * 2, -100, 100);
  signed['资金'] = clamp(flow * 12, -100, 100);
  if (fund) signed['基本面'] = clamp(fund.trendSign * 35 + (fund.basis.indexOf('升水') >= 0 ? 25 : -25) + (fund.supply.indexOf('偏紧') >= 0 ? 20 : fund.supply.indexOf('偏松') >= 0 ? -20 : 0), -100, 100);
  let nsum = 0; NEWS.forEach((n) => { if (n.codes.indexOf(v.code) >= 0) { const w = n.impact === '高' ? 3 : n.impact === '中' ? 2 : 1, s = n.dir === 'up' ? 1 : n.dir === 'down' ? -1 : 0; nsum += s * w; } });
  signed['资讯'] = clamp(nsum * 12, -100, 100);
  const dxy = GLOBAL.find((g) => g.code === 'DXY'), us10 = GLOBAL.find((g) => g.code === 'US10Y');
  signed['宏观'] = clamp(-((dxy ? dxy.chgPct : 0) + (us10 ? us10.chgPct * 0.5 : 0)) * 18, -100, 100);
  const linked = GLOBAL.filter((g) => g.link === v.code && g.g === '国际期货');
  const cross = linked.length ? linked.reduce((a, g) => a + g.chgPct, 0) / linked.length : 0;
  signed['跨市场'] = clamp(cross * 30, -100, 100);

  const dims = {}; Object.keys(DIM_W).forEach((k) => { dims[k] = signed[k] === undefined ? null : Math.round((signed[k] + 100) / 2); });
  let net = 0, netW = 0;
  Object.keys(DIM_W).forEach((k) => { if (signed[k] === undefined) return; net += DIM_W[k] * signed[k]; netW += DIM_W[k]; });
  net = netW ? net / netW : 0;
  const bullScore = clamp(Math.round(50 + net * 0.62), 0, 100);
  const bearScore = clamp(Math.round(50 - net * 0.62), 0, 100);
  const sign = net > 0 ? 1 : net < 0 ? -1 : 0;
  let counterW = 0, supportW = 0;
  Object.keys(DIM_W).forEach((k) => { if (signed[k] === undefined || sign === 0) return; if (Math.sign(signed[k]) === -sign) counterW += DIM_W[k]; else if (Math.sign(signed[k]) === sign) supportW += DIM_W[k]; });
  const missingFund = !fund;
  const sufficiency = missingFund ? '部分不足（基本面未接入）' : '充分';

  let direction, conclusion, conclusionNote, confidence;
  if (missingFund && Math.abs(net) < 22) { direction = 'neutral'; conclusion = '无法判断（数据不足）'; conclusionNote = '该品种基本面数据未接入，且多维证据不一致，暂无法形成可靠判断。'; confidence = '低'; }
  else if (Math.abs(net) < 12) { direction = 'neutral'; conclusion = '中性观察'; conclusionNote = '多空证据接近均衡，暂不形成方向性结论。'; confidence = '低'; }
  else if (counterW >= 0.45) { direction = 'neutral'; conclusion = '中性观察'; conclusionNote = '反向证据较强，方向不稳定，建议观察等待确认。'; confidence = '低'; }
  else if (counterW >= 0.25) { direction = net > 0 ? 'long' : 'short'; conclusion = '降低置信度'; conclusionNote = '存在明显反向证据，置信度下调，需等待确认。'; confidence = '中'; }
  else { direction = net > 0 ? 'long' : 'short'; conclusion = '方向初步成立'; conclusionNote = '多维证据基本一致，按条件式计划观察触发。'; confidence = missingFund ? '中' : (Math.abs(net) >= 55 ? '中高' : '中'); }

  const plan = buildPlan(v, direction === 'neutral' ? v.dir : direction);
  const fmtFund = fund ? `库存 ${fund.inv}${fund.invUnit}（${fund.invTrend}），基差${fund.basis} ${fund.basisVal}，开工率 ${fund.opRate}，供需${fund.supply}。` : '基本面数据未接入（V2 补齐），该维度不参与评分。';
  const rationale = {
    '技术': `趋势强度 ${v.trend}（${v.trend >= 50 ? '偏强' : '偏弱'}），涨跌幅 ${pctStr(v.chgPct)}，信号 ${v.tags.join(' / ')}。`,
    '资金': `持仓变化 ${pctStr(FLOW[v.code] || 0)}，成交 ${v.vol} 万手，量仓${(FLOW[v.code] || 0) >= 0 ? '偏多' : '偏空'}。`,
    '基本面': fmtFund,
    '资讯': `关联资讯净影响 ${nsum > 0 ? '+' : ''}${nsum}（影响方向与程度加权，已去重）。`,
    '宏观': `美元指数 ${pctStr(dxy ? dxy.chgPct : 0)}，美债 10Y ${pctStr(us10 ? us10.chgPct : 0)}，对商品偏${signed['宏观'] >= 0 ? '多' : '空'}。`,
    '跨市场': linked.length ? `外盘联动：${linked.map((g) => g.name + ' ' + pctStr(g.chgPct)).join('、')}。` : '暂无对应外盘映射。'
  };
  const strength = (s) => Math.abs(s) >= 60 ? '强' : Math.abs(s) >= 25 ? '中' : '弱';
  const analysts = [
    { k: '行情分析', s: dims['技术'], t: rationale['技术'] },
    { k: '资金分析', s: dims['资金'], t: rationale['资金'] },
    { k: '基本面', s: dims['基本面'] === null ? '—' : dims['基本面'], t: rationale['基本面'] },
    { k: '国际资讯', s: dims['资讯'], t: rationale['资讯'] },
    { k: '宏观分析', s: dims['宏观'], t: rationale['宏观'] },
    { k: '跨市场', s: dims['跨市场'], t: rationale['跨市场'] }
  ];
  const pairs = [];
  Object.keys(DIM_W).forEach((k) => {
    if (signed[k] === undefined) return;
    const side = signed[k] >= 0 ? '多头' : '空头';
    pairs.push([`${k}：${rationale[k]}`, `${DIM_Q[k]}（当前该维度偏向${side}，强度${strength(signed[k])}）`]);
  });
  const evidence = [];
  let id = 1;
  Object.keys(DIM_W).forEach((k) => {
    if (signed[k] === undefined) { evidence.push({ id: 'E' + (id++), t: k + '：数据未接入', src: DIM_SRC[k], when: '—', strength: '—', status: '未接入' }); return; }
    evidence.push({ id: 'E' + (id++), t: `${k}：${rationale[k]}`, src: DIM_SRC[k], when: '12-25', strength: strength(signed[k]), status: '模拟' });
  });
  const baseInval = direction === 'long' ? `日线跌破 ${fmtPrice(plan.stop)}（结构失效）` : direction === 'short' ? `日线站上 ${fmtPrice(plan.stop)}（结构失效）` : `方向明确后按统一计划设置失效价（当前参考 ${fmtPrice(plan.stop)}）`;
  const invalidations = [baseInval, missingFund ? '基本面数据接入后重新评估' : '交易所库存 / 基差趋势反转', '出现系统性宏观风险事件或政策突变'];
  const signals = { direction: v.dir === 'long' ? 'long' : 'short' };
  return {
    signed, dims, net, longScore: bullScore, shortScore: bearScore, direction,
    conclusion, conclusionNote, confidence, sufficiency, rationale, analysts, pairs, evidence, invalidations,
    plan, mismatch: direction !== 'neutral' && direction !== signals.direction,
    meta: { model: 'deepseek-reasoner（原型未接入真实 API，结果为规则推演演示）', version: 'analysis-v1.5', time: '2026-12-25 14:30（模拟）', snapshot: 'snap-20261225-1430' }
  };
}
