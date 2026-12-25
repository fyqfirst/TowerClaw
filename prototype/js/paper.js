/* TowerClaw V1.1 · paper account, predictions, backtest, data sources (mock) */
const POSITIONS = [
  { code: 'RB', contract: 'RB2705', name: '螺纹钢', dir: 'long', lots: 1, open: 3480, price: 3524, mult: 10, stop: 3418 },
  { code: 'M', contract: 'M2705', name: '豆粕', dir: 'long', lots: 1, open: 2990, price: 3021, mult: 10, stop: 2936 },
  { code: 'SA', contract: 'SA2705', name: '纯碱', dir: 'short', lots: 1, open: 1450, price: 1426, mult: 20, stop: 1476 },
  { code: 'HC', contract: 'HC2705', name: '热卷', dir: 'long', lots: 1, open: 3650, price: 3688, mult: 10, stop: 3584 }
];
const ORDERS_INIT = [
  { time: '14:12', code: 'RB', name: '螺纹钢', dir: 'buy', type: '条件单', lots: 1, price: 3518, status: '已触发', note: '回调企稳入场', fee: 7 },
  { time: '13:55', code: 'CU', name: '沪铜', dir: 'buy', type: '条件单', lots: 1, price: 73750, status: '监控中', note: '等待回踩确认', fee: 0 },
  { time: '11:02', code: 'SA', name: '纯碱', dir: 'sell', type: '限价', lots: 1, price: 1450, status: '已成交', note: '破位做空', fee: 8 },
  { time: '10:30', code: 'SC', name: '原油', dir: 'sell', type: '条件单', lots: 1, price: 551.0, status: '已撤销', note: '资金不足自动拦截', fee: 0 },
  { time: '09:45', code: 'I', name: '铁矿石', dir: 'buy', type: '市价', lots: 1, price: 798.5, status: '被风控拦截', note: '单手风险超预算', fee: 0 }
];
state.orders = ORDERS_INIT.slice();
const TRADES = [
  { date: '12-25', code: 'RB', name: '螺纹钢', dir: 'long', lots: 1, open: 3440, close: 3502, pnl: 620 },
  { date: '12-25', code: 'MA', name: '甲醇', dir: 'short', lots: 1, open: 2530, close: 2487, pnl: 430 },
  { date: '12-24', code: 'M', name: '豆粕', dir: 'long', lots: 1, open: 2960, close: 2931, pnl: -290 },
  { date: '12-23', code: 'SA', name: '纯碱', dir: 'short', lots: 1, open: 1408, close: 1432, pnl: -480 },
  { date: '12-22', code: 'P', name: '棕榈油', dir: 'long', lots: 1, open: 9080, close: 9205, pnl: 1250 },
  { date: '12-20', code: 'SR', name: '白糖', dir: 'long', lots: 1, open: 6060, close: 6110, pnl: 500 },
  { date: '12-19', code: 'HC', name: '热卷', dir: 'long', lots: 1, open: 3620, close: 3602, pnl: -180 }
];
state.positions = POSITIONS.map((p) => Object.assign({}, p));
state.trades = TRADES.map((t) => Object.assign({}, t));
const REVIEWS = [
  { code: 'RB', date: '12-22', reason: '日线突破 + 增仓', source: 'AI 综合研判', dev: '按计划入场，无偏差', result: '止盈 +620' },
  { code: 'MA', date: '12-18', reason: '空头趋势延续', source: 'AI 综合研判', dev: '入场偏早 0.4%', result: '止盈 +430' },
  { code: 'M', date: '12-16', reason: '基本面偏多', source: 'AI 综合研判', dev: '按计划入场', result: '止损 −290' },
  { code: 'SA', date: '12-15', reason: '破位做空', source: '量化初筛', dev: '追空 0.6%', result: '止损 −480' },
  { code: 'P', date: '12-12', reason: '政策预期 + 放量', source: 'AI 综合研判', dev: '按计划分批止盈', result: '止盈 +1250' },
  { code: 'SR', date: '12-10', reason: '干旱减产预期', source: '资讯事件', dev: '按计划入场', result: '止盈 +500' },
  { code: 'HC', date: '12-08', reason: '黑色联动做多', source: '跨市场联动', dev: '跟随螺纹钢，逻辑偏弱', result: '止损 −180' }
];
const EQUITY_PTS = (function () {
  const r = rngFor('equity'); const pts = []; let v = 50000;
  for (let i = 0; i < 70; i++) { const t = i / 69, target = 50000 + 3460 * t; v = v * 0.6 + target * 0.4 + (r() - 0.5) * 420; if (i >= 38 && i <= 46) v -= (i - 38) * 95; pts.push(v); }
  pts[pts.length - 1] = 53460; return pts;
})();

