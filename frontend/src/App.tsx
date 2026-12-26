import { useEffect, useMemo, useState } from 'react';
import { api } from './api';
import { Icon } from './components';
import { useAsync } from './utils';
import { Toaster } from './toast';
import Cockpit from './pages/Cockpit';
import Scan from './pages/Scan';
import Research from './pages/Research';
import News from './pages/News';
import AI from './pages/AI';
import Trade from './pages/Trade';
import Verify from './pages/Verify';
import Admin from './pages/Admin';
import Team from './pages/Team';

export type PageKey = 'cockpit' | 'scan' | 'research' | 'news' | 'ai' | 'trade' | 'verify' | 'admin' | 'team';
export type GoFn = (page: PageKey, opts?: { code?: string; tab?: string }) => void;

const PAGES: Record<PageKey, { title: string; crumb: string }> = {
  cockpit: { title: '市场驾驶舱', crumb: '全球市场 · 热点异动 · AI 每日总结 · 风险预警' },
  scan: { title: '全市场扫描', crumb: '全品种主力合约 · 分层筛选 · 机会排名' },
  research: { title: '品种研究中心', crumb: '行情 · 技术 · 基本面 · 产业链 · 内外盘联动' },
  news: { title: '全球资讯与事件中心', crumb: '国内外资讯 · 事件研究 · 影响追踪' },
  ai: { title: 'AI 综合研判中心', crumb: '证据驱动 · 正反论证 · 失效条件' },
  trade: { title: '交易计划与模拟交易', crumb: '统一交易计划 · 仓位引擎 · 观察池 · 模拟' },
  verify: { title: '风控与策略验证', crumb: '风控规则 · 回测 · 预测评估 · 数据质量' },
  admin: { title: '系统管理中心', crumb: '数据源 · 模型 · 任务 · 成本 · 参数' },
  team: { title: 'AI 智能体团队', crumb: 'AITC 组织 · CEO + 5 专业 Agent · 模拟交易与风控' },
};

const NAV: { section: string; items: { page: PageKey; label: string; icon: string }[] }[] = [
  {
    section: '研究',
    items: [
      { page: 'cockpit', label: '市场驾驶舱', icon: 'cockpit' },
      { page: 'scan', label: '全市场扫描', icon: 'scan' },
      { page: 'research', label: '品种研究中心', icon: 'research' },
      { page: 'ai', label: 'AI 综合研判中心', icon: 'ai' },
    ],
  },
  { section: 'AI 组织', items: [{ page: 'team', label: 'AI 智能体团队', icon: 'team' }] },
  { section: '信息', items: [{ page: 'news', label: '全球资讯与事件', icon: 'news' }] },
  { section: '交易与验证', items: [{ page: 'trade', label: '交易计划与模拟交易', icon: 'trade' }, { page: 'verify', label: '风控与策略验证', icon: 'verify' }] },
  { section: '系统', items: [{ page: 'admin', label: '系统管理中心', icon: 'admin' }] },
];

const CODE_PAGES: PageKey[] = ['research', 'ai', 'trade'];

