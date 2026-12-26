import { useCallback, useEffect, useRef, useState } from 'react';

export const clamp = (x: number, a: number, b: number) => Math.max(a, Math.min(b, x));

export function priceDigits(p: number): number {
  if (Math.abs(p * 100 - Math.round(p * 100)) > 1e-6) return 2;
  if (Math.abs(p * 10 - Math.round(p * 10)) > 1e-6) return 1;
  return 0;
}

export function fmt(n: number, d = 2): string {
  return Number(n).toLocaleString('zh-CN', { minimumFractionDigits: d, maximumFractionDigits: d });
}

export const fmtPrice = (p: number) => fmt(p, priceDigits(p));
export const pctStr = (n: number) => (n >= 0 ? '+' : '') + n.toFixed(2) + '%';
export const signed = (n: number, d = 0) => (n >= 0 ? '+' : '−') + fmt(Math.abs(n), d);
export const yuan = (n: number) => '¥' + fmt(n, 0);

export function mulberry32(a: number) {
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function hash(str: string): number {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

export interface AsyncState<T> {
  data?: T;
  loading: boolean;
  error?: string;
  reload: () => void;
}

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]): AsyncState<T> {
  const [state, setState] = useState<{ data?: T; loading: boolean; error?: string }>({ loading: true });
  const seq = useRef(0);
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const reload = useCallback(() => {
    const my = ++seq.current;
    setState((s) => ({ data: s.data, loading: true, error: undefined }));
    fnRef.current()
      .then((d) => { if (my === seq.current) setState({ data: d, loading: false }); })
      .catch((e: Error) => { if (my === seq.current) setState({ loading: false, error: e.message }); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => { reload(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, deps);
  return { ...state, reload };
}