const PREDICTIONS = [
  { date: '12-24', code: 'CU', name: '沪铜', dir: 'long', horizon: '3–10 天', conf: '中高', entry: 73500, actual: 74230, status: '已验证', correct: true, note: '回踩未破，延续上行' },
  { date: '12-22', code: 'RB', name: '螺纹钢', dir: 'long', horizon: '3–10 天', conf: '中高', entry: 3440, actual: 3524, status: '已验证', correct: true, note: '突破确认，趋势启动' },
  { date: '12-20', code: 'SA', name: '纯碱', dir: 'short', horizon: '3–10 天', conf: '中', entry: 1440, actual: 1426, status: '已验证', correct: true, note: '破位下行' },
  { date: '12-18', code: 'M', name: '豆粕', dir: 'long', horizon: '3–10 天', conf: '中', entry: 2995, actual: 3021, status: '已验证', correct: true, note: '温和上行' },
  { date: '12-17', code: 'MA', name: '甲醇', dir: 'long', horizon: '3–10 天', conf: '中', entry: 2520, actual: 2487, status: '已验证', correct: false, note: '判断偏差，已止损' },
  { date: '12-15', code: 'P', name: '棕榈油', dir: 'long', horizon: '3–10 天', conf: '中', entry: 9080, actual: 9246, status: '已验证', correct: true, note: '政策预期推动' },
  { date: '12-25', code: 'CU', name: '沪铜', dir: 'long', horizon: '3–10 天', conf: '中高', entry: 74230, actual: null, status: '评估中', correct: null, note: '预测快照已保存' },
  { date: '12-25', code: 'RB', name: '螺纹钢', dir: 'long', horizon: '3–10 天', conf: '中高', entry: 3524, actual: null, status: '评估中', correct: null, note: '预测快照已保存' }
];

const BACKTEST = {
  config: { breed: 'RB 螺纹钢', tf: '日线', strategy: '趋势突破 + 量仓确认', inSample: '2021-01 ~ 2024-06', outSample: '2024-07 ~ 2026-12', fee: '0.01%', slip: '0.01%', roll: '主力连续（复权）', data: '合成行情（模拟）' },
  metrics: [['总收益', '+38.6%'], ['年化', '+11.2%'], ['胜率', '46.8%'], ['盈亏比', '2.1'], ['最大回撤', '−12.4%'], ['夏普', '1.32'], ['交易次数', '142']],
  inSample: [['收益', '+27.1%'], ['最大回撤', '−9.8%'], ['夏普', '1.41']],
  outSample: [['收益', '+11.5%'], ['最大回撤', '−12.4%'], ['夏普', '1.24']],
  guards: ['仅使用当时可获取数据（point-in-time）', '公告 / 数据按原始发布时间对齐', '主力换月使用复权连续合约', '不使用未来函数']
};

const DATA_SOURCES = [
  { name: '国内期货行情（CTP 接口规划 · 示例源）', type: '行情', status: '模拟', delay: '< 1s（示例）', cover: '26 主力', updated: '14:32:05', conf: '高（模拟）' },
  { name: '国际期货行情（示例源）', type: '行情', status: '模拟', delay: '延迟（示例）', cover: '10 标的', updated: '14:30:00', conf: '中（模拟）' },
  { name: '交易所库存 / 仓单（示例口径）', type: '基本面', status: '模拟', delay: '日频（示例）', cover: '8 品种', updated: '12-24 收盘', conf: '高（模拟）' },
  { name: '全球资讯（示例内容）', type: '资讯', status: '模拟', delay: '< 5min（示例）', cover: '11 条', updated: '14:20', conf: '中（模拟）' },
  { name: '宏观数据（示例源）', type: '宏观', status: '模拟', delay: '日频（示例）', cover: '—', updated: '12-24', conf: '中（模拟）' },
  { name: '产业链付费数据', type: '产业', status: '未接入', delay: '—', cover: 'V2', updated: '—', conf: '—' },
  { name: '模型 API（DeepSeek）', type: 'AI', status: '未接入', delay: '—', cover: '原型规则推演', updated: '—', conf: '—' }
];
