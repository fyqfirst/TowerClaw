import { useState } from 'react';
import { api } from '../api';
import { Card, DirPill, DirPillAny, ErrorBox, Icon, Loading, MockTag } from '../components';
import type { GoFn } from '../App';
import { candlestickSvg } from '../charts';
import { fmt, fmtPrice, pctStr, signed, useAsync } from '../utils';
import type { Analysis, InstrumentDetail, NewsItem, PlanResult } from '../types';

const TABS = ['行情', '基本面', '产业链', '内外盘联动', '资讯', '研判'];

function chainFor(name: string, sector: string) {
  const tpl: Record<string, [string, string[]][]> = {
    黑色: [['上游 · 原料', ['铁矿 / 焦煤', '焦炭', '运费']], ['中游 · 冶炼', ['高炉开工', '粗钢产量', '钢厂利润']], ['下游 · 需求', ['地产', '基建', '制造业']], ['价格传导', ['供需', '库存', '基差', '利润']]],
    有色: [['上游 · 矿端', ['矿山产量', '进口', 'TC/RC']], ['中游 · 冶炼', ['精炼产量', '开工率', '冶炼利润']], ['下游 · 消费', ['电力', '新能源', '建筑']], ['价格传导', ['供需', '库存', '基差', '比价']]],
    能化: [['上游 · 原料', ['原油 / 煤', '石脑油', '运费']], ['中游 · 装置', ['开工率', '检修', '加工利润']], ['下游 · 需求', ['塑料', '纺织', '建材']], ['价格传导', ['成本', '库存', '基差', '利润']]],
    农产品: [['上游 · 种植', ['产量', '天气', '种植面积']], ['中游 · 加工', ['压榨 / 加工', '开工率', '加工利润']], ['下游 · 需求', ['饲料', '食品', '出口']], ['价格传导', ['供需', '库存', '基差', '政策']]],
    贵金属: [['上游 · 供给', ['矿产金 / 银', '回收', '进口']], ['中游 · 精炼', ['精炼产量', '库存', '流向']], ['下游 · 需求', ['投资', '珠宝', '工业']], ['价格传导', ['美元', '利率', '避险', '比价']]],
    金融: [['宏观 · 流动性', ['货币供应', '利率', '汇率']], ['中观 · 盈利', ['企业盈利', '估值', '风险偏好']], ['微观 · 结构', ['板块轮动', '资金流', '成交']], ['价格传导', ['政策', '情绪', '预期']]],
  };
  const rows = tpl[sector] || tpl['有色'];
  return rows.map(([t, keys]) => ({ t, m: `${name} · ${sector}`, items: keys.map((k) => [k, '模拟口径']) }));
}

