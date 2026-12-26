import { useState } from 'react';
import { api } from '../api';
import { Card, ErrorBox, Icon, Loading, MockTag, Stat } from '../components';
import type { GoFn } from '../App';
import { toast } from '../toast';
import { fmt, signed, useAsync } from '../utils';
import type { Backtest, Predictions, Risk } from '../types';

type VTab = 'risk' | 'backtest' | 'predict' | 'data';
const TABS: [VTab, string][] = [['risk', '风控中心'], ['backtest', '策略回测'], ['predict', 'AI 预测评估'], ['data', '数据质量']];

export default function Verify({ tab, setTab }: { tab: string; setTab: (t: string) => void; go: GoFn }) {
  const active = (TABS.find((t) => t[0] === tab)?.[0] || 'risk') as VTab;
  return (
    <>
      <div className="toolbar mb12">
        <div className="seg wrap">{TABS.map(([k, l]) => <button key={k} className={active === k ? 'active' : ''} onClick={() => setTab(k)}>{l}</button>)}</div>
        <div className="grow" /><MockTag />
      </div>
      {active === 'risk' && <RiskTab />}
      {active === 'backtest' && <BacktestTab />}
      {active === 'predict' && <PredictTab />}
      {active === 'data' && <DataTab />}
    </>
  );
}