export default function App() {
  const [page, setPage] = useState<PageKey>('cockpit');
  const [code, setCode] = useState<Record<string, string>>({ research: 'CU', ai: 'CU', plan: 'RB' });
  const [tabs, setTabs] = useState<Record<string, string>>({ research: '行情', trade: 'plan', verify: 'risk', admin: 'models' });
  const [clock, setClock] = useState('2026-12-25 14:32:10');
  const health = useAsync(() => api.health(), []);

  useEffect(() => {
    const h = window.location.hash.replace(/^#\/?/, '');
    if (h) {
      const parts = decodeURIComponent(h).split('/');
      const p = parts[0] as PageKey;
      if (p in PAGES) {
        setPage(p);
        if (parts[1]) {
          setCode((c) => ({ ...c, [p === 'research' ? 'research' : p === 'ai' ? 'ai' : 'plan']: parts[1] }));
        }
      }
    }
    const base = new Date(2026, 11, 25, 14, 32, 10).getTime();
    const start = Date.now();
    const pad = (n: number) => String(n).padStart(2, '0');
    const upd = () => {
      const d = new Date(base + (Date.now() - start));
      setClock(`${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`);
    };
    upd();
    const t = setInterval(upd, 1000);
    return () => clearInterval(t);
  }, []);

  const go: GoFn = (p, opts) => {
    setPage(p);
    if (opts?.code) {
      const key = p === 'research' ? 'research' : p === 'ai' ? 'ai' : 'plan';
      setCode((c) => ({ ...c, [key]: opts.code as string }));
    }
    if (opts?.tab) setTabs((t) => ({ ...t, [p]: opts.tab as string }));
    try {
      let c = '';
      if (CODE_PAGES.includes(p)) c = p === 'research' ? code.research : p === 'ai' ? code.ai : code.plan;
      history.replaceState(null, '', '#/' + p + (c ? '/' + c : ''));
    } catch { /* ignore */ }
  };

  const cur = PAGES[page];
  const status = health.data ? `API 正常 · v${health.data.version} · ${health.data.data}` : (health.error ? 'API 未连接' : '连接中…');

  const body = useMemo(() => {
    switch (page) {
      case 'cockpit': return <Cockpit go={go} />;
      case 'scan': return <Scan go={go} />;
      case 'research': return <Research code={code.research} setCode={(c) => go('research', { code: c })} go={go} tab={tabs.research} setTab={(t) => setTabs((s) => ({ ...s, research: t }))} />;
      case 'news': return <News />;
      case 'ai': return <AI code={code.ai} setCode={(c) => go('ai', { code: c })} go={go} />;
      case 'trade': return <Trade code={code.plan} setCode={(c) => go('trade', { code: c })} go={go} tab={tabs.trade} setTab={(t) => setTabs((s) => ({ ...s, trade: t }))} />;
      case 'verify': return <Verify tab={tabs.verify} setTab={(t) => setTabs((s) => ({ ...s, verify: t }))} go={go} />;
      case 'admin': return <Admin tab={tabs.admin} setTab={(t) => setTabs((s) => ({ ...s, admin: t }))} />;
      case 'team': return <Team />;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, code, tabs]);

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><Icon name="research" size={18} /></div>
          <div>
            <div className="brand-name">TowerClaw</div>
            <div className="brand-sub">AI Futures Terminal · V1.5</div>
          </div>
        </div>
        <nav className="nav">
          {NAV.map((g) => (
            <div key={g.section}>
              <div className="nav-label">{g.section}</div>
              {g.items.map((it) => (
                <button key={it.page} className={'nav-item' + (page === it.page ? ' active' : '')} onClick={() => go(it.page)}>
                  <Icon name={it.icon} />
                  <span>{it.label}</span>
                </button>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-foot">
          <div className="sys-card">
            <div className="sys-row"><span className={'dot ' + (health.error ? 'dot-danger' : 'dot-ok')} /><span>{status}</span></div>
            <div className="sys-meta">数据 14:32:05 · 模拟（示例）</div>
            <div className="sys-meta">AI 成本 ¥1.84 / 日限 ¥5（模拟）</div>
          </div>
          <div className="disclaimer">原型 V1.5 · 全部行情 / 资讯 / 分析 / 交易均为模拟数据，不构成投资建议。信号需充分验证，止损不保证成交。</div>
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <div className="topbar-left">
            <h1>{cur.title}</h1>
            <span className="crumb">{cur.crumb}</span>
          </div>
          <div className="topbar-right">
            <div className="tb-pill"><span className="dot dot-live" /> 日盘交易中（模拟）</div>
            <div className="tb-item">数据 <b>14:32:05</b></div>
            <div className="tb-item">AI <b>¥1.84</b>/日限¥5</div>
            <div className="tb-clock">{clock}</div>
            <div className="avatar">Y</div>
          </div>
        </header>
        <div className="mockbar">⚠ 原型 V1.5 · 本页全部行情 / 资讯 / 分析 / 交易均为<b>模拟数据</b>，非真实市场信息，不构成投资建议；未接入真实模型 API 与交易接口。</div>
        <main className="content">{body}</main>
      </div>
      <Toaster />
    </div>
  );
}
