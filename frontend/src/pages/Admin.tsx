import { useEffect, useState } from 'react';
import { api } from '../api';
import { Card, ErrorBox, Icon, Loading, MockTag, Stat } from '../components';
import { toast } from '../toast';
import { fmt, useAsync } from '../utils';
import type { Admin as AdminData, Config, Meta } from '../types';

type ATab = 'models' | 'tasks' | 'cost' | 'config' | 'audit';
const TABS: [ATab, string][] = [['models', '模型与 Agent'], ['tasks', '任务调度'], ['cost', '成本与日志'], ['config', '参数设置'], ['audit', '操作审计']];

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

export default function Admin({ tab, setTab }: { tab: string; setTab: (t: string) => void }) {
  const active = (TABS.find((t) => t[0] === tab)?.[0] || 'models') as ATab;
  const admin = useAsync<AdminData>(() => api.admin(), []);
  const meta = useAsync<Meta>(() => api.meta(), []);
  const aiSt = useAsync(() => api.aiStatus(), []);
  const prov = useAsync(() => api.providers(), []);
  if (admin.loading && !admin.data) return <Loading />;
  if (admin.error) return <ErrorBox msg={admin.error} onRetry={admin.reload} />;
  const d = admin.data!;
  const cfg: Config | undefined = meta.data?.config;

  const commit = async (k: string, v: number) => {
    try {
      await api.putConfig(k, v);
      toast('参数已更新并记录审计', 'ok');
      meta.reload(); admin.reload();
      return true;
    } catch (e) { toast((e as Error).message, 'danger'); return false; }
  };

  return (
    <>
      <div className="toolbar mb12">
        <div className="seg wrap">{TABS.map(([k, l]) => <button key={k} className={active === k ? 'active' : ''} onClick={() => setTab(k)}>{l}</button>)}</div>
        <div className="grow" /><MockTag />
      </div>

      {active === 'models' && (
        <div className="grid-12">
          <Card className="c5" title={<><Icon name="ai" size={14} /> 模型接入</>} sub="可替换抽象层 · DeepSeek 优先" bodyStyle={{ padding: '6px 8px 10px' }}>
            <table className="table">
              <thead><tr><th className="l">模型</th><th className="c">类型</th><th className="l">用途</th><th className="c">状态</th></tr></thead>
              <tbody>
                {d.models.map((m) => (
                  <tr key={m.name}>
                    <td className="l"><b>{m.name}</b></td><td className="c"><span className="tag accent">{m.type}</span></td>
                    <td className="l td-wrap">{m.role}</td><td className="c"><span className="pill pill-warn">{m.status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="banner banner-warn mt10"><span className="bi">!</span><span>原型未接入真实模型 API：当前 AI 研判为后端规则引擎推演演示（证据驱动、无随机结论）；正式版在后端接入 DeepSeek，前端不保存密钥。</span></div>
          </Card>
          <Card className="c7" title={<><Icon name="ai" size={14} /> Agent 角色与执行方式</>} sub="程序负责确定性计算，AI 负责理解与推理" bodyStyle={{ padding: '6px 8px 10px' }}>
            <table className="table">
              <thead><tr><th className="l">角色</th><th className="l">执行方式</th><th className="l">说明</th></tr></thead>
              <tbody>
                {d.agents.map((a) => (
                  <tr key={a.name}><td className="l"><b>{a.name}</b></td><td className="l">{a.mode}</td><td className="l muted">{a.note}</td></tr>
                ))}
              </tbody>
            </table>
          </Card>
          <Card className="c12" title={<><Icon name="verify" size={14} /> 接入状态（后端）</>} sub="AI 与数据 Provider（密钥只存在后端环境变量 / .env）">
            <div className="grid-12">
              <div className="c6">
                <div className="card-title" style={{ fontSize: 12, marginBottom: 6 }}>DeepSeek 模型层</div>
                {aiSt.data ? (
                  <>
                    <div className="kv-row"><span className="kv-k">模型</span><span className="kv-v">{aiSt.data.model}</span></div>
                    <div className="kv-row"><span className="kv-k">API Key</span><span className="kv-v">{aiSt.data.available ? <span className="pill pill-ok">已配置</span> : <span className="pill pill-warn">未配置（规则兜底）</span>}</span></div>
                    <div className="kv-row"><span className="kv-k">预算（今日 / 月）</span><span className="kv-v">¥{fmt(aiSt.data.budget.today, 2)} / ¥{fmt(aiSt.data.budget.day_limit, 2)} · ¥{fmt(aiSt.data.budget.month, 2)} / ¥{fmt(aiSt.data.budget.month_limit, 2)}</span></div>
                    <div className="card-sub mt8">{aiSt.data.note}</div>
                  </>
                ) : <div className="card-sub">{aiSt.loading ? '加载中…' : aiSt.error}</div>}
              </div>
              <div className="c6">
                <div className="card-title" style={{ fontSize: 12, marginBottom: 6 }}>数据 Provider</div>
                {(prov.data?.providers || []).map((p) => (
                  <div className="kv-row" key={p.name}><span className="kv-k">{p.name === 'mock' ? 'Mock（模拟）' : 'CTP（仿真 / 实盘占位）'}</span><span className="kv-v"><span className={'pill ' + (p.status === '模拟' ? 'pill-warn' : 'pill-neutral')}>{p.status}</span></span></div>
                ))}
                <div className="card-sub mt8">{(prov.data?.providers || [])[0]?.note}</div>
              </div>
            </div>
          </Card>
        </div>
      )}

      {active === 'tasks' && (
        <Card title={<><Icon name="admin" size={14} /> 每日任务调度</>} sub="实际运行时间按交易所交易日历与品种时段自动调整（示例）" bodyStyle={{ padding: '6px 8px 10px' }}>
          <table className="table">
            <thead><tr><th className="l">时间节点</th><th className="l">系统自动任务</th><th className="c">状态</th><th className="l">触发</th></tr></thead>
            <tbody>
              {d.tasks.map((t) => (
                <tr key={t.node}>
                  <td className="l"><b>{t.node}</b></td><td className="l td-wrap">{t.task}</td>
                  <td className="c"><span className={'pill ' + (t.status === '运行' ? 'pill-ok' : t.status === '定时快照' ? 'pill-accent' : 'pill-neutral')}>{t.status}</span></td>
                  <td className="l muted">{t.trigger}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="card-sub mt8">原型展示调度结构；正式版需任务队列、状态机、失败重试，并处理夜盘归属下一交易日、节假日与换月。</div>
        </Card>
      )}

      {active === 'cost' && (
        <div className="grid-12">
          <Card className="c7" title={<><Icon name="admin" size={14} /> Token 成本</>} sub="按节点记录 · 费用上限保护">
            <div className="stats-grid" style={{ gridTemplateColumns: 'repeat(3,1fr)', marginBottom: 12 }}>
              <Stat label="今日已用（模拟）" value={'¥' + fmt(d.cost.today, 2)} foot={`日限 ¥${fmt(d.cost.day_limit, 2)}`} />
              <Stat label="本月已用（模拟）" value={'¥' + fmt(d.cost.month, 2)} foot={`月限 ¥${fmt(d.cost.month_limit, 2)}`} />
              <Stat label="超限策略" value={<span style={{ fontSize: 16 }}>降级为程序</span>} foot="不调 AI" />
            </div>
            <table className="table">
              <thead><tr><th className="l">节点</th><th className="l">模型</th><th>费用</th><th className="c">次数</th></tr></thead>
              <tbody>
                {d.cost.breakdown.map((b) => (
                  <tr key={b.node}><td className="l">{b.node}</td><td className="l muted">{b.model}</td><td className="num">¥{fmt(b.cost, 2)}</td><td className="c">{b.calls}</td></tr>
                ))}
              </tbody>
            </table>
            <div className="card-sub mt8">{d.cost.note} · {d.cost.policy}</div>
          </Card>
          <Card className="c5" title={<><Icon name="admin" size={14} /> 最近审计</>} sub="后端 SQLite 持久化">
            {d.audit.length === 0 ? <div className="card-sub">暂无操作记录。修改参数、加入观察池、生成委托、紧急停止等操作会记录。</div> :
              d.audit.slice(0, 12).map((l, i) => (
                <div className="news-compact" key={i}><span className="tm">{l.time}</span><span className="t"><span className="tag accent">{l.action}</span> {l.detail}</span></div>
              ))}
          </Card>
        </div>
      )}

      {active === 'config' && cfg && (
        <div className="grid-12">
          <Card className="c7" title={<><Icon name="admin" size={14} /> 风险与仓位参数</>} sub="修改后实时驱动交易计划与风控中心（后端校验）">
            <div className="cfg-grid" style={{ gridTemplateColumns: 'repeat(3,1fr)' }}>
              <CfgNum label="账户权益" k="equity" value={cfg.equity} suffix="元" onDone={commit} />
              <CfgNum label="单笔风险预算" k="risk_budget_pct" value={cfg.risk_budget_pct} suffix="%" onDone={commit} />
              <CfgNum label="止损距离" k="stop_pct" value={cfg.stop_pct} suffix="%" onDone={commit} />
              <CfgNum label="最大保证金占用" k="max_margin_pct" value={cfg.max_margin_pct} suffix="%" onDone={commit} />
              <CfgNum label="板块集中度上限" k="sector_cap_pct" value={cfg.sector_cap_pct} suffix="%" onDone={commit} />
              <CfgNum label="最大持仓合约数" k="max_contracts" value={cfg.max_contracts} suffix="个" onDone={commit} />
              <CfgNum label="最大总持仓手数" k="max_total_lots" value={cfg.max_total_lots} suffix="手" onDone={commit} />
              <CfgNum label="单品种最大手数" k="max_single_lots" value={cfg.max_single_lots} suffix="手" onDone={commit} />
              <CfgNum label="券商保证金缓冲" k="broker_buffer" value={cfg.broker_buffer} onDone={commit} />
              <CfgNum label="手续费率（双边）" k="fee_rate" value={cfg.fee_rate} onDone={commit} />
              <CfgNum label="滑点率（双边）" k="slippage_rate" value={cfg.slippage_rate} onDone={commit} />
            </div>
            <div className="banner banner-warn mt12"><span className="bi">!</span><span>建议初始资金 1–5 万元；参数由人工设置并需独立测试与人工验收后用于真实资金。</span></div>
          </Card>
          <Card className="c5" title={<><Icon name="verify" size={14} /> 当前参数预览</>}>
            <div className="kv-row"><span className="kv-k">账户权益</span><span className="kv-v">¥{fmt(cfg.equity, 0)}</span></div>
            <div className="kv-row"><span className="kv-k">单笔风险预算</span><span className="kv-v">¥{fmt(cfg.equity * cfg.risk_budget_pct / 100, 0)}</span></div>
            <div className="kv-row"><span className="kv-k">最大保证金占用</span><span className="kv-v">¥{fmt(cfg.equity * cfg.max_margin_pct / 100, 0)}</span></div>
            <div className="kv-row"><span className="kv-k">单板块上限</span><span className="kv-v">¥{fmt(cfg.equity * cfg.sector_cap_pct / 100, 0)}</span></div>
            <div className="kv-row"><span className="kv-k">单边成本合计</span><span className="kv-v">{((cfg.fee_rate + cfg.slippage_rate) * 100).toFixed(3)}%</span></div>
            <div className="kv-row"><span className="kv-k">券商保证金缓冲</span><span className="kv-v">+{(cfg.broker_buffer * 100).toFixed(1)}%</span></div>
          </Card>
        </div>
      )}

      {active === 'audit' && (
        <Card title={<><Icon name="verify" size={14} /> 操作审计</>} sub="参数 / 紧急停止 / 观察池 / 委托 / 撮合（后端 SQLite）">
          {d.audit.length === 0 ? <div className="card-sub">暂无操作记录。</div> :
            d.audit.map((l, i) => (
              <div className="news-compact" key={i}><span className="tm">{l.time}</span><span className="t"><span className="tag accent">{l.action}</span> {l.detail}</span></div>
            ))}
        </Card>
      )}
    </>
  );
}
