import type {
  Admin, Analysis, Backtest, Cockpit, Config, Instrument, InstrumentDetail,
  Meta, NewsItem, Order, Paper, PlanResult, Predictions, Risk, WatchItem,
} from './types';

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  });
  if (!res.ok) {
    let detail = '请求失败';
    try {
      const j = await res.json();
      if (j && j.detail) detail = String(j.detail);
    } catch { /* ignore */ }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => req<{ status: string; version: string; data: string }>('/api/health'),
  meta: () => req<Meta>('/api/meta'),
  instruments: () => req<Instrument[]>('/api/instruments'),
  instrument: (code: string) => req<InstrumentDetail>('/api/instruments/' + code),
  cockpit: () => req<Cockpit>('/api/cockpit'),
  news: (cat?: string, code?: string) => {
    const p = new URLSearchParams();
    if (cat && cat !== '全部') p.set('cat', cat);
    if (code) p.set('code', code);
    const q = p.toString();
    return req<{ data_status: string; items: NewsItem[] }>('/api/news' + (q ? '?' + q : ''));
  },
  analysis: (code: string) => req<Analysis>('/api/analysis/' + code),
  plan: (code: string) => req<PlanResult>('/api/plan/' + code),
  config: () => req<Config>('/api/config'),
  putConfig: (key: string, value: number) =>
    req<{ config: Config }>('/api/config', { method: 'PUT', body: JSON.stringify({ key, value }) }),
  risk: () => req<Risk>('/api/risk'),
  emergency: (stop: boolean) =>
    req<{ emergency: boolean }>('/api/risk/emergency', { method: 'POST', body: JSON.stringify({ stop }) }),
  watchlist: () => req<{ items: WatchItem[]; emergency: boolean }>('/api/watchlist'),
  addWatch: (code: string) =>
    req<{ item: WatchItem; items: WatchItem[] }>('/api/watchlist', { method: 'POST', body: JSON.stringify({ code }) }),
  removeWatch: (code: string) =>
    req<{ items: WatchItem[] }>('/api/watchlist/' + code, { method: 'DELETE' }),
  watchOrder: (code: string) =>
    req<{ order: Order; items: WatchItem[] }>('/api/watchlist/' + code + '/order', { method: 'POST' }),
  orders: () => req<{ orders: Order[] }>('/api/orders'),
  cancelOrder: (id: string) =>
    req<{ order: Order }>('/api/orders/' + encodeURIComponent(id) + '/cancel', { method: 'POST' }),
  simRun: () => req<{ handled: number; filled: number }>('/api/sim/run', { method: 'POST' }),
  checkStops: () => req<{ closed: number }>('/api/sim/check-stops', { method: 'POST' }),
  paper: () => req<Paper>('/api/paper'),
  predictions: () => req<Predictions>('/api/predictions'),
  backtest: () => req<Backtest>('/api/backtest'),
  dataQuality: () => req<{ data_status: string; sources: { name: string; type: string; status: string; delay: string; cover: string; updated: string; conf: string }[] }>('/api/data-quality'),
  admin: () => req<Admin>('/api/admin'),
  aiStatus: () => req<{ provider: string; model: string; available: boolean; budget: { today: number; month: number; day_limit: number; month_limit: number; remaining_today: number }; note: string }>('/api/ai/status'),
  generateReport: (code: string) => req<{ id: number; code: string; name: string; source: string; model: string; tokens: number; cost: number; snapshot: string; error: string; content: string; budget: { today: number; month: number; day_limit: number; month_limit: number; remaining_today: number }; data_status: string; disclaimer: string }>('/api/report/' + code, { method: 'POST' }),
  reports: (code: string) => req<{ items: { id: number; time: string; code: string; source: string; model: string; snapshot: string; content: string }[] }>('/api/reports/' + code),
  providers: () => req<{ data_status: string; providers: { name: string; status: string; connected: boolean; note: string }[] }>('/api/providers'),
  marketStatus: () => req<{ provider: string; data_status: string; meta: { provider: string; status: string; last_refresh: string | null; updated: number; missing: string[]; error?: string; note: string }; providers: { name: string; status: string; connected: boolean; note: string }[] }>('/api/market/status'),
  refreshMarket: () => req<{ ok: boolean; provider: string; status: string; updated: number; missing: string[]; last_refresh: string; count: number }>('/api/market/refresh', { method: 'POST' }),
  contracts: (product: string) => req<{ ref_date: string; main: Record<string, unknown>; chain: Record<string, unknown>[]; note: string }>('/api/contracts/' + product),
  aitcDashboard: () => req<any>('/api/aitc/dashboard'),
  aitcCommand: (body: Record<string, unknown>) => req<any>('/api/aitc/command', { method: 'POST', body: JSON.stringify(body) }),
  calendarStatus: (product: string, time?: string) => {
    const p = new URLSearchParams({ product });
    if (time) p.set('time', time);
    return req<{ market: string; label: string; trading_day: string; timezone: string; time: string }>('/api/calendar/status?' + p.toString());
  },
};
