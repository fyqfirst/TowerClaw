/* TowerClaw V1.1 · market data (all mock) */
const V = [
  { code: 'RB', name: '螺纹钢', ex: '上期所', sector: '黑色', price: 3524, chgPct: 1.82, score: 86, dir: 'long', mult: 10, marginRate: 0.10, contract: 'RB2610', tags: ['趋势启动', '放量突破'] },
  { code: 'CU', name: '沪铜', ex: '上期所', sector: '有色', price: 74230, chgPct: 0.94, score: 82, dir: 'long', mult: 5, marginRate: 0.10, contract: 'CU2602', tags: ['趋势延续', '增仓上行'] },
  { code: 'I', name: '铁矿石', ex: '大商所', sector: '黑色', price: 798.5, chgPct: 2.31, score: 79, dir: 'long', mult: 100, marginRate: 0.12, contract: 'I2605', tags: ['放量突破'] },
  { code: 'SC', name: '原油', ex: '上期能源', sector: '能化', price: 546.2, chgPct: -1.64, score: 78, dir: 'short', mult: 1000, marginRate: 0.10, contract: 'SC2602', tags: ['趋势延续'] },
  { code: 'JM', name: '焦煤', ex: '大商所', sector: '黑色', price: 1348, chgPct: 1.12, score: 75, dir: 'long', mult: 60, marginRate: 0.12, contract: 'JM2605', tags: ['趋势启动'] },
  { code: 'SA', name: '纯碱', ex: '郑商所', sector: '能化', price: 1426, chgPct: -1.08, score: 73, dir: 'short', mult: 20, marginRate: 0.12, contract: 'SA2605', tags: ['趋势延续', '增仓下行'] },
  { code: 'MA', name: '甲醇', ex: '郑商所', sector: '能化', price: 2487, chgPct: -0.83, score: 71, dir: 'short', mult: 10, marginRate: 0.10, contract: 'MA2605', tags: ['趋势延续'] },
  { code: 'M', name: '豆粕', ex: '大商所', sector: '农产品', price: 3021, chgPct: 0.61, score: 70, dir: 'long', mult: 10, marginRate: 0.08, contract: 'M2605', tags: ['趋势启动'] },
  { code: 'AU', name: '沪金', ex: '上期所', sector: '贵金属', price: 618.4, chgPct: 0.56, score: 69, dir: 'long', mult: 1000, marginRate: 0.08, contract: 'AU2602', tags: ['趋势延续'] },
  { code: 'AG', name: '沪银', ex: '上期所', sector: '贵金属', price: 7812, chgPct: 0.37, score: 67, dir: 'long', mult: 15, marginRate: 0.09, contract: 'AG2602', tags: ['震荡偏强'] },
  { code: 'J', name: '焦炭', ex: '大商所', sector: '黑色', price: 2015, chgPct: 0.90, score: 66, dir: 'long', mult: 100, marginRate: 0.12, contract: 'J2605', tags: ['趋势启动'] },
  { code: 'TA', name: 'PTA', ex: '郑商所', sector: '能化', price: 5186, chgPct: -0.74, score: 65, dir: 'short', mult: 5, marginRate: 0.10, contract: 'TA2605', tags: ['趋势延续'] },
  { code: 'P', name: '棕榈油', ex: '大商所', sector: '农产品', price: 9246, chgPct: 1.05, score: 64, dir: 'long', mult: 10, marginRate: 0.09, contract: 'P2605', tags: ['放量突破'] },
  { code: 'HC', name: '热卷', ex: '上期所', sector: '黑色', price: 3688, chgPct: 1.24, score: 63, dir: 'long', mult: 10, marginRate: 0.10, contract: 'HC2610', tags: ['趋势延续'] },
  { code: 'SR', name: '白糖', ex: '郑商所', sector: '农产品', price: 6104, chgPct: 0.28, score: 62, dir: 'long', mult: 10, marginRate: 0.09, contract: 'SR2605', tags: ['震荡偏强'] },
  { code: 'AL', name: '沪铝', ex: '上期所', sector: '有色', price: 20480, chgPct: 0.42, score: 61, dir: 'long', mult: 5, marginRate: 0.10, contract: 'AL2602', tags: ['趋势启动'] },
  { code: 'FG', name: '玻璃', ex: '郑商所', sector: '能化', price: 1284, chgPct: -0.93, score: 60, dir: 'short', mult: 20, marginRate: 0.12, contract: 'FG2605', tags: ['趋势延续'] },
  { code: 'Y', name: '豆油', ex: '大商所', sector: '农产品', price: 7922, chgPct: 0.66, score: 59, dir: 'long', mult: 10, marginRate: 0.09, contract: 'Y2605', tags: ['趋势启动'] },
  { code: 'ZN', name: '沪锌', ex: '上期所', sector: '有色', price: 25130, chgPct: -0.35, score: 57, dir: 'short', mult: 5, marginRate: 0.10, contract: 'ZN2602', tags: ['震荡偏弱'] },
  { code: 'CF', name: '棉花', ex: '郑商所', sector: '农产品', price: 14265, chgPct: 0.21, score: 56, dir: 'long', mult: 5, marginRate: 0.09, contract: 'CF2605', tags: ['震荡偏强'] },
  { code: 'RU', name: '橡胶', ex: '上期所', sector: '能化', price: 17480, chgPct: 0.88, score: 55, dir: 'long', mult: 10, marginRate: 0.10, contract: 'RU2605', tags: ['趋势启动'] },
  { code: 'NI', name: '沪镍', ex: '上期所', sector: '有色', price: 127600, chgPct: -0.67, score: 54, dir: 'short', mult: 1, marginRate: 0.12, contract: 'NI2602', tags: ['高风险'] },
  { code: 'IF', name: '沪深300', ex: '中金所', sector: '金融', price: 3982.4, chgPct: 0.52, score: 53, dir: 'long', mult: 300, marginRate: 0.12, contract: 'IF2601', tags: ['震荡'] },
  { code: 'AP', name: '苹果', ex: '郑商所', sector: '农产品', price: 7860, chgPct: -0.44, score: 51, dir: 'short', mult: 10, marginRate: 0.10, contract: 'AP2605', tags: ['高风险'] },
  { code: 'LH', name: '生猪', ex: '大商所', sector: '农产品', price: 13920, chgPct: -0.52, score: 49, dir: 'short', mult: 16, marginRate: 0.12, contract: 'LH2605', tags: ['高风险'] },
  { code: 'T', name: '十债', ex: '中金所', sector: '金融', price: 106.35, chgPct: -0.08, score: 48, dir: 'short', mult: 10000, marginRate: 0.02, contract: 'T2603', tags: ['高风险'] }
];
V.forEach((v) => {
  const r = rngFor(v.code + '|base');
  v.chg = v.price * v.chgPct / 100;
  v.trend = Math.round(clamp(v.score + (r() * 24 - 12), 30, 98));
  v.oiChg = Number(((v.dir === 'long' ? 1 : -1) * (0.4 + r() * 6.5)).toFixed(2));
  v.vol = Math.round((2 + r() * 28) * 10) / 10;
  v.oi = Math.round((8 + r() * 90) * 10) / 10;
  if (Math.abs(v.chgPct) >= 1) v.tags = v.tags.concat(['异动']);
});
const byCode = {}; V.forEach((v) => { byCode[v.code] = v; });

