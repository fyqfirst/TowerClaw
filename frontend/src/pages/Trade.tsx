import { useEffect, useState } from 'react';
import { api } from '../api';
import { Card, DirPill, ErrorBox, Icon, Loading, MockTag, Stat } from '../components';
import type { GoFn } from '../App';
import { toast } from '../toast';
import { equitySvg } from '../charts';
import { fmt, fmtPrice, pctStr, signed, useAsync } from '../utils';
import type { Analysis, Config, Meta, Paper, PlanResult, Predictions, WatchItem } from '../types';

type TradeTab = 'plan' | 'watch' | 'paper' | 'review';
const TABS: [TradeTab, string][] = [['plan', '交易计划'], ['watch', '观察池'], ['paper', '模拟交易'], ['review', '交易复盘']];

function CfgNum({ label, k, value, suffix, onDone }: { label: string; k: string; value: number; suffix?: string; onDone: (k: string, v: number) => Promise<boolean> }) {
  const [v, setV] = useState(String(value));
  useEffect(() => { setV(String(value)); }, [value]);
  return (
    <label className="cfg-field">
      <span>{label}</span>
      <span className="cfg-in">
        <input className="input" type="number" value={v} onChange={(e) => setV(e.target.value)}
          onBlur={async () => {
            const n = parseFloat(v);
            if (isNaN(n) || n === value) { setV(String(value)); return; }
            const ok = await onDone(k, n);
            if (!ok) setV(String(value));
          }} />
        {suffix && <i>{suffix}</i>}
      </span>
    </label>
  );
}

export default function Trade({ code, setCode, go, tab, setTab }: {
  code: string; setCode: (c: string) => void; go: GoFn; tab: string; setTab: (t: string) => void;
}) {
  const meta = useAsync<Meta>(() => api.meta(), []);
  const plan = useAsync<PlanResult>(() => api.plan(code), [code]);
  const analysis = useAsync<Analysis>(() => api.analysis(code), [code]);
  const watch = useAsync(() => api.watchlist(), []);
  const paper = useAsync<Paper>(() => api.paper(), []);
  const pred = useAsync<Predictions>(() => api.predictions(), []);
  const active = (TABS.find((t) => t[0] === tab)?.[0] || 'plan') as TradeTab;

  const commitCfg = async (k: string, v: number) => {
    try {
      await api.putConfig(k, v);
      toast('参数已更新', 'ok');
      meta.reload(); plan.reload(); paper.reload();
      return true;
    } catch (e) {
      toast((e as Error).message, 'danger');
      return false;
    }
  };

  const doAddWatch = async () => {
    try {
      await api.addWatch(code);
      toast(`${code} 已加入观察池（条件触发后生成演示委托）`, 'ok');
      watch.reload();
    } catch (e) { toast((e as Error).message, 'danger'); }
  };

  const reloadAllPaper = () => { paper.reload(); watch.reload(); };

  return (
    <>
      <div className="toolbar mb12">
        <div className="seg wrap">
          {TABS.map(([k, label]) => <button key={k} className={active === k ? 'active' : ''} onClick={() => setTab(k)}>{label}</button>)}
        </div>
        <div className="grow" />
        <MockTag />
      </div>

      {active === 'plan' && <PlanTab code={code} setCode={setCode} go={go} meta={meta} plan={plan} analysis={analysis} onAddWatch={doAddWatch} onCfg={commitCfg} />}
      {active === 'watch' && <WatchTab watch={watch} onOrder={async (c) => {
        try { await api.watchOrder(c); toast(`${c} 已生成“待撮合”演示委托`, 'ok'); watch.reload(); setTab('paper'); paper.reload(); }
        catch (e) { toast((e as Error).message, 'danger'); }
      }} onRemove={async (c) => {
        try { await api.removeWatch(c); toast(`${c} 已从观察池移除`, 'ok'); watch.reload(); }
        catch (e) { toast((e as Error).message, 'danger'); }
      }} onGoPlan={() => setTab('plan')} />}
      {active === 'paper' && <PaperTab paper={paper} onSim={async () => {
        try { const r = await api.simRun(); toast(`演示撮合完成：处理 ${r.handled} 笔，成交 ${r.filled} 笔`, 'ok'); reloadAllPaper(); }
        catch (e) { toast((e as Error).message, 'danger'); }
      }} onStops={async () => {
        try { const r = await api.checkStops(); toast(r.closed ? `止损检查：${r.closed} 笔触发并平仓（演示）` : '止损检查完成：无持仓触发', r.closed ? 'warn' : 'ok'); reloadAllPaper(); }
        catch (e) { toast((e as Error).message, 'danger'); }
      }} onCancel={async (id) => {
        try { await api.cancelOrder(id); toast('已撤单', 'ok'); paper.reload(); }
        catch (e) { toast((e as Error).message, 'danger'); }
      }} />}
      {active === 'review' && <ReviewTab paper={paper} pred={pred} />}
    </>
  );
}

