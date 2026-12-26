import { useState } from 'react';
import { api } from '../api';
import { Card, DirPillAny, ErrorBox, Icon, Loading, MockTag, Stat } from '../components';
import type { GoFn } from '../App';
import { toast } from '../toast';
import { fmtPrice, useAsync } from '../utils';
import type { Analysis, Meta } from '../types';

const DIMS: [string, number][] = [['技术', 30], ['资金', 20], ['基本面', 20], ['资讯', 10], ['宏观', 10], ['跨市场', 10]];
const CONCL = ['方向初步成立', '降低置信度', '中性观察', '无法判断（数据不足）', '原判断失效', '暂不交易'];

export default function AI({ code, setCode, go }: { code: string; setCode: (c: string) => void; go: GoFn }) {
  const { data, loading, error, reload } = useAsync<Analysis>(() => api.analysis(code), [code]);
  const meta = useAsync<Meta>(() => api.meta(), []);
  const [report, setReport] = useState<{ source: string; model: string; cost: number; tokens: number; error: string; content: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const genReport = async () => {
    setBusy(true);
    try {
      const r = await api.generateReport(code);
      setReport(r);
      toast('研究报告已生成（' + (r.source === 'deepseek' ? 'DeepSeek' : '规则兜底') + '）', 'ok');
    } catch (e) { toast((e as Error).message, 'danger'); }
    finally { setBusy(false); }
  };
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox msg={error} onRetry={reload} />;
  const a = data!;
  const nameOf = (c: string) => meta.data?.instruments.find((x) => x.code === c)?.name || c;
  const score = a.direction === 'short' ? a.short_score : a.direction === 'long' ? a.long_score : Math.round((a.long_score + a.short_score) / 2);
  const layers = ['客观数据分析', '专业分析智能体', '反向验证智能体', '综合决策引擎', '独立风险校验'];

  return (
    <>
      <div className="toolbar mb12">
        <span className="card-sub">选择品种</span>
        <div className="chips">
          {['CU', 'RB', 'I', 'SC', 'SA', 'M', 'AU', 'IF', 'NI'].map((c) => (
            <button key={c} className={'chip' + (code === c ? ' active' : '')} onClick={() => setCode(c)}>{nameOf(c)} {c}</button>
          ))}
        </div>
        <div className="grow" />
        <MockTag />
      </div>

      <div className="card mb14">
        <div className="card-body">
          <div className="layer-stepper">
            {layers.map((l, i) => (
              <span key={l} style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                <span className="layer-step"><b>{i + 1}</b>{l}</span>
                {i < layers.length - 1 && <span className="layer-sep">→</span>}
              </span>
            ))}
          </div>
          <div className="meta-row mt10">
            <span>{a.meta.model}</span><span>{a.meta.version}</span><span>分析时间 {a.meta.time}</span><span>输入快照 {a.meta.snapshot}</span>
            <span className="meta-badge">模拟</span>
          </div>
          <div className="vh mt10">
            <div className="vh-left">
              <div className="vh-name">
                <span className="big">{nameOf(code)}</span><span className="code">{code}</span>
                <DirPillAny dir={a.direction} />
                <span className="tag">趋势周期 · 日线</span><span className="tag">计划周期 · 3–10 天</span>
                <span className="tag">数据充分性 · {a.sufficiency}</span>
              </div>
              <div className="card-sub" style={{ maxWidth: 680, lineHeight: 1.6 }}>
                结论由客观指标独立计算：先由程序计算六维证据，再形成多头/空头评分并由净证据决定方向与结论；不做预设方向包装，允许输出“中性观察 / 无法判断”。
              </div>
            </div>
            <div className="vh-right">
              <div className="vh-score"><div className="k">综合评分</div><div className={'v ' + (a.direction === 'long' ? 'up' : a.direction === 'short' ? 'down' : '')}>{score}</div></div>
              <div className="vh-score"><div className="k">方向</div><div style={{ marginTop: 6 }}><DirPillAny dir={a.direction} /></div></div>
              <div className="vh-score"><div className="k">置信度</div><div style={{ marginTop: 6 }}><span className="pill pill-accent">{a.confidence}</span></div></div>
            </div>
          </div>
          {a.mismatch && (
            <div className="banner banner-warn mt12"><span className="bi">!</span><span>AI 研判方向（{a.direction === 'long' ? '多头' : '空头'}）与量化初筛方向不一致 → 建议仅保留观察，不生成交易计划。</span></div>
          )}
        </div>
      </div>

      <div className="stats-grid">
        <Stat label="多头评分" value={a.long_score} tone="up" foot="由多头证据强度计算" />
        <Stat label="空头评分" value={a.short_score} tone="down" foot="由空头证据强度计算" />
        <Stat label="研究结论" value={<span style={{ fontSize: 18 }}>{a.conclusion}</span>} foot="允许“中性 / 无法判断”" />
        <Stat label="数据充分性" value={<span style={{ fontSize: 16 }}>{a.sufficiency}</span>} foot="缺失维度不参与评分" />
      </div>

      <div className="grid-12">
        <Card className="c6" title={<><Icon name="ai" size={14} /> 综合评分构成</>} sub="初始权重 · 未经回测校准 · 缺失维度降权">
          {DIMS.map(([k, w]) => {
            const val = a.dims[k];
            const sgn = (a.signed[k] ?? 0) >= 0;
            return (
              <div className="dim-row" key={k}>
                <div className="dim-k">{k}<span className="dim-w">{w}%</span></div>
                <div className={'bar ' + (sgn ? 'up' : 'down')}><i style={{ width: (val ?? 0) + '%' }} /></div>
                <div className="dim-s">{val === null ? '—' : val}</div>
              </div>
            );
          })}
          <hr className="sep" />
          <div className="card-title" style={{ fontSize: 12, marginBottom: 4 }}>评分依据（客观指标 → 得分）</div>
          {DIMS.map(([k]) => (
            <div className="kv-row" key={k}>
              <span className="kv-k">{k}</span>
              <span className="kv-v" style={{ textAlign: 'right', fontWeight: 500, maxWidth: '66%', lineHeight: 1.5 }}>{a.rationale[k]}</span>
            </div>
          ))}
          <p className="card-sub mt10">风险控制独立于机会评分，不能用高分抵消重大风险。</p>
        </Card>

        <Card className="c6" title={<><Icon name="trade" size={14} /> 反向验证与结论</>} sub="独立寻找反例，允许结论被推翻">
          <div className="conclusion mb12">
            <span className="pill pill-ok">{a.conclusion}</span>
            <span className="card-sub">{a.conclusion_note}</span>
          </div>
          <div className="chips mb12">
            {CONCL.map((c) => <span key={c} className={'chip' + (a.conclusion === c ? ' active' : '')}>{c}</span>)}
          </div>
          <div className="card-title" style={{ fontSize: 12, margin: '8px 0 4px' }}>判断失效条件（与统一交易计划一致）</div>
          {a.invalidations.map((x) => (
            <div className="kv-row" key={x}><span className="kv-k">✕</span><span className="kv-v" style={{ textAlign: 'right', fontWeight: 500 }}>{x}</span></div>
          ))}
          <div className="banner banner-warn mt10"><span className="bi">!</span><span>任一失效条件触发，当前结论作废并重新评估，不自动翻转为反向交易。</span></div>
        </Card>

        <Card className="c12" title={<><Icon name="ai" size={14} /> 多分析师视角</>} sub="每维评分来自客观数据；缺失维度显示为“—”不参与评分">
          <div className="analyst-grid">
            {a.analysts.map((x) => (
              <div className="analyst-card" key={x.k}>
                <div className="analyst-top">
                  <div className="analyst-k">{x.k}</div>
                  <div className={'analyst-s ' + (x.s === '—' ? 'muted' : Number(x.s) >= 60 ? 'up' : Number(x.s) < 40 ? 'amber' : '')}>{x.s}</div>
                </div>
                <div className="analyst-t">{x.t}</div>
              </div>
            ))}
          </div>
        </Card>

        <Card className="c7" title={<><Icon name="verify" size={14} /> 正反论证对照</>} sub="支持证据 vs 反向质疑">
          <div className="pairs">
            <div className="pair-head"><div className="pos">正向 / 支持证据</div><div className="neg">反向验证 / 质疑</div></div>
            {a.pairs.map((p, i) => (
              <div className="pair-row" key={i}>
                <div className="pair-cell pair-pos"><span className="mk">+</span><span>{p[0]}</span></div>
                <div className="pair-cell pair-neg"><span className="mk">?</span><span>{p[1]}</span></div>
              </div>
            ))}
          </div>
          <div className="flex gap8 mt14">
            <button className="btn btn-primary" disabled={busy} onClick={genReport}>{busy ? '生成中…' : '生成研究报告'}</button>
            <button className="btn" onClick={() => go('trade', { code, tab: 'plan' })}>进入交易计划 →</button>
          </div>
        </Card>

        <Card className="c5" title={<><Icon name="news" size={14} /> 证据链（编号可追溯）</>} sub="编号 · 来源 · 时间 · 强度 · 状态">
          {a.evidence.map((e) => (
            <div className="evidence-item" key={e.id}>
              <span><span className="tag accent">{e.id}</span> {e.t}</span>
              <span className="muted">{e.src} · {e.when}</span>
              <span className={'tag ' + (e.strength === '强' ? 'up' : e.strength === '弱' ? 'amber' : '')}>强度·{e.strength}</span>
              <span className="meta-badge">{e.status}</span>
            </div>
          ))}
          <div className="banner banner-info mt10"><span className="bi">i</span><span>本判断已写入预测验证记录（含输入快照、模型版本与失效条件）。</span></div>
          <button className="btn btn-block mt10" onClick={() => go('verify', { tab: 'predict' })}>查看 AI 预测效果评估 →</button>
        </Card>

        {report && (
          <Card className="c12" title={<><Icon name="news" size={14} /> 研究简报（{nameOf(code)} {code}）</>}
            right={<span><span className={'pill ' + (report.source === 'deepseek' ? 'pill-ok' : 'pill-warn')}>{report.source === 'deepseek' ? 'DeepSeek' : '规则兜底'}</span>{' '}<span className="meta-badge">模拟</span></span>}>
            <div className="card-sub" style={{ marginBottom: 8 }}>
              模型 {report.model} · tokens {report.tokens} · 估算成本 ¥{report.cost.toFixed(4)} {report.error ? '· ' + report.error : ''}
            </div>
            <pre className="ph-wrap" style={{ margin: 0, fontSize: 12, lineHeight: 1.65, color: 'var(--text2)', fontFamily: 'inherit' }}>{report.content}</pre>
            <div className="card-sub mt10">研究辅助，不构成投资建议；报告已保存到后端。未配置 DEEPSEEK_API_KEY 时使用规则兜底；预算超限自动降级。</div>
          </Card>
        )}
      </div>
    </>
  );
}
