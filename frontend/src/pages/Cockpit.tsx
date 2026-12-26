import { useState } from 'react';
import { api } from '../api';
import { Card, ErrorBox, Icon, Loading, MockTag, Stat } from '../components';
import type { GoFn } from '../App';
import { toast } from '../toast';
import { useAsync, pctStr, fmtPrice } from '../utils';
import type { Cockpit as CockpitData } from '../types';

export default function Cockpit({ go }: { go: GoFn }) {
  const { data, loading, error, reload } = useAsync<CockpitData>(() => api.cockpit(), []);
  const mkt = useAsync(() => api.marketStatus(), []);
  const [refreshing, setRefreshing] = useState(false);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox msg={error} onRetry={reload} />;
  if (!data) return null;

  const doRefresh = async () => {
    setRefreshing(true);
    try {
      const r = await api.refreshMarket();
      toast(`真实行情已刷新：${r.updated} 个品种（${r.status}）`, 'ok');
      reload(); mkt.reload();
    } catch (e) { toast((e as Error).message, 'danger'); }
    finally { setRefreshing(false); }
  };
  const real = mkt.data && mkt.data.meta.provider === 'eastmoney' && (mkt.data.meta.status === '正常' || mkt.data.meta.status === '部分缺失');

  const rankRow = (v: { code: string; name: string; sector: string; score: number; chg_pct: number }, i: number) => (
    <div className="rank-item" key={v.code} onClick={() => go('research', { code: v.code })}>
      <div className={'rank-num' + (i < 3 ? ' top' : '')}>{i + 1}</div>
      <div className="rank-main">
        <div className="rank-name">{v.name}<span className="code">{v.code}</span></div>
        <div className="rank-meta"><span>{v.sector}</span><span className={v.chg_pct >= 0 ? 'up' : 'down'}>{pctStr(v.chg_pct)}</span></div>
      </div>
      <div className="rank-score">
        <b>{v.score}</b>
        <div className="bar"><i style={{ width: v.score + '%' }} /></div>
      </div>
    </div>
  );

  const heatStyle = (trend: number, dir: string) => {
    const a = Math.max(0.1, Math.min(0.6, 0.12 + ((trend - 40) / 60) * 0.42)).toFixed(2);
    return dir === 'long'
      ? { background: `rgba(239,83,80,${a})`, borderColor: 'rgba(239,83,80,.25)' }
      : { background: `rgba(34,181,115,${a})`, borderColor: 'rgba(34,181,115,.25)' };
  };

  return (
    <>
      <div className="card mb14">
        <div className="card-body" style={{ padding: '10px 14px' }}>
          <div className="toolbar">
            <span className="card-sub">行情数据源：</span>
            <span className={'pill ' + (real ? 'pill-ok' : 'pill-warn')}>
              {mkt.data ? (mkt.data.meta.provider === 'eastmoney' ? '东方财富公开行情（主连）' : '模拟数据') : '加载中…'}
            </span>
            {mkt.data && (
              <span className="card-sub">
                状态：{mkt.data.meta.status} · 最后刷新：{mkt.data.meta.last_refresh || '—'} · 更新 {mkt.data.meta.updated} 品种
              </span>
            )}
            <div className="grow" />
            <button className="btn btn-primary" disabled={refreshing} onClick={doRefresh}>{refreshing ? '刷新中…' : '刷新真实行情'}</button>
          </div>
          {mkt.data && <div className="card-sub" style={{ marginTop: 6 }}>{mkt.data.meta.note}</div>}
        </div>
      </div>
      {data.emergency && (
        <div className="banner banner-danger mb14"><span className="bi">■</span><span><b>已触发人工紧急停止</b>：停止新开仓并进入风控模式。</span></div>
      )}
      <div className="card mb14">
        <div className="card-body">
          <div className="ds-head">
            <div className="card-title"><Icon name="ai" size={14} /> AI 每日市场总结 <span className="meta-badge">AI 生成 · 模拟</span></div>
            <div className="card-sub">模型 {data.daily_summary.model} · 数据快照 {data.daily_summary.snapshot}</div>
          </div>
          <ul className="ds-list">
            {data.daily_summary.points.map((p, i) => (
              <li key={i}><b>{['海外', '国内', '能化', '风险'][i] || '要点'}</b>{p.replace(/^[^：]+：/, '')}</li>
            ))}
          </ul>
          <div className="meta-row mt10">
            <span>来源：系统自动汇总（模拟行情 / 资讯）</span>
            <span>状态：正常（模拟）</span>
            <span className="meta-badge">模拟</span>
          </div>
        </div>
      </div>

      <div className="stats-grid">
        <Stat label="扫描品种" value={data.counts.instruments} foot="主力合约 · 示例数据" />
        <Stat label="候选机会" value={data.counts.candidates} delta="↑ 2 较昨日" />
        <Stat label="重点关注（观察池）" value={data.counts.watch} foot="条件式计划" />
        <Stat label="全市场趋势强度" value={<><span className="up">{data.market_trend_strength}</span><span className="muted" style={{ fontSize: 13, fontWeight: 500 }}> / 100</span></>} foot="中性偏多 · 日线" />
      </div>

      <div className="grid-12">
        <Card className="c7" title={<><Icon name="ai" size={14} /> AI 机会排行榜</>} sub="全品种评分 · 多空分列" >
          <div className="rank-cols">
            <div>
              <div className="rank-col-title"><span className="pill pill-up">多头机会</span></div>
              {data.leaderboards.long.map(rankRow)}
            </div>
            <div>
              <div className="rank-col-title"><span className="pill pill-down">空头机会</span></div>
              {data.leaderboards.short.map(rankRow)}
            </div>
          </div>
        </Card>

        <Card className="c5" title={<><Icon name="news" size={14} /> 全球市场联动</>} sub="国内 · 国际 · 外汇 · 债券 · 股指">
          <table className="table">
            <thead><tr><th className="l">市场 / 品种</th><th className="l">代码</th><th>最新</th><th>涨跌</th><th className="c">关联内盘</th></tr></thead>
            <tbody>
              {data.global.map((g) => (
                <tr key={g.code}>
                  <td className="l"><span className="tag">{g.group}</span> <span className="nm">{g.name}</span><div className="ex">{g.ccy} · {g.unit} · 模拟</div></td>
                  <td className="l muted">{g.code}</td>
                  <td className="num">{fmtPrice(g.price)}</td>
                  <td className={'num ' + (g.chg_pct >= 0 ? 'up' : 'down')}>{pctStr(g.chg_pct)}</td>
                  <td className="c"><span className="tag">→ {g.link}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="card-sub mt8">比价 / 相关性含汇率与税费折算，均为模拟示意；不同交易所合约规格、计价与时段不同，不能直接比较。</div>
        </Card>

        <Card className="c7" title={<><Icon name="scan" size={14} /> 全市场趋势热力图</>} sub="日线 · 颜色越深趋势越强">
          <div className="sector-row">
            {Object.entries(data.sector_trend).map(([s, v]) => (
              <div className="sector-chip" key={s}><span className="nm">{s}</span><b className={v >= 55 ? 'up' : 'down'}>{v}</b><span className="muted">趋势</span></div>
            ))}
          </div>
          <div className="heat-grid">
            {data.heatmap.map((v) => (
              <div key={v.code} className="heat-tile" style={heatStyle(v.trend, v.dir)} onClick={() => go('research', { code: v.code })}>
                <div className="hc">{v.code}</div>
                <div><div className="hs">{v.score}</div><div className="hd">{v.dir === 'long' ? '多' : '空'} · {v.trend}</div></div>
              </div>
            ))}
          </div>
          <div className="heat-legend">
            <span><i className="sw" style={{ background: 'rgba(239,83,80,.45)' }} />多头趋势</span>
            <span><i className="sw" style={{ background: 'rgba(34,181,115,.45)' }} />空头趋势</span>
            <span style={{ marginLeft: 'auto' }}>数值 = 机会评分 {MockTag()}</span>
          </div>
        </Card>

        <Card className="c5" title={<><Icon name="news" size={14} /> 全球事件与预警</>} sub="海外联动 · 数据发布">
          {data.events.map((e, i) => (
            <div className="event-item" key={i}>
              <div className="et">{e.time}</div>
              <div className="em">
                <div className="en">{e.name}</div>
                <div className="ec"><span className={'tag ' + (e.impact === '高' ? 'up' : e.impact === '中' ? 'amber' : '')}>影响·{e.impact}</span>{e.codes.map((c) => <span className="tag" key={c}>{c}</span>)}</div>
                <div className="card-sub mt8" style={{ marginTop: 4 }}>{e.note}</div>
              </div>
            </div>
          ))}
        </Card>

        <Card className="c12" title={<><Icon name="verify" size={14} /> 实时风险提示</>} sub="风控独立于机会评分">
          {data.alerts.map((a, i) => (
            <div className="event-item" key={i}>
              <div className="et">{a.t}</div>
              <div className="em">
                <div className="en" style={{ fontWeight: 500, fontSize: 12, lineHeight: 1.5 }}>
                  <span className={'dot ' + (a.lv === 'danger' ? 'dot-danger' : a.lv === 'warn' ? 'dot-warn' : 'dot-ok')} style={{ marginRight: 6 }} />{a.msg}
                </div>
              </div>
            </div>
          ))}
        </Card>
      </div>
    </>
  );
}