function PlanTab({ code, setCode, go, meta, plan, analysis, onAddWatch, onCfg }: {
  code: string; setCode: (c: string) => void; go: GoFn;
  meta: { data?: Meta }; plan: { data?: PlanResult; loading: boolean; error?: string; reload: () => void };
  analysis: { data?: Analysis };
  onAddWatch: () => void; onCfg: (k: string, v: number) => Promise<boolean>;
}) {
  if (plan.loading && !plan.data) return <Loading />;
  if (plan.error) return <ErrorBox msg={plan.error} onRetry={plan.reload} />;
  const p = plan.data!;
  const cfg: Config | undefined = meta.data?.config;
  const a = analysis.data;
  const v = meta.data?.instruments.find((x) => x.code === code);
  const isLong = p.plan.dir === 'long';
  const chk = [
    { ok: p.passed, n: '最终建议手数', s: `min(风险, 可用保证金, 集中度, 持仓数) = ${p.final_lots} 手（瓶颈：${p.binding}）`, v: p.passed ? p.final_lots + ' 手' : '0 手' },
    { ok: p.total_margin <= p.max_margin_amt, n: '总保证金占用', s: `${p.final_lots} 手 × ¥${fmt(p.margin_per_lot, 0)} = ¥${fmt(p.total_margin, 0)} / 上限 ¥${fmt(p.max_margin_amt, 0)}`, v: (p.total_margin / (cfg?.equity || 1) * 100).toFixed(1) + '%' },
    { ok: p.total_risk <= p.risk_budget, n: '总止损风险', s: `${p.final_lots} 手 × ¥${fmt(p.risk_per_lot, 0)} = ¥${fmt(p.total_risk, 0)} / 预算 ¥${fmt(p.risk_budget, 0)}`, v: (p.total_risk / (cfg?.equity || 1) * 100).toFixed(2) + '%' },
    { ok: true, n: '合约规则', s: `${v?.contract || code} · 乘数 ${v?.mult} · 最小变动 ${v?.tick} · 保证金率 ${((v?.margin_rate || 0) * 100).toFixed(0)}% + 券商缓冲 ${((cfg?.broker_buffer || 0) * 100).toFixed(0)}%`, v: '模拟' },
  ];
  const constraints = [
    ['单笔风险', p.risk_lots, `风险预算 ¥${fmt(p.risk_budget, 0)} ÷ 单手总风险 ¥${fmt(p.risk_per_lot, 0)}（价格 ¥${fmt(p.risk_per_lot_price, 0)} + 成本 ¥${fmt(p.cost_per_lot, 0)}）`],
    ['可用保证金', p.margin_lots, `可用额度 ¥${fmt(p.avail_margin, 0)}（上限 ¥${fmt(p.max_margin_amt, 0)} − 已占用 ¥${fmt(p.max_margin_amt - p.avail_margin, 0)}）÷ 一手保证金 ¥${fmt(p.margin_per_lot, 0)}`],
    ['板块集中度', p.conc_lots, `敞口 ¥${fmt(p.sector_used, 0)} / 上限 ¥${fmt(p.sector_cap, 0)}，剩余 ¥${fmt(p.sector_remain, 0)}`],
    ['持仓数量', p.pos_lots, `合约剩余 ${p.contracts_left} · 总手剩余 ${p.lots_left} · 单品种剩余 ${p.single_left}`],
  ] as [string, number, string][];
  const canWatch = p.passed && !a?.mismatch && a?.direction !== 'neutral';

  return (
    <>
      <div className="toolbar mb12">
        <span className="card-sub">品种</span>
        <div className="chips">
          {['RB', 'CU', 'I', 'SC', 'SA', 'M', 'AU', 'JM'].map((c) => (
            <button key={c} className={'chip' + (code === c ? ' active' : '')} onClick={() => setCode(c)}>{c}</button>
          ))}
        </div>
      </div>

      {cfg && (
        <div className="card mb14">
          <div className="card-body" style={{ padding: '12px 14px' }}>
            <div className="card-sub mb12">仓位引擎参数（可配置 · 校验后实时重算）</div>
            <div className="cfg-grid">
              <CfgNum label="账户权益" k="equity" value={cfg.equity} suffix="元" onDone={onCfg} />
              <CfgNum label="单笔风险预算" k="risk_budget_pct" value={cfg.risk_budget_pct} suffix="%" onDone={onCfg} />
              <CfgNum label="止损距离" k="stop_pct" value={cfg.stop_pct} suffix="%" onDone={onCfg} />
              <CfgNum label="最大保证金占用" k="max_margin_pct" value={cfg.max_margin_pct} suffix="%" onDone={onCfg} />
              <CfgNum label="券商保证金缓冲" k="broker_buffer" value={cfg.broker_buffer} onDone={onCfg} />
            </div>
            <div className="card-sub mt8">参数越界会被后端拒绝并提示；变更写入审计。保证金 = 上限 − 已占用。</div>
          </div>
        </div>
      )}

      {a && (a.direction === 'neutral' || a.mismatch) && (
        <div className="banner banner-warn mb14"><span className="bi">!</span><span>AI 研判当前为「{a.conclusion}」{a.mismatch ? '（与量化初筛方向不一致）' : ''}；建议保持观察、不执行计划。</span></div>
      )}

      <div className="grid-12">
        <Card className="c8" title={<><Icon name="trade" size={14} /> {v?.name || code} · 统一交易计划（{p.plan.version}）</>}
          right={<><DirPill dir={p.plan.dir} /> <span className={'pill ' + (p.passed ? 'pill-ok' : 'pill-danger')}>{p.passed ? '风控通过' : '风控拦截'}</span>{MockTag()}</>}>
          <div className="plan-rows">
            <div className="plan-row"><div className="plan-k">研究方向</div><div className="plan-v">{isLong ? '条件式做多' : '条件式做空'} <span className="tag">{v?.contract}</span><span className="tag">日线 · 最长持仓 {p.plan.max_hold_days} 天</span></div></div>
            <div className="plan-row"><div className="plan-k">计划入场价</div><div className="plan-v">{fmtPrice(p.plan.entry)} 附近（有效{isLong ? '突破 / 回踩企稳' : '跌破 / 反抽承压'}确认）</div></div>
            <div className="plan-row"><div className="plan-k">结构失效 / 止损</div><div className="plan-v">{isLong ? '跌破' : '站上'} <b>{fmtPrice(p.plan.stop)}</b>（{p.plan.stop_method} · 距入场 {p.plan.stop_pct}%，已按最小变动 {p.plan.tick} 取整）</div></div>
            <div className="plan-row"><div className="plan-k">止盈目标</div><div className="plan-v">T1 <b>{fmtPrice(p.plan.target1)}</b>（减半仓）· T2 <b>{fmtPrice(p.plan.target2)}</b>（移动止损）</div></div>
            <div className="plan-row"><div className="plan-k">预估盈亏比</div><div className="plan-v">{p.plan.rr.toFixed(2)} : 1（不含成本；成本 ¥{fmt(p.cost_per_lot, 0)}/手）</div></div>
            <div className="plan-row"><div className="plan-k">仓位计算</div><div className="plan-v">
              一手保证金 ¥{fmt(p.margin_per_lot, 0)} · 单手价格风险 ¥{fmt(p.risk_per_lot_price, 0)} + 成本 ¥{fmt(p.cost_per_lot, 0)} = 单手总风险 ¥{fmt(p.risk_per_lot, 0)}<br />
              <b className={p.passed ? 'accent' : 'up'}>建议手数：{p.passed ? `${p.final_lots} 手（总保证金 ¥${fmt(p.total_margin, 0)}，总风险 ¥${fmt(p.total_risk, 0)}，瓶颈：${p.binding}）` : '0 手 · 最小一手即超出资金 / 风险承受，直接排除，仅保留观察'}</b>
            </div></div>
            <div className="plan-row"><div className="plan-k">主要风险</div><div className="plan-v">{isLong ? '假突破、重大数据发布（今晚 21:30 PCE）、美元走强' : '假跌破、空头回补、政策与地缘扰动'}</div></div>
            <div className="plan-row"><div className="plan-k">当前操作</div><div className="plan-v"><span className={'pill ' + (p.passed ? 'pill-warn' : 'pill-danger')}>{p.passed ? '观察，等待条件触发' : '不参与（资金匹配不足）'}</span></div></div>
          </div>
          <div className="flex gap8 mt14">
            <button className="btn btn-primary" disabled={!canWatch} onClick={onAddWatch}>加入观察池</button>
            <button className="btn" onClick={() => window.alert('原型演示：交易计划导出接口待接入。')}>导出交易计划</button>
            <button className="btn" onClick={() => go('ai', { code })}>查看反向验证</button>
          </div>
        </Card>

        <Card className="c4" title={<><Icon name="verify" size={14} /> 仓位约束（取最小值）</>} sub="程序强制执行 · 不可绕过">
          {constraints.map(([n, lots, s]) => (
            <div className="check-item" key={n}>
              <div className={'check-ico ' + (lots >= 1 ? 'check-ok' : 'check-bad')}>{Math.max(0, lots)}</div>
              <div className="check-main">
                <div className="cn">{n}约束 → 最多 {Math.max(0, lots)} 手{n === p.binding && <span className="tag amber" style={{ marginLeft: 6 }}>约束瓶颈</span>}</div>
                <div className="cs">{s}</div>
              </div>
            </div>
          ))}
          <hr className="sep" />
          {chk.map((c) => (
            <div className="check-item" key={c.n}>
              <div className={'check-ico ' + (c.ok ? 'check-ok' : 'check-bad')}>{c.ok ? '✓' : '✕'}</div>
              <div className="check-main"><div className="cn">{c.n}</div><div className="cs">{c.s}</div></div>
              <div className={'check-val ' + (c.ok ? '' : 'up')}>{c.v}</div>
            </div>
          ))}
          <hr className="sep" />
          {p.passed
            ? <div className="banner banner-ok"><span className="bi">✓</span><span>风控通过：按最终手数计算的总保证金与总风险均在限额内，可按条件触发进入模拟盘。</span></div>
            : <div className="banner banner-danger"><span className="bi">!</span><span>风控拦截：约束瓶颈为「{p.binding}」，最小一手无法满足资金 / 风险约束，{code} 已自动排除，仅保留观察。</span></div>}
        </Card>
      </div>
    </>
  );
}

