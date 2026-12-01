import { type ReactNode, useState } from 'react';
import { Loader2, X } from 'lucide-react';

export const C = {
  ochre: '#D58A5D', earth: '#B06C49', onyx: '#333F48', ink: '#2A3037', sand: '#E0D2C0', sand50: '#EFE8DF', sand25: '#F7F4EF',
  banksia: '#CB9B45', fern: '#849041', eucalypt: '#7F9B88', surf: '#7E98AB', jacaranda: '#88859E', storm: '#8C8C8C', pos: '#00883C', neg: '#DA291C',
};
export const SERIES = [C.onyx, C.ochre, C.surf, C.fern, C.jacaranda, C.banksia, C.eucalypt, C.earth];

export function Card({ title, subtitle, actions, children, className = '', pad = true }: {
  title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; pad?: boolean;
}) {
  return (
    <section className={`bg-white border border-[#E0D2C0] rounded-lg shadow-[0_1px_0_rgba(42,48,55,0.04)] min-w-0 ${className}`}>
      {(title || actions) && (
        <header className="flex items-start justify-between gap-3 px-4 pt-3.5 pb-2.5 border-b border-[#EFE8DF]">
          <div className="min-w-0">
            {title && <h3 className="text-[13px] font-semibold text-[#2A3037] tracking-tight">{title}</h3>}
            {subtitle && <p className="text-[11px] text-[#5C646B] mt-0.5">{subtitle}</p>}
          </div>
          {actions && <div className="flex items-center gap-2 shrink-0">{actions}</div>}
        </header>
      )}
      <div className={pad ? 'p-4' : ''}>{children}</div>
    </section>
  );
}

export function Kpi({ label, value, sub, tone, icon }: { label: string; value: ReactNode; sub?: ReactNode; tone?: 'pos' | 'neg' | 'warn'; icon?: ReactNode }) {
  const color = tone === 'pos' ? 'text-[#00883C]' : tone === 'neg' ? 'text-[#DA291C]' : tone === 'warn' ? 'text-[#B06C49]' : 'text-[#2A3037]';
  return (
    <div className="bg-white border border-[#E0D2C0] rounded-lg px-4 py-3 min-w-0">
      <div className="flex items-center justify-between text-[10px] uppercase tracking-[0.12em] text-[#5C646B] font-semibold">
        <span className="leading-tight">{label}</span>
        {icon}
      </div>
      <div className={`mt-1.5 text-[22px] leading-none font-semibold tabular-nums font-serif-bj ${color}`}>{value}</div>
      {sub && <div className="mt-1.5 text-[11px] leading-snug text-[#5C646B] line-clamp-2">{sub}</div>}
    </div>
  );
}

const PILL: Record<string, string> = {
  ok: 'bg-[#00883C]/10 text-[#00683A] border-[#00883C]/25',
  bad: 'bg-[#DA291C]/10 text-[#B42318] border-[#DA291C]/25',
  warn: 'bg-[#CB9B45]/15 text-[#8A5A12] border-[#CB9B45]/35',
  info: 'bg-[#7E98AB]/15 text-[#3F5A6E] border-[#7E98AB]/35',
  neutral: 'bg-[#EFE8DF] text-[#5C646B] border-[#E0D2C0]',
  dark: 'bg-[#333F48] text-white border-[#333F48]',
};
const AUTO: Record<string, keyof typeof PILL> = {
  pass: 'ok', settled: 'ok', matched: 'ok', approved: 'ok', released: 'ok', resolved: 'ok', healthy: 'ok', validated: 'ok', locked: 'ok', met: 'ok',
  'on track': 'ok', effective: 'ok', 'within limit': 'ok', 'within tolerance': 'ok', fresh: 'ok', processed: 'ok', success: 'ok', agreed: 'ok', active: 'info',
  breach: 'bad', failed: 'bad', fail: 'bad', breached: 'bad', unmatched: 'bad', rejected: 'bad', disputed: 'bad', hard: 'bad', high: 'bad', stale: 'warn',
  deficient: 'bad', error: 'bad', warning: 'warn', 'at risk': 'warn', pending: 'warn', 'pending approval': 'warn', open: 'warn', escalated: 'bad', challenge: 'warn',
  medium: 'warn', rebalance: 'warn', degraded: 'warn', partial: 'warn', alleged: 'warn', draft: 'neutral', low: 'neutral', soft: 'warn', scheduled: 'info',
  announced: 'info', upcoming: 'info', 'election required': 'warn', waived: 'neutral', 'sent to vendor': 'info', assigned: 'info', 'pending review': 'warn',
  open_: 'warn',
};
export function Pill({ children, tone }: { children: ReactNode; tone?: keyof typeof PILL }) {
  const t = tone || AUTO[String(children).toLowerCase()] || 'neutral';
  return <span className={`inline-flex items-center px-1.5 py-[1px] rounded border text-[10.5px] font-semibold whitespace-nowrap ${PILL[t]}`}>{children}</span>;
}

