/* TowerClaw · AI Futures Terminal — prototype app (mock data, no backend) */
(function () {
  'use strict';

  /* ============ utils ============ */
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  function hash(str) {
    let h = 2166136261;
    for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
    return h >>> 0;
  }
  function mulberry32(a) {
    return function () {
      a |= 0; a = a + 0x6D2B79F5 | 0;
      let t = Math.imul(a ^ a >>> 15, 1 | a);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }
  const rngFor = (key) => mulberry32(hash(key));
  function fmt(n, d) { if (d === undefined) d = 2; return Number(n).toLocaleString('zh-CN', { minimumFractionDigits: d, maximumFractionDigits: d }); }
  function priceDigits(p) {
    if (Math.abs(p * 100 - Math.round(p * 100)) > 1e-6) return 2;
    if (Math.abs(p * 10 - Math.round(p * 10)) > 1e-6) return 1;
    return 0;
  }
  const fmtPrice = (p) => fmt(p, priceDigits(p));
  const pctStr = (n) => (n >= 0 ? '+' : '') + n.toFixed(2) + '%';
  const signed = (n, d) => (n >= 0 ? '+' : '−') + fmt(Math.abs(n), d || 0);

  /* ============ data ============ */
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
  const byCode = {};
  V.forEach((v) => { byCode[v.code] = v; });

  const CURATED = {
    CU: {
      dims: { '技术': 90, '资金': 86, '基本面': 80, '资讯': 72, '宏观': 66, '跨市场': 76 },
      longScore: 82, shortScore: 34, confidence: '中高',
      conclusion: '支持原判断',
      conclusionNote: '宏观与资讯维度偏弱，置信度由「高」下调至「中高」；建议等待回踩确认后再执行。',
      analysts: [
        { k: '行情分析', s: 90, t: '日线突破 73,800 关键阻力，MA5/10/20 多头排列，量能同步放大；60 分钟级别回踩不破，结构偏多。' },
        { k: '资金分析', s: 86, t: '持仓量连续 3 日增加 6.8%，价涨仓增，资金偏多；需防短线成交集中度过热带来的回撤。' },
        { k: '基本面', s: 80, t: '交易所铜库存连续三周去库，现货升水走强；冶炼加工费低位，供应端偏紧支撑价格。' },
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
        ['上期所铜库存周报', '交易所公开数据', '12-24'],
        ['LME 3M 铜价与升贴水', '海外行情', '12-25'],
        ['现货铜升水报价', '产业链公开口径', '12-25'],
        ['美联储会议纪要', '宏观资讯', '12-24']
      ]
    }
  };

  function analysisFor(v) {
    const c = CURATED[v.code];
    if (c) return Object.assign({ longScore: v.dir === 'long' ? v.score : c.longScore, shortScore: v.dir === 'short' ? v.score : c.shortScore }, c, { curated: true });
    const r = rngFor(v.code + '|an');
    const base = v.score;
    const mk = () => Math.round(clamp(base + (r() * 36 - 18), 26, 96));
    const dims = { '技术': mk(), '资金': mk(), '基本面': mk(), '资讯': mk(), '宏观': mk(), '跨市场': mk() };
    const isLong = v.dir === 'long';
    const ls = isLong ? v.score : Math.round(clamp((100 - v.score) * 0.42 + r() * 14, 14, 46));
    const ss = isLong ? Math.round(clamp((100 - v.score) * 0.42 + r() * 14, 14, 46)) : v.score;
    const side = isLong ? '多头' : '空头';
    const weak = Math.min(...Object.values(dims)) < 58;
    return {
      dims, longScore: ls, shortScore: ss,
      confidence: weak ? '中' : (base >= 78 ? '中高' : '中'),
      conclusion: weak ? '降低置信度' : '支持原判断',
      conclusionNote: weak
        ? '部分维度证据偏弱，置信度下调，等待更多确认信号再执行。'
        : '多维证据基本一致，结构清晰，按条件式计划观察触发。',
      analysts: [
        { k: '行情分析', s: dims['技术'], t: `日线结构维持${side}格局，趋势强度 ${v.trend}，${isLong ? '均线多头排列，关注前高突破' : '均线空头排列，关注前低跌破'}。` },
        { k: '资金分析', s: dims['资金'], t: `持仓变化 ${pctStr(v.oiChg)}，成交活跃度 ${v.vol} 万手，${v.oiChg >= 0 ? '资金偏多' : '资金偏空'}。` },
        { k: '基本面', s: dims['基本面'], t: `${v.name}相关交易所库存与仓单处于季节性${isLong ? '去库' : '累库'}阶段，供需边际${isLong ? '改善' : '走弱'}。` },
        { k: '国际资讯', s: dims['资讯'], t: `海外同类品种与相关信息${isLong ? '偏强' : '偏弱'}，消息面影响以中短期为主。` },
        { k: '宏观分析', s: dims['宏观'], t: '美元与利率路径带来扰动，风险偏好中性，需跟踪宏观数据发布。' },
        { k: '跨市场', s: dims['跨市场'], t: `内外盘${isLong ? '联动向上' : '联动向下'}，需防背离修复带来的回撤。` }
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
        [`${v.name}交易所库存 / 仓单`, '交易所公开数据', '12-24'],
        [`${v.contract} 行情与持仓`, '国内行情', '12-25'],
        [`${v.name}现货 / 基差`, '产业链公开口径', '12-25'],
        ['宏观与海外资讯', '全球资讯中心', '12-24']
      ]
    };
  }

  const NEWS = [
    { t: '14:20', d: '12-25', src: '路透', region: '海外', cat: '产业', title: '智利铜矿工会达成薪资协议，供应扰动担忧缓解', sum: 'Codelco 与工会达成初步协议，罢工风险下降，海外铜价短线承压。', codes: ['CU', 'AL'], dir: 'down', impact: '中', horizon: '1–3 天', type: '事实', conf: 92, merged: 3 },
    { t: '13:45', d: '12-25', src: '上期所', region: '国内', cat: '数据', title: '上期所铜库存连续三周下降，单周去库 1.2 万吨', sum: '交易所库存降至 4.8 万吨，现货升水走强，支撑铜价。', codes: ['CU'], dir: 'up', impact: '中', horizon: '1–2 周', type: '事实', conf: 98, merged: 1 },
    { t: '11:30', d: '12-25', src: '证券时报', region: '国内', cat: '宏观', title: '国内 11 月 PMI 超预期回升，黑色系情绪回暖', sum: '制造业 PMI 重回扩张区间，基建需求预期改善，利好黑色系。', codes: ['RB', 'I', 'J', 'HC'], dir: 'up', impact: '高', horizon: '3–10 天', type: '事实', conf: 95, merged: 2 },
    { t: '10:15', d: '12-25', src: '彭博', region: '海外', cat: '宏观', title: '美联储会议纪要偏鹰，美元指数走强', sum: '纪要显示降息节奏或放缓，美元反弹，压制有色与贵金属。', codes: ['CU', 'AU', 'AG', 'IF'], dir: 'down', impact: '高', horizon: '1–2 周', type: '事实', conf: 93, merged: 4 },
    { t: '09:50', d: '12-25', src: 'OPEC 月报', region: '海外', cat: '产业', title: 'OPEC+ 维持减产计划，国际油价反弹', sum: '减产执行率维持高位，原油反弹带动能化情绪修复。', codes: ['SC', 'P', 'MA', 'TA'], dir: 'up', impact: '中', horizon: '3–10 天', type: '事实', conf: 90, merged: 1 },
    { t: '09:20', d: '12-25', src: 'USDA', region: '海外', cat: '数据', title: 'USDA 下调美豆出口预估，CBOT 大豆收跌', sum: '出口预期下调，豆类承压，拖累豆粕、豆油。', codes: ['M', 'Y', 'P'], dir: 'down', impact: '中', horizon: '1–2 周', type: '事实', conf: 94, merged: 1 },
    { t: '08:40', d: '12-25', src: '行业资讯', region: '海外', cat: '地缘', title: '红海航运扰动升级，欧线运价上行', sum: '航线绕行推升运费，能化及集运成本抬升；消息尚待进一步确认。', codes: ['SC', 'TA', 'MA'], dir: 'up', impact: '中', horizon: '1–3 天', type: '传闻', conf: 55, merged: 2 },
    { t: '08:10', d: '12-25', src: '郑商所', region: '国内', cat: '产业', title: '部分产区干旱，白糖产量预期下调', sum: '主产区降雨偏少，机构下调新榨季产量预估，短期偏多。', codes: ['SR'], dir: 'up', impact: '低', horizon: '2–4 周', type: '观点', conf: 68, merged: 1 },
    { t: '07:55', d: '12-25', src: '交易所公告', region: '国内', cat: '政策', title: '交易所调整螺纹钢部分合约保证金比例', sum: '临近交割月合约保证金比例上调，短期资金成本上升。', codes: ['RB', 'HC'], dir: 'down', impact: '低', horizon: '1 周', type: '事实', conf: 99, merged: 1 },
    { t: '07:30', d: '12-25', src: '路透', region: '海外', cat: '政策', title: '印尼计划提高棕榈油出口关税', sum: '出口关税上调预期推升棕榈油价格，关注政策落地节奏。', codes: ['P', 'Y'], dir: 'up', impact: '中', horizon: '2–4 周', type: '观点', conf: 72, merged: 1 },
    { t: '07:00', d: '12-25', src: '国家统计局', region: '国内', cat: '数据', title: '今日 09:30 将公布 11 月 CPI / PPI 数据', sum: '市场预期 PPI 降幅收窄，关注对黑色、能化的情绪影响。', codes: ['RB', 'I', 'SA'], dir: 'flat', impact: '中', horizon: '事件日', type: '事实', conf: 99, merged: 1 }
  ];

  const EVENTS = [
    { time: '今日 21:30', name: '美国 11 月 PCE 物价指数', impact: '高', codes: ['AU', 'CU', 'IF', 'T'], note: '关注美元与利率路径' },
    { time: '明日 09:30', name: '中国 11 月 CPI / PPI', impact: '中', codes: ['RB', 'I', 'SA'], note: '关注 PPI 降幅是否收窄' },
    { time: '周六 02:00', name: '美联储 FOMC 利率决议', impact: '高', codes: ['AU', 'CU', 'IF', 'T'], note: '点阵图与措辞变化' },
    { time: '12-27', name: 'EIA 原油库存周报', impact: '中', codes: ['SC', 'MA', 'TA'], note: '关注去库持续性' }
  ];

  const POSITIONS = [
    { code: 'RB', contract: 'RB2610', name: '螺纹钢', dir: 'long', lots: 1, open: 3480, price: 3524, mult: 10, stop: 3420 },
    { code: 'M', contract: 'M2605', name: '豆粕', dir: 'long', lots: 1, open: 2990, price: 3021, mult: 10, stop: 2948 },
    { code: 'SA', contract: 'SA2605', name: '纯碱', dir: 'short', lots: 1, open: 1450, price: 1426, mult: 20, stop: 1478 },
    { code: 'HC', contract: 'HC2610', name: '热卷', dir: 'long', lots: 1, open: 3650, price: 3688, mult: 10, stop: 3595 }
  ];

  const ORDERS = [
    { time: '14:12', code: 'RB', name: '螺纹钢', dir: 'buy', type: '条件单', lots: 1, price: 3518, status: '已触发', note: '回调企稳入场' },
    { time: '13:55', code: 'CU', name: '沪铜', dir: 'buy', type: '条件单', lots: 1, price: 73750, status: '监控中', note: '等待回踩确认' },
    { time: '11:02', code: 'SA', name: '纯碱', dir: 'sell', type: '限价', lots: 1, price: 1450, status: '已成交', note: '破位做空' },
    { time: '10:30', code: 'SC', name: '原油', dir: 'sell', type: '条件单', lots: 1, price: 551.0, status: '已撤销', note: '资金不足自动拦截' },
    { time: '09:45', code: 'I', name: '铁矿石', dir: 'buy', type: '市价', lots: 1, price: 798.5, status: '被风控拦截', note: '单手风险超预算' }
  ];

  const TRADES = [
    { code: 'RB', name: '螺纹钢', dir: 'long', lots: 1, open: 3440, close: 3502, pnl: 620 },
    { code: 'MA', name: '甲醇', dir: 'short', lots: 1, open: 2530, close: 2487, pnl: 430 },
    { code: 'M', name: '豆粕', dir: 'long', lots: 1, open: 2960, close: 2931, pnl: -290 },
    { code: 'SA', name: '纯碱', dir: 'short', lots: 1, open: 1408, close: 1432, pnl: -480 },
    { code: 'P', name: '棕榈油', dir: 'long', lots: 1, open: 9080, close: 9205, pnl: 1250 },
    { code: 'SR', name: '白糖', dir: 'long', lots: 1, open: 6060, close: 6110, pnl: 500 },
    { code: 'HC', name: '热卷', dir: 'long', lots: 1, open: 3620, close: 3602, pnl: -180 }
  ];

  const EQUITY = 50000;
  const RISK_BUDGET = 800;
  const MAX_MARGIN_RATIO = 0.60;
  const STOP_PCT = 0.015;

  function posPnl(p) { return (p.dir === 'long' ? (p.price - p.open) : (p.open - p.price)) * p.mult * p.lots; }
  function planFor(v) {
    const contractValue = v.price * v.mult;
    const margin = contractValue * v.marginRate;
    const riskPerLot = contractValue * STOP_PCT;
    const lots = Math.floor(RISK_BUDGET / riskPerLot);
    const marginRatio = margin / EQUITY;
    const pass = lots >= 1 && marginRatio <= MAX_MARGIN_RATIO;
    return { contractValue, margin, riskPerLot, lots, marginRatio, pass };
  }

  const EQUITY_PTS = (function () {
    const r = rngFor('equity');
    const pts = []; let v = 50000;
    for (let i = 0; i < 70; i++) {
      const t = i / 69;
      const target = 50000 + 1742 * t;
      v = v * 0.6 + target * 0.4 + (r() - 0.5) * 420;
      if (i >= 38 && i <= 46) v -= (i - 38) * 95;
      pts.push(v);
    }
    pts[pts.length - 1] = 51742;
    return pts;
  })();

  const RULES = [
    { name: '单笔最大亏损', cur: '¥440', lim: '≤ ¥800', status: 'ok' },
    { name: '当日最大亏损', cur: '+¥1,240', lim: '≥ −¥1,000', status: 'ok' },
    { name: '累计最大回撤', cur: '−1.8%', lim: '≥ −8%', status: 'ok' },
    { name: '最大持仓数量', cur: '4 手', lim: '≤ 6 手', status: 'ok' },
    { name: '保证金占用', cur: '26.4%', lim: '≤ 60%', status: 'ok' },
    { name: '产业链同向集中度', cur: '黑色多头 38%', lim: '≤ 40%', status: 'warn' },
    { name: '连续亏损暂停', cur: '0 次', lim: '3 次暂停', status: 'ok' },
    { name: '最小一手风险校验', cur: '已启用', lim: '超限则排除', status: 'ok' },
    { name: '行情异常禁开仓', cur: '数据正常', lim: '异常即禁新开', status: 'ok' },
    { name: '人工紧急停止', cur: '待命', lim: '随时可用', status: 'ok' }
  ];

  const ALERTS = [
    { lv: 'warn', t: '14:25', msg: '黑色系多头同向集中度 38%，接近上限 40%，新开仓将自动拦截。' },
    { lv: 'info', t: '14:00', msg: '今晚 21:30 美国 PCE 数据公布，涉及 AU / CU / IF / T，建议控制隔夜仓位。' },
    { lv: 'info', t: '11:02', msg: 'SA2605 空单成交，止损 1478，风险预算占用 ¥480。' },
    { lv: 'danger', t: '09:45', msg: 'I2605 市价开仓被风控拦截：单手止损风险 ¥1,198 超单笔预算 ¥800。' }
  ];

  /* ============ state ============ */
  const state = {
    page: 'overview',
    variety: 'CU',
    aiVariety: 'CU',
    planVariety: 'RB',
    detailTab: '技术面',
    detailTf: '日线',
    scannerView: 'all',
    scannerSector: '全部',
    query: '',
    sort: { key: 'score', dir: -1 },
    newsFilter: '全部',
    emergency: false
  };

  const PAGES = {
    overview: { title: '市场总览', crumb: '全球市场状态 · 热点 · 预警' },
    scan: { title: '全品种扫描', crumb: '全市场主力合约 · 分层筛选' },
    detail: { title: '品种详情', crumb: '行情 · 持仓 · 基本面 · 资讯' },
    news: { title: '全球资讯中心', crumb: '国内外资讯 · 事件 · 宏观' },
    ai: { title: 'AI 综合研判', crumb: '多视角证据 · 正反论证 · 结论' },
    plan: { title: '交易计划', crumb: '条件式计划 · 仓位 · 风控校验' },
    paper: { title: '模拟交易', crumb: '持仓 · 订单 · 资金曲线' },
    risk: { title: '风控中心', crumb: '风险敞口 · 规则 · 预警' },
    chain: { title: '产业链分析', crumb: 'V2 规划' },
    backtest: { title: '策略回测', crumb: 'V2 规划' },
    admin: { title: '系统管理', crumb: '数据源 · 模型 · 任务 · 成本' }
  };

  const ICONS = {
    overview: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    scan: '<path d="M4 6h16M4 12h16M4 18h10"/><circle cx="19" cy="18" r="2"/>',
    detail: '<path d="M7 4v16M7 8h-3M7 14h-3M17 4v16M17 9h3M17 16h3"/><rect x="6" y="10" width="2" height="5"/><rect x="16" y="7" width="2" height="6"/>',
    news: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
    ai: '<path d="M12 3l1.8 4.6L18 9l-4.2 1.4L12 15l-1.8-4.6L6 9l4.2-1.4L12 3z"/><path d="M18 15l.9 2.3L21 18l-2.1.7L18 21l-.9-2.3L15 18l2.1-.7L18 15z"/>',
    plan: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V3h6v1M9 11h6M9 15h4"/>',
    paper: '<path d="M4 17l5-5 4 3 7-8"/><path d="M4 21h16"/>',
    risk: '<path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6l7-3z"/><path d="M9 12l2 2 4-4"/>',
    chain: '<circle cx="6" cy="6" r="2.2"/><circle cx="18" cy="7" r="2.2"/><circle cx="12" cy="18" r="2.2"/><path d="M7.5 7.5l3 8M16.5 8.7l-3 7.2"/>',
    backtest: '<path d="M4 12a8 8 0 1 0 8-8"/><path d="M4 4v4h4"/><path d="M12 8v4l3 2"/>',
    admin: '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="9" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="7" cy="18" r="2"/>'
  };
  function icon(name, size) {
    const s = size || 16;
    return `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] || ''}</svg>`;
  }

  /* ============ charts ============ */
  function ma(closes, period) {
    const out = []; let sum = 0;
    for (let i = 0; i < closes.length; i++) {
      sum += closes[i];
      if (i >= period) sum -= closes[i - period];
      out.push(i >= period - 1 ? sum / period : null);
    }
    return out;
  }
  function buildChart(key, n, endPrice, bias) {
    const r = rngFor(key);
    const c = []; let p = endPrice * (0.9 + r() * 0.05);
    for (let i = 0; i < n; i++) {
      const o = p;
      const range = endPrice * (0.004 + r() * 0.012);
      const ch = (r() - 0.5) * 2 * range + p * (bias > 0 ? 0.0016 : -0.0016);
      const cl = o + ch;
      const hi = Math.max(o, cl) + r() * range * 0.7;
      const lo = Math.min(o, cl) - r() * range * 0.7;
      c.push({ o, h: hi, l: lo, c: cl, v: Math.round((0.35 + r() * 0.9) * 1000) });
      p = cl;
    }
    const scale = endPrice / c[c.length - 1].c;
    c.forEach((k) => { k.o *= scale; k.h *= scale; k.l *= scale; k.c *= scale; });
    return c;
  }
  function candlestickSVG(v, tf) {
    const cfg = tf === '60分' ? { n: 48, k: '60' } : tf === '周线' ? { n: 40, k: 'w' } : { n: 64, k: 'd' };
    const n = cfg.n, bias = v.dir === 'long' ? 1 : -1;
    const c = buildChart(v.code + '|' + cfg.k, n, v.price, bias);
    const closes = c.map((x) => x.c);
    const m5 = ma(closes, 5), m10 = ma(closes, 10), m20 = ma(closes, 20);
    const W = 820, H = 320, padL = 6, padR = 56, top = 10, pBot = 214, vTop = 236, vBot = 286, xLabelY = 306;
    const plotW = W - padL - padR;
    let lo = Infinity, hi = -Infinity;
    c.forEach((x) => { lo = Math.min(lo, x.l); hi = Math.max(hi, x.h); });
    [m5, m10, m20].forEach((arr) => arr.forEach((val) => { if (val != null) { lo = Math.min(lo, val); hi = Math.max(hi, val); } }));
    const pad = (hi - lo) * 0.06; lo -= pad; hi += pad;
    const yOf = (p) => top + (hi - p) / (hi - lo) * (pBot - top);
    const step = plotW / n;
    const bw = Math.max(2, step * 0.62);
    const maxV = Math.max(...c.map((x) => x.v));
    let g = '';
    for (let gi = 0; gi <= 4; gi++) {
      const val = hi - (hi - lo) * gi / 4;
      const y = yOf(val);
      g += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="#1a2433" stroke-width="1"/>`;
      g += `<text x="${W - padR + 6}" y="${(y + 3.5).toFixed(1)}" fill="#61708a" font-size="10">${fmt(val, priceDigits(v.price))}</text>`;
    }
    g += `<line x1="${padL}" y1="${vBot}" x2="${W - padR}" y2="${vBot}" stroke="#1a2433" stroke-width="1"/>`;
    let candlesSvg = '', volSvg = '';
    c.forEach((x, i) => {
      const xc = padL + step * (i + 0.5);
      const up = x.c >= x.o;
      const col = up ? '#ef5350' : '#22b573';
      const yO = yOf(x.o), yC = yOf(x.c), yH = yOf(x.h), yL = yOf(x.l);
      const yTop = Math.min(yO, yC), h = Math.max(1, Math.abs(yC - yO));
      candlesSvg += `<line x1="${xc.toFixed(1)}" y1="${yH.toFixed(1)}" x2="${xc.toFixed(1)}" y2="${yL.toFixed(1)}" stroke="${col}" stroke-width="1"/>`;
      candlesSvg += `<rect x="${(xc - bw / 2).toFixed(1)}" y="${yTop.toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" fill="${col}" rx="0.5"/>`;
      const vh = (x.v / maxV) * (vBot - vTop);
      volSvg += `<rect x="${(xc - bw / 2).toFixed(1)}" y="${(vBot - vh).toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1, vh).toFixed(1)}" fill="${col}" opacity="0.55"/>`;
    });
    function line(arr, col) {
      let d = '', started = false;
      arr.forEach((val, i) => {
        if (val == null) return;
        const xc = padL + step * (i + 0.5), y = yOf(val);
        d += (started ? 'L' : 'M') + xc.toFixed(1) + ' ' + y.toFixed(1) + ' ';
        started = true;
      });
      return d ? `<path d="${d}" fill="none" stroke="${col}" stroke-width="1.2" opacity="0.9"/>` : '';
    }
    const maSvg = line(m5, '#e0b15b') + line(m10, '#4d8dff') + line(m20, '#8b7bf0');
    let xl = '';
    for (let k = 0; k <= 4; k++) {
      const i = Math.round((n - 1) * k / 4);
      const xc = padL + step * (i + 0.5);
      const d = new Date(2026, 11, 25); d.setDate(d.getDate() - (n - 1 - i) * (tf === '周线' ? 7 : 1));
      const lbl = `${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
      xl += `<text x="${xc.toFixed(1)}" y="${xLabelY}" fill="#61708a" font-size="10" text-anchor="middle">${lbl}</text>`;
    }
    return `<svg viewBox="0 0 ${W} ${H}" class="chart-svg">${g}${volSvg}${candlesSvg}${maSvg}${xl}</svg>`;
  }
  function equitySVG() {
    const pts = EQUITY_PTS, W = 760, H = 220, padL = 6, padR = 54, top = 12, bot = 190;
    const mn = Math.min(...pts), mx = Math.max(...pts), pd = (mx - mn) * 0.1 || 1;
    const lo = mn - pd, hi = mx + pd;
    const xOf = (i) => padL + (W - padL - padR) * (i / (pts.length - 1));
    const yOf = (v) => top + (hi - v) / (hi - lo) * (bot - top);
    let d = '';
    pts.forEach((v, i) => { d += (i ? 'L' : 'M') + xOf(i).toFixed(1) + ' ' + yOf(v).toFixed(1) + ' '; });
    const area = d + `L${xOf(pts.length - 1).toFixed(1)} ${bot} L${padL} ${bot} Z`;
    let g = '';
    for (let k = 0; k <= 4; k++) {
      const val = hi - (hi - lo) * k / 4, y = yOf(val);
      g += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="#1a2433"/>`;
      g += `<text x="${W - padR + 6}" y="${(y + 3).toFixed(1)}" fill="#61708a" font-size="10">${(val / 1000).toFixed(1)}k</text>`;
    }
    return `<svg viewBox="0 0 ${W} ${H}" class="chart-svg"><defs><linearGradient id="eqg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#4d8dff" stop-opacity="0.28"/><stop offset="1" stop-color="#4d8dff" stop-opacity="0"/></linearGradient></defs>${g}<path d="${area}" fill="url(#eqg)"/><path d="${d}" fill="none" stroke="#4d8dff" stroke-width="1.8"/></svg>`;
  }
  function oiSVG(v) {
    const r = rngFor(v.code + '|oi');
    const n = 24, bars = []; let val = 100;
    for (let i = 0; i < n; i++) { val += (r() - 0.5) * 16 + (v.dir === 'long' ? 0.9 : -0.9); bars.push(Math.max(45, val)); }
    const W = 520, H = 120, padL = 4, padB = 16, padT = 8;
    const mx = Math.max(...bars), mn = Math.min(...bars);
    const step = (W - padL - 6) / n;
    let s = '';
    bars.forEach((b, i) => {
      const h = (b - mn * 0.85) / (mx - mn * 0.85) * (H - padB - padT);
      const x = padL + step * i, y = H - padB - h;
      const up = i === 0 ? true : bars[i] >= bars[i - 1];
      s += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${(step * 0.62).toFixed(1)}" height="${h.toFixed(1)}" fill="${up ? '#ef5350' : '#22b573'}" opacity="0.7" rx="1"/>`;
    });
    return `<svg viewBox="0 0 ${W} ${H}" class="chart-svg">${s}</svg>`;
  }

  /* ============ small components ============ */
  const dirPill = (dir, text) => `<span class="pill ${dir === 'long' ? 'pill-up' : 'pill-down'}">${text || (dir === 'long' ? '多头' : '空头')}</span>`;
  const scoreBar = (score, dir, w) => `<div class="score-cell"><div class="bar ${dir === 'long' ? 'up' : 'down'}" style="width:${w || 52}px"><i style="width:${score}%"></i></div><b>${score}</b></div>`;
  const tagHtml = (t) => `<span class="tag ${t === '趋势启动' ? 'up' : t === '放量突破' ? 'accent' : t === '高风险' ? 'amber' : ''}">${t}</span>`;
  const impactHtml = (imp) => `<span class="tag ${imp === '高' ? 'up' : imp === '中' ? 'amber' : ''}">影响·${imp}</span>`;
  const dirTag = (d) => d === 'up' ? '<span class="tag up">▲ 偏多</span>' : d === 'down' ? '<span class="tag down">▼ 偏空</span>' : '<span class="tag">— 中性</span>';

  function heatStyle(v) {
    const a = clamp(0.12 + (v.trend - 40) / 60 * 0.42, 0.1, 0.6).toFixed(2);
    return v.dir === 'long'
      ? `background:rgba(239,83,80,${a});border-color:rgba(239,83,80,.25)`
      : `background:rgba(34,181,115,${a});border-color:rgba(34,181,115,.25)`;
  }

  /* ============ news helpers ============ */
  function newsItemHTML(n) {
    const codeTags = n.codes.map((c) => `<span class="tag">${c}</span>`).join('');
    return `<div class="news-item">
      <div class="news-head"><span class="src">${n.src}</span><span>${n.d} ${n.t}</span><span class="tag">${n.region}</span><span class="tag accent">${n.cat}</span>
        ${n.merged > 1 ? `<span class="tag">已合并 ${n.merged} 条同源</span>` : ''}</div>
      <div class="news-title">${n.title}</div>
      <div class="news-sum">${n.sum}</div>
      <div class="news-tags">${dirTag(n.dir)}${impactHtml(n.impact)}<span class="tag">${n.type}</span><span class="tag">可信度 ${n.conf}</span>${codeTags}</div>
      <div class="news-meta"><span>影响周期 <b>${n.horizon}</b></span><span>来源已记录</span><span class="" style="color:var(--accent)">查看原文 ↗</span></div>
    </div>`;
  }
  function newsCompact(n) {
    return `<div class="news-compact"><span class="dot ${n.dir === 'up' ? 'dot-danger' : n.dir === 'down' ? 'dot-ok' : 'dot-warn'}"></span><span class="t">${n.title}</span><span class="tm">${n.t}</span></div>`;
  }

  /* ============ pages ============ */
  function pageOverview() {
    const longs = V.filter((v) => v.dir === 'long').slice().sort((a, b) => b.score - a.score).slice(0, 5);
    const shorts = V.filter((v) => v.dir === 'short').slice().sort((a, b) => b.score - a.score).slice(0, 5);
    const rankRow = (v, i) => `<div class="rank-item" data-action="open-variety" data-code="${v.code}">
      <div class="rank-num ${i < 3 ? 'top' : ''}">${i + 1}</div>
      <div class="rank-main"><div class="rank-name">${v.name}<span class="code">${v.code}</span></div>
        <div class="rank-meta"><span>${v.sector}</span><span class="${v.chgPct >= 0 ? 'up' : 'down'}">${pctStr(v.chgPct)}</span><span>${v.tags[0]}</span></div></div>
      <div class="rank-score"><b class="${v.dir === 'long' ? 'up' : 'down'}">${v.score}</b><div class="bar ${v.dir === 'long' ? 'up' : 'down'}"><i style="width:${v.score}%"></i></div></div>
    </div>`;

    const sectors = ['黑色', '有色', '能化', '农产品', '贵金属', '金融'];
    const sectorRow = sectors.map((s) => {
      const arr = V.filter((v) => v.sector === s);
      const avg = Math.round(arr.reduce((a, b) => a + b.trend, 0) / arr.length);
      const netLong = arr.filter((v) => v.dir === 'long').length >= arr.filter((v) => v.dir === 'short').length;
      return `<div class="sector-chip"><span class="nm">${s}</span><b class="${netLong ? 'up' : 'down'}">${avg}</b><span class="muted">趋势</span></div>`;
    }).join('');

    const heat = V.slice().sort((a, b) => b.score - a.score).map((v) => `
      <div class="heat-tile" style="${heatStyle(v)}" data-action="open-variety" data-code="${v.code}">
        <div class="hc">${v.code}</div>
        <div><div class="hs">${v.score}</div><div class="hd">${v.dir === 'long' ? '多' : '空'} · ${v.trend}</div></div>
      </div>`).join('');

    const events = EVENTS.map((e) => `<div class="event-item">
      <div class="et">${e.time}</div>
      <div class="em"><div class="en">${e.name}</div>
        <div class="ec">${impactHtml(e.impact)}${e.codes.map((c) => `<span class="tag">${c}</span>`).join('')}</div>
        <div class="card-sub" style="margin-top:4px">${e.note}</div></div>
    </div>`).join('');

    const alerts = ALERTS.slice(0, 3).map((a) => `<div class="event-item">
      <div class="et">${a.t}</div>
      <div class="em"><div class="en" style="font-weight:500;font-size:12px;line-height:1.5">${a.msg}</div></div>
    </div>`).join('');

    return `
    <div class="stats-grid">
      <div class="stat"><div class="stat-label">扫描品种</div><div class="stat-value">26</div>
        <div class="stat-foot">主力合约 · 合约池 68</div></div>
      <div class="stat"><div class="stat-label">候选机会</div><div class="stat-value">12</div>
        <div class="stat-delta up">↑ 2 较昨日</div></div>
      <div class="stat"><div class="stat-label">重点关注</div><div class="stat-value">5</div>
        <div class="stat-foot">观察名单 · 条件式计划</div></div>
      <div class="stat"><div class="stat-label">全市场趋势强度</div><div class="stat-value"><span class="up">76</span><span class="muted" style="font-size:13px;font-weight:500"> / 100</span></div>
        <div class="stat-delta up">中性偏多 · 日线</div></div>
    </div>

    <div class="grid-12">
      <div class="card c7">
        <div class="card-head"><div class="card-title">${icon('ai', 14)} AI 机会排行榜</div>
          <div class="card-sub">全品种评分 · 多空分列 · <span style="color:var(--accent)">点击查看</span></div></div>
        <div class="card-body">
          <div class="rank-cols">
            <div><div class="rank-col-title"><span class="pill pill-up">多头机会</span></div>${longs.map(rankRow).join('')}</div>
            <div><div class="rank-col-title"><span class="pill pill-down">空头机会</span></div>${shorts.map(rankRow).join('')}</div>
          </div>
        </div>
      </div>

      <div class="card c5">
        <div class="card-head"><div class="card-title">${icon('scan', 14)} 全市场趋势热力图</div>
          <div class="card-sub">日线 · 颜色越深趋势越强</div></div>
        <div class="card-body">
          <div class="sector-row">${sectorRow}</div>
          <div class="heat-grid">${heat}</div>
          <div class="heat-legend">
            <span><i class="sw" style="background:rgba(239,83,80,.45)"></i>多头趋势</span>
            <span><i class="sw" style="background:rgba(34,181,115,.45)"></i>空头趋势</span>
            <span style="margin-left:auto">数值 = 机会评分</span>
          </div>
        </div>
      </div>

      <div class="card c7">
        <div class="card-head"><div class="card-title">${icon('news', 14)} 全球事件与预警</div>
          <div class="card-sub">海外联动 · 数据发布 · 事件驱动</div></div>
        <div class="card-body">${events}</div>
      </div>

      <div class="card c5">
        <div class="card-head"><div class="card-title">${icon('risk', 14)} 实时风险提示</div>
          <div class="card-sub">风控独立于机会评分</div></div>
        <div class="card-body">${alerts}
          <div class="banner banner-warn" style="margin-top:8px"><span class="bi">!</span><span>黑色系同向集中度 38%，接近上限 40%，新开仓将被自动拦截。</span></div>
        </div>
      </div>
    </div>`;
  }

  function pageScan() {
    const views = [
      ['all', '全部'], ['long', '多头排行'], ['short', '空头排行'],
      ['start', '趋势启动'], ['cont', '趋势延续'], ['highrisk', '高风险'],
      ['changed', '变化品种'], ['events', '未来事件']
    ];
    const viewBar = views.map(([k, n]) => `<button class="${state.scannerView === k ? 'active' : ''}" data-action="scanner-view" data-view="${k}">${n}</button>`).join('');
    const sectors = ['全部', '黑色', '有色', '能化', '农产品', '贵金属', '金融'];
    const sectorChips = sectors.map((s) => `<button class="chip ${state.scannerSector === s ? 'active' : ''}" data-action="scanner-sector" data-sector="${s}">${s}</button>`).join('');

    let rows;
    if (state.scannerView === 'events') {
      rows = EVENTS.map((e) => `<tr><td class="l"><div class="vname"><span class="code">事件</span><span class="nm">${e.name}</span></div></td><td class="l"><span class="muted">${e.time}</span></td><td>${impactHtml(e.impact)}</td><td class="l">${e.codes.map((c) => `<span class="tag">${c}</span>`).join(' ')}</td><td class="l muted">${e.note}</td></tr>`).join('');
      return scanShell(viewBar, sectorChips, `
        <table class="table"><thead><tr><th class="l">事件</th><th class="l">时间</th><th>影响</th><th class="l">潜在影响品种</th><th class="l">关注点</th></tr></thead>
        <tbody>${rows}</tbody></table>`, '未来重要事件与潜在影响品种');
    }

    let list = V.slice();
    if (state.scannerView === 'long') list = list.filter((v) => v.dir === 'long');
    else if (state.scannerView === 'short') list = list.filter((v) => v.dir === 'short');
    else if (state.scannerView === 'start') list = list.filter((v) => v.tags.includes('趋势启动'));
    else if (state.scannerView === 'cont') list = list.filter((v) => v.tags.includes('趋势延续'));
    else if (state.scannerView === 'highrisk') list = list.filter((v) => v.tags.includes('高风险') || v.score < 52);
    else if (state.scannerView === 'changed') list = list.filter((v) => Math.abs(v.chgPct) >= 1);

    if (state.scannerSector !== '全部') list = list.filter((v) => v.sector === state.scannerSector);
    if (state.query.trim()) {
      const q = state.query.trim().toLowerCase();
      list = list.filter((v) => v.code.toLowerCase().includes(q) || v.name.includes(state.query.trim()));
    }
    const s = state.sort;
    list.sort((a, b) => {
      const ka = s.key === 'chg' ? a.chgPct : s.key === 'oiChg' ? a.oiChg : a[s.key];
      const kb = s.key === 'chg' ? b.chgPct : s.key === 'oiChg' ? b.oiChg : b[s.key];
      return (ka - kb) * s.dir;
    });

    const arrow = (k) => s.key === k ? `<span class="arrow">${s.dir === -1 ? '▼' : '▲'}</span>` : '';
    const th = (k, label) => `<th class="sortable ${s.key === k ? 'sorted' : ''}" data-action="sort" data-key="${k}">${label}${arrow(k)}</th>`;

    const tableRows = list.map((v) => `<tr class="clickable" data-action="open-variety" data-code="${v.code}">
      <td class="l"><div class="vname"><span class="code">${v.code}</span><div><div class="nm">${v.name}</div><div class="ex">${v.ex} · ${v.contract}</div></div></div></td>
      <td class="l"><span class="tag">${v.sector}</span></td>
      <td class="num">${fmtPrice(v.price)}</td>
      <td class="num ${v.chgPct >= 0 ? 'up' : 'down'}">${pctStr(v.chgPct)}</td>
      <td>${scoreBar(v.trend, v.dir, 46)}</td>
      <td>${scoreBar(v.score, v.dir, 52)}</td>
      <td class="c">${dirPill(v.dir)}</td>
      <td class="num ${v.oiChg >= 0 ? 'up' : 'down'}">${pctStr(v.oiChg)}</td>
      <td class="num">${v.vol} 万</td>
      <td class="l">${v.tags.slice(0, 2).map(tagHtml).join(' ')}</td>
      <td class="c"><span class="muted">详情 →</span></td>
    </tr>`).join('');

    return scanShell(viewBar, sectorChips + `<div class="grow"></div>
      <input id="scan-search" class="input" placeholder="搜索品种 / 代码…" value="${state.query.replace(/"/g, '&quot;')}" style="width:180px"/>`,
      `<table class="table">
        <thead><tr><th class="l">品种</th><th class="l">板块</th>${th('price', '最新价')}${th('chg', '涨跌幅')}${th('trend', '趋势强度')}${th('score', '机会评分')}
          <th class="c">方向</th>${th('oiChg', '持仓变化')}<th class="num">成交量</th><th class="l">信号</th><th class="c">操作</th></tr></thead>
        <tbody>${tableRows || `<tr><td colspan="11" class="c muted" style="padding:30px">没有匹配的品种</td></tr>`}</tbody>
      </table>`, `共 ${list.length} 个品种 · 点击表头排序 · 点击行查看品种详情`);
  }

  function scanShell(viewBar, filters, body, foot) {
    return `
    <div class="card" style="margin-bottom:14px"><div class="card-body" style="padding:12px 14px">
      <div class="toolbar" style="margin-bottom:10px"><div class="seg">${viewBar}</div></div>
      <div class="toolbar">${filters}</div>
    </div></div>
    <div class="card"><div class="card-body tight">${body}
      <div class="card-sub" style="padding:10px 8px 4px">${foot}</div></div></div>`;
  }

  function pageDetail() {
    const v = byCode[state.variety] || byCode.CU;
    const a = analysisFor(v);
    const plan = planFor(v);
    const tfTabs = ['日线', '60分', '周线'].map((t) => `<button class="${state.detailTf === t ? 'active' : ''}" data-action="detail-tf" data-tf="${t}">${t}</button>`).join('');
    const tabs = ['技术面', '资金持仓', '基本面', '资讯', '研判'].map((t) => `<button class="${state.detailTab === t ? 'active' : ''}" data-action="detail-tab" data-tab="${t}">${t}</button>`).join('');

    let tabContent;
    if (state.detailTab === '技术面') {
      tabContent = `<div class="metric-grid">
        <div class="metric"><div class="k">趋势方向</div><div class="v ${v.dir === 'long' ? 'up' : 'down'}">${v.dir === 'long' ? '多头' : '空头'}</div><div class="s">日线级别 · 强度 ${v.trend}</div></div>
        <div class="metric"><div class="k">均线排列</div><div class="v">MA5 / 10 / 20</div><div class="s">${v.dir === 'long' ? '多头排列' : '空头排列'}</div></div>
        <div class="metric"><div class="k">支撑位</div><div class="v">${fmtPrice(v.price * 0.975)}</div><div class="s">近端结构低点</div></div>
        <div class="metric"><div class="k">阻力位</div><div class="v">${fmtPrice(v.price * 1.022)}</div><div class="s">前高 / 密集区</div></div>
        <div class="metric"><div class="k">波动率 ATR</div><div class="v">${(v.price * 0.011).toFixed(priceDigits(v.price))}</div><div class="s">约 1.1% / 日</div></div>
        <div class="metric"><div class="k">多周期共振</div><div class="v accent">${v.dir === 'long' ? '偏多' : '偏空'}</div><div class="s">日线 + 60 分钟一致</div></div>
      </div>
      <p class="card-sub" style="margin:12px 2px 0;line-height:1.6">技术面仅作为多维证据之一；评分权重 30%，不单独决定交易方向。</p>`;
    } else if (state.detailTab === '资金持仓') {
      tabContent = `<div class="metric-grid" style="margin-bottom:12px">
        <div class="metric"><div class="k">成交量</div><div class="v">${v.vol} 万手</div><div class="s">活跃度${v.tags.includes('放量突破') ? '放大' : '平稳'}</div></div>
        <div class="metric"><div class="k">持仓量</div><div class="v">${v.oi} 万手</div><div class="s">主力合约</div></div>
        <div class="metric"><div class="k">持仓变化</div><div class="v ${v.oiChg >= 0 ? 'up' : 'down'}">${pctStr(v.oiChg)}</div><div class="s">${v.oiChg >= 0 ? '增仓' : '减仓'}</div></div>
        <div class="metric"><div class="k">资金流向（代理）</div><div class="v ${v.dir === 'long' ? 'up' : 'down'}">${v.dir === 'long' ? '净流入' : '净流出'}</div><div class="s">价仓配合度 ${v.dir === 'long' ? '较高' : '中'}</div></div>
        <div class="metric"><div class="k">持仓集中度</div><div class="v">${v.tags.includes('放量突破') ? '偏高' : '中性'}</div><div class="s">前 20 席位</div></div>
        <div class="metric"><div class="k">量仓配合</div><div class="v accent">${v.dir === 'long' ? '价涨仓增' : '价跌仓增'}</div><div class="s">偏${v.dir === 'long' ? '多' : '空'}</div></div>
      </div>
      ${oiSVG(v)}
      <p class="card-sub" style="margin:8px 2px 0;line-height:1.6">持仓量走势示意 · 资金维度权重 20%。</p>`;
    } else if (state.detailTab === '基本面') {
      tabContent = `<table class="table">
        <thead><tr><th class="l">指标</th><th>最新值</th><th class="l">变化 / 说明</th></tr></thead>
        <tbody>
          <tr><td class="l">交易所库存</td><td class="num">${(6 + v.score % 30).toFixed(1)} 万吨</td><td class="l ${v.dir === 'long' ? 'up' : 'down'}">${v.dir === 'long' ? '连续去库' : '持续累库'}</td></tr>
          <tr><td class="l">仓单</td><td class="num">${(3 + v.score % 20).toFixed(1)} 万吨</td><td class="l">${v.dir === 'long' ? '注销加快' : '注册增加'}</td></tr>
          <tr><td class="l">开工率</td><td class="num">${(58 + v.score % 30).toFixed(0)}%</td><td class="l">${v.dir === 'long' ? '边际回升' : '边际回落'}</td></tr>
          <tr><td class="l">加工利润</td><td class="num">${v.dir === 'long' ? '低位' : '中高位'}</td><td class="l">${v.dir === 'long' ? '成本支撑偏强' : '利润回落压力'}</td></tr>
          <tr><td class="l">现货基差</td><td class="num">${v.dir === 'long' ? '升水' : '贴水'}</td><td class="l ${v.dir === 'long' ? 'up' : 'down'}">${v.dir === 'long' ? '现货偏强' : '现货偏弱'}</td></tr>
          <tr><td class="l">供需状态</td><td class="num">${v.dir === 'long' ? '偏紧' : '偏松'}</td><td class="l">${v.dir === 'long' ? '需求改善' : '供应宽松'}</td></tr>
        </tbody></table>
        <p class="card-sub" style="margin:10px 2px 0;line-height:1.6">数据来源：交易所公开库存 / 仓单口径（免费源）；付费产业链数据 V2 接入。基本面权重 20%。</p>`;
    } else if (state.detailTab === '资讯') {
      let related = NEWS.filter((n) => n.codes.includes(v.code));
      if (!related.length) related = NEWS.slice(0, 3);
      tabContent = related.map(newsCompact).join('');
    } else {
      tabContent = `<div class="conclusion" style="margin-bottom:12px">
          <span class="pill pill-accent">综合评分 ${v.dir === 'long' ? a.longScore : a.shortScore}</span>${dirPill(v.dir)}
          <span class="tag">置信度 ${a.confidence}</span><span class="tag amber">反向验证 · ${a.conclusion}</span></div>
        <div class="dim-row"><div class="dim-k">技术</div><div class="bar up"><i style="width:${a.dims['技术']}%"></i></div><div class="dim-s">${a.dims['技术']}</div></div>
        <div class="dim-row"><div class="dim-k">资金持仓</div><div class="bar up"><i style="width:${a.dims['资金']}%"></i></div><div class="dim-s">${a.dims['资金']}</div></div>
        <div class="dim-row"><div class="dim-k">基本面</div><div class="bar up"><i style="width:${a.dims['基本面']}%"></i></div><div class="dim-s">${a.dims['基本面']}</div></div>
        <div class="dim-row"><div class="dim-k">资讯</div><div class="bar up"><i style="width:${a.dims['资讯']}%"></i></div><div class="dim-s">${a.dims['资讯']}</div></div>
        <div class="dim-row"><div class="dim-k">宏观</div><div class="bar up"><i style="width:${a.dims['宏观']}%"></i></div><div class="dim-s">${a.dims['宏观']}</div></div>
        <div class="dim-row"><div class="dim-k">跨市场</div><div class="bar up"><i style="width:${a.dims['跨市场']}%"></i></div><div class="dim-s">${a.dims['跨市场']}</div></div>
        <div style="display:flex;gap:8px;margin-top:12px">
          <button class="btn btn-primary" data-action="goto" data-page="ai" data-code="${v.code}">查看完整研判与反向验证 →</button></div>`;
    }

    const planPill = plan.pass
      ? `<span class="pill pill-ok">风控通过</span>`
      : `<span class="pill pill-danger">风控拦截</span>`;

    return `
    <div class="card" style="margin-bottom:14px"><div class="card-body">
      <div class="vh">
        <div class="vh-left">
          <div class="vh-name"><span class="big">${v.name}</span><span class="code">${v.code}</span>
            <span class="tag">${v.ex}</span><span class="tag">${v.contract}</span>${v.tags.map(tagHtml).join('')}</div>
          <div class="vh-price"><span class="p ${v.chgPct >= 0 ? 'up' : 'down'}">${fmtPrice(v.price)}</span>
            <span class="d ${v.chgPct >= 0 ? 'up' : 'down'}">${v.chg >= 0 ? '+' : ''}${fmt(v.chg, priceDigits(v.price))} (${pctStr(v.chgPct)})</span>
            <span class="card-sub">日线 · 主力合约</span></div>
        </div>
        <div class="vh-right">
          <div class="vh-score"><div class="k">综合评分</div><div class="v ${v.dir === 'long' ? 'up' : 'down'}">${v.score}</div></div>
          <div class="vh-score"><div class="k">方向</div><div style="margin-top:6px">${dirPill(v.dir)}</div></div>
          <div class="vh-actions">
            <button class="btn btn-primary" data-action="goto" data-page="ai" data-code="${v.code}">AI 综合研判</button>
            <button class="btn" data-action="goto" data-page="plan" data-code="${v.code}">查看交易计划</button>
          </div>
        </div>
      </div>
    </div></div>

    <div class="grid-12">
      <div class="card c8">
        <div class="card-head"><div class="card-title">${icon('detail', 14)} ${v.name} · ${state.detailTf} K 线</div>
          <div class="seg">${tfTabs}</div></div>
        <div class="card-body" style="padding-top:6px">
          ${candlestickSVG(v, state.detailTf)}
          <div class="chart-legend">
            <span class="li"><i class="sw" style="background:#e0b15b"></i>MA5</span>
            <span class="li"><i class="sw" style="background:#4d8dff"></i>MA10</span>
            <span class="li"><i class="sw" style="background:#8b7bf0"></i>MA20</span>
            <span class="li"><i class="sw" style="background:#ef5350"></i>涨 / 多头</span>
            <span class="li"><i class="sw" style="background:#22b573"></i>跌 / 空头</span>
          </div>
        </div>
      </div>

      <div class="card c4">
        <div class="card-head"><div class="card-title">${icon('plan', 14)} 交易计划速览</div>${planPill}</div>
        <div class="card-body">
          <div class="kv-row"><span class="kv-k">交易方向</span><span class="kv-v">${v.dir === 'long' ? '条件式做多' : '条件式做空'}</span></div>
          <div class="kv-row"><span class="kv-k">建议手数</span><span class="kv-v">${plan.pass ? plan.lots + ' 手' : '0 手（观察）'}</span></div>
          <div class="kv-row"><span class="kv-k">一手保证金</span><span class="kv-v">¥${fmt(plan.margin, 0)}</span></div>
          <div class="kv-row"><span class="kv-k">保证金占比</span><span class="kv-v ${plan.marginRatio > MAX_MARGIN_RATIO ? 'up' : ''}">${(plan.marginRatio * 100).toFixed(1)}%</span></div>
          <div class="kv-row"><span class="kv-k">单手止损风险</span><span class="kv-v">¥${fmt(plan.riskPerLot, 0)}</span></div>
          <div class="kv-row"><span class="kv-k">当前操作</span><span class="kv-v ${plan.pass ? 'amber' : 'up'}">${plan.pass ? '观察，等待触发' : '不参与 · 超资金承受'}</span></div>
          ${!plan.pass ? `<div class="banner banner-danger" style="margin-top:10px"><span class="bi">!</span><span>最小一手保证金 ¥${fmt(plan.margin, 0)}（占 ${(plan.marginRatio * 100).toFixed(0)}%），超出资金承受能力，已自动排除。</span></div>` : ''}
        </div>
      </div>

      <div class="card c8">
        <div class="card-head"><div class="card-title">${{ '技术面': '技术指标', '资金持仓': '资金与持仓', '基本面': '基本面（免费口径）', '资讯': '关联资讯', '研判': 'AI 研判摘要' }[state.detailTab]}</div>
          <div class="seg">${tabs}</div></div>
        <div class="card-body">${tabContent}</div>
      </div>

      <div class="card c4">
        <div class="card-head"><div class="card-title">${icon('risk', 14)} 风险提示</div></div>
        <div class="card-body">
          <div class="kv-row"><span class="kv-k">主要风险</span><span class="kv-v">${v.dir === 'long' ? '假突破 / 数据发布' : '假跌破 / 空头回补'}</span></div>
          <div class="kv-row"><span class="kv-k">关键位</span><span class="kv-v">${fmtPrice(v.price * (v.dir === 'long' ? 0.985 : 1.015))}</span></div>
          <div class="kv-row"><span class="kv-k">事件风险</span><span class="kv-v amber">今晚 21:30 PCE</span></div>
          <div class="kv-row"><span class="kv-k">数据可信度</span><span class="kv-v">高（交易所口径）</span></div>
          <div class="banner banner-info" style="margin-top:10px"><span class="bi">i</span><span>止损不能保证在极端行情下按预期价格成交；信号需充分验证。</span></div>
        </div>
      </div>
    </div>`;
  }

  function pageAI() {
    const v = byCode[state.aiVariety] || byCode.CU;
    const a = analysisFor(v);
    const dims = [['技术', 30], ['资金', 20], ['基本面', 20], ['资讯', 10], ['宏观', 10], ['跨市场', 10]];
    const dimsHtml = dims.map(([k, w]) => `<div class="dim-row">
      <div class="dim-k">${k}<span class="dim-w">${w}%</span></div>
      <div class="bar ${v.dir === 'long' ? 'up' : 'down'}"><i style="width:${a.dims[k]}%"></i></div>
      <div class="dim-s">${a.dims[k]}</div></div>`).join('');
    const analysts = a.analysts.map((x) => `<div class="analyst-card">
      <div class="analyst-top"><div class="analyst-k">${x.k}</div><div class="analyst-s ${x.s >= 75 ? 'up' : x.s < 60 ? 'amber' : ''}">${x.s}</div></div>
      <div class="analyst-t">${x.t}</div></div>`).join('');
    const pairs = a.pairs.map((p) => `<div class="pair-row">
      <div class="pair-cell pair-pos"><span class="mk">+</span><span>${p[0]}</span></div>
      <div class="pair-cell pair-neg"><span class="mk">?</span><span>${p[1]}</span></div></div>`).join('');
    const evidence = a.evidence.map((e) => `<div class="evidence-item"><span>${e[0]}</span><span class="muted">${e[1]} · ${e[2]}</span><span class="lk">原文 ↗</span></div>`).join('');

    const chips = ['CU', 'RB', 'I', 'SC', 'SA', 'M', 'AU'].map((c) => `<button class="chip ${v.code === c ? 'active' : ''}" data-action="ai-variety" data-code="${c}">${byCode[c].name} ${c}</button>`).join('');
    const score = v.dir === 'long' ? a.longScore : a.shortScore;
    const other = v.dir === 'long' ? a.shortScore : a.longScore;

    return `
    <div class="card" style="margin-bottom:14px"><div class="card-body" style="padding:12px 14px">
      <div class="toolbar"><span class="card-sub">选择品种</span><div class="chips">${chips}</div></div>
    </div></div>

    <div class="card" style="margin-bottom:14px"><div class="card-body">
      <div class="vh">
        <div class="vh-left">
          <div class="vh-name"><span class="big">${v.name}</span><span class="code">${v.code}</span>${dirPill(v.dir)}<span class="tag">趋势周期 · 日线</span><span class="tag">计划周期 · 3–10 天</span></div>
          <div class="card-sub" style="max-width:640px;line-height:1.6">多智能体视角综合研判（底层为程序流水线 + 关键 LLM 节点，角色化呈现）：行情 / 资金 / 基本面 / 国际资讯 / 宏观 / 跨市场六维证据，经反向验证后给出结论。</div>
        </div>
        <div class="vh-right">
          <div class="vh-score"><div class="k">综合评分</div><div class="v ${v.dir === 'long' ? 'up' : 'down'}">${score}</div></div>
          <div class="vh-score"><div class="k">方向</div><div style="margin-top:6px">${dirPill(v.dir)}</div></div>
          <div class="vh-score"><div class="k">置信度</div><div style="margin-top:6px"><span class="pill pill-accent">${a.confidence}</span></div></div>
        </div>
      </div>
    </div></div>

    <div class="grid-12">
      <div class="card c5">
        <div class="card-head"><div class="card-title">${icon('ai', 14)} 综合评分构成</div><div class="card-sub">多头 / 空头分别打分</div></div>
        <div class="card-body">
          <div style="display:flex;gap:10px;margin-bottom:10px">
            <div class="metric" style="flex:1"><div class="k">多头评分</div><div class="v ${v.dir === 'long' ? 'up' : ''}">${v.dir === 'long' ? score : other}</div></div>
            <div class="metric" style="flex:1"><div class="k">空头评分</div><div class="v ${v.dir === 'short' ? 'down' : ''}">${v.dir === 'short' ? score : other}</div></div>
          </div>
          ${dimsHtml}
          <p class="card-sub" style="margin:10px 2px 0;line-height:1.6">权重为初始研究权重，未经回测校准；风险控制独立于机会评分，不能用高分抵消重大风险。</p>
        </div>
      </div>

      <div class="card c7">
        <div class="card-head"><div class="card-title">${icon('plan', 14)} 反向验证结论</div><div class="card-sub">主动寻找反例，允许结论被推翻</div></div>
        <div class="card-body">
          <div class="conclusion" style="margin-bottom:10px">
            <span class="pill pill-ok">${a.conclusion}</span>
            <span class="card-sub">${a.conclusionNote}</span>
          </div>
          <div class="card-sub" style="margin-bottom:8px">系统允许五种结论状态：</div>
          <div class="chips">
            <span class="chip ${a.conclusion === '支持原判断' ? 'active' : ''}">支持原判断</span>
            <span class="chip ${a.conclusion === '降低置信度' ? 'active' : ''}">降低置信度</span>
            <span class="chip">观察等待确认</span>
            <span class="chip">原判断失效</span>
            <span class="chip">暂不交易</span>
          </div>
          <hr class="sep"/>
          <div class="conc_title card-title" style="font-size:12px;margin-bottom:4px">证据链</div>
          ${evidence}
        </div>
      </div>

      <div class="card c12">
        <div class="card-head"><div class="card-title">${icon('ai', 14)} 多分析师视角</div><div class="card-sub">角色化呈现 · 底层为程序 + 少量 LLM 节点</div></div>
        <div class="card-body"><div class="analyst-grid">${analysts}</div></div>
      </div>

      <div class="card c12">
        <div class="card-head"><div class="card-title">${icon('risk', 14)} 正反论证对照</div><div class="card-sub">正向论证 vs 反向验证</div></div>
        <div class="card-body">
          <div class="pairs">
            <div class="pair-head"><div class="pos">正向论证（支持原判断）</div><div class="neg">反向验证（质疑与反例）</div></div>
            ${pairs}
          </div>
          <div style="display:flex;gap:8px;margin-top:14px">
            <button class="btn btn-primary" data-action="report" data-code="${v.code}">生成研究报告</button>
            <button class="btn" data-action="goto" data-page="plan" data-code="${v.code}">进入交易计划 →</button>
          </div>
        </div>
      </div>
    </div>`;
  }

  function pagePlan() {
    const v = byCode[state.planVariety] || byCode.RB;
    const plan = planFor(v);
    const chips = ['RB', 'CU', 'I', 'SC', 'SA', 'M', 'AU', 'JM'].map((c) => `<button class="chip ${v.code === c ? 'active' : ''}" data-action="plan-variety" data-code="${c}">${byCode[c].name} ${c}</button>`).join('');
    const isLong = v.dir === 'long';

    const entry = isLong ? `回调至 ${fmtPrice(v.price * 0.993)}–${fmtPrice(v.price * 0.996)} 企稳，或有效突破 ${fmtPrice(v.price * 1.006)} 回踩确认` : `反弹至 ${fmtPrice(v.price * 1.004)}–${fmtPrice(v.price * 1.007)} 承压，或有效跌破 ${fmtPrice(v.price * 0.994)} 反抽确认`;
    const stop = isLong ? `跌破 ${fmtPrice(v.price * 0.978)}（结构位失效）` : `站上 ${fmtPrice(v.price * 1.022)}（结构位失效）`;
    const take = isLong ? `第一目标 ${fmtPrice(v.price * 1.022)} 减半仓，其余移动止损` : `第一目标 ${fmtPrice(v.price * 0.978)} 减半仓，其余移动止损`;

    const checks = [
      { ok: plan.lots >= 1, n: '单笔止损风险', s: `一手止损风险 ¥${fmt(plan.riskPerLot, 0)} vs 单笔预算 ¥${RISK_BUDGET}`, v: plan.lots >= 1 ? `可通过 (${plan.lots} 手)` : '超预算' },
      { ok: plan.marginRatio <= MAX_MARGIN_RATIO, n: '保证金占用', s: `一手保证金 ¥${fmt(plan.margin, 0)} vs 权益 ¥${fmt(EQUITY, 0)}（上限 ${(MAX_MARGIN_RATIO * 100).toFixed(0)}%）`, v: `${(plan.marginRatio * 100).toFixed(1)}%` },
      { ok: true, n: '同产业链同向集中度', s: '黑色多头当前 38% vs 上限 40%', v: '接近上限' },
      { ok: true, n: '交割月 / 换月 / 交易时间', s: `${v.contract} 非临近交割月 · 夜盘可交易`, v: '通过' },
      { ok: true, n: '数据与行情状态', s: '行情正常，无异常中断', v: '通过' }
    ];
    const checksHtml = checks.map((c) => `<div class="check-item">
      <div class="check-ico ${c.ok ? 'check-ok' : 'check-bad'}">${c.ok ? '✓' : '✕'}</div>
      <div class="check-main"><div class="cn">${c.n}</div><div class="cs">${c.s}</div></div>
      <div class="check-val ${c.ok ? '' : 'up'}">${c.v}</div></div>`).join('');

    return `
    <div class="card" style="margin-bottom:14px"><div class="card-body" style="padding:12px 14px">
      <div class="toolbar"><span class="card-sub">选择品种</span><div class="chips">${chips}</div></div>
    </div></div>

    <div class="grid-12">
      <div class="card c8">
        <div class="card-head"><div class="card-title">${icon('plan', 14)} ${v.name} · 条件式交易计划</div>
          <div>${dirPill(v.dir)} <span class="pill ${plan.pass ? 'pill-ok' : 'pill-danger'}">${plan.pass ? '风控通过' : '风控拦截'}</span></div></div>
        <div class="card-body">
          <div class="plan-rows">
            <div class="plan-row"><div class="plan-k">交易方向</div><div class="plan-v">${isLong ? '条件式做多' : '条件式做空'} <span class="tag">${v.contract}</span> <span class="tag">日线 · 3–10 天</span></div></div>
            <div class="plan-row"><div class="plan-k">入场条件</div><div class="plan-v">${entry}</div></div>
            <div class="plan-row"><div class="plan-k">止损条件</div><div class="plan-v">${stop}</div></div>
            <div class="plan-row"><div class="plan-k">止盈策略</div><div class="plan-v">${take}</div></div>
            <div class="plan-row"><div class="plan-k">仓位计算</div><div class="plan-v">
              合约乘数 ${v.mult} · 合约价值 ¥${fmt(plan.contractValue, 0)} · 保证金率 ${(v.marginRate * 100).toFixed(0)}%<br/>
              一手保证金 ¥${fmt(plan.margin, 0)} · 止损距离 ${(STOP_PCT * 100).toFixed(1)}% · 一手止损风险 ¥${fmt(plan.riskPerLot, 0)}<br/>
              <b class="${plan.pass ? 'accent' : 'up'}">建议手数：${plan.pass ? plan.lots + ' 手（风险预算 ¥' + RISK_BUDGET + ' 约束）' : '0 手 · 最小一手超出资金承受能力，直接排除'}</b>
            </div></div>
            <div class="plan-row"><div class="plan-k">主要风险</div><div class="plan-v">${isLong ? '假突破、重大数据发布（今晚 21:30 PCE）、美元走强' : '假跌破、空头回补、政策与地缘扰动'}</div></div>
            <div class="plan-row"><div class="plan-k">当前操作</div><div class="plan-v"><span class="pill ${plan.pass ? 'pill-warn' : 'pill-danger'}">${plan.pass ? '观察，等待条件触发' : '不参与（资金匹配不足）'}</span></div></div>
          </div>
          <div style="display:flex;gap:8px;margin-top:14px">
            <button class="btn btn-primary" data-action="add-watch" data-code="${v.code}" ${plan.pass ? '' : 'disabled'}>加入模拟观察</button>
            <button class="btn" data-action="report" data-code="${v.code}">导出交易计划</button>
            <button class="btn" data-action="goto" data-page="ai" data-code="${v.code}">查看反向验证</button>
          </div>
        </div>
      </div>

      <div class="card c4">
        <div class="card-head"><div class="card-title">${icon('risk', 14)} 风控校验</div>
          <div class="card-sub">由程序强制执行 · 不可绕过</div></div>
        <div class="card-body">
          ${checksHtml}
          <hr class="sep"/>
          ${plan.pass
            ? `<div class="banner banner-ok"><span class="bi">✓</span><span>风控通过：计划符合单笔风险、保证金与集中度限制，可按条件触发进入模拟盘。</span></div>`
            : `<div class="banner banner-danger"><span class="bi">!</span><span>风控拦截：最小一手保证金 ¥${fmt(plan.margin, 0)} 占权益 ${(plan.marginRatio * 100).toFixed(0)}%，且单手止损风险 ¥${fmt(plan.riskPerLot, 0)} 超单笔预算，${v.name}（${v.code}）已自动排除，仅保留观察。</span></div>`}
        </div>
      </div>

      <div class="card c12">
        <div class="card-head"><div class="card-title">${icon('scan', 14)} 触发条件跟踪</div><div class="card-sub">条件触发式，不预测、不追单</div></div>
        <div class="card-body">
          <div class="timeline">
            <div class="tl-item done"><div class="tl-t">量化初筛通过</div><div class="tl-s">趋势强度 ${v.trend} · 评分 ${v.score} · 流动性达标</div></div>
            <div class="tl-item done"><div class="tl-t">多维研判 + 反向验证完成</div><div class="tl-s">结论：${analysisFor(v).conclusion} · 置信度 ${analysisFor(v).confidence}</div></div>
            <div class="tl-item now"><div class="tl-t">等待入场条件触发</div><div class="tl-s">${plan.pass ? '条件满足后自动生成模拟委托并写入模拟盘' : '已被风控排除，进入观察名单，不生成委托'}</div></div>
            <div class="tl-item"><div class="tl-t">入场 · 设置止损 / 止盈</div><div class="tl-s">成交后按计划写入止损与分批止盈</div></div>
            <div class="tl-item"><div class="tl-t">跟踪 · 复盘 · 归因</div><div class="tl-s">收盘后统计表现，纳入策略有效性评估</div></div>
          </div>
        </div>
      </div>
    </div>`;
  }

  function pagePaper() {
    const posRows = POSITIONS.map((p) => {
      const pnl = posPnl(p);
      const pnlPct = pnl / (p.open * p.mult * p.lots) * 100;
      return `<tr>
        <td class="l"><div class="vname"><span class="code">${p.code}</span><div><div class="nm">${p.name}</div><div class="ex">${p.contract}</div></div></div></td>
        <td class="c">${dirPill(p.dir)}</td>
        <td class="num">${p.lots}</td>
        <td class="num">${fmtPrice(p.open)}</td>
        <td class="num">${fmtPrice(p.price)}</td>
        <td class="num ${pnl >= 0 ? 'up' : 'down'}">${signed(pnl, 0)}</td>
        <td class="num ${pnlPct >= 0 ? 'up' : 'down'}">${pctStr(pnlPct)}</td>
        <td class="num">${fmtPrice(p.stop)}</td>
        <td class="c"><span class="pill pill-neutral">持有中</span></td>
      </tr>`;
    }).join('');

    const orderRows = ORDERS.map((o) => {
      const st = o.status === '已成交' || o.status === '已触发' ? 'pill-ok' : o.status === '监控中' ? 'pill-accent' : o.status === '被风控拦截' ? 'pill-danger' : 'pill-neutral';
      return `<tr>
        <td class="l muted">${o.time}</td>
        <td class="l"><div class="vname"><span class="code">${o.code}</span><span class="nm">${o.name}</span></div></td>
        <td class="c"><span class="pill ${o.dir === 'buy' ? 'pill-up' : 'pill-down'}">${o.dir === 'buy' ? '买入' : '卖出'}</span></td>
        <td class="c">${o.type}</td>
        <td class="num">${o.lots}</td>
        <td class="num">${fmtPrice(o.price)}</td>
        <td class="c"><span class="pill ${st}">${o.status}</span></td>
        <td class="l muted">${o.note}</td>
      </tr>`;
    }).join('');

    const tradeRows = TRADES.map((t) => `<tr>
      <td class="l"><div class="vname"><span class="code">${t.code}</span><span class="nm">${t.name}</span></div></td>
      <td class="c">${dirPill(t.dir)}</td>
      <td class="num">${t.lots}</td>
      <td class="num">${fmtPrice(t.open)}</td>
      <td class="num">${fmtPrice(t.close)}</td>
      <td class="num ${t.pnl >= 0 ? 'up' : 'down'}">${signed(t.pnl, 0)}</td>
    </tr>`).join('');

    return `
    <div class="stats-grid six">
      <div class="stat"><div class="stat-label">总权益</div><div class="stat-value sm">¥${fmt(51742, 0)}</div><div class="stat-delta up">累计 +3.48%</div></div>
      <div class="stat"><div class="stat-label">今日盈亏</div><div class="stat-value sm up">+¥1,240</div><div class="stat-foot">今日已实现 + 浮动</div></div>
      <div class="stat"><div class="stat-label">胜率</div><div class="stat-value sm">57.1%</div><div class="stat-foot">4 胜 / 3 负</div></div>
      <div class="stat"><div class="stat-label">盈亏比</div><div class="stat-value sm">2.2</div><div class="stat-foot">平均盈利 / 平均亏损</div></div>
      <div class="stat"><div class="stat-label">最大回撤</div><div class="stat-value sm down">−3.4%</div><div class="stat-foot">历史峰值回落</div></div>
      <div class="stat"><div class="stat-label">可用资金</div><div class="stat-value sm">¥${fmt(51742 - 13190, 0)}</div><div class="stat-foot">保证金占用 26.4%</div></div>
    </div>

    <div class="grid-12">
      <div class="card c8">
        <div class="card-head"><div class="card-title">${icon('paper', 14)} 资金曲线</div><div class="card-sub">初始资金 ¥50,000 · 模拟盘</div></div>
        <div class="card-body">${equitySVG()}</div>
      </div>
      <div class="card c4">
        <div class="card-head"><div class="card-title">${icon('risk', 14)} 模拟盘提示</div></div>
        <div class="card-body">
          <div class="banner banner-info" style="margin-bottom:10px"><span class="bi">i</span><span>V1 采用本地虚拟撮合；交易接口已抽象，后续可无改动切换 CTP / SimNow 仿真与实盘。</span></div>
          <div class="kv-row"><span class="kv-k">当前持仓</span><span class="kv-v">${POSITIONS.length} 笔</span></div>
          <div class="kv-row"><span class="kv-k">浮盈合计</span><span class="kv-v up">+¥${fmt(POSITIONS.reduce((a, p) => a + posPnl(p), 0), 0)}</span></div>
          <div class="kv-row"><span class="kv-k">保证金占用</span><span class="kv-v">26.4%</span></div>
          <div class="kv-row"><span class="kv-k">风控状态</span><span class="kv-v"><span class="pill pill-warn">1 项预警</span></span></div>
        </div>
      </div>

      <div class="card c12">
        <div class="card-head"><div class="card-title">${icon('paper', 14)} 当前持仓</div><div class="card-sub">本地虚拟撮合 · 逐笔风控</div></div>
        <div class="card-body tight">
          <table class="table">
            <thead><tr><th class="l">品种</th><th class="c">方向</th><th>手数</th><th>开仓价</th><th>现价</th><th>浮动盈亏</th><th>收益率</th><th>止损价</th><th class="c">状态</th></tr></thead>
            <tbody>${posRows}</tbody>
          </table>
        </div>
      </div>

      <div class="card c7">
        <div class="card-head"><div class="card-title">${icon('scan', 14)} 委托 / 条件单</div><div class="card-sub">条件触发式执行</div></div>
        <div class="card-body tight">
          <table class="table">
            <thead><tr><th class="l">时间</th><th class="l">品种</th><th class="c">方向</th><th class="c">类型</th><th>手数</th><th>价格</th><th class="c">状态</th><th class="l">备注</th></tr></thead>
            <tbody>${orderRows}</tbody>
          </table>
        </div>
      </div>

      <div class="card c5">
        <div class="card-head"><div class="card-title">${icon('paper', 14)} 已平仓交易</div><div class="card-sub">用于绩效归因</div></div>
        <div class="card-body tight">
          <table class="table">
            <thead><tr><th class="l">品种</th><th class="c">方向</th><th>手数</th><th>开仓</th><th>平仓</th><th>盈亏</th></tr></thead>
            <tbody>${tradeRows}</tbody>
          </table>
        </div>
      </div>
    </div>`;
  }

  function pageRisk() {
    const rulesHtml = RULES.map((r) => {
      const st = r.status === 'warn' ? 'pill-warn' : 'pill-ok';
      const txt = r.status === 'warn' ? '预警' : '正常';
      return `<div class="rule-row">
        <div class="rule-main"><span class="dot ${r.status === 'warn' ? 'dot-warn' : 'dot-ok'}"></span><span>${r.name}</span></div>
        <div style="display:flex;align-items:center;gap:10px">
          <div><div class="rule-cur">${r.cur}</div><div class="rule-lim">限额 ${r.lim}</div></div>
          <span class="pill ${st}">${txt}</span>
        </div>
      </div>`;
    }).join('');

    const expo = [
      ['黑色', 38, 'up'], ['能化', 22, 'down'], ['农产品', 16, 'up'], ['有色', 4, 'up'], ['现金', 20, '']
    ].map(([k, v, cls]) => `<div class="expo-row"><div class="expo-k">${k}</div>
      <div class="bar ${cls === 'up' ? 'up' : cls === 'down' ? 'down' : ''}" style="${cls === '' ? '--x:1' : ''}"><i style="width:${v}%;${cls === '' ? 'background:#33455f' : ''}"></i></div>
      <div class="expo-v">${v}%</div></div>`).join('');

    const alerts = ALERTS.map((a) => `<div class="event-item">
      <div class="et">${a.t}</div>
      <div class="em"><div class="en" style="font-weight:500;font-size:12px;line-height:1.5">
        <span class="dot ${a.lv === 'danger' ? 'dot-danger' : a.lv === 'warn' ? 'dot-warn' : 'dot-ok'}" style="margin-right:6px"></span>${a.msg}</div></div>
    </div>`).join('');

    return `
    ${state.emergency ? `<div class="banner banner-danger" style="margin-bottom:14px"><span class="bi">■</span><span><b>已触发人工紧急停止</b>：系统已停止新开仓并进入风控模式，现有持仓保留但禁止加仓。请确认后手动恢复。</span></div>` : ''}
    <div class="stats-grid">
      <div class="stat"><div class="stat-label">保证金占用</div><div class="stat-value">26.4%</div><div class="stat-foot">上限 60% · 正常</div></div>
      <div class="stat"><div class="stat-label">当日盈亏</div><div class="stat-value up">+¥1,240</div><div class="stat-foot">当日最大亏损限额 −¥1,000</div></div>
      <div class="stat"><div class="stat-label">累计回撤</div><div class="stat-value down">−1.8%</div><div class="stat-foot">上限 −8%</div></div>
      <div class="stat"><div class="stat-label">持仓数量</div><div class="stat-value">4 <span class="muted" style="font-size:13px;font-weight:500">/ 6 手</span></div><div class="stat-foot">黑色同向集中度 38%</div></div>
    </div>

    <div class="grid-12">
      <div class="card c7">
        <div class="card-head"><div class="card-title">${icon('risk', 14)} 风控规则清单</div><div class="card-sub">确定性程序执行 · AI 不可绕过</div></div>
        <div class="card-body">${rulesHtml}</div>
      </div>

      <div class="card c5">
        <div class="card-head"><div class="card-title">${icon('scan', 14)} 当前风险敞口</div><div class="card-sub">按板块 / 方向</div></div>
        <div class="card-body">
          <div class="card-sub" style="margin-bottom:6px">板块敞口</div>
          ${expo}
          <hr class="sep"/>
          <div class="card-sub" style="margin-bottom:8px">方向分布</div>
          <div style="display:flex;gap:10px">
            <div class="metric" style="flex:1"><div class="k">多头</div><div class="v up">3 笔</div><div class="s">RB / M / HC</div></div>
            <div class="metric" style="flex:1"><div class="k">空头</div><div class="v down">1 笔</div><div class="s">SA</div></div>
          </div>
          <hr class="sep"/>
          <div class="card-sub" style="margin-bottom:6px">人工控制</div>
          <button class="btn btn-danger btn-block btn-lg" data-action="stop-open">■ 人工紧急停止</button>
          <div class="card-sub" style="margin-top:6px;text-align:center">触发后立即停止新开仓并进入风控模式</div>
        </div>
      </div>

      <div class="card c12">
        <div class="card-head"><div class="card-title">${icon('news', 14)} 风险告警</div><div class="card-sub">实时 / 定时</div></div>
        <div class="card-body">${alerts}</div>
      </div>
    </div>`;
  }

  function pagePlaceholder(page) {
    const map = {
      chain: {
        ic: 'chain', title: '产业链分析',
        desc: '上下游关系、库存、利润、供需与成本传导。V1 已在品种详情中接入交易所公开库存 / 仓单口径，完整产业链数据库与可视化将在 V2 开放。',
        feats: ['上下游关系图', '库存 / 仓单追踪', '加工利润曲线', '供需平衡表', '成本传导路径']
      },
      backtest: {
        ic: 'backtest', title: '策略回测',
        desc: 'V1 采用固定研究权重 + 模拟盘前瞻验证；完整历史回测引擎、样本外测试与绩效归因将在 V2 开放。',
        feats: ['换月 / 乘数 / 保证金规则', '手续费与滑点', 'Point-in-time 数据', '样本外测试', '绩效归因']
      },
      admin: {
        ic: 'admin', title: '系统管理',
        desc: '数据源、模型、任务调度、日志与 Token 成本管理。原型阶段为占位页，将在 V1 实现阶段逐步补齐。',
        feats: ['数据源与调度', '模型与 Prompt 版本', '任务与日志', 'Token / 成本预算', '用户与权限（云端预留）']
      }
    };
    const m = map[page] || map.chain;
    return `<div class="placeholder">
      <div class="pi">${icon(m.ic, 26)}</div>
      <span class="pill pill-accent">V2 规划 · 敬请期待</span>
      <h2>${m.title}</h2>
      <p>${m.desc}</p>
      <div class="feat">${m.feats.map((f) => `<span class="tag">${f}</span>`).join('')}</div>
    </div>`;
  }

  const PAGE_RENDER = {
    overview: pageOverview, scan: pageScan, detail: pageDetail, news: pageNews,
    ai: pageAI, plan: pagePlan, paper: pagePaper, risk: pageRisk
  };

  function pageNews() {
    const filters = ['全部', '宏观', '产业', '政策', '地缘', '数据'].map((f) => `<button class="chip ${state.newsFilter === f ? 'active' : ''}" data-action="news-filter" data-f="${f}">${f}</button>`).join('');
    const list = NEWS.filter((n) => state.newsFilter === '全部' || n.cat === state.newsFilter);
    const feed = list.map(newsItemHTML).join('') || `<div class="muted" style="padding:24px;text-align:center">暂无匹配资讯</div>`;

    const hot = NEWS.filter((n) => n.impact === '高').map((n) => `<div class="event-item">
      <div class="et">${n.t}</div>
      <div class="em"><div class="en">${n.title}</div><div class="ec">${dirTag(n.dir)}${n.codes.slice(0, 3).map((c) => `<span class="tag">${c}</span>`).join('')}</div></div>
    </div>`).join('');

    return `
    <div class="grid-12">
      <div class="card c8">
        <div class="card-head"><div class="card-title">${icon('news', 14)} 全球资讯流</div><div class="card-sub">事实 / 观点 / 传闻分离 · 去重 · 可追溯</div></div>
        <div class="card-body">
          <div class="chips" style="margin-bottom:6px">${filters}</div>
          <div style="margin-top:4px">${feed}</div>
        </div>
      </div>
      <div class="card c4">
        <div class="card-head"><div class="card-title">${icon('risk', 14)} 高影响事件</div><div class="card-sub">可能导致品种快速波动</div></div>
        <div class="card-body">${hot}</div>
        <hr class="sep" style="margin:0 15px"/>
        <div class="card-body">
          <div class="card-title" style="font-size:12px;margin-bottom:6px">事件 → 品种影响</div>
          <div class="chips">
            <span class="tag">CU · 供应扰动 · 偏空</span>
            <span class="tag">RB · 钢材需求 · 偏多</span>
            <span class="tag">SC · OPEC 减产 · 偏多</span>
            <span class="tag">AU · 美元走强 · 偏空</span>
          </div>
          <div class="banner banner-info" style="margin-top:10px"><span class="bi">i</span><span>每条资讯均记录来源、发布时间、获取时间；同一事件已去重合并，避免重复计分。</span></div>
        </div>
      </div>
    </div>`;
  }

  /* ============ shell ============ */
  const NAV = [
    { section: '研究', items: [
      ['overview', '市场总览', 'overview'], ['scan', '全品种扫描', 'scan'], ['detail', '品种详情', 'detail'],
      ['ai', 'AI 综合研判', 'ai'], ['plan', '交易计划', 'plan']
    ] },
    { section: '信息', items: [['news', '全球资讯中心', 'news']] },
    { section: '交易', items: [['paper', '模拟交易', 'paper'], ['risk', '风控中心', 'risk']] },
    { section: '扩展', items: [
      ['chain', '产业链分析', 'chain', true], ['backtest', '策略回测', 'backtest', true], ['admin', '系统管理', 'admin', true]
    ] }
  ];

  function buildShell() {
    const navHtml = NAV.map((g) => `<div class="nav-label">${g.section}</div>${g.items.map(([p, label, ic, soon]) =>
      `<button class="nav-item" data-action="nav" data-page="${p}">${icon(ic)}<span>${label}</span>${soon ? '<span class="soon">V2</span>' : ''}</button>`).join('')}`).join('');

    document.getElementById('app').innerHTML = `
    <div class="app">
      <aside class="sidebar">
        <div class="brand">
          <div class="brand-mark">${icon('detail', 18)}</div>
          <div><div class="brand-name">TowerClaw</div><div class="brand-sub">AI Futures Terminal</div></div>
        </div>
        <nav class="nav">${navHtml}</nav>
        <div class="sidebar-foot">
          <div class="sys-card">
            <div class="sys-row"><span class="dot dot-ok" id="sys-dot"></span> <span id="sys-text">系统运行中</span></div>
            <div class="sys-meta">数据 14:32:05 · 延迟 &lt; 1s</div>
            <div class="sys-meta">AI 成本 ¥1.84 / 日限 ¥5</div>
          </div>
          <div class="disclaimer">原型演示 · 全部数据为模拟，不构成任何投资建议。交易信号需充分验证，止损不保证成交。</div>
        </div>
      </aside>
      <div class="main">
        <header class="topbar">
          <div class="topbar-left">
            <h1 id="page-title">市场总览</h1>
            <span class="crumb" id="page-crumb"></span>
            <span class="demo-badge">原型 · 模拟数据</span>
          </div>
          <div class="topbar-right">
            <div class="tb-pill"><span class="dot dot-live"></span> 日盘交易中</div>
            <div class="tb-item">数据 <b id="tb-data">14:32:05</b></div>
            <div class="tb-item">AI 成本 <b>¥1.84</b> / 日限 ¥5</div>
            <div class="tb-clock" id="clock">2026-12-25 14:32:10</div>
            <div class="avatar">Y</div>
          </div>
        </header>
        <main class="content" id="content"></main>
      </div>
    </div>`;
  }

  function updateStatus() {
    const dot = document.getElementById('sys-dot');
    const txt = document.getElementById('sys-text');
    if (!dot) return;
    if (state.emergency) { dot.className = 'dot dot-danger'; txt.textContent = '已紧急停止'; }
    else { dot.className = 'dot dot-ok'; txt.textContent = '系统运行中'; }
    const pill = document.querySelector('.tb-pill');
    if (pill) pill.innerHTML = state.emergency
      ? '<span class="dot dot-danger"></span> 已紧急停止'
      : '<span class="dot dot-live"></span> 日盘交易中';
  }

  function render() {
    document.querySelectorAll('.nav-item').forEach((n) => n.classList.toggle('active', n.dataset.page === state.page));
    const p = PAGES[state.page] || PAGES.overview;
    document.getElementById('page-title').textContent = p.title;
    document.getElementById('page-crumb').textContent = p.crumb;
    const c = document.getElementById('content');
    const fn = PAGE_RENDER[state.page];
    c.innerHTML = fn ? fn() : pagePlaceholder(state.page);
    updateStatus();
    try {
      let code = '';
      if (state.page === 'detail') code = state.variety;
      else if (state.page === 'ai') code = state.aiVariety;
      else if (state.page === 'plan') code = state.planVariety;
      history.replaceState(null, '', '#/' + state.page + (code ? '/' + code : ''));
    } catch (_) { /* file:// history may be restricted */ }
  }

  function applyHash() {
    const h = (location.hash || '').replace(/^#\/?/, '');
    if (!h) return;
    const parts = h.split('/');
    if (parts[0] && PAGES[parts[0]]) state.page = parts[0];
    if (parts[1] && byCode[parts[1]]) {
      state.variety = parts[1]; state.aiVariety = parts[1]; state.planVariety = parts[1];
    }
  }

  /* ============ toast / modal ============ */
  function toast(msg, type) {
    const root = document.getElementById('toast-root');
    const el = document.createElement('div');
    el.className = 'toast ' + (type || '');
    el.innerHTML = `<span class="ti"></span><span>${msg}</span>`;
    root.appendChild(el);
    setTimeout(() => { el.style.opacity = '0'; el.style.transform = 'translateY(8px)'; el.style.transition = '.2s'; setTimeout(() => el.remove(), 220); }, 2600);
  }
  function openModal() {
    const root = document.getElementById('modal-root');
    root.innerHTML = `<div class="modal-backdrop" data-action="stop-cancel">
      <div class="modal" onclick="event.stopPropagation()">
        <div class="modal-ico">${icon('risk', 22)}</div>
        <div class="modal-title">确认人工紧急停止？</div>
        <div class="modal-text">触发后系统将<b>立即停止新开仓</b>并进入风控模式，现有持仓保留但禁止加仓。该操作需人工确认后恢复。</div>
        <div class="modal-actions">
          <button class="btn" data-action="stop-cancel">取消</button>
          <button class="btn btn-danger" data-action="stop-confirm">确认停止</button>
        </div>
      </div>
    </div>`;
    root.classList.add('open');
  }
  function closeModal() {
    const root = document.getElementById('modal-root');
    root.classList.remove('open');
    root.innerHTML = '';
  }

  /* ============ events ============ */
  function onClick(e) {
    const t = e.target.closest('[data-action]');
    if (!t) return;
    const a = t.dataset.action;
    if (a === 'nav') { state.page = t.dataset.page; render(); }
    else if (a === 'open-variety') { state.variety = t.dataset.code; state.page = 'detail'; render(); }
    else if (a === 'goto') {
      const p = t.dataset.page, c = t.dataset.code;
      if (c) { if (p === 'ai') state.aiVariety = c; if (p === 'plan') state.planVariety = c; if (p === 'detail') state.variety = c; }
      state.page = p; if (p === 'ai') state.aiVariety = c || state.aiVariety; render();
    }
    else if (a === 'scanner-view') { state.scannerView = t.dataset.view; render(); }
    else if (a === 'scanner-sector') { state.scannerSector = t.dataset.sector; render(); }
    else if (a === 'sort') {
      const k = t.dataset.key;
      if (state.sort.key === k) state.sort.dir *= -1; else { state.sort.key = k; state.sort.dir = -1; }
      render();
    }
    else if (a === 'detail-tab') { state.detailTab = t.dataset.tab; render(); }
    else if (a === 'detail-tf') { state.detailTf = t.dataset.tf; render(); }
    else if (a === 'ai-variety') { state.aiVariety = t.dataset.code; render(); }
    else if (a === 'plan-variety') { state.planVariety = t.dataset.code; render(); }
    else if (a === 'news-filter') { state.newsFilter = t.dataset.f; render(); }
    else if (a === 'report') {
      const v = byCode[t.dataset.code] || byCode.CU;
      toast(`已生成《${v.name} ${v.code}》研究简报（原型演示，调用 deepseek-reasoner）`, 'ok');
    }
    else if (a === 'add-watch') {
      const v = byCode[t.dataset.code];
      toast(`${v.name} ${v.code} 已加入模拟观察名单，条件满足后生成模拟委托`, 'ok');
    }
    else if (a === 'stop-open') { openModal(); }
    else if (a === 'stop-confirm') { state.emergency = true; closeModal(); toast('已触发人工紧急停止：停止新开仓，进入风控模式', 'danger'); render(); }
    else if (a === 'stop-cancel') { closeModal(); }
  }
  function onInput(e) {
    if (e.target && e.target.id === 'scan-search') {
      state.query = e.target.value;
      const pos = e.target.selectionStart;
      render();
      const el = document.getElementById('scan-search');
      if (el) { el.focus(); try { el.setSelectionRange(pos, pos); } catch (_) { } }
    }
  }

  /* ============ boot ============ */
  applyHash();
  buildShell();
  render();
  document.addEventListener('click', onClick);
  document.addEventListener('input', onInput);

  // live clock from a fixed base (prototype feel)
  (function tickClock() {
    const base = new Date(2026, 11, 25, 14, 32, 10).getTime();
    const start = Date.now();
    const pad = (n) => String(n).padStart(2, '0');
    function upd() {
      const d = new Date(base + (Date.now() - start));
      const s = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
      const clk = document.getElementById('clock'); if (clk) clk.textContent = s;
      const td = document.getElementById('tb-data'); if (td) td.textContent = `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
    }
    upd(); setInterval(upd, 1000);
  })();
})();
