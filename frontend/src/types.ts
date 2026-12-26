export type Dir = 'long' | 'short';

export interface Instrument {
  code: string; name: string; exchange: string; sector: string;
  price: number; chg_pct: number; score: number; signal_dir: Dir;
  mult: number; margin_rate: number; contract: string; tick: number;
  trend: number; volume: number; tags: string[]; is_main: boolean;
}

export interface Fundamental {
  inv: number; inv_unit: string; inv_trend: string; trend_sign: number;
  basis: string; basis_val: string; op_rate: string; supply: string;
}

export interface Plan {
  dir: string; entry: number; stop: number; target1: number; target2: number;
  stop_method: string; rr: number; max_hold_days: number; version: string;
  tick: number; stop_pct: number;
}

export interface PlanResult {
  plan: Plan; contract_value: number; stop_dist: number; risk_per_lot_price: number;
  cost_per_lot: number; risk_per_lot: number; margin_per_lot: number; risk_budget: number;
  max_margin_amt: number; avail_margin: number; sector_cap: number; sector_used: number;
  sector_remain: number; risk_lots: number; margin_lots: number; conc_lots: number;
  pos_lots: number; contracts_left: number; lots_left: number; single_left: number;
  final_lots: number; binding: string; total_margin: number; total_risk: number;
  margin_ratio: number; risk_ratio: number; passed: boolean;
}

export interface Analysis {
  signed: Record<string, number>;
  dims: Record<string, number | null>;
  net: number; long_score: number; short_score: number;
  direction: 'long' | 'short' | 'neutral';
  conclusion: string; conclusion_note: string; confidence: string; sufficiency: string;
  rationale: Record<string, string>;
  analysts: { k: string; s: number | string; t: string }[];
  pairs: string[][];
  evidence: { id: string; t: string; src: string; when: string; strength: string; status: string }[];
  invalidations: string[];
  plan: Plan; mismatch: boolean;
  meta: { model: string; version: string; time: string; snapshot: string };
}

export interface Rule { name: string; current: string; limit: string; status: 'ok' | 'warn' }

export interface Exposure {
  total_margin: number; by_sector: Record<string, number>; by_code_lot: Record<string, number>;
  contracts: number; total_lots: number;
}

export interface AccountSummary {
  realized: number; floating: number; initial: number; equity: number;
  win_rate: number; pl_ratio: number; mdd: number; consec_loss: number;
  today_pnl: number; trade_count: number; wins: number; losses: number;
}

export interface Position { code: string; contract: string; name: string; dir: string; lots: number; open: number; price: number; mult: number; stop: number }
export interface Trade { date: string; code: string; name: string; dir: string; lots: number; open: number; close: number; pnl: number }
export interface Order { id: string; time: string; code: string; name: string; dir: string; type: string; lots: number; price: number; status: string; note: string; fee: number }
export interface WatchItem { code: string; entry: number; stop: number; target: number; lots: number; status: string }

export interface Config {
  equity: number; risk_budget_pct: number; stop_pct: number; max_margin_pct: number;
  max_contracts: number; max_total_lots: number; max_single_lots: number;
  sector_cap_pct: number; broker_buffer: number; fee_rate: number; slippage_rate: number;
}

export interface Meta {
  data_status: string; disclaimer: string; sectors: string[];
  config: Config; contract_map: Record<string, string>; tick_map: Record<string, number>;
  instruments: Instrument[];
}

export interface InstrumentDetail {
  instrument: Instrument; fundamental: Fundamental | null; fundamental_status: string;
  contract_info: { code: string; exchange?: string; delivery_month?: string; last_trade: string; roll: string; note?: string };
  meta: Record<string, string>;
}

export interface GlobalQuote {
  code: string; group: string; name: string; price: number; chg_pct: number;
  link: string; ccy: string; unit: string;
}

export interface Cockpit {
  data_status: string;
  counts: { instruments: number; candidates: number; watch: number };
  market_trend_strength: number;
  daily_summary: { model: string; snapshot: string; points: string[] };
  leaderboards: { long: { code: string; name: string; sector: string; score: number; chg_pct: number }[]; short: { code: string; name: string; sector: string; score: number; chg_pct: number }[] };
  heatmap: { code: string; name: string; sector: string; score: number; trend: number; dir: Dir }[];
  sector_trend: Record<string, number>;
  global: GlobalQuote[];
  events: { time: string; name: string; impact: string; codes: string[]; note: string }[];
  alerts: { lv: string; t: string; msg: string }[];
  emergency: boolean;
}

export interface NewsItem {
  id: number; t: string; date: string; src: string; region: string; cat: string; kind: string;
  title: string; sum: string; codes: string[]; dir: string; impact: string;
  horizon: string; conf: number; merged: number;
}

export interface Paper {
  data_status: string; account: AccountSummary; positions: Position[];
  orders: Order[]; trades: Trade[]; equity_curve: number[]; exposure: Exposure;
}

export interface Risk {
  data_status: string; rules: Rule[]; exposure: Exposure;
  account: AccountSummary; emergency: boolean; config: Config;
}

export interface Predictions { data_status: string; items: { date: string; code: string; name: string; dir: string; horizon: string; conf: string; entry: number; actual: number | null; status: string; correct: boolean | null; note: string }[] }

export interface Backtest {
  data_status: string;
  config: Record<string, string>;
  metrics: [string, string][];
  inSample: [string, string][];
  outSample: [string, string][];
  guards: string[];
}

export interface Admin {
  models: { name: string; type: string; role: string; status: string }[];
  agents: { name: string; mode: string; note: string }[];
  tasks: { node: string; task: string; status: string; trigger: string }[];
  cost: { today: number; day_limit: number; month: number; month_limit: number; policy: string; breakdown: { node: string; model: string; cost: number; calls: number }[]; note: string };
  audit: { time: string; action: string; detail: string }[];
}