export function Btn({ children, onClick, kind = 'primary', busy, disabled, small, title, icon }: {
  children?: ReactNode; onClick?: () => void; kind?: 'primary' | 'accent' | 'ghost' | 'danger'; busy?: boolean; disabled?: boolean; small?: boolean; title?: string; icon?: ReactNode;
}) {
  const k = {
    primary: 'bg-[#333F48] hover:bg-[#2A3037] text-white border-[#333F48]',
    accent: 'bg-[#D58A5D] hover:bg-[#c87d50] text-[#2A3037] border-[#D58A5D]',
    ghost: 'bg-white hover:bg-[#F7F4EF] text-[#2A3037] border-[#E0D2C0]',
    danger: 'bg-white hover:bg-[#DA291C]/5 text-[#B42318] border-[#DA291C]/40',
  }[kind];
  return (
    <button title={title} disabled={disabled || busy} onClick={onClick}
      className={`inline-flex items-center gap-1.5 border rounded-md font-semibold transition disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap ${small ? 'px-2 py-1 text-[11px]' : 'px-3 py-1.5 text-xs'} ${k}`}>
      {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : icon}
      {children}
    </button>
  );
}

export type Col<T> = { key: string; label: ReactNode; align?: 'left' | 'right' | 'center'; render?: (r: T) => ReactNode; width?: string; className?: string };
export function Table<T extends object>({ cols, rows, onRow, empty = 'No records', dense = true, maxH, rowKey, selected, foot }: {
  cols: Col<T>[]; rows: T[]; onRow?: (r: T) => void; empty?: string; dense?: boolean; maxH?: string; rowKey?: (r: T) => string; selected?: string | null; foot?: ReactNode;
}) {
  return (
    <div className={`overflow-auto ${maxH || ''}`}>
      <table className="w-full text-[11.5px] tabular-nums">
        <thead className="sticky top-0 z-[1] bg-[#F7F4EF]">
          <tr className="text-[10px] uppercase tracking-wider text-[#5C646B]">
            {cols.map((c) => (
              <th key={c.key} style={{ width: c.width }} className={`px-2.5 py-2 font-semibold border-b border-[#E0D2C0] whitespace-nowrap text-${c.align || 'left'}`}>{c.label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && (
            <tr><td colSpan={cols.length} className="px-3 py-6 text-center text-[#8C8C8C]">{empty}</td></tr>
          )}
          {rows.map((r, i) => {
            const k = rowKey ? rowKey(r) : String(i);
            return (
              <tr key={k} onClick={onRow ? () => onRow(r) : undefined}
                className={`border-b border-[#EFE8DF] last:border-0 ${onRow ? 'cursor-pointer hover:bg-[#F7F4EF]' : ''} ${selected === k ? 'bg-[#D58A5D]/10' : ''}`}>
                {cols.map((c) => (
                  <td key={c.key} className={`px-2.5 ${dense ? 'py-1.5' : 'py-2.5'} text-${c.align || 'left'} ${c.className || ''}`}>
                    {c.render ? c.render(r) : String((r as Record<string, unknown>)[c.key] ?? '–')}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
        {foot}
      </table>
    </div>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: ReactNode }[]; value: T; onChange: (t: T) => void }) {
  return (
    <div className="flex items-center gap-0.5 border-b border-[#E0D2C0] mb-4 overflow-x-auto">
      {tabs.map((t) => (
        <button key={t.id} onClick={() => onChange(t.id)}
          className={`px-3.5 py-2 text-xs font-semibold -mb-px border-b-2 whitespace-nowrap transition ${value === t.id ? 'border-[#D58A5D] text-[#2A3037]' : 'border-transparent text-[#5C646B] hover:text-[#2A3037]'}`}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Seg<T extends string>({ options, value, onChange }: { options: { id: T; label: ReactNode }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="inline-flex p-0.5 bg-[#EFE8DF] rounded-md border border-[#E0D2C0]">
      {options.map((o) => (
        <button key={o.id} onClick={() => onChange(o.id)}
          className={`px-2.5 py-1 text-[11px] font-semibold rounded transition ${value === o.id ? 'bg-white text-[#2A3037] shadow-sm' : 'text-[#5C646B] hover:text-[#2A3037]'}`}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Drawer({ open, onClose, title, subtitle, children, width = 'w-[560px]' }: {
  open: boolean; onClose: () => void; title: ReactNode; subtitle?: ReactNode; children: ReactNode; width?: string;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div className="absolute inset-0 bg-[#2A3037]/30 backdrop-blur-[1px]" onClick={onClose} />
      <aside className={`relative h-full ${width} max-w-full bg-white shadow-2xl flex flex-col animate-[slidein_.18s_ease-out]`}>
        <header className="px-5 py-4 border-b border-[#E0D2C0] flex items-start justify-between bg-[#F7F4EF]">
          <div>
            <h2 className="font-serif-bj text-lg font-bold text-[#2A3037]">{title}</h2>
            {subtitle && <p className="text-[11px] text-[#5C646B] mt-0.5">{subtitle}</p>}
          </div>
          <button onClick={onClose} className="p-1 rounded hover:bg-white"><X className="w-4 h-4" /></button>
        </header>
        <div className="flex-1 overflow-y-auto p-5">{children}</div>
      </aside>
    </div>
  );
}

export function Loading({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-16 text-xs text-[#5C646B]">
      <Loader2 className="w-4 h-4 animate-spin text-[#D58A5D]" /> {label}…
    </div>
  );
}

export function ErrorBox({ error }: { error: string }) {
  return <div className="p-3 rounded-md border border-[#DA291C]/30 bg-[#DA291C]/5 text-xs text-[#B42318]">{error}</div>;
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="block text-[10px] uppercase tracking-wider font-semibold text-[#5C646B] mb-1">{label}</span>
      {children}
    </label>
  );
}
export const inputCls = 'w-full px-2.5 py-1.5 text-xs border border-[#E0D2C0] rounded-md bg-white focus:outline-none focus:ring-2 focus:ring-[#D58A5D]/40 focus:border-[#D58A5D] tabular-nums';

export function Bar({ value, max = 100, tone }: { value: number; max?: number; tone?: string }) {
  const w = Math.max(0, Math.min(100, (Math.abs(value) / (max || 1)) * 100));
  const col = tone || (w >= 100 ? C.neg : w >= 80 ? C.banksia : C.fern);
  return (
    <div className="h-1.5 w-full bg-[#EFE8DF] rounded-full overflow-hidden">
      <div className="h-full rounded-full" style={{ width: `${w}%`, background: col }} />
    </div>
  );
}

export function Signed({ v, children }: { v: number; children: ReactNode }) {
  return <span className={v < 0 ? 'text-[#DA291C]' : v > 0 ? 'text-[#00883C]' : ''}>{children}</span>;
}

export function Feature({ code, children }: { code: string; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-[#B06C49] bg-[#D58A5D]/10 border border-[#D58A5D]/30 rounded px-1.5 py-[1px] uppercase tracking-wider">
      <span className="text-[#2A3037]/50">{code}</span> {children}
    </span>
  );
}

export function KV({ rows }: { rows: [ReactNode, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[minmax(120px,auto)_1fr] gap-x-4 gap-y-1.5 text-xs">
      {rows.map(([k, v], i) => (
        <div key={i} className="contents">
          <dt className="text-[#5C646B]">{k}</dt>
          <dd className="text-[#2A3037] font-medium tabular-nums break-words">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export function useToggle(init = false) {
  const [v, setV] = useState(init);
  return [v, () => setV((x) => !x), setV] as const;
}

export function Note({ children }: { children: ReactNode }) {
  return <div className="text-[11px] text-[#5C646B] bg-[#F7F4EF] border border-[#EFE8DF] rounded-md px-3 py-2 leading-relaxed">{children}</div>;
}
