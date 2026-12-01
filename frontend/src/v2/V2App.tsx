import { type ReactNode, useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity, BadgeCheck, Banknote, BookOpen, Bot, Building2, CalendarClock, CheckCircle2, ChevronDown, ClipboardCheck, Clock4, Coins, Database,
  FileSearch, Fingerprint, GitBranch, Gauge, Handshake, History, Landmark, Layers, LayoutDashboard, Leaf, LineChart, Network, PieChart, Plug, Receipt,
  RefreshCw, Scale, ScrollText, ShieldAlert, ShieldCheck, Shuffle, Sparkles, Split, Users, Wallet, Waves, XCircle,
} from 'lucide-react';
import { AppCtx, type Meta, get, post, setApiUser, short } from './lib';
import { CopilotDrawer } from './pages/Copilot';
import { Home } from './pages/Home';
import { Close, Investors, Ledger, Performance } from './pages/Accounting';
import { Blotter, CashRecon, CorpActions, Derivatives, Exceptions, Settlements } from './pages/PostTrade';
import { CashLadder, Liquidity, Margin, Payments, SecFin } from './pages/Treasury';
import { Compliance, Counterparty, MarketRisk, Regulatory } from './pages/Risk';
import { Connectors, DataQuality, Entities, Lineage, Pricing, PrivateMarkets, TimeTravel } from './pages/Data';
import { AIStudio, Approvals, AuditControls } from './pages/Governance';

type Page = { id: string; label: string; icon: typeof Activity; el: () => ReactNode; desc: string };
type Group = { label: string; items: Page[] };

