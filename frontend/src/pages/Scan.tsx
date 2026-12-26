import { useMemo, useState } from 'react';
import { api } from '../api';
import { Card, DirPill, ErrorBox, Loading } from '../components';
import type { GoFn } from '../App';
import { fmtPrice, pctStr, useAsync } from '../utils';
import type { Instrument, Meta } from '../types';

type ViewKey = 'all' | 'long' | 'short' | 'start' | 'cont' | 'highrisk' | 'changed';

const VIEWS: [ViewKey, string][] = [
  ['all', '全部'], ['long', '多头排行'], ['short', '空头排行'], ['start', '趋势启动'],
  ['cont', '趋势延续'], ['highrisk', '高风险'], ['changed', '变化品种'],
];

export default function Scan({ go }: { go: GoFn }) {
  const { data, loading, error, reload } = useAsync<Meta>(() => api.meta(), []);
  const [view, setView] = useState<ViewKey>('all');
  const [sector, setSector] = useState('全部');
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<{ key: string; dir: number }>({ key: 'score', dir: -1 });

  const rows = useMemo(() => {
    if (!data) return [];
    let list = data.instruments.slice();
    if (view === 'long') list = list.filter((v) => v.signal_dir === 'long');
    else if (view === 'short') list = list.filter((v) => v.signal_dir === 'short');
    else if (view === 'start') list = list.filter((v) => v.tags.includes('趋势启动'));
    else if (view === 'cont') list = list.filter((v) => v.tags.includes('趋势延续'));
    else if (view === 'highrisk') list = list.filter((v) => v.tags.includes('高风险') || v.score < 52);
    else if (view === 'changed') list = list.filter((v) => Math.abs(v.chg_pct) >= 1);
    if (sector !== '全部') list = list.filter((v) => v.sector === sector);
    if (query.trim()) {
      const q = query.trim().toLowerCase();
      list = list.filter((v) => v.code.toLowerCase().includes(q) || v.name.includes(query.trim()));
    }
    const k = sort.key;
    list.sort((a, b) => {
      const ka = k === 'chg' ? a.chg_pct : k === 'oi' ? a.trend : (a as unknown as Record<string, number>)[k];
      const kb = k === 'chg' ? b.chg_pct : k === 'oi' ? b.trend : (b as unknown as Record<string, number>)[k];
      return (Number(ka) - Number(kb)) * sort.dir;
    });
    return list;
  }, [data, view, sector, query, sort]);

  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox msg={error} onRetry={reload} />;
  if (!data) return null;

  const th = (key: string, label: string) => (
    <th className={'sortable' + (sort.key === key ? ' sorted' : '')}
      onClick={() => setSort((s) => (s.key === key ? { key, dir: s.dir * -1 } : { key, dir: -1 }))}>
      {label}{sort.key === key ? <span className="arrow">{sort.dir === -1 ? '▼' : '▲'}</span> : null}
    </th>
  );

  return (
    <>
      <div className="card mb14">
        <div className="card-body" style={{ padding: '12px 14px' }}>
          <div className="toolbar mb12">
            <div className="seg wrap">
              {VIEWS.map(([k, label]) => (
                <button key={k} className={view === k ? 'active' : ''} onClick={() => setView(k)}>{label}</button>
              ))}
            </div>
          </div>
          <div className="toolbar">
            <div className="chips">
              {['全部', '黑色', '有色', '能化', '农产品', '贵金属', '金融'].map((s) => (
                <button key={s} className={'chip' + (sector === s ? ' active' : '')} onClick={() => setSector(s)}>{s}</button>
              ))}
            </div>
            <div className="grow" />
            <input className="input" style={{ width: 180 }} placeholder="搜索品种 / 代码…" value={query} onChange={(e) => setQuery(e.target.value)} />
          </div>
        </div>
      </div>

      <Card
        title={<span>扫描结果</span>}
        right={<div className="card-sub">共 {rows.length} 个品种 · 点击表头排序 · 点击行进入品种研究中心 · 全部为模拟数据</div>}
        bodyStyle={{ padding: '6px 8px 10px' }}
      >
        <table className="table">
          <thead>
            <tr>
              <th className="l">品种</th><th className="l">板块</th>
              {th('price', '最新价')}{th('chg', '涨跌幅')}{th('trend', '趋势强度')}{th('score', '机会评分')}
              <th className="c">方向</th><th className="num">成交量</th><th className="l">信号</th><th className="c">操作</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((v: Instrument) => (
              <tr key={v.code} className="clickable" onClick={() => go('research', { code: v.code })}>
                <td className="l">
                  <div className="vname">
                    <span className="code">{v.code}</span>
                    <div><div className="nm">{v.name}</div><div className="ex">{v.exchange} · {v.contract}</div></div>
                  </div>
                </td>
                <td className="l"><span className="tag">{v.sector}</span></td>
                <td className="num">{fmtPrice(v.price)}</td>
                <td className={'num ' + (v.chg_pct >= 0 ? 'up' : 'down')}>{pctStr(v.chg_pct)}</td>
                <td><div className="score-cell"><div className={'bar ' + (v.signal_dir === 'long' ? 'up' : 'down')} style={{ width: 46 }}><i style={{ width: v.trend + '%' }} /></div><b>{v.trend}</b></div></td>
                <td><div className="score-cell"><div className={'bar ' + (v.signal_dir === 'long' ? 'up' : 'down')} style={{ width: 52 }}><i style={{ width: v.score + '%' }} /></div><b>{v.score}</b></div></td>
                <td className="c"><DirPill dir={v.signal_dir} /></td>
                <td className="num">{v.volume} 万</td>
                <td className="l">{v.tags.slice(0, 2).map((t) => <span key={t} className={'tag ' + (t === '趋势启动' ? 'up' : t === '放量突破' ? 'accent' : t === '高风险' ? 'amber' : '')} style={{ marginRight: 4 }}>{t}</span>)}</td>
                <td className="c"><span className="muted">研究 →</span></td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={10} className="c muted" style={{ padding: 30 }}>没有匹配的品种</td></tr>}
          </tbody>
        </table>
      </Card>
    </>
  );
}
