import { useEffect, useState } from 'react';

interface ToastItem { id: number; msg: string; type?: string }
let listeners: ((t: ToastItem) => void)[] = [];
let seq = 0;

export function toast(msg: string, type?: 'ok' | 'warn' | 'danger') {
  const t: ToastItem = { id: ++seq, msg, type };
  listeners.forEach((l) => l(t));
}

export function Toaster() {
  const [items, setItems] = useState<ToastItem[]>([]);
  useEffect(() => {
    const l = (t: ToastItem) => {
      setItems((s) => [...s, t]);
      setTimeout(() => setItems((s) => s.filter((x) => x.id !== t.id)), 2600);
    };
    listeners.push(l);
    return () => { listeners = listeners.filter((x) => x !== l); };
  }, []);
  return (
    <div id="toast-root">
      {items.map((t) => (
        <div key={t.id} className={'toast ' + (t.type || '')}>
          <span className="ti" />
          <span>{t.msg}</span>
        </div>
      ))}
    </div>
  );
}