const GROUPS: Group[] = [
  { label: 'Overview', items: [{ id: 'home', label: 'Command Center', icon: LayoutDashboard, el: () => <Home />, desc: 'Firm-wide NAV, risk, exceptions, cash and close readiness — derived live from the transaction ledger' }] },
  {
    label: 'Portfolio Accounting', items: [
      { id: 'close', label: 'NAV Close & Shadow NAV', icon: ClipboardCheck, el: () => <Close />, desc: 'Close checklist, administrator shadow-NAV tie-out and four-eyes period lock' },
      { id: 'ledger', label: 'General Ledger & Lots', icon: BookOpen, el: () => <Ledger />, desc: 'Event-driven multi-basis GL, tax lots (FIFO/LIFO/HIFO), trial balance and book/tax differences' },
      { id: 'investors', label: 'Investor Allocations', icon: Users, el: () => <Investors />, desc: 'Capital accounts, fees, high-water marks, master-feeder look-through and investor statements' },
      { id: 'performance', label: 'Performance & Attribution', icon: LineChart, el: () => <Performance />, desc: 'TWR / IRR, risk-adjusted returns, strategy contribution and Brinson attribution' },
    ],
  },
  {
    label: 'Post-Trade Operations', items: [
      { id: 'blotter', label: 'Trade Blotter & IBOR', icon: Layers, el: () => <Blotter />, desc: 'Trade capture with pre-trade compliance, amend/cancel versioning, intraday IBOR' },
      { id: 'settlements', label: 'Settlements & Confirms', icon: Handshake, el: () => <Settlements />, desc: 'Fails queue with CSDR penalties, confirm/affirm matching and SSI master' },
      { id: 'corpactions', label: 'Corporate Actions', icon: CalendarClock, el: () => <CorpActions />, desc: 'Golden-copy events, entitlements, elections and receivables' },
      { id: 'cashrecon', label: 'Cash Reconciliation', icon: Receipt, el: () => <CashRecon />, desc: 'camt.053 bank statements vs cash ledger — exact, tolerance and many-to-one matching' },
      { id: 'exceptions', label: 'Exception Workbench', icon: ShieldAlert, el: () => <Exceptions />, desc: 'Unified exception queue with SLAs, aging, root-cause taxonomy and auto-close rules' },
      { id: 'derivatives', label: 'OTC Lifecycle', icon: Shuffle, el: () => <Derivatives />, desc: 'Resets, fixings, expiries and rolls for swaps, CDS, options and FX forwards' },
    ],
  },
  {
    label: 'Treasury & Collateral', items: [
      { id: 'cash', label: 'Cash Forecast & Sweeps', icon: Wallet, el: () => <CashLadder />, desc: 'T+0..T+10 projected cash ladder and MMF sweep optimisation' },
      { id: 'margin', label: 'Margin & Collateral', icon: Scale, el: () => <Margin />, desc: 'Independent margin replication, call management and cheapest-to-deliver optimisation' },
      { id: 'secfin', label: 'Securities Finance', icon: Coins, el: () => <SecFin />, desc: 'Borrow availability, locates, HTB flags and financing cost' },
      { id: 'payments', label: 'Payments', icon: Banknote, el: () => <Payments />, desc: 'Maker-checker wire approvals with ISO 20022 pain.001 output' },
      { id: 'liquidity', label: 'Liquidity & FX Hedging', icon: Waves, el: () => <Liquidity />, desc: 'Liquidity buckets, redemption stress and share-class hedge rebalancing' },
    ],
  },
  {
    label: 'Risk & Compliance', items: [
      { id: 'compliance', label: 'Compliance Engine', icon: ShieldCheck, el: () => <Compliance />, desc: 'Pre/post-trade rules, breach workflow and restricted list' },
      { id: 'risk', label: 'Market Risk', icon: Gauge, el: () => <MarketRisk />, desc: 'Historical & parametric VaR, expected shortfall, stress scenarios and sensitivities' },
      { id: 'regulatory', label: 'Regulatory Reporting', icon: ScrollText, el: () => <Regulatory />, desc: 'Form 13F, short-position disclosure, Form PF / AIFMD Annex IV' },
      { id: 'counterparty', label: 'Counterparty & ESG', icon: Leaf, el: () => <Counterparty />, desc: 'Credit limit monitoring with PFE, ESG ratings, carbon intensity and SFDR' },
    ],
  },
  {
    label: 'Data Platform', items: [
      { id: 'connectors', label: 'Connectors & Ingestion', icon: Plug, el: () => <Connectors />, desc: 'Managed connectors, canonical mappings and ingestion run monitoring' },
      { id: 'pricing', label: 'Security Master & Pricing', icon: Fingerprint, el: () => <Pricing />, desc: 'Golden-copy pricing waterfall, vendor dispersion, challenges and four-eyes overrides' },
      { id: 'dq', label: 'Data Quality & Contracts', icon: CheckCircle2, el: () => <DataQuality />, desc: 'User-defined SQL rules, trends and freshness SLAs' },
      { id: 'timetravel', label: 'Time Travel (Bitemporal)', icon: History, el: () => <TimeTravel />, desc: 'What did we know, and when — valid-time × record-time history' },
      { id: 'lineage', label: 'Lineage & Data Sharing', icon: GitBranch, el: () => <Lineage />, desc: 'Column-level lineage, impact analysis, exports, APIs and webhooks' },
      { id: 'entities', label: 'Entity Master', icon: Building2, el: () => <Entities />, desc: 'Legal entities, LEIs, ultimate-parent hierarchy and accounts' },
      { id: 'privatemkts', label: 'Private Markets', icon: PieChart, el: () => <PrivateMarkets />, desc: 'Commitments, capital calls, distributions, IRR / MOIC / DPI' },
    ],
  },
  {
    label: 'AI & Governance', items: [
      { id: 'ai', label: 'AI Studio', icon: Bot, el: () => <AIStudio />, desc: 'Break root-cause AI, document extraction and the AI audit log' },
      { id: 'approvals', label: 'Approvals (Four-Eyes)', icon: BadgeCheck, el: () => <Approvals />, desc: 'Maker-checker queue for waivers, overrides, payments, sweeps and period locks' },
      { id: 'audit', label: 'Audit & Controls', icon: Network, el: () => <AuditControls />, desc: 'Hash-chained audit trail, entitlements and SOC 1 control evidence' },
    ],
  },
];
const ALL = GROUPS.flatMap((g) => g.items);

