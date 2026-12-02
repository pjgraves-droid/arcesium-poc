import { createContext, useCallback, useContext, useEffect, useState } from 'react';

export type User = { user_id: string; name: string; title: string; role: string; funds: string[]; permissions?: string[] };
export type Meta = {
  as_of: string;
  funds: string[];
  user: User & { permissions: string[] };
  users: User[];
  roles: Record<string, string[]>;
  pending_approvals: number;
  sso: Record<string, string>;
};

type Ctx = {
  userId: string;
  meta: Meta | null;
  fund: string;
  setFund: (f: string) => void;
  setUserId: (u: string) => void;
  refreshKey: number;
  refresh: () => void;
  navigate: (page: string) => void;
  toast: (msg: string, kind?: 'ok' | 'err' | 'info') => void;
  askCopilot: (q: string) => void;
};

export const AppCtx = createContext<Ctx>(null as unknown as Ctx);
export const useApp = () => useContext(AppCtx);

let currentUser = localStorage.getItem('v2.user') || 'm.chen';
export const setApiUser = (u: string) => {
  currentUser = u;
  localStorage.setItem('v2.user', u);
};

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    const d = err.detail;
    throw new Error(typeof d === 'string' ? d : d?.message || JSON.stringify(d));
  }
  const ct = res.headers.get('content-type') || '';
  return (ct.includes('json') ? res.json() : res.text()) as Promise<T>;
}

export async function download(exportId: string): Promise<void> {
  const r = await fetch(`/api/v2/platform/exports/${exportId}/download`, { headers: { 'X-User-ID': currentUser } });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  const name = /filename="?([^";]+)/.exec(r.headers.get('content-disposition') || '')?.[1] || exportId;
  const a = document.createElement('a');
  a.href = URL.createObjectURL(await r.blob());
  a.download = name;
  a.click();
}

export const get = <T,>(path: string) => fetch(`/api/v2/${path}`, { headers: { 'X-User-ID': currentUser } }).then((r) => handle<T>(r));
export const post = <T,>(path: string, body?: unknown) =>
  fetch(`/api/v2/${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-User-ID': currentUser },
    body: JSON.stringify(body ?? {}),
  }).then((r) => handle<T>(r));

export function useGet<T>(path: string | null, deps: unknown[] = []) {
  const { refreshKey, userId } = useApp();
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    setLoading(true);
    get<T>(path)
      .then((d) => {
        if (live) {
          setData(d);
          setError(null);
        }
      })
      .catch((e: Error) => live && setError(e.message))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, refreshKey, userId, tick, ...deps]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, error, loading, reload };
}

export function useAction() {
  const { toast, refresh } = useApp();
  const [busy, setBusy] = useState<string | null>(null);
  const run = async <T,>(key: string, fn: () => Promise<T>, ok?: string | ((r: T) => string)) => {
    setBusy(key);
    try {
      const r = await fn();
      if (ok) toast(typeof ok === 'function' ? ok(r) : ok, 'ok');
      refresh();
      return r;
    } catch (e) {
      toast((e as Error).message, 'err');
      return undefined;
    } finally {
      setBusy(null);
    }
  };
  return { busy, run };
}

export const fq = (fund: string) => (fund && fund !== 'ALL' ? `fund=${encodeURIComponent(fund)}` : '');

export function usd(v: number | null | undefined, dp = 0): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '–';
  const s = Math.abs(v).toLocaleString('en-US', { minimumFractionDigits: dp, maximumFractionDigits: dp });
  return v < 0 ? `(${s})` : s;
}
export function musd(v: number | null | undefined, dp = 2): string {
  if (v === null || v === undefined) return '–';
  const a = Math.abs(v);
  const s = a >= 1e9 ? `$${(a / 1e9).toFixed(dp)}bn` : a >= 1e6 ? `$${(a / 1e6).toFixed(dp)}m` : a >= 1e3 ? `$${(a / 1e3).toFixed(1)}k` : `$${a.toFixed(0)}`;
  return v < 0 ? `−${s}` : s;
}
export const pct = (v: number | null | undefined, dp = 2, sign = false) =>
  v === null || v === undefined ? '–' : `${sign && v > 0 ? '+' : ''}${v.toFixed(dp)}%`;
export const num = (v: number | null | undefined, dp = 0) =>
  v === null || v === undefined ? '–' : v.toLocaleString('en-US', { minimumFractionDigits: dp, maximumFractionDigits: dp });
export const short = (f: string) =>
  ({ 'Meridian Multi-Strat LP': 'Multi-Strat', 'Meridian Global Macro': 'Global Macro', 'Meridian Private Credit I': 'Private Credit' })[f] || f;
export const ts = (s?: string | null) => (s ? s.replace('T', ' ').replace('Z', '').slice(0, 16) : '–');
