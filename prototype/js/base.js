/* TowerClaw V1.1 · base: utils, config, state, icons, pages
   NOTE: 全部为高保真原型数据，均为模拟数据，非真实行情。 */
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
function hash(str) { let h = 2166136261; for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
function mulberry32(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const rngFor = (key) => mulberry32(hash(key));
function fmt(n, d) { if (d === undefined) d = 2; return Number(n).toLocaleString('zh-CN', { minimumFractionDigits: d, maximumFractionDigits: d }); }
function priceDigits(p) { if (Math.abs(p * 100 - Math.round(p * 100)) > 1e-6) return 2; if (Math.abs(p * 10 - Math.round(p * 10)) > 1e-6) return 1; return 0; }
const fmtPrice = (p) => fmt(p, priceDigits(p));
const pctStr = (n) => (n >= 0 ? '+' : '') + n.toFixed(2) + '%';
const signed = (n, d) => (n >= 0 ? '+' : '−') + fmt(Math.abs(n), d || 0);
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

const DEFAULT_CONFIG = {
  equity: 50000,
  riskBudgetPct: 1.6,
  stopPct: 1.8,
  maxMarginPct: 60,
  maxContracts: 6,
  maxTotalLots: 8,
  maxSingleLots: 3,
  sectorCapPct: 40,
  brokerBuffer: 0.03,
  feeRate: 0.0001,
  slippageRate: 0.0001
};

const state = {
  page: 'cockpit',
  variety: 'CU',
  aiVariety: 'CU',
  planVariety: 'RB',
  scannerView: 'all',
  scannerSector: '全部',
  query: '',
  sort: { key: 'score', dir: -1 },
  newsFilter: '全部',
  researchTf: '日线',
  tabs: { research: '行情技术', trade: 'plan', verify: 'risk', admin: 'sources' },
  emergency: false,
  watchlist: [],
  orders: null,
  positions: null,
  trades: null,
  auditLog: [],
  config: Object.assign({}, DEFAULT_CONFIG)
};

const PAGES = {
  cockpit: { title: '市场驾驶舱', crumb: '全球市场 · 热点异动 · AI 每日总结 · 风险预警' },
  scan: { title: '全市场扫描', crumb: '全品种主力合约 · 分层筛选 · 机会排名' },
  research: { title: '品种研究中心', crumb: '行情 · 技术 · 量仓 · 基本面 · 产业链 · 内外盘联动' },
  news: { title: '全球资讯与事件中心', crumb: '国内外资讯 · 事件研究 · 宏观政策 · 影响追踪' },
  ai: { title: 'AI 综合研判中心', crumb: '五层研究引擎 · 正反论证 · 证据追溯 · 失效条件' },
  trade: { title: '交易计划与模拟交易', crumb: '条件式计划 · 仓位引擎 · 观察池 · 模拟复盘' },
  verify: { title: '风控与策略验证', crumb: '风控规则 · 策略回测 · AI 预测评估 · 数据质量' },
  admin: { title: '系统管理中心', crumb: '数据源 · 模型 · 任务 · 成本 · 参数' }
};

const ICONS = {
  cockpit: '<path d="M4 13a8 8 0 1 1 16 0"/><path d="M12 13l4-4"/><circle cx="12" cy="13" r="1.4"/><path d="M4 19h16"/>',
  scan: '<path d="M4 6h16M4 12h16M4 18h10"/><circle cx="19" cy="18" r="2"/>',
  research: '<path d="M7 4v16M7 8h-3M7 14h-3M17 4v16M17 9h3M17 16h3"/><rect x="6" y="10" width="2" height="5"/><rect x="16" y="7" width="2" height="6"/>',
  news: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
  ai: '<path d="M12 3l1.8 4.6L18 9l-4.2 1.4L12 15l-1.8-4.6L6 9l4.2-1.4L12 3z"/><path d="M18 15l.9 2.3L21 18l-2.1.7L18 21l-.9-2.3L15 18l2.1-.7L18 15z"/>',
  trade: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V3h6v1M9 11h6M9 15h4"/>',
  verify: '<path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6l7-3z"/><path d="M9 12l2 2 4-4"/>',
  admin: '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="9" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="7" cy="18" r="2"/>'
};
function icon(name, size) {
  const s = size || 16;
  return `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] || ''}</svg>`;
}

const vMeta = (v) => ({ type: '模拟', status: '正常（模拟）', source: v.ex + ' 行情（模拟）', dataTime: '2026-12-25 14:32', updatedAt: '14:32:05', confidence: '高（模拟）' });
