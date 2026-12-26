import type { ReactNode } from 'react';

const ICONS: Record<string, string> = {
  cockpit: '<path d="M4 13a8 8 0 1 1 16 0"/><path d="M12 13l4-4"/><circle cx="12" cy="13" r="1.4"/><path d="M4 19h16"/>',
  scan: '<path d="M4 6h16M4 12h16M4 18h10"/><circle cx="19" cy="18" r="2"/>',
  research: '<path d="M7 4v16M7 8h-3M7 14h-3M17 4v16M17 9h3M17 16h3"/><rect x="6" y="10" width="2" height="5"/><rect x="16" y="7" width="2" height="6"/>',
  news: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
  ai: '<path d="M12 3l1.8 4.6L18 9l-4.2 1.4L12 15l-1.8-4.6L6 9l4.2-1.4L12 3z"/><path d="M18 15l.9 2.3L21 18l-2.1.7L18 21l-.9-2.3L15 18l2.1-.7L18 15z"/>',
  trade: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V3h6v1M9 11h6M9 15h4"/>',
  verify: '<path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6l7-3z"/><path d="M9 12l2 2 4-4"/>',
  admin: '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="9" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="7" cy="18" r="2"/>',
  team: '<circle cx="12" cy="7" r="3"/><path d="M5 20c0-3.3 3.1-6 7-6s7 2.7 7 6"/><path d="M3 9a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM21 9a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z"/>',
};

export function Icon({ name, size = 16 }: { name: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"
      dangerouslySetInnerHTML={{ __html: ICONS[name] || '' }} />
  );
}

export function DirPill({ dir, text }: { dir: string; text?: string }) {
  return <span className={'pill ' + (dir === 'long' ? 'pill-up' : 'pill-down')}>{text || (dir === 'long' ? '多头' : '空头')}</span>;
}

export function DirPillAny({ dir }: { dir: string }) {
  if (dir === 'long') return <span className="pill pill-up">多头</span>;
  if (dir === 'short') return <span className="pill pill-down">空头</span>;
  return <span className="pill pill-neutral">中性</span>;
}

export function Stat({ label, value, foot, tone, delta }: { label: string; value: ReactNode; foot?: ReactNode; tone?: string; delta?: ReactNode }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className={'stat-value ' + (tone || '')}>{value}</div>
      {delta && <div className="stat-delta up">{delta}</div>}
      {foot && <div className="stat-foot">{foot}</div>}
    </div>
  );
}

export function Loading({ text }: { text?: string }) {
  return <div className="muted" style={{ padding: 24 }}>{text || '加载中…'}</div>;
}

export function ErrorBox({ msg, onRetry }: { msg: string; onRetry?: () => void }) {
  return (
    <div className="banner banner-danger" style={{ marginBottom: 14 }}>
      <span className="bi">!</span>
      <span>加载失败：{msg}（请确认后端 API 已启动：python3 -m uvicorn backend.api.main:app --port 8000）</span>
      {onRetry && <button className="btn" onClick={onRetry} style={{ marginLeft: 8 }}>重试</button>}
    </div>
  );
}

export function MockTag() {
  return <span className="meta-badge">模拟数据</span>;
}

export function Card({ title, sub, right, children, className, bodyStyle }: {
  title?: ReactNode; sub?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; bodyStyle?: React.CSSProperties;
}) {
  return (
    <div className={'card ' + (className || '')}>
      {(title || right) && (
        <div className="card-head">
          {title ? <div className="card-title">{title}</div> : <span />}
          {right || (sub ? <div className="card-sub">{sub}</div> : null)}
        </div>
      )}
      <div className="card-body" style={bodyStyle}>{children}</div>
    </div>
  );
}
