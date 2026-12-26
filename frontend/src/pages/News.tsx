import { useState } from 'react';
import { api } from '../api';
import { Card, ErrorBox, Icon, Loading } from '../components';
import { pctStr, useAsync } from '../utils';
import type { NewsItem } from '../types';

const CATS = ['全部', '宏观', '产业', '政策', '地缘', '数据'];

export default function News() {
  const [cat, setCat] = useState('全部');
  const { data, loading, error, reload } = useAsync(() => api.news(cat), [cat]);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox msg={error} onRetry={reload} />;
  const items = data?.items || [];

  const dirTag = (d: string) => d === 'up' ? <span className="tag up">▲ 偏多</span> : d === 'down' ? <span className="tag down">▼ 偏空</span> : <span className="tag">— 中性</span>;
  const kindTag = (k: string) => <span className={'tag ' + (k === '事实' ? 'accent' : k === '市场预期' ? 'amber' : k === '传闻' ? 'up' : '')}>{k}</span>;

  return (
    <div className="grid-12">
      <div className="card c8">
        <div className="card-head">
          <div className="card-title"><Icon name="news" size={14} /> 全球资讯与事件流</div>
          <div className="card-sub">来源追踪 · 采集时间 · 事实/预期/推断分离 · 去重</div>
        </div>
        <div className="card-body">
          <div className="chips mb12">
            {CATS.map((c) => <button key={c} className={'chip' + (cat === c ? ' active' : '')} onClick={() => setCat(c)}>{c}</button>)}
          </div>
          <div className="banner banner-warn mb12"><span className="bi">!</span><span>原型内资讯为模拟内容，来源机构名称为“示例·…”占位；真实版本将保留可追溯的来源链接与采集快照。</span></div>
          {items.map((n: NewsItem) => (
            <div className="news-item" key={n.id}>
              <div className="news-head">
                <span className="src">{n.src}</span><span>{n.date} {n.t}</span>
                <span className="tag">{n.region}</span><span className="tag accent">{n.cat}</span>{kindTag(n.kind)}
                {n.merged > 1 && <span className="tag">已合并 {n.merged} 条同源</span>}
              </div>
              <div className="news-title">{n.title}</div>
              <div className="news-sum">{n.sum}</div>
              <div className="news-tags">
                {dirTag(n.dir)}
                <span className={'tag ' + (n.impact === '高' ? 'up' : n.impact === '中' ? 'amber' : '')}>影响·{n.impact}</span>
                <span className="tag">可信度 {n.conf}</span>
                {n.codes.map((c) => <span key={c} className="tag">{c}</span>)}
              </div>
              <div className="news-meta">
                <span>影响周期 <b>{n.horizon}</b></span>
                <span>原文链接：<b>示意链接（原型）</b></span>
              </div>
            </div>
          ))}
          {items.length === 0 && <div className="muted" style={{ padding: 24, textAlign: 'center' }}>暂无匹配资讯</div>}
        </div>
      </div>

      <div className="card c4">
        <div className="card-head">
          <div className="card-title"><Icon name="verify" size={14} /> 事件提示</div>
          <div className="card-sub">模拟</div>
        </div>
        <div className="card-body">
          <div className="card-title" style={{ fontSize: 12, marginBottom: 6 }}>事件 → 品种影响</div>
          <div className="chips">
            <span className="tag">CU · 供应扰动 · 偏空</span>
            <span className="tag">RB · 钢材需求 · 偏多</span>
            <span className="tag">SC · OPEC 减产 · 偏多</span>
            <span className="tag">AU · 美元走强 · 偏空</span>
          </div>
          <div className="banner banner-info mt10"><span className="bi">i</span><span>每条资讯记录来源、原始发布时间、采集时间、语言与翻译、是否转载、是否重复；正式版事件发布后跟踪价格 / 量 / 仓变化。</span></div>
        </div>
      </div>
    </div>
  );
}
