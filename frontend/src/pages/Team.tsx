import { useState } from 'react';
import { api } from '../api';
import { Card, Loading } from '../components';
import { toast } from '../toast';
import { fmt, useAsync, yuan } from '../utils';

function pillClass(color: string): string {
  switch (color) {
    case 'green': return 'pill pill-ok';
    case 'red': return 'pill pill-danger';
    case 'amber': return 'pill pill-warn';
    case 'blue': return 'pill pill-accent';
    case 'purple': return 'pill pill-accent';
    default: return 'pill pill-neutral';
  }
}

export default function Team() {
  const { data, loading, error, reload } = useAsync<any>(() => api.aitcDashboard(), []);
  const [busy, setBusy] = useState('');

  const run = async (action: string, extra?: Record<string, unknown>) => {
    setBusy(action);
    try {
      await api.aitcCommand({ action, ...(extra || {}) });
      toast(action === 'cycle' ? 'AITC 每日流程已执行' : action === 'review' ? '周度复盘已完成' : '指令已执行', 'ok');
      reload();
    } catch (e) {
      toast((e as Error).message, 'danger');
    } finally {
      setBusy('');
    }
  };

  if (loading && !data) return <Loading text="正在连接 AITC 智能体团队…" />;
  if (error) {
    return <div className="banner banner-danger"><span className="bi">!</span><span>加载失败：{error}</span></div>;
  }
  if (!data || data.available === false) {
    return (
      <div className="card mb14">
        <div className="card-body">
          <div className="banner banner-warn mb12">
            <span className="bi">!</span>
            <span>
              AITC 智能体服务未连接（{data?.aitc_url || 'http://127.0.0.1:8020'}）。
              请在「简化程序」目录执行 <b>bash scripts/start.sh</b> 启动服务后重试。
            </span>
          </div>
          <button className="btn" onClick={reload}>重新连接</button>
        </div>
      </div>
    );
  }

  const d = data;
  const accounts = d.account || {};
  const agents: any[] = d.agents || [];
  const ceo = agents.find((a) => a.id === 'ceo');
  const team = agents.filter((a) => a.id !== 'ceo');
  const modelBudget = (d.budgets || []).find((b: any) => b.name === '模型 API') || { spent: 0, total: 600 };
  const opps: any[] = d.opportunities || [];
  const alerts: any[] = d.alerts || [];
  const tasks: any[] = d.tasks || [];
  const todayPnl = Number(accounts.todayPnl || 0);

  return (
    <>
      <div className="toolbar mb12 team-toolbar">
        <span className={'pill ' + (d.meta?.mode === 'live' ? 'pill-accent' : 'pill-neutral')}>
          {d.meta?.mode === 'live' ? 'LIVE 模型' : 'STUB 离线'}
        </span>
        <span className="pill pill-ok">PAPER 模拟环境</span>
        <span className="pill pill-danger">实盘禁用</span>
        <span className="fs12 tx-muted">版本 V{d.meta?.version} · {d.meta?.date}</span>
        <div className="grow" />
        <button className="btn" disabled={busy !== ''} onClick={() => run('scan')}>{busy === 'scan' ? '扫描中…' : '全品种扫描'}</button>
        <button className="btn" disabled={busy !== ''} onClick={() => run('review', { kind: 'weekly' })}>{busy === 'review' ? '复盘中…' : '生成周复盘'}</button>
        <button className="btn" disabled={busy !== ''} onClick={() => run('cycle')} style={{ borderColor: 'rgba(77,141,255,.5)', color: '#bcd4ff' }}>
          {busy === 'cycle' ? '运行中…' : '运行每日流程'}
        </button>
        <a className="btn" href={d.aitc_url || 'http://127.0.0.1:8020'} target="_blank" rel="noreferrer">打开完整工作台 ↗</a>
      </div>

      <div className="stats-grid">
        <div className="stat">
          <div className="stat-label">模拟权益</div>
          <div className="stat-value">{yuan(Number(accounts.equity || 0))}</div>
          <div className="stat-foot">初始 {yuan(Number(accounts.initial || 0))}</div>
        </div>
        <div className="stat">
          <div className="stat-label">今日盈亏</div>
          <div className={'stat-value ' + (todayPnl >= 0 ? 'up' : 'down')}>{todayPnl >= 0 ? '+' : ''}{fmt(todayPnl, 0)}</div>
          <div className="stat-foot">模拟账户</div>
        </div>
        <div className="stat">
          <div className="stat-label">保证金占用</div>
          <div className="stat-value">{yuan(Number(accounts.margin || 0))}</div>
          <div className="stat-foot">可用 {yuan(Number(accounts.available || 0))}</div>
        </div>
        <div className="stat">
          <div className="stat-label">本月模型预算</div>
          <div className="stat-value">¥{modelBudget.spent} / ¥{modelBudget.total}</div>
          <div className="stat-foot">全含总预算 1000 元/月</div>
        </div>
        <div className="stat">
          <div className="stat-label">模拟持仓 / 订单</div>
          <div className="stat-value">{(d.positions || []).length} / {(d.orders || []).length}</div>
          <div className="stat-foot">订单状态机 · 日终对账</div>
        </div>
      </div>

      <div className="card mb14">
        <div className="card-head">
          <div className="card-title">AITC CEO · 总指挥</div>
          <div className="card-sub">Codex 主 Agent · 唯一日常入口 · 负责调度 5 个专业 Agent</div>
        </div>
        <div className="card-body">
          <div className="team-ceo">
            <div className="team-avatar">CEO</div>
            <div style={{ flex: 1, minWidth: 220 }}>
              <div className="fw6" style={{ fontSize: 14 }}>{ceo ? ceo.name : 'CEO'}</div>
              <div className="fs12 tx-muted" style={{ marginTop: 3 }}>{ceo ? ceo.task : '等待任务'}</div>
            </div>
            <div className="team-ceo-stats">
              <div><div className="stat-label">状态</div><div className="mt8">{ceo ? <span className={pillClass(ceo.color)}>{ceo.status}</span> : '—'}</div></div>
              <div><div className="stat-label">今日 Tokens</div><div className="mono-num fw6">{ceo ? ceo.tokens : '—'}</div></div>
              <div><div className="stat-label">今日费用</div><div className="mono-num fw6">{ceo ? ceo.cost : '—'}</div></div>
              <div><div className="stat-label">模型</div><div className="mono-num fw6">{ceo ? ceo.model : '—'}</div></div>
            </div>
          </div>
        </div>
      </div>

      <div className="team-grid mb14">
        {team.map((a) => (
          <div className="card team-agent" key={a.id}>
            <div className="card-body">
              <div className="team-agent-head">
                <div>
                  <div className="fw6">{a.name}</div>
                  <div className="fs12 tx-muted">{a.role}</div>
                </div>
                <span className={pillClass(a.color)}>{a.status}</span>
              </div>
              <div className="team-agent-task">{a.task}</div>
              <div className="team-agent-foot">
                <span>Tokens {a.tokens}</span><span>{a.cost}</span><span>{a.model}</span>
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="grid-12">
        <Card className="c7" title="今日机会与决策" sub="独立研究 → 反方审查 → CEO 结论 → 程序风控">
          {opps.length === 0 ? <div className="fs12 tx-muted">暂无机会，可点击“运行每日流程”。</div> : (
            <div className="team-opps">
              {opps.map((o) => (
                <div className="team-opp" key={o.id}>
                  <div className="team-opp-top">
                    <div><b>{o.name}</b> <span className="fs12 tx-muted mono-num">{o.code}</span> <span className="fs12 tx-muted">· {o.sector}</span></div>
                    <span className={pillClass(o.statusColor)}>{o.status}</span>
                  </div>
                  <div className="team-opp-meta">
                    <span>方向 {o.direction}</span>
                    <span>评分 {o.score}</span>
                    <span>入场 {o.fields?.['入场区间']}</span>
                    <span>止损 {o.fields?.['止损条件']}</span>
                    <span>置信度 {o.fields?.['置信度']}</span>
                  </div>
                  {o.noTrade && (
                    <div className="fs12 tx-muted" style={{ marginTop: 4 }}>不交易理由：{String(o.noTrade).slice(0, 160)}</div>
                  )}
                </div>
              ))}
            </div>
          )}
        </Card>
        <Card className="c5" title="告警与任务队列" sub="程序监控 · 幂等 · 可恢复">
          <div className="mb12">
            {alerts.map((a, i) => (
              <div key={i} className="fs12" style={{ padding: '6px 0', borderBottom: '1px solid var(--border)' }}>
                <span className={a.tag === 'amber' ? 'pill pill-warn' : a.tag === 'red' ? 'pill pill-danger' : 'pill pill-accent'} style={{ marginRight: 6 }}>
                  {a.tag === 'amber' ? '关注' : a.tag === 'red' ? '风险' : '提示'}
                </span>
                {a.text}
              </div>
            ))}
          </div>
          {tasks.slice(0, 5).map((t) => (
            <div key={t.id} className="fs12" style={{ display: 'flex', gap: 8, alignItems: 'center', padding: '4px 0' }}>
              <span className="mono-num tx-muted">{t.id}</span>
              <span style={{ flex: 1 }}>{t.kind}</span>
              <span className={pillClass(t.color)}>{t.status}</span>
            </div>
          ))}
        </Card>
      </div>
    </>
  );
}