export default function Research({ code, setCode, go, tab, setTab }: {
  code: string; setCode: (c: string) => void; go: GoFn; tab: string; setTab: (t: string) => void;
}) {
  const [tf, setTf] = useState('日线');
  const detail = useAsync<InstrumentDetail>(() => api.instrument(code), [code]);
  const analysis = useAsync<Analysis>(() => api.analysis(code), [code]);
  const plan = useAsync<PlanResult>(() => api.plan(code), [code]);
  const news = useAsync<{ items: NewsItem[] }>(() => api.news(undefined, code), [code]);
  const cockpit = useAsync(() => api.cockpit(), []);

  if (detail.loading && !detail.data) return <Loading />;
  if (detail.error) return <ErrorBox msg={detail.error} onRetry={detail.reload} />;
  const d = detail.data!;
  const v = d.instrument;
  const a = analysis.data;
  const p = plan.data;
  const meta = d.meta;
  const linked = (cockpit.data?.global || []).filter((g) => g.link === v.code && g.group === '国际期货');

  return (
    <>
      <div className="toolbar mb12">
        <span className="card-sub">研究中心品种</span>
        <div className="chips">
          {['CU', 'RB', 'I', 'SC', 'M', 'AU', 'SA'].map((c) => (
            <button key={c} className={'chip' + (code === c ? ' active' : '')} onClick={() => setCode(c)}>{c}</button>
          ))}
        </div>
      </div>

      <div className="card mb14">
        <div className="card-body">
          <div className="meta-row">
            <span>来源：{d.meta.source}</span><span>数据时间：{d.meta.data_time}</span><span>更新：{d.meta.updated_at}</span>
            <span className="meta-badge">{d.meta.status}</span><span>可信度：{d.meta.confidence}</span>
          </div>
          <div className="vh mt10">
            <div className="vh-left">
              <div className="vh-name">
                <span className="big">{v.name}</span><span className="code">{v.code}</span>
                <span className="tag">{v.exchange}</span><span className="tag">{v.contract}</span>
                {v.tags.map((t) => <span key={t} className="tag">{t}</span>)}
              </div>
              <div className="vh-price">
                <span className={'p ' + (v.chg_pct >= 0 ? 'up' : 'down')}>{fmtPrice(v.price)}</span>
                <span className={'d ' + (v.chg_pct >= 0 ? 'up' : 'down')}>{pctStr(v.chg_pct)}</span>
                <span className="card-sub">日线 · 主力合约 · 模拟</span>
              </div>
            </div>
            <div className="vh-right">
              <div className="vh-score"><div className="k">综合评分</div><div className={'v ' + (v.signal_dir === 'long' ? 'up' : 'down')}>{v.score}</div></div>
              <div className="vh-score"><div className="k">方向</div><div style={{ marginTop: 6 }}><DirPill dir={v.signal_dir} /></div></div>
              <div className="vh-actions">
                <button className="btn btn-primary" onClick={() => go('ai', { code: v.code })}>AI 综合研判</button>
                <button className="btn" onClick={() => go('trade', { code: v.code, tab: 'plan' })}>查看交易计划</button>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="grid-12">
        <Card className="c8" title={<><Icon name="research" size={14} /> {v.name} · {tf} K 线 {MockTag()}</>}
          right={<div className="seg">{['日线', '60分', '周线'].map((t) => <button key={t} className={tf === t ? 'active' : ''} onClick={() => setTf(t)}>{t}</button>)}</div>}>
          <div dangerouslySetInnerHTML={{ __html: candlestickSvg(v.code, v.price, v.signal_dir, tf) }} />
          <div className="chart-legend">
            <span className="li"><i className="sw" style={{ background: '#e0b15b' }} />MA5</span>
            <span className="li"><i className="sw" style={{ background: '#4d8dff' }} />MA10</span>
            <span className="li"><i className="sw" style={{ background: '#8b7bf0' }} />MA20</span>
            <span className="li"><i className="sw" style={{ background: '#ef5350' }} />涨 / 多头</span>
            <span className="li"><i className="sw" style={{ background: '#22b573' }} />跌 / 空头</span>
          </div>
          <p className="card-sub mt8">模拟 K 线：由合成行情生成，仅用于展示交互与布局，非真实历史行情。</p>
        </Card>

        <Card className="c4" title={<><Icon name="trade" size={14} /> 交易计划速览</>}
          right={<span className={'pill ' + (p?.passed ? 'pill-ok' : 'pill-danger')}>{p?.passed ? '风控通过' : '风控拦截'}</span>}>
          {p ? (
            <>
              <div className="kv-row"><span className="kv-k">交易方向</span><span className="kv-v">{p.plan.dir === 'long' ? '条件式做多' : '条件式做空'}</span></div>
              <div className="kv-row"><span className="kv-k">建议手数</span><span className="kv-v">{p.passed ? p.final_lots + ' 手' : '0 手（观察）'}</span></div>
              <div className="kv-row"><span className="kv-k">可用保证金</span><span className="kv-v">¥{fmt(p.avail_margin, 0)}</span></div>
              <div className="kv-row"><span className="kv-k">一手保证金</span><span className="kv-v">¥{fmt(p.margin_per_lot, 0)}</span></div>
              <div className="kv-row"><span className="kv-k">单手止损风险</span><span className="kv-v">¥{fmt(p.risk_per_lot, 0)}</span></div>
              <div className="kv-row"><span className="kv-k">约束瓶颈</span><span className="kv-v">{p.binding}</span></div>
              <div className="kv-row"><span className="kv-k">统一止损</span><span className="kv-v">{fmtPrice(p.plan.stop)}</span></div>
              {!p.passed && <div className="banner banner-danger mt10"><span className="bi">!</span><span>按当前参数：建议手数受限（{p.binding}），已自动排除，仅保留观察。</span></div>}
            </>
          ) : <div className="muted">{plan.loading ? '计算中…' : '暂无法计算'}</div>}
        </Card>

        <Card className="c8" title={{ 行情: '技术指标', 基本面: '基本面（免费口径）', 产业链: '产业链分析', 内外盘联动: '内外盘联动', 资讯: '关联资讯', 研判: 'AI 研判摘要' }[tab] || tab}
          right={<div className="seg wrap">{TABS.map((t) => <button key={t} className={tab === t ? 'active' : ''} onClick={() => setTab(t)}>{t}</button>)}</div>}>
          {tab === '行情' && (
            <>
              <div className="metric-grid">
                <div className="metric"><div className="k">趋势方向</div><div className={'v ' + (v.signal_dir === 'long' ? 'up' : 'down')}>{v.signal_dir === 'long' ? '多头' : '空头'}</div><div className="s">日线 · 强度 {v.trend}</div></div>
                <div className="metric"><div className="k">均线排列</div><div className="v">MA5 / 10 / 20</div><div className="s">{v.signal_dir === 'long' ? '多头排列' : '空头排列'}</div></div>
                <div className="metric"><div className="k">支撑位</div><div className="v">{fmtPrice(v.price * 0.975)}</div><div className="s">近端结构低点</div></div>
                <div className="metric"><div className="k">阻力位</div><div className="v">{fmtPrice(v.price * 1.022)}</div><div className="s">前高 / 密集区</div></div>
                <div className="metric"><div className="k">波动率 ATR</div><div className="v">{(v.price * 0.011).toFixed(1)}</div><div className="s">约 1.1% / 日</div></div>
                <div className="metric"><div className="k">多周期共振</div><div className="v accent">{v.signal_dir === 'long' ? '偏多' : '偏空'}</div><div className="s">日线 + 60 分钟</div></div>
              </div>
              <div className="kv-row mt10"><span className="kv-k">合约</span><span className="kv-v">{d.contract_info.code}（主力识别 · 示例）</span></div>
              <div className="kv-row"><span className="kv-k">最后交易日</span><span className="kv-v">{d.contract_info.last_trade}</span></div>
              <div className="kv-row"><span className="kv-k">换月</span><span className="kv-v">{d.contract_info.roll}</span></div>
              <p className="card-sub mt10">技术面仅作为多维证据之一（权重 30%），不单独决定交易方向。合约月份由后端合约主数据规则生成。</p>
            </>
          )}
          {tab === '基本面' && (d.fundamental ? (
            <>
              <div className="meta-row"><span>来源：交易所公开口径（模拟）</span><span>数据时间：12-24 收盘</span><span className="meta-badge">模拟</span></div>
              <table className="table mt8">
                <thead><tr><th className="l">指标</th><th>最新值</th><th className="l">状态 / 说明</th></tr></thead>
                <tbody>
                  <tr><td className="l">交易所库存</td><td className="num">{d.fundamental.inv} {d.fundamental.inv_unit}</td><td className="l">{d.fundamental.inv_trend}</td></tr>
                  <tr><td className="l">现货基差</td><td className="num">{d.fundamental.basis}</td><td className="l">{d.fundamental.basis_val}</td></tr>
                  <tr><td className="l">开工率</td><td className="num">{d.fundamental.op_rate}</td><td className="l">{d.fundamental.op_rate === '—' ? '不适用 / 未统计' : '周度口径'}</td></tr>
                  <tr><td className="l">供需状态</td><td className="num">{d.fundamental.supply}</td><td className="l">按库存趋势与基差综合</td></tr>
                </tbody>
              </table>
              <p className="card-sub mt10">基本面权重 20%；字段为独立的公开口径示例数据，不由评分推导。</p>
            </>
          ) : (
            <div className="banner banner-warn"><span className="bi">!</span><span>{v.name}（{v.code}）基本面数据未接入（V2 补齐）。该维度在 AI 研判中不参与评分。</span></div>
          ))}
          {tab === '产业链' && (
            <>
              <div className="banner banner-info mb12"><span className="bi">i</span><span>产业链模板按品种所属板块生成（模拟口径）。完整产业链数据库 V2 接入。</span></div>
              <div className="chain-grid">
                {chainFor(v.name, v.sector).map((s) => (
                  <div className="chain-stage" key={s.t}>
                    <div className="chain-head"><span className="chain-t">{s.t}</span><span className="tag">{s.m}</span></div>
                    {s.items.map(([k, val]) => <div className="kv-row" key={k}><span className="kv-k">{k}</span><span className="kv-v">{val}</span></div>)}
                  </div>
                ))}
              </div>
            </>
          )}
          {tab === '内外盘联动' && (linked.length ? (
            <>
              <div className="metric-grid">
                <div className="metric"><div className="k">外盘联动</div><div className="v" style={{ fontSize: 13 }}>{linked.map((g) => g.name).join(' / ')}</div><div className="s">汇率 / 税费折算（模拟）</div></div>
                {linked.map((g) => (
                  <div className="metric" key={g.code}><div className="k">{g.name}（{g.code}）</div><div className={'v ' + (g.chg_pct >= 0 ? 'up' : 'down')}>{pctStr(g.chg_pct)}</div><div className="s">{g.ccy} · {g.unit}</div></div>
                ))}
              </div>
              <p className="card-sub mt12">注意：不同交易所合约规格、计价货币、交易时区与时段不同，比价需统一折算，不能简单比较绝对价格。相关性 / 领先滞后关系 V2 接入真实历史数据计算。</p>
            </>
          ) : <div className="banner banner-info"><span className="bi">i</span><span>{v.name} 暂无对应外盘主力映射（V2 扩展）。</span></div>)}
          {tab === '资讯' && (
            <div>
              {news.loading ? <div className="muted">加载中…</div> : (news.data?.items || []).length === 0 ? <div className="muted">暂无关联资讯</div> :
                (news.data?.items || []).map((n) => (
                  <div className="news-compact" key={n.id}>
                    <span className={'dot ' + (n.dir === 'up' ? 'dot-danger' : n.dir === 'down' ? 'dot-ok' : 'dot-warn')} />
                    <span className="t">{n.title}</span><span className="tm">{n.t}</span>
                  </div>
                ))}
            </div>
          )}
          {tab === '研判' && (a ? (
            <>
              <div className="conclusion mb12">
                <span className="pill pill-accent">多头 {a.long_score} / 空头 {a.short_score}</span>
                <DirPillAny dir={a.direction} />
                <span className="tag">置信度 {a.confidence}</span>
                <span className="tag amber">{a.conclusion}</span>
              </div>
              {['技术', '资金', '基本面', '资讯', '宏观', '跨市场'].map((k) => {
                const val = a.dims[k];
                const sgn = (a.signed[k] ?? 0) >= 0;
                return (
                  <div className="dim-row" key={k}>
                    <div className="dim-k">{k}</div>
                    <div className={'bar ' + (sgn ? 'up' : 'down')}><i style={{ width: (val ?? 0) + '%' }} /></div>
                    <div className="dim-s">{val === null ? '—' : val}</div>
                  </div>
                );
              })}
              <button className="btn btn-primary mt12" onClick={() => go('ai', { code: v.code })}>查看完整研判与反向验证 →</button>
            </>
          ) : <div className="muted">{analysis.loading ? '分析中…' : '暂无分析'}</div>)}
        </Card>

        <Card className="c4" title={<><Icon name="verify" size={14} /> 风险提示</>} right={MockTag()}>
          <div className="kv-row"><span className="kv-k">主要风险</span><span className="kv-v">{v.signal_dir === 'long' ? '假突破 / 数据发布' : '假跌破 / 空头回补'}</span></div>
          <div className="kv-row"><span className="kv-k">统一失效价</span><span className="kv-v">{p ? fmtPrice(p.plan.stop) : '—'}</span></div>
          <div className="kv-row"><span className="kv-k">事件风险</span><span className="kv-v amber">今晚 21:30 PCE</span></div>
          <div className="kv-row"><span className="kv-k">数据充分性</span><span className="kv-v">{a?.sufficiency || '—'}</span></div>
          <div className="banner banner-info mt10"><span className="bi">i</span><span>止损不能保证在极端行情下按预期价格成交；信号需充分验证。</span></div>
        </Card>
      </div>
      <div className="card-sub mt8">当前持仓浮盈参考：{p ? signed(0) && '' : ''}</div>
    </>
  );
}