function WatchTab({ watch, onOrder, onRemove, onGoPlan }: {
  watch: { data?: { items: WatchItem[]; emergency: boolean }; loading: boolean; error?: string; reload: () => void };
  onOrder: (c: string) => void; onRemove: (c: string) => void; onGoPlan: () => void;
}) {
  if (watch.loading && !watch.data) return <Loading />;
  if (watch.error) return <ErrorBox msg={watch.error} onRetry={watch.reload} />;
  const items = watch.data?.items || [];
  if (!items.length) {
    return (
      <Card>
        <div style={{ textAlign: 'center', padding: 34 }}>
          <div className="card-title" style={{ justifyContent: 'center', marginBottom: 8 }}><Icon name="trade" size={14} /> 观察池为空</div>
          <div className="card-sub" style={{ maxWidth: 520, margin: '0 auto 14px', lineHeight: 1.6 }}>到「交易计划」选择一个风控通过且 AI 方向一致的品种，点击「加入观察池」。观察池持久化在后端 SQLite。</div>
          <button className="btn btn-primary" onClick={onGoPlan}>前往交易计划</button>
        </div>
      </Card>
    );
  }
  return (
    <Card title={<><Icon name="trade" size={14} /> 机会观察池</>} sub="生成“待撮合”演示委托 · 不会自动成交"
      bodyStyle={{ padding: '6px 8px 10px' }}>
      <table className="table">
        <thead><tr><th className="l">品种</th><th>触发价</th><th>失效/止损</th><th>目标</th><th>手数</th><th className="c">状态</th><th className="c">操作</th></tr></thead>
        <tbody>
          {items.map((w) => (
            <tr key={w.code}>
              <td className="l"><span className="code">{w.code}</span></td>
              <td className="num">{fmtPrice(w.entry)}</td>
              <td className="num">{fmtPrice(w.stop)}</td>
              <td className="num">{fmtPrice(w.target)}</td>
              <td className="num">{w.lots} 手</td>
              <td className="c"><span className="pill pill-warn">{w.status}</span></td>
              <td className="c">
                <button className="btn" disabled={watch.data?.emergency} onClick={() => onOrder(w.code)} style={{ marginRight: 6 }}>生成演示委托</button>
                <button className="btn" onClick={() => onRemove(w.code)}>移除</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="card-sub" style={{ padding: '10px 8px 4px' }}>正式版由后端条件监控与撮合引擎执行；当前为本地演示规则。</div>
    </Card>
  );
}

function PaperTab({ paper, onSim, onStops, onCancel }: {
  paper: { data?: Paper; loading: boolean; error?: string; reload: () => void };
  onSim: () => void; onStops: () => void; onCancel: (id: string) => void;
}) {
  if (paper.loading && !paper.data) return <Loading />;
  if (paper.error) return <ErrorBox msg={paper.error} onRetry={paper.reload} />;
  const d = paper.data!;
  const acc = d.account;
  const expo = d.exposure;
  return (
    <>
      <div className="stats-grid six">
        <Stat label="总权益（动态）" value={'¥' + fmt(acc.equity, 0)} delta={pctStr((acc.equity - acc.initial) / acc.initial * 100)} />
        <Stat label="今日已实现盈亏" value={(acc.today_pnl >= 0 ? '+¥' : '−¥') + fmt(Math.abs(acc.today_pnl), 0)} tone={acc.today_pnl >= 0 ? 'up' : 'down'} foot="由交易记录计算" />
        <Stat label="胜率" value={acc.win_rate.toFixed(1) + '%'} foot={`${acc.wins} 胜 / ${acc.losses} 负`} />
        <Stat label="盈亏比" value={acc.pl_ratio.toFixed(2)} foot="平均盈利 / 平均亏损" />
        <Stat label="最大回撤" value={'−' + acc.mdd.toFixed(1) + '%'} tone="down" foot="由资金曲线计算" />
        <Stat label="保证金占用" value={(expo.total_margin / 15000 * 0).toString() === '' ? '' : ((expo.total_margin / (expo.total_margin + 1)) * 0).toString()} foot="" />
      </div>
      <div style={{ display: 'none' }}>{expo.total_lots}</div>
      <div className="grid-12">
        <Card className="c8" title={<><Icon name="trade" size={14} /> 资金曲线 {MockTag()}</>} sub={`初始 ¥50,000 · 已实现 ¥${fmt(acc.realized, 0)} · 浮动 ¥${fmt(acc.floating, 0)}`}>
          <div dangerouslySetInnerHTML={{ __html: equitySvg(d.equity_curve) }} />
        </Card>
        <Card className="c4" title={<><Icon name="verify" size={14} /> 演示撮合引擎</>} sub="非自动成交 · 本地模拟规则">
          <div className="banner banner-info mb12"><span className="bi">i</span><span>按“触发价 + 滑点”撮合，收取手续费并更新持仓 / 资金；支持撤单与止损止盈检查。</span></div>
          <button className="btn btn-primary btn-block mb12" onClick={onSim}>运行演示撮合（待撮合委托）</button>
          <button className="btn btn-block mb12" onClick={onStops}>检查止损 / 止盈（当前价）</button>
          <div className="kv-row"><span className="kv-k">待撮合委托</span><span className="kv-v">{d.orders.filter((o) => o.status === '待撮合').length} 笔</span></div>
          <div className="kv-row"><span className="kv-k">持仓合约 / 总手</span><span className="kv-v">{expo.contracts} 个 / {expo.total_lots} 手</span></div>
          <div className="kv-row"><span className="kv-k">浮盈合计</span><span className={'kv-v ' + (acc.floating >= 0 ? 'up' : 'down')}>{signed(acc.floating, 0)}</span></div>
        </Card>

        <Card className="c12" title={<><Icon name="trade" size={14} /> 当前持仓</>} sub="随撮合 / 止损止盈动态更新" bodyStyle={{ padding: '6px 8px 10px' }}>
          <table className="table">
            <thead><tr><th className="l">品种</th><th className="c">方向</th><th>手数</th><th>开仓价</th><th>现价</th><th>浮动盈亏</th><th>止损价</th></tr></thead>
            <tbody>
              {d.positions.map((p, i) => {
                const pnl = (p.dir === 'long' ? p.price - p.open : p.open - p.price) * p.mult * p.lots;
                return (
                  <tr key={i}>
                    <td className="l"><div className="vname"><span className="code">{p.code}</span><div><div className="nm">{p.name}</div><div className="ex">{p.contract}</div></div></div></td>
                    <td className="c"><DirPill dir={p.dir} /></td>
                    <td className="num">{p.lots}</td><td className="num">{fmtPrice(p.open)}</td><td className="num">{fmtPrice(p.price)}</td>
                    <td className={'num ' + (pnl >= 0 ? 'up' : 'down')}>{signed(pnl, 0)}</td><td className="num">{fmtPrice(p.stop)}</td>
                  </tr>
                );
              })}
              {d.positions.length === 0 && <tr><td colSpan={7} className="c muted" style={{ padding: 24 }}>暂无持仓</td></tr>}
            </tbody>
          </table>
        </Card>

        <Card className="c8" title={<><Icon name="scan" size={14} /> 委托 / 条件单（状态机）</>} sub="待撮合 → 已成交 / 已撤单 / 被风控拦截" bodyStyle={{ padding: '6px 8px 10px' }}>
          <table className="table">
            <thead><tr><th className="l">时间</th><th className="l">品种</th><th className="c">方向</th><th className="c">类型</th><th>手数</th><th>价格</th><th>手续费</th><th className="c">状态</th><th className="l">备注</th><th className="c">操作</th></tr></thead>
            <tbody>
              {d.orders.map((o) => {
                const canCancel = o.status === '待撮合' || o.status === '监控中';
                const st = (o.status === '已成交' || o.status === '已触发' || o.status === '已生成') ? 'pill-ok' : o.status === '待撮合' || o.status === '监控中' ? 'pill-accent' : o.status === '被风控拦截' ? 'pill-danger' : 'pill-neutral';
                return (
                  <tr key={o.id}>
                    <td className="l muted">{o.time}</td>
                    <td className="l"><div className="vname"><span className="code">{o.code}</span><span className="nm">{o.name}</span></div></td>
                    <td className="c"><span className={'pill ' + (o.dir === 'buy' ? 'pill-up' : 'pill-down')}>{o.dir === 'buy' ? '买入' : '卖出'}</span></td>
                    <td className="c">{o.type}</td><td className="num">{o.lots}</td><td className="num">{fmtPrice(o.price)}</td>
                    <td className="num">¥{fmt(o.fee || 0, 0)}</td>
                    <td className="c"><span className={'pill ' + st}>{o.status}</span></td>
                    <td className="l muted">{o.note}</td>
                    <td className="c">{canCancel ? <button className="btn" onClick={() => onCancel(o.id)}>撤单</button> : <span className="muted">—</span>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>

        <Card className="c4" title={<><Icon name="trade" size={14} /> 已平仓交易</>} sub="含当日平仓记录" bodyStyle={{ padding: '6px 8px 10px' }}>
          <table className="table">
            <thead><tr><th className="l">日期</th><th className="l">品种</th><th>手数</th><th>盈亏</th></tr></thead>
            <tbody>
              {d.trades.slice().reverse().map((t, i) => (
                <tr key={i}><td className="l muted">{t.date}</td><td className="l"><span className="code">{t.code}</span></td><td className="num">{t.lots}</td><td className={'num ' + (t.pnl >= 0 ? 'up' : 'down')}>{signed(t.pnl, 0)}</td></tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
    </>
  );
}

function ReviewTab({ paper, pred }: { paper: { data?: Paper }; pred: { data?: Predictions } }) {
  const trades = paper.data?.trades || [];
  const items = pred.data?.items || [];
  return (
    <div className="grid-12">
      <Card className="c12" title={<><Icon name="trade" size={14} /> 交易复盘（按笔）</>} sub="交易理由 · 信号来源 · 执行偏差 · 结果" bodyStyle={{ padding: '6px 8px 10px' }}>
        <table className="table">
          <thead><tr><th className="l">日期</th><th className="l">品种</th><th className="c">方向</th><th>手数</th><th>开仓</th><th>平仓</th><th>盈亏</th></tr></thead>
          <tbody>
            {trades.slice().reverse().map((t, i) => (
              <tr key={i}>
                <td className="l muted">{t.date}</td><td className="l"><span className="code">{t.code}</span> {t.name}</td>
                <td className="c"><DirPill dir={t.dir} /></td><td className="num">{t.lots}</td>
                <td className="num">{fmtPrice(t.open)}</td><td className="num">{fmtPrice(t.close)}</td>
                <td className={'num ' + (t.pnl >= 0 ? 'up' : 'down')}>{signed(t.pnl, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <Card className="c7" title={<><Icon name="ai" size={14} /> AI 预测 vs 实际</>} sub="长期验证研究能力 · 模拟记录" bodyStyle={{ padding: '6px 8px 10px' }}>
        <table className="table">
          <thead><tr><th className="l">日期</th><th className="l">品种</th><th className="c">预测</th><th className="c">结果</th><th className="l">说明</th></tr></thead>
          <tbody>
            {items.slice(0, 6).map((p, i) => (
              <tr key={i}>
                <td className="l muted">{p.date}</td><td className="l"><span className="code">{p.code}</span> {p.name}</td>
                <td className="c"><DirPill dir={p.dir} /></td>
                <td className="c">{p.status === '已验证' ? (p.correct ? <span className="pill pill-ok">有效</span> : <span className="pill pill-danger">偏差</span>) : <span className="pill pill-neutral">评估中</span>}</td>
                <td className="l muted td-wrap">{p.note}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <Card className="c5" title={<><Icon name="verify" size={14} /> 复盘要点</>}>
        <div className="kv-row"><span className="kv-k">盈利单共性</span><span className="kv-v" style={{ fontWeight: 500, textAlign: 'right' }}>趋势启动 + 量仓确认</span></div>
        <div className="kv-row"><span className="kv-k">亏损单共性</span><span className="kv-v" style={{ fontWeight: 500, textAlign: 'right' }}>入场偏早 / 追单</span></div>
        <div className="kv-row"><span className="kv-k">下一步改进</span><span className="kv-v" style={{ fontWeight: 500, textAlign: 'right' }}>严格执行条件触发，不追单</span></div>
        <div className="banner banner-info mt10"><span className="bi">i</span><span>复盘为模拟数据；正式版由程序统计 + AI 归因生成。</span></div>
      </Card>
    </div>
  );
}
