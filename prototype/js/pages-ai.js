/* TowerClaw V1.1 · AI 综合研判中心 */
function pageAI() {
  const v = byCode[state.aiVariety] || byCode.CU;
  const a = analysisFor(v);
  const dims = [['技术', 30], ['资金', 20], ['基本面', 20], ['资讯', 10], ['宏观', 10], ['跨市场', 10]];
  const dimsHtml = dims.map(([k, w]) => `<div class="dim-row"><div class="dim-k">${k}<span class="dim-w">${w}%</span></div><div class="bar ${v.dir === 'long' ? 'up' : 'down'}"><i style="width:${a.dims[k]}%"></i></div><div class="dim-s">${a.dims[k]}</div></div>`).join('');
  const rationale = dims.map(([k]) => `<div class="kv-row"><span class="kv-k">${k}</span><span class="kv-v" style="text-align:right;font-weight:500;max-width:66%;line-height:1.5">${a.rationale[k]}</span></div>`).join('');
  const analysts = a.analysts.map((x) => `<div class="analyst-card"><div class="analyst-top"><div class="analyst-k">${x.k}</div><div class="analyst-s ${x.s >= 75 ? 'up' : x.s < 60 ? 'amber' : ''}">${x.s}</div></div><div class="analyst-t">${x.t}</div></div>`).join('');
  const pairs = a.pairs.map((p) => `<div class="pair-row"><div class="pair-cell pair-pos"><span class="mk">+</span><span>${p[0]}</span></div><div class="pair-cell pair-neg"><span class="mk">?</span><span>${p[1]}</span></div></div>`).join('');
  const evidence = a.evidence.map((e) => `<div class="evidence-item"><span>${e.t}</span><span class="muted">${e.src} · ${e.when}</span><span class="tag ${e.strength === '强' ? 'up' : e.strength === '弱' ? 'amber' : ''}">强度·${e.strength}</span><span class="meta-badge">${e.status}</span></div>`).join('');
  const invalid = a.invalidations.map((x) => `<div class="kv-row"><span class="kv-k">✕</span><span class="kv-v" style="text-align:right;font-weight:500">${x}</span></div>`).join('');
  const chips = ['CU', 'RB', 'I', 'SC', 'SA', 'M', 'AU'].map((c) => `<button class="chip ${v.code === c ? 'active' : ''}" data-action="ai-variety" data-code="${c}">${byCode[c].name} ${c}</button>`).join('');
  const score = v.dir === 'long' ? a.longScore : a.shortScore, other = v.dir === 'long' ? a.shortScore : a.longScore;
  const layers = ['客观数据分析', '专业分析智能体', '反向验证智能体', '综合决策引擎', '独立风险校验'];
  const layerHtml = layers.map((l, i) => `<span class="layer-step"><b>${i + 1}</b>${l}</span>`).join('<span class="layer-sep">→</span>');

  return `
  <div class="toolbar" style="margin-bottom:12px"><span class="card-sub">选择品种</span><div class="chips">${chips}</div><div class="grow"></div>${mockTag}</div>

  <div class="card" style="margin-bottom:14px"><div class="card-body">
    <div class="layer-stepper">${layerHtml}</div>
    <div class="vh" style="margin-top:12px">
      <div class="vh-left"><div class="vh-name"><span class="big">${v.name}</span><span class="code">${v.code}</span>${dirPill(v.dir)}<span class="tag">趋势周期 · 日线</span><span class="tag">计划周期 · 3–10 天</span><span class="tag">数据充分性 · ${a.sufficiency}</span></div>
        <div class="card-sub" style="max-width:660px;line-height:1.6">五层研究引擎：程序负责数据与计算，AI 仅在研判 / 反向验证 / 报告 / 复盘节点调用（DeepSeek，可替换）；界面角色化为多分析师视角。</div></div>
      <div class="vh-right"><div class="vh-score"><div class="k">综合评分</div><div class="v ${v.dir === 'long' ? 'up' : 'down'}">${score}</div></div>
        <div class="vh-score"><div class="k">方向</div><div style="margin-top:6px">${dirPill(v.dir)}</div></div>
        <div class="vh-score"><div class="k">置信度</div><div style="margin-top:6px"><span class="pill pill-accent">${a.confidence}</span></div></div></div>
    </div>
  </div></div>

  <div class="stats-grid">
    <div class="stat"><div class="stat-label">多头评分</div><div class="stat-value ${v.dir === 'long' ? 'up' : ''}">${v.dir === 'long' ? score : other}</div><div class="stat-foot">独立打分</div></div>
    <div class="stat"><div class="stat-label">空头评分</div><div class="stat-value ${v.dir === 'short' ? 'down' : ''}">${v.dir === 'short' ? score : other}</div><div class="stat-foot">独立打分</div></div>
    <div class="stat"><div class="stat-label">反向验证结论</div><div class="stat-value" style="font-size:18px">${a.conclusion}</div><div class="stat-foot">允许被推翻</div></div>
    <div class="stat"><div class="stat-label">数据充分性</div><div class="stat-value" style="font-size:18px">${a.sufficiency}</div><div class="stat-foot">国内 + 国际 + 基本面</div></div>
  </div>

  <div class="grid-12">
    <div class="card c6"><div class="card-head"><div class="card-title">${icon('ai', 14)} 综合评分构成</div><div class="card-sub">初始权重 · 未经回测校准</div></div>
      <div class="card-body">${dimsHtml}<hr class="sep"/><div class="card-title" style="font-size:12px;margin-bottom:4px">评分依据</div>${rationale}
        <p class="card-sub" style="margin:10px 2px 0;line-height:1.6">风险控制独立于机会评分，不能用高分抵消重大风险。</p></div></div>

    <div class="card c6"><div class="card-head"><div class="card-title">${icon('trade', 14)} 反向验证与结论</div><div class="card-sub">主动寻找反例，允许结论被推翻</div></div>
      <div class="card-body">
        <div class="conclusion" style="margin-bottom:10px"><span class="pill pill-ok">${a.conclusion}</span><span class="card-sub">${a.conclusionNote}</span></div>
        <div class="chips" style="margin-bottom:10px"><span class="chip ${a.conclusion === '支持原判断' ? 'active' : ''}">支持原判断</span><span class="chip ${a.conclusion === '降低置信度' ? 'active' : ''}">降低置信度</span><span class="chip">观察等待确认</span><span class="chip">原判断失效</span><span class="chip">暂不交易</span></div>
        <div class="card-title" style="font-size:12px;margin:8px 0 4px">判断失效条件</div>${invalid}
        <div class="banner banner-warn" style="margin-top:10px"><span class="bi">!</span><span>任一失效条件触发，当前结论作废并重新评估，不自动翻转为反向交易。</span></div>
      </div></div>

    <div class="card c12"><div class="card-head"><div class="card-title">${icon('ai', 14)} 多分析师视角</div><div class="card-sub">角色化呈现 · 底层为程序 + 少量 LLM 节点</div></div>
      <div class="card-body"><div class="analyst-grid">${analysts}</div></div></div>

    <div class="card c7"><div class="card-head"><div class="card-title">${icon('verify', 14)} 正反论证对照</div><div class="card-sub">正向论证 vs 反向验证</div></div>
      <div class="card-body"><div class="pairs"><div class="pair-head"><div class="pos">正向论证（支持原判断）</div><div class="neg">反向验证（质疑与反例）</div></div>${pairs}</div>
        <div style="display:flex;gap:8px;margin-top:14px"><button class="btn btn-primary" data-action="report" data-code="${v.code}">生成研究报告</button><button class="btn" data-action="goto" data-page="trade" data-tab="plan" data-code="${v.code}">进入交易计划 →</button></div></div></div>

    <div class="card c5"><div class="card-head"><div class="card-title">${icon('news', 14)} 证据链</div><div class="card-sub">来源 · 时间 · 强度 · 状态</div></div>
      <div class="card-body">${evidence}
        <div class="banner banner-info" style="margin-top:10px"><span class="bi">i</span><span>本判断已写入预测验证记录（含数据快照与失效条件），可在「风控与策略验证 → AI 预测评估」跟踪实际结果。</span></div>
        <div style="margin-top:10px"><button class="btn btn-block" data-action="goto" data-page="verify" data-tab="predict">查看 AI 预测效果评估 →</button></div></div></div>
  </div>`;
}