const GLOBAL = [
  { g: '国际期货', name: 'LME 3M 铜', code: 'LME-CU', price: 9685, chgPct: 0.88, link: 'CU', ccy: 'USD/吨', unit: '3M 连续' },
  { g: '国际期货', name: 'COMEX 铜', code: 'HG', price: 4.42, chgPct: 0.74, link: 'CU', ccy: 'USD/磅', unit: '主力' },
  { g: '国际期货', name: 'WTI 原油', code: 'CL', price: 70.3, chgPct: -1.42, link: 'SC', ccy: 'USD/桶', unit: '主力' },
  { g: '国际期货', name: 'CBOT 大豆', code: 'ZS', price: 1024, chgPct: -0.61, link: 'M', ccy: '美分/蒲', unit: '主力' },
  { g: '国际期货', name: 'COMEX 黄金', code: 'GC', price: 2684, chgPct: 0.42, link: 'AU', ccy: 'USD/盎司', unit: '主力' },
  { g: '外汇', name: '美元指数', code: 'DXY', price: 106.8, chgPct: 0.31, link: 'CU', ccy: '指数', unit: '—' },
  { g: '外汇', name: '离岸人民币', code: 'USD/CNH', price: 7.284, chgPct: 0.12, link: 'CU', ccy: 'CNY', unit: '即期' },
  { g: '债券', name: '美债 10Y 收益率', code: 'US10Y', price: 4.42, chgPct: 0.90, link: 'IF', ccy: '%', unit: '收益率' },
  { g: '股指', name: '标普 500', code: 'SPX', price: 5982, chgPct: 0.26, link: 'IF', ccy: '点', unit: '指数' },
  { g: '股指', name: '沪深 300', code: 'IF', price: 3982.4, chgPct: 0.52, link: 'IF', ccy: 'CNY 点', unit: '指数' }
];
const LINKAGE = [
  { code: 'CU', pair: '沪铜 ↔ LME 3M 铜', ratio: '7.67', spread: '内盘升水 +0.8%', corr: '0.92', lead: '外盘领先约 1 日', dir: 'long' },
  { code: 'SC', pair: '原油 ↔ WTI', ratio: '7.77', spread: '内外价差 +1.2%', corr: '0.88', lead: '外盘同步', dir: 'short' },
  { code: 'M', pair: '豆粕 ↔ CBOT 大豆', ratio: '压榨折算', spread: '贴水 −0.6%', corr: '0.81', lead: '内盘滞后 1–2 日', dir: 'long' },
  { code: 'AU', pair: '沪金 ↔ COMEX 黄金', ratio: '汇率折算', spread: '内盘升水 +0.4%', corr: '0.95', lead: '基本同步', dir: 'long' },
  { code: 'I', pair: '铁矿石 ↔ SGX / 掉期', ratio: '折算', spread: '内外价差 +0.5%', corr: '0.79', lead: '外盘领先', dir: 'long' },
  { code: 'P', pair: '棕榈油 ↔ BMD 毛棕油', ratio: '汇率折算', spread: '贴水 −0.3%', corr: '0.86', lead: '内盘领先', dir: 'long' }
];
const byLinkCode = {}; LINKAGE.forEach((l) => { byLinkCode[l.code] = l; });

