/* TowerClaw V1.5 · AI 综合研判中心（证据驱动 · 无预设方向 · 无随机结论） */
function dirPillAny(d) { if (d === 'long') return '<span class="pill pill-up">多头</span>'; if (d === 'short') return '<span class="pill pill-down">空头</span>'; return '<span class="pill pill-neutral">中性</span>'; }
function pageAI() {
  const v = byCode[state.aiVariety] || byCode.CU;
  const a = analysisFor(v);
  const dims = [['技术', 30], ['资金', 20], ['基本面', 20], ['资讯', 10], ['宏观', 10], ['跨市场', 10]];
  const dimsHtml = dims.map(([k, w]) => { const d = a.dims[k]; return `<div class="dim-row"><div class="dim-k">${k}<span class="dim-w">${w}%</span></div><div class="bar ${a.signed[k] >= 0 ? 'up' : 'down'}"><i style="width:${d === null ? 0 : d}%"></i></div><div class="dim-s">${d === null ? '—' : d}</div></div>`; }).join('');
  const rationale = dims.map(([k]) => `<div class="kv-row"><span class="kv-k">${k}</span><span class="kv-v" style="text-align:right;font-weight:500;max-width:66%;line-height:1.5">${a.rationale[k]}</span></div>`).join('');
  const analysts = a.analysts.map((x) => `<div class="analyst-card"><div class="analyst-top"><div class="analyst-k">${x.k}</div><div class="analyst-s ${x.s === '—' ? 'muted' : x.s >= 60 ? 'up' : x.s < 40 ? 'amber' : ''}">${x.s}</div></div><div class="analyst-t">${x.t}</div></div>`).join('');
  const pairs = a.pairs.map((p) => `<div class="pair-row"><div class="pair-cell pair-pos"><span class="mk">+</span><span>${p[0]}</span></div><div class="pair-cell pair-neg"><span class="mk">?</span><span>${p[1]}</span></div></div>`).join('');
  const evidence = a.evidence.map((e) => `<div class="evidence-item"><span><span class="tag accent">${e.id}</span> ${e.t}</span><span class="muted">${e.src} · ${e.when}</span><span class="tag ${e.strength === '强' ? 'up' : e.strength === '弱' ? 'amber' : ''}">强度·${e.strength}</span><span class="meta-badge">${e.status}</span></div>`).join('');
  const invalid = a.invalidations.map((x) => `<div class="kv-row"><span class="kv-k">✕</span><span class="kv-v" style="text-align:right;font-weight:500">${x}</span></div>`).join('');
  const chips = ['CU', 'RB', 'I', 'SC', 'SA', 'M', 'AU', 'IF', 'NI'].map((c) => `<button class="chip ${v.code === c ? 'active' : ''}" data-action="ai-variety" data-code="${c}">${byCode[c].name} ${c}</button>`).join('');
  const score = a.direction === 'short' ? a.shortScore : a.direction === 'long' ? a.longScore : Math.round((a.longScore + a.shortScore) / 2);
  const layers = ['客观数据分析', '专业分析智能体', '反向验证智能体', '综合决策引擎', '独立风险校验'];
  const layerHtml = layers.map((l, i) => `<span class="layer-step"><b>${i + 1}</b>${l}</span>`).join('<span class="layer-sep">→</span>');
  const conclStates = ['方向初步成立', '降低置信度', '中性观察', '无法判断（数据不足）', '原判断失效', '暂不交易'];

  return `
  <div class="toolbar" style="margin-bottom:12px"><span class="card-sub">选择品种</span><div class="chips">${chips}</div><div class="grow"></div>${mockTag}</div>

  <div class="card" style="margin-bottom:14px"><div class="card-body">
    <div class="layer-stepper">${layerHtml}</div>
    <div class="meta-row" style="margin-top:10px">${a.meta.model} · ${a.meta.version} · 分析时间 ${a.meta.time} · 输入快照 ${a.meta.snapshot}</div>
    <div class="vh" style="margin-top:10px">
      <div class="vh-left"><div class="vh-name"><span class="big">${v.name}</span><span class="code">${v.code}</span>${dirPillAny(a.direction)}<span class="tag">趋势周期 · 日线</span><span class="tag">计划周期 · 3–10 天</span><span class="tag">数据充分性 · ${a.sufficiency}</span></div>
        <div class="card-sub" style="max-width:680px;line-height:1.6">结论由客观指标独立计算：先由程序计算技术 / 资金 / 基本面 / 资讯 / 宏观 / 跨市场证据，再形成多头与空头评分并由净证据决定方向与结论；不做预设方向包装，允许输出“中性观察 / 无法判断”。</div></div>
      <div class="vh-right"><div class="vh-score"><div class="k">综合评分</div><div class="v ${a.direction === 'long' ? 'up' : a.direction === 'short' ? 'down' : ''}">${score}</div></div>
        <div class="vh-score"><div class="k">方向</div><div style="margin-top:6px">${dirPillAny(a.direction)}</div></div>
        <div class="vh-score"><div class="k">置信度</div><div style="margin-top:6px"><span class="pill pill-accent">${a.confidence}</span></div></div></div>
    </div>
    ${a.mismatch ? `<div class="banner banner-warn" style="margin-top:12px"><span class="bi">!</span><span>AI 研判方向（${a.direction === 'long' ? '多头' : '空头'}）与量化初筛方向不一致 → 建议仅保留观察，不生成交易计划。</span></div>` : ''}
  </div></div>

  <div class="stats-grid">
    <div class="stat"><div class="stat-label">多头评分</div><div class="stat-value up">${a.longScore}</div><div class="stat-foot">由多头证据强度计算</div></div>
    <div class="stat"><div class="stat-label">空头评分</div><div class="stat-value down">${a.shortScore}</div><div class="stat-foot">由空头证据强度计算</div></div>
    <div class="stat"><div class="stat-label">研究结论</div><div class="stat-value" style="font-size:18px">${a.conclusion}</div><div class="stat-foot">允许“中性 / 无法判断”</div></div>
    <div class="stat"><div class="stat-label">数据充分性</div><div class="stat-value" style="font-size:16px">${a.sufficiency}</div><div class="stat-foot">缺失维度不参与评分</div></div>
  </div>

  <div class="grid-12">
    <div class="card c6"><div class="card-head"><div class="card-title">${icon('ai', 14)} 综合评分构成</div><div class="card-sub">初始权重 · 未经回测校准 · 缺失维度降权</div></div>
      <div class="card-body">${dimsHtml}<hr class="sep"/><div class="card-title" style="font-size:12px;margin-bottom:4px">评分依据（客观指标 → 得分）</div>${rationale}
        <p class="card-sub" style="margin:10px 2px 0;line-height:1.6">风险控制独立于机会评分，不能用高分抵消重大风险。</p></div></div>

    <div class="card c6"><div class="card-head"><div class="card-title">${icon('trade', 14)} 反向验证与结论</div><div class="card-sub">独立寻找反例，允许结论被推翻</div></div>
      <div class="card-body">
        <div class="conclusion" style="margin-bottom:10px"><span class="pill pill-ok">${a.conclusion}</span><span class="card-sub">${a.conclusionNote}</span></div>
        <div class="chips" style="margin-bottom:10px">${conclStates.map((c) => `<span class="chip ${a.conclusion === c ? 'active' : ''}">${c}</span>`).join('')}</div>
        <div class="card-title" style="font-size:12px;margin:8px 0 4px">判断失效条件（与统一交易计划一致）</div>${invalid}
        <div class="banner banner-warn" style="margin-top:10px"><span class="bi">!</span><span>任一失效条件触发，当前结论作废并重新评估，不自动翻转为反向交易。</span></div>
      </div></div>

    <div class="card c12"><div class="card-head"><div class="card-title">${icon('ai', 14)} 多分析师视角</div><div class="card-sub">每维评分来自客观数据；缺失维度显示为“—”不参与评分</div></div>
      <div class="card-body"><div class="analyst-grid">${analysts}</div></div></div>

    <div class="card c7"><div class="card-head"><div class="card-title">${icon('verify', 14)} 正反论证对照</div><div class="card-sub">支持证据 vs 反向质疑</div></div>
      <div class="card-body"><div class="pairs"><div class="pair-head"><div class="pos">正向 / 支持证据</div><div class="neg">反向验证 / 质疑</div></div>${pairs}</div>
        <div style="display:flex;gap:8px;margin-top:14px"><button class="btn btn-primary" data-action="report" data-code="${v.code}">生成研究报告</button><button class="btn" data-action="goto" data-page="trade" data-tab="plan" data-code="${v.code}">进入交易计划 →</button></div></div></div>

    <div class="card c5"><div class="card-head"><div class="card-title">${icon('news', 14)} 证据链（编号可追溯）</div><div class="card-sub">编号 · 来源 · 时间 · 强度 · 状态</div></div>
      <div class="card-body">${evidence}
        <div class="banner banner-info" style="margin-top:10px"><span class="bi">i</span><span>本判断已写入预测验证记录（含输入快照、模型版本与失效条件），可在「风控与策略验证 → AI 预测评估」跟踪实际结果。</span></div>
        <div style="margin-top:10px"><button class="btn btn-block" data-action="goto" data-page="verify" data-tab="predict">查看 AI 预测效果评估 →</button></div></div></div>
  </div>`;
}