function RiskTab() {
  const { data, loading, error, reload } = useAsync<Risk>(() => api.risk(), []);
  const [modal, setModal] = useState(false);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox msg={error} onRetry={reload} />;
  const d = data!;
  const acc = d.account;
  const expo = d.exposure;
  const marginPct = (expo.total_margin / d.config.equity) * 100;

  const setEmergency = async (stop: boolean) => {
    try {
      await api.emergency(stop);
      toast(stop ? '已触发人工紧急停止（持久化）' : '已恢复交易（人工确认）', stop ? 'danger' : 'ok');
      reload(); setModal(false);
    } catch (e) { toast((e as Error).message, 'danger'); }
  };

  return (
    <>
      {d.emergency && (
        <div className="banner banner-danger mb14"><span className="bi">■</span><span><b>已触发人工紧急停止</b>：停止新开仓并进入风控模式，现有持仓保留但禁止加仓。正式版须由后端风控网关强制执行。</span></div>
      )}
      <div className="banner banner-warn mb14"><span className="bi">!</span><span>风控数值均由当前持仓、交易记录与参数实时计算（模拟数据）；正式版由独立后端风控网关执行，AI 不可绕过。</span></div>
      <div className="stats-grid">
        <Stat label="保证金占用" value={marginPct.toFixed(1) + '%'} foot={`上限 ${d.config.max_margin_pct}% · ${marginPct <= d.config.max_margin_pct ? '正常' : '超限'}`} />
        <Stat label="当日已实现盈亏" value={signed(acc.today_pnl, 0)} tone={acc.today_pnl >= 0 ? 'up' : 'down'} foot={`当日最大亏损限额 −¥${fmt(d.config.equity * 0.02, 0)}`} />
        <Stat label="累计最大回撤" value={'−' + acc.mdd.toFixed(1) + '%'} tone="down" foot="上限 −8% · 由资金曲线计算" />
        <Stat label="持仓合约 / 总手" value={<>{expo.contracts}<span className="muted" style={{ fontSize: 13, fontWeight: 500 }}> / {d.config.max_contracts} 个</span></>} foot={`总手 ${expo.total_lots}/${d.config.max_total_lots} · 单品种 ≤ ${d.config.max_single_lots}`} />
      </div>

      <div className="grid-12">
        <Card className="c7" title={<><Icon name="verify" size={14} /> 风控规则清单</>} sub="确定性程序执行 · 随参数与持仓实时更新">
          {d.rules.map((r) => (
            <div className="rule-row" key={r.name}>
              <div className="rule-main"><span className={'dot ' + (r.status === 'warn' ? 'dot-warn' : 'dot-ok')} /><span>{r.name}</span></div>
              <div className="flex items-center gap10">
                <div><div className="rule-cur">{r.current}</div><div className="rule-lim">限额 {r.limit}</div></div>
                <span className={'pill ' + (r.status === 'warn' ? 'pill-warn' : 'pill-ok')}>{r.status === 'warn' ? '预警' : '正常'}</span>
              </div>
            </div>
          ))}
        </Card>

        <Card className="c5" title={<><Icon name="scan" size={14} /> 当前风险敞口</>} sub="按板块 / 方向">
          <div className="card-sub" style={{ marginBottom: 6 }}>板块保证金敞口（占权益）</div>
          {Object.entries(expo.by_sector).map(([k, v]) => {
            const pct = (v / d.config.equity) * 100;
            return (
              <div className="expo-row" key={k}>
                <div className="expo-k">{k}</div>
                <div className={'bar ' + (k === '黑色' ? 'up' : k === '能化' ? 'down' : '')}><i style={{ width: Math.min(100, pct * 1.5) + '%' }} /></div>
                <div className="expo-v">{pct.toFixed(1)}%</div>
              </div>
            );
          })}
          <hr className="sep" />
          <div className="card-sub" style={{ marginBottom: 8 }}>人工控制</div>
          <button className="btn btn-danger btn-block btn-lg" onClick={() => setModal(true)}>■ 人工紧急停止</button>
          {d.emergency && <button className="btn btn-block mt8" onClick={() => setEmergency(false)}>确认恢复交易（需人工）</button>}
          <div className="card-sub mt8" style={{ textAlign: 'center' }}>状态持久化在后端 SQLite；正式版含权限、审批与后端拦截</div>
        </Card>
      </div>

      {modal && (
        <div className="modal-backdrop" onClick={() => setModal(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-ico"><Icon name="verify" size={22} /></div>
            <div className="modal-title">确认人工紧急停止？</div>
            <div className="modal-text">触发后系统将<b>立即停止新开仓</b>并进入风控模式，现有持仓保留但禁止加仓。该操作需人工确认后恢复。</div>
            <div className="modal-actions">
              <button className="btn" onClick={() => setModal(false)}>取消</button>
              <button className="btn btn-danger" onClick={() => setEmergency(true)}>确认停止</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

function BacktestTab() {
  const { data, loading, error, reload } = useAsync<Backtest>(() => api.backtest(), []);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox msg={error} onRetry={reload} />;
  const b = data!;
  return (
    <>
      <div className="banner banner-warn mb14"><span className="bi">!</span><span><b>基础回测框架（模拟）</b>：当前结果为合成行情上的模拟回测，用于演示流程与数据结构，不构成策略有效性结论。{b.data_status}</span></div>
      <div className="grid-12">
        <Card className="c5" title={<><Icon name="verify" size={14} /> 回测配置</>} sub="历史行情回放 · 样本内外测试">
          {Object.entries(b.config).map(([k, v]) => (
            <div className="kv-row" key={k}><span className="kv-k">{k}</span><span className="kv-v">{v}</span></div>
          ))}
        </Card>
        <Card className="c7" title={<><Icon name="verify" size={14} /> 回测结果（样本内 + 样本外）</>} sub="费用与换月已计入">
          <div className="metric-grid" style={{ gridTemplateColumns: 'repeat(4, 1fr)' }}>
            {b.metrics.map(([k, v]) => <div className="metric" key={k}><div className="k">{k}</div><div className="v">{v}</div></div>)}
          </div>
          <hr className="sep" />
          <div className="flex gap10">
            <div style={{ flex: 1 }}>
              <div className="card-title" style={{ fontSize: 12, marginBottom: 4 }}>样本内</div>
              {b.inSample.map(([k, v]) => <div className="kv-row" key={k}><span className="kv-k">{k}</span><span className="kv-v">{v}</span></div>)}
            </div>
            <div style={{ flex: 1 }}>
              <div className="card-title" style={{ fontSize: 12, marginBottom: 4 }}>样本外</div>
              {b.outSample.map(([k, v]) => <div className="kv-row" key={k}><span className="kv-k">{k}</span><span className="kv-v">{v}</span></div>)}
            </div>
          </div>
          <div className="banner banner-info mt12"><span className="bi">i</span><span>样本外表现弱于样本内，说明策略可能过拟合；正式版需做参数敏感性分析与滚动验证。</span></div>
        </Card>
        <Card className="c12" title={<><Icon name="verify" size={14} /> 防未来数据泄漏</>} sub="回测硬性要求">
          {b.guards.map((g) => (
            <div className="check-item" key={g}>
              <div className="check-ico check-ok">✓</div>
              <div className="check-main"><div className="cn">{g}</div></div>
            </div>
          ))}
          <div className="banner banner-info mt10"><span className="bi">i</span><span>回测只能使用当时已公开且系统可获得的信息，不能用后来公布的数据解释过去的交易。</span></div>
        </Card>
      </div>
    </>
  );
}

function PredictTab() {
  const { data, loading, error, reload } = useAsync<Predictions>(() => api.predictions(), []);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox msg={error} onRetry={reload} />;
  const items = data!.items;
  const verified = items.filter((p) => p.status === '已验证');
  const correct = verified.filter((p) => p.correct).length;
  return (
    <>
      <div className="banner banner-warn mb14"><span className="bi">!</span><span><b>AI 预测效果评估（模拟记录）</b>：每次判断保存结论、数据快照、置信度与失效条件，之后对照真实结果统计有效性。样本量很小，仅供流程演示。</span></div>
      <div className="stats-grid">
        <Stat label="已验证预测" value={verified.length} foot={`评估中 ${items.length - verified.length} 条`} />
        <Stat label="方向准确率" value={verified.length ? ((correct / verified.length) * 100).toFixed(1) + '%' : '—'} foot={`${correct} / ${verified.length}（模拟）`} />
        <Stat label="样本量" value={items.length} foot="样本过少，暂不用于参数调整" />
        <Stat label="记录机制" value={<span style={{ fontSize: 16 }}>快照 + 失效条件</span>} foot="可追溯、可比对" />
      </div>
      <Card title={<><Icon name="ai" size={14} /> 预测记录与实际对照</>} sub="每次判断留痕 · 结束后复盘" bodyStyle={{ padding: '6px 8px 10px' }}>
        <table className="table">
          <thead><tr><th className="l">日期</th><th className="l">品种</th><th className="c">方向</th><th className="c">周期</th><th className="c">置信度</th><th>预测时价格</th><th>实际价格</th><th className="c">结果</th><th className="l">说明</th></tr></thead>
          <tbody>
            {items.map((p, i) => (
              <tr key={i}>
                <td className="l muted">{p.date}</td>
                <td className="l"><span className="code">{p.code}</span> {p.name}</td>
                <td className="c"><span className={'pill ' + (p.dir === 'long' ? 'pill-up' : 'pill-down')}>{p.dir === 'long' ? '多头' : '空头'}</span></td>
                <td className="c">{p.horizon}</td><td className="c"><span className="tag">{p.conf}</span></td>
                <td className="num">{fmt(p.entry, 0)}</td><td className="num">{p.actual === null ? '—' : fmt(p.actual, 0)}</td>
                <td className="c">{p.status === '已验证' ? (p.correct ? <span className="pill pill-ok">有效</span> : <span className="pill pill-danger">偏差</span>) : <span className="pill pill-neutral">评估中</span>}</td>
                <td className="l muted">{p.note}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  );
}

function DataTab() {
  const { data, loading, error, reload } = useAsync(() => api.dataQuality(), []);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox msg={error} onRetry={reload} />;
  const rows = data!.sources;
  return (
    <div className="grid-12">
      <Card className="c8" title={<><Icon name="verify" size={14} /> 数据源健康度</>} sub="行情 · 资讯 · 基本面 · 宏观" bodyStyle={{ padding: '6px 8px 10px' }}>
        <table className="table">
          <thead><tr><th className="l">数据源</th><th className="c">类型</th><th className="c">状态</th><th className="c">延迟</th><th className="c">覆盖</th><th className="l">最后更新</th><th className="c">可信度</th></tr></thead>
          <tbody>
            {rows.map((s) => (
              <tr key={s.name}>
                <td className="l">{s.name}</td>
                <td className="c"><span className="tag">{s.type}</span></td>
                <td className="c"><span className={'pill ' + (s.status === '模拟' ? 'pill-warn' : 'pill-neutral')}>{s.status}</span></td>
                <td className="c">{s.delay}</td><td className="c">{s.cover}</td>
                <td className="l muted">{s.updated}</td><td className="c">{s.conf}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="chips mt10">
          {['模拟', '已连接', '正常', '延迟', '部分缺失', '异常', '未接入', '断开'].map((x) => <span key={x} className={'tag ' + (x === '模拟' ? 'amber' : '')}>{x}</span>)}
        </div>
        <div className="card-sub mt8">状态口径：区分“接口连接”与“数据有效”。原型全部为模拟数据；正式版接入 CTP 行情、交易所公开口径、资讯源与 DeepSeek。</div>
      </Card>
      <Card className="c4" title={<><Icon name="verify" size={14} /> 数据治理字段</>} sub="每条重要数据的统一属性">
        {[['来源', '来源机构'], ['时间', '原始发布时间 / 采集时间 / 交易时间'], ['状态', '正常 / 延迟 / 缺失 / 异常'], ['类型', '实时 / 历史 / 估算 / 模拟'], ['可信度', '来源可靠性与数据质量'], ['修订', '数据是否经修订及版本'], ['关联', '关联品种与事件'], ['原文', '原始数据或原文链接']].map(([k, v]) => (
          <div className="kv-row" key={k}><span className="kv-k">{k}</span><span className="kv-v" style={{ fontWeight: 500, textAlign: 'right', maxWidth: '70%' }}>{v}</span></div>
        ))}
        <div className="banner banner-info mt10"><span className="bi">i</span><span>同时需解决国内外时区、节假日、夜盘、换月与计价单位差异。</span></div>
      </Card>
    </div>
  );
}