const EVENTS = [
  { time: '今日 21:30', name: '美国 11 月 PCE 物价指数', impact: '高', codes: ['AU', 'CU', 'IF', 'T'], note: '关注美元与利率路径' },
  { time: '明日 09:30', name: '中国 11 月 CPI / PPI', impact: '中', codes: ['RB', 'I', 'SA'], note: '关注 PPI 降幅是否收窄' },
  { time: '周六 02:00', name: '美联储 FOMC 利率决议', impact: '高', codes: ['AU', 'CU', 'IF', 'T'], note: '点阵图与措辞变化' },
  { time: '12-27', name: 'EIA 原油库存周报', impact: '中', codes: ['SC', 'MA', 'TA'], note: '关注去库持续性' }
];
const ALERTS = [
  { lv: 'info', t: '14:00', msg: '今晚 21:30 美国 PCE 数据公布，涉及 AU / CU / IF / T，建议控制隔夜仓位。' },
  { lv: 'info', t: '11:02', msg: 'SA2605 空单成交，止损 1476，风险预算占用 ¥522。' },
  { lv: 'danger', t: '09:45', msg: 'I2605 市价开仓被风控拦截：单手止损风险超单笔预算，且最小一手保证金过高。' },
  { lv: 'warn', t: '09:10', msg: '国际行情数据源为模拟 / 延迟状态，跨市场结论置信度已下调。' }
];