type Toast = { id: number; msg: string; kind: 'ok' | 'err' | 'info' };

export default function V2App({ switcher }: { switcher: ReactNode }) {
  const [page, setPage] = useState(() => localStorage.getItem('v2.page') || 'home');
  const [userId, setUserIdState] = useState(() => localStorage.getItem('v2.user') || 'm.chen');
  const [fund, setFund] = useState('ALL');
  const [meta, setMeta] = useState<Meta | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [copilot, setCopilot] = useState<{ open: boolean; q?: string }>({ open: false });
  const [personaOpen, setPersonaOpen] = useState(false);
  const [resetting, setResetting] = useState(false);

  const refresh = useCallback(() => setRefreshKey((k) => k + 1), []);
  const toast = useCallback((msg: string, kind: Toast['kind'] = 'info') => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, msg, kind }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === 'err' ? 7000 : 4200);
  }, []);
  const setUserId = useCallback((u: string) => {
    setApiUser(u);
    setUserIdState(u);
    setFund('ALL');
  }, []);

  useEffect(() => {
    setApiUser(userId);
    get<Meta>('meta').then(setMeta).catch(() => undefined);
  }, [userId, refreshKey]);
  useEffect(() => {
    localStorage.setItem('v2.page', page);
  }, [page]);

  const current = ALL.find((p) => p.id === page) || ALL[0];
  const group = GROUPS.find((g) => g.items.includes(current));
  const ctx = useMemo(
    () => ({ userId, meta, fund, setFund, setUserId, refreshKey, refresh, navigate: setPage, toast, askCopilot: (q: string) => setCopilot({ open: true, q }) }),
    [userId, meta, fund, setUserId, refreshKey, refresh, toast],
  );
  const me = meta?.user;
  const funds = me?.funds || [];

  const reset = async () => {
    setResetting(true);
    try {
      await post('admin/reset');
      toast('Demo data reset to the 1 Dec 2026 opening state', 'ok');
      refresh();
    } catch (e) {
      toast((e as Error).message, 'err');
    } finally {
      setResetting(false);
    }
  };

  return (
    <AppCtx.Provider value={ctx}>
      <div className="h-screen flex flex-col bg-[#F7F4EF] text-[#2A3037]">
        <header className="h-12 shrink-0 bg-[#2A3037] text-white flex items-center gap-4 px-4 border-b border-black/20 z-20">
          <div className="flex items-center gap-2.5 w-[232px] shrink-0">
            <div className="w-7 h-7 rounded bg-[#D58A5D] text-[#2A3037] flex items-center justify-center font-serif-bj font-bold">M</div>
            <div className="leading-tight">
              <div className="font-serif-bj font-bold text-[14px] tracking-tight">Meridian Ops</div>
              <div className="text-[9px] uppercase tracking-[0.18em] text-[#D58A5D] font-semibold">Investment Data Platform</div>
            </div>
          </div>
          {switcher}
          <div className="h-5 w-px bg-white/15" />
          <div className="flex items-center gap-1.5 text-[11px] text-white/70">
            <Clock4 className="w-3.5 h-3.5 text-[#D58A5D]" /> As of <span className="font-semibold text-white tabular-nums">Tue 1 Dec 2026</span>
            <span className="ml-1 px-1.5 py-[1px] rounded bg-[#00883C]/25 text-[#7CE0A3] text-[9.5px] font-bold uppercase tracking-wider">Live T</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="text-[10px] uppercase tracking-wider text-white/50">Fund</span>
            <select value={fund} onChange={(e) => setFund(e.target.value)} data-testid="fund-select"
              className="bg-white/10 border border-white/15 rounded px-2 py-1 text-[11px] font-semibold text-white focus:outline-none [&>option]:text-[#2A3037]">
              {funds.length > 1 && <option value="ALL">All funds ({funds.length})</option>}
              {funds.map((f) => <option key={f} value={f}>{short(f)}</option>)}
            </select>
          </div>
          <div className="flex-1" />
          <button onClick={() => setPage('approvals')} className="relative flex items-center gap-1.5 px-2.5 py-1 rounded text-[11px] font-semibold text-white/85 hover:bg-white/10" data-testid="approvals-badge">
            <BadgeCheck className="w-4 h-4" /> Approvals
            {!!meta?.pending_approvals && <span className="ml-0.5 min-w-[18px] h-[18px] px-1 rounded-full bg-[#D58A5D] text-[#2A3037] text-[10px] font-bold flex items-center justify-center">{meta.pending_approvals}</span>}
          </button>
          <button onClick={() => setCopilot({ open: true })} className="flex items-center gap-1.5 px-3 py-1 rounded-md bg-[#D58A5D] hover:bg-[#c87d50] text-[#2A3037] text-[11px] font-bold" data-testid="copilot-open">
            <Sparkles className="w-3.5 h-3.5" /> Copilot
          </button>
          <div className="relative">
            <button onClick={() => setPersonaOpen((o) => !o)} className="flex items-center gap-2 pl-1 pr-2 py-0.5 rounded-full hover:bg-white/10" data-testid="persona-switch">
              <span className="w-7 h-7 rounded-full bg-[#7E98AB] text-white text-[11px] font-bold flex items-center justify-center">
                {me?.name.split(' ').map((s) => s[0]).join('') || '··'}
              </span>
              <span className="text-left leading-tight hidden md:block">
                <span className="block text-[11px] font-semibold">{me?.name || '…'}</span>
                <span className="block text-[9.5px] text-white/60">{me?.role}</span>
              </span>
              <ChevronDown className="w-3.5 h-3.5 text-white/60" />
            </button>
            {personaOpen && meta && (
              <div className="absolute right-0 mt-1.5 w-[330px] bg-white text-[#2A3037] rounded-lg shadow-2xl border border-[#E0D2C0] overflow-hidden z-50">
                <div className="px-3.5 py-2.5 bg-[#F7F4EF] border-b border-[#E0D2C0]">
                  <div className="text-[10px] uppercase tracking-wider font-bold text-[#5C646B]">Sign in as (SSO persona)</div>
                  <div className="text-[10.5px] text-[#5C646B] mt-0.5">{meta.sso.provider} · MFA {meta.sso.mfa} · {meta.sso.scim}</div>
                </div>
                {meta.users.map((u) => (
                  <button key={u.user_id} onClick={() => { setUserId(u.user_id); setPersonaOpen(false); toast(`Signed in as ${u.name} (${u.role})`, 'info'); }}
                    className={`w-full text-left px-3.5 py-2 flex items-center gap-2.5 hover:bg-[#F7F4EF] ${u.user_id === userId ? 'bg-[#D58A5D]/10' : ''}`}>
                    <span className="w-7 h-7 rounded-full bg-[#333F48] text-white text-[10px] font-bold flex items-center justify-center shrink-0">{u.name.split(' ').map((s) => s[0]).join('')}</span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-xs font-semibold">{u.name} <span className="font-normal text-[#5C646B]">· {u.title}</span></span>
                      <span className="block text-[10.5px] text-[#5C646B]">{u.role} · {u.funds.length === 3 ? 'All funds' : u.funds.map(short).join(', ')}</span>
                    </span>
                    {u.user_id === userId && <CheckCircle2 className="w-4 h-4 text-[#00883C]" />}
                  </button>
                ))}
              </div>
            )}
          </div>
        </header>

        <div className="flex-1 flex min-h-0">
          <aside className="w-[248px] shrink-0 bg-[#333F48] text-[#F7F4EF] flex flex-col border-r border-[#2A3037]">
            <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-4">
              {GROUPS.map((g) => (
                <div key={g.label}>
                  <div className="px-2 mb-1 text-[9.5px] font-bold tracking-[0.16em] uppercase text-[#E0D2C0]/55">{g.label}</div>
                  {g.items.map((it) => {
                    const Icon = it.icon;
                    const active = it.id === page;
                    return (
                      <button key={it.id} onClick={() => setPage(it.id)} data-testid={`nav-${it.id}`}
                        className={`w-full flex items-center gap-2.5 px-2.5 py-[7px] rounded-md text-[11.5px] font-medium transition ${active ? 'bg-[#D58A5D] text-[#2A3037] font-semibold' : 'text-[#F7F4EF]/80 hover:bg-white/10 hover:text-white'}`}>
                        <Icon className="w-[15px] h-[15px] shrink-0" />
                        <span className="truncate">{it.label}</span>
                      </button>
                    );
                  })}
                </div>
              ))}
            </nav>
            <div className="p-3 border-t border-white/10 space-y-2">
              <div className="flex items-center justify-between text-[10px] text-[#E0D2C0]/75">
                <span className="flex items-center gap-1.5"><span className="w-1.5 h-1.5 rounded-full bg-[#00883C]" />Ledger engine live</span>
                <span className="flex items-center gap-1"><Database className="w-3 h-3" />DuckDB</span>
              </div>
              <button onClick={reset} disabled={resetting || !me?.permissions?.includes('demo.reset')} title={me?.permissions?.includes('demo.reset') ? 'Restore the 1 Dec 2026 opening state' : 'Read-only personas cannot reset shared demo data'} className="w-full flex items-center justify-center gap-1.5 px-2 py-1.5 rounded border border-white/15 text-[10.5px] text-white/75 hover:bg-white/10 disabled:opacity-50">
                <RefreshCw className={`w-3 h-3 ${resetting ? 'animate-spin' : ''}`} /> Reset demo data
              </button>
            </div>
          </aside>

          <main className="flex-1 min-w-0 flex flex-col">
            <div className="px-6 pt-4 pb-3 bg-white border-b border-[#E0D2C0] flex items-end justify-between gap-4">
              <div className="min-w-0">
                <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.14em] font-bold text-[#B06C49]">
                  <Landmark className="w-3 h-3" /> {group?.label}
                </div>
                <h1 className="font-serif-bj text-[21px] font-bold leading-tight mt-0.5">{current.label}</h1>
                <p className="text-[11.5px] text-[#5C646B] mt-0.5">{current.desc}</p>
              </div>
              <div className="flex items-center gap-2 text-[10.5px] text-[#5C646B] shrink-0">
                <Split className="w-3.5 h-3.5" /> {fund === 'ALL' ? 'All entitled funds' : fund}
              </div>
            </div>
            <div className="flex-1 overflow-y-auto p-6" key={`${page}-${userId}`}>{meta ? current.el() : null}</div>
          </main>
        </div>

        <CopilotDrawer open={copilot.open} initial={copilot.q} onClose={() => setCopilot({ open: false })} />

        <div className="fixed bottom-4 right-4 z-50 space-y-2 w-[380px]">
          {toasts.map((t) => (
            <div key={t.id} className={`flex items-start gap-2 px-3.5 py-2.5 rounded-lg shadow-xl border text-xs bg-white ${t.kind === 'err' ? 'border-[#DA291C]/40' : t.kind === 'ok' ? 'border-[#00883C]/40' : 'border-[#E0D2C0]'}`}>
              {t.kind === 'err' ? <XCircle className="w-4 h-4 text-[#DA291C] shrink-0" /> : t.kind === 'ok' ? <CheckCircle2 className="w-4 h-4 text-[#00883C] shrink-0" /> : <FileSearch className="w-4 h-4 text-[#7E98AB] shrink-0" />}
              <span className="leading-snug">{t.msg}</span>
            </div>
          ))}
        </div>
      </div>
    </AppCtx.Provider>
  );
}
