/* TowerClaw V1.1 · 全球资讯与事件中心 */
function pageNews() {
  const filters = ['全部', '宏观', '产业', '政策', '地缘', '数据'].map((f) => `<button class="chip ${state.newsFilter === f ? 'active' : ''}" data-action="news-filter" data-f="${f}">${f}</button>`).join('');
  const list = NEWS.filter((n) => state.newsFilter === '全部' || n.cat === state.newsFilter);
  const feed = list.map(newsItemHTML).join('') || `<div class="muted" style="padding:24px;text-align:center">暂无匹配资讯</div>`;
  const hot = NEWS.filter((n) => n.impact === '高').map((n) => `<div class="event-item"><div class="et">${n.t}</div><div class="em"><div class="en">${n.title}</div><div class="ec">${dirTag(n.dir)}${n.codes.slice(0, 3).map((c) => `<span class="tag">${c}</span>`).join('')}</div></div></div>`).join('');
  const kinds = ['事实', '市场预期', 'AI 推断', '传闻'].map((k) => { const cnt = NEWS.filter((n) => n.kind === k).length; return `<span class="tag">${k} ${cnt}</span>`; }).join('');

  return `<div class="grid-12">
    <div class="card c8"><div class="card-head"><div class="card-title">${icon('news', 14)} 全球资讯与事件流</div><div class="card-sub">原文链接 · 来源追踪 · 采集时间 · 事实/预期/推断分离 · 去重</div></div>
      <div class="card-body"><div class="toolbar" style="margin-bottom:6px"><div class="chips">${filters}</div><div class="grow"></div><div class="chips">${kinds}</div></div>
        <div class="banner banner-warn" style="margin:8px 0"><span class="bi">!</span><span>原型内资讯为模拟内容，来源与时间为示意；原文链接为占位，真实版本将保留可追溯的来源链接与采集快照。</span></div>
        <div style="margin-top:4px">${feed}</div></div></div>
    <div class="card c4"><div class="card-head"><div class="card-title">${icon('verify', 14)} 高影响事件</div><div class="card-sub">可能导致品种快速波动</div></div>
      <div class="card-body">${hot}</div>
      <hr class="sep" style="margin:0 15px"/>
      <div class="card-body"><div class="card-title" style="font-size:12px;margin-bottom:6px">事件 → 品种影响</div>
        <div class="chips"><span class="tag">CU · 供应扰动 · 偏空</span><span class="tag">RB · 钢材需求 · 偏多</span><span class="tag">SC · OPEC 减产 · 偏多</span><span class="tag">AU · 美元走强 · 偏空</span></div>
        <div class="banner banner-info" style="margin-top:10px"><span class="bi">i</span><span>每条资讯记录来源、原始发布时间、采集时间、语言与翻译、是否转载、是否重复；事件发布后会跟踪价格 / 量 / 仓变化与影响持续性。</span></div>
      </div></div>
  </div>`;
}
