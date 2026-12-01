import { useState } from 'react';
import { Bar as RBar, BarChart, CartesianGrid, Cell, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { CheckCircle2, FileText, Lock, XCircle } from 'lucide-react';
import { fq, musd, num, pct, post, short, ts, usd, useAction, useApp, useGet } from '../lib';
import { Btn, C, Card, Drawer, ErrorBox, Feature, KV, Kpi, Loading, Note, Pill, Seg, Signed, Table, Tabs } from '../ui';

const useFund = () => {
  const { fund, meta } = useApp();
  return fund === 'ALL' ? meta?.user.funds[0] || 'Meridian Multi-Strat LP' : fund;
};

type Check = { id: string; label: string; ok: boolean; detail: string; link: string };
type Shadow = { date: string; internal_nav: number; admin_nav: number; difference_usd: number; difference_bps: number; within_tolerance: boolean; administrator: string };
type CloseT = { fund: string; period: string; items: Check[]; ready: boolean; complete: number; total: number; shadow: Shadow[]; nav_usd: number;
  periods: { period_date: string; status: string; locked_by: string; locked_at: string; note: string }[]; pending_override: { approval_id: string } | null };

export function Close() {
  const fund = useFund();
  const { navigate } = useApp();
  const { data, error } = useGet<CloseT>(`close/checklist?${fq(fund)}`);
  const { busy, run } = useAction();
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const last = data.shadow[data.shadow.length - 1];
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
        <Kpi label={`NAV ${data.period}`} value={musd(data.nav_usd)} sub={short(fund)} />
        <Kpi label="Close checklist" value={`${data.complete}/${data.total}`} tone={data.ready ? 'pos' : 'warn'} sub={data.ready ? 'Ready to lock' : 'Open items remain'} />
        <Kpi label="Shadow NAV Δ vs admin" value={`${last?.difference_bps ?? 0} bp`} tone={last?.within_tolerance ? 'pos' : 'neg'} sub={`${usd(last?.difference_usd)} vs ${last?.administrator}`} />
        <Kpi label="Last locked period" value={data.periods[0]?.period_date || '–'} sub={data.periods[0] ? `${data.periods[0].locked_by} · ${ts(data.periods[0].locked_at)}` : ''} />
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-5 gap-4">
        <Card className="xl:col-span-2" title={<span className="flex items-center gap-2">Close checklist <Feature code="PA-02">NAV close</Feature></span>} subtitle="Each control is evaluated live against the ledger, recs, pricing and compliance engines"
          actions={data.periods.some((p) => p.period_date === data.period && p.status === 'Locked') ? <Pill tone="ok">{`Locked · ${data.period}`}</Pill> : data.pending_override ? <Pill tone="warn">{`Override ${data.pending_override.approval_id} pending`}</Pill> : <Btn icon={<Lock className="w-3.5 h-3.5" />} busy={busy === 'lock'} kind={data.ready ? 'primary' : 'accent'}
            onClick={() => run('lock', () => post<{ message: string }>('close/lock', { fund, period: data.period, note: 'November month-end' }), (r) => r.message)}>
            {data.ready ? 'Lock period' : 'Request override lock'}</Btn>}>
          <ul className="divide-y divide-[#EFE8DF]">
            {data.items.map((i) => (
              <li key={i.id} className="py-2 flex items-start gap-2.5">
                {i.ok ? <CheckCircle2 className="w-4 h-4 text-[#00883C] mt-0.5 shrink-0" /> : <XCircle className="w-4 h-4 text-[#DA291C] mt-0.5 shrink-0" />}
                <div className="flex-1 min-w-0">
                  <div className="text-xs font-semibold">{i.label}</div>
                  <div className="text-[11px] text-[#5C646B] truncate">{i.detail}</div>
                </div>
                {!i.ok && <button onClick={() => navigate({ reconciliations: 'exceptions', cash: 'cashrecon', ca: 'corpactions', pricing: 'pricing', compliance: 'compliance', posttrade: 'settlements', close: 'close', accounting: 'ledger' }[i.link] || 'home')} className="text-[11px] font-semibold text-[#B06C49] shrink-0">Fix →</button>}
              </li>
            ))}
          </ul>
          {data.pending_override && <Note>Override lock {data.pending_override.approval_id} is awaiting a second Fund Controller in the Approvals queue.</Note>}
        </Card>
        <Card className="xl:col-span-3" title={<span className="flex items-center gap-2">Shadow NAV vs administrator <Feature code="PA-02">Shadow NAV</Feature></span>} subtitle="Independent daily NAV compared with the fund administrator’s strike · tolerance ±1.0 bp">
          <div className="h-[200px]">
            <ResponsiveContainer>
              <BarChart data={data.shadow}>
                <CartesianGrid stroke="#EFE8DF" vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 10 }} tickFormatter={(d: string) => d.slice(5)} />
                <YAxis tick={{ fontSize: 10 }} width={36} unit="bp" />
                <ReferenceLine y={1} stroke={C.neg} strokeDasharray="3 3" /><ReferenceLine y={-1} stroke={C.neg} strokeDasharray="3 3" />
                <Tooltip contentStyle={{ fontSize: 11 }} formatter={(v) => `${v} bp`} />
                <RBar dataKey="difference_bps" name="Δ bp">
                  {data.shadow.map((s) => <Cell key={s.date} fill={s.within_tolerance ? C.eucalypt : C.neg} />)}
                </RBar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <Table maxH="max-h-[190px]" rows={[...data.shadow].reverse()} rowKey={(r) => r.date} cols={[
            { key: 'date', label: 'Date' },
            { key: 'i', label: 'Internal NAV', align: 'right', render: (r) => usd(r.internal_nav) },
            { key: 'a', label: 'Admin NAV', align: 'right', render: (r) => usd(r.admin_nav) },
            { key: 'd', label: 'Difference', align: 'right', render: (r) => <Signed v={r.difference_usd}>{usd(r.difference_usd)}</Signed> },
            { key: 'b', label: 'bp', align: 'right', render: (r) => r.difference_bps.toFixed(2) },
            { key: 's', label: '', render: (r) => <Pill>{r.within_tolerance ? 'Matched' : 'Breach'}</Pill> },
          ]} />
        </Card>
      </div>
    </div>
  );
}

type Leg = { account: string; name: string; debit: number; credit: number };
type JE = { date: string; source: string; ref: string; description: string; legs: Leg[] };
type TB = { basis: string; basis_description: string; lot_method: string; rows: { account: string; name: string; type: string; debit: number; credit: number }[]; total_debit: number; total_credit: number; balanced: boolean; net_assets: number };
type Lot = { lot_id: string; fund: string; ticker: string; open_date: string; qty: number; cost_px_usd: number; market_px_usd: number; cost_usd: number; market_value_usd: number; unrealized_usd: number; holding_days: number; term: string };
type Cmp = { method: string; realized_usd: number; short_term_usd: number; long_term_usd: number; unrealized_usd: number; total_pnl_usd: number; open_lots: number; est_tax_usd: number };
type Pos = { fund: string; ticker: string; name: string; strategy: string; asset_class: string; quantity: number; sod_quantity: number; intraday_quantity: number; settled_quantity: number; pending_quantity: number; failed_quantity: number; price: number; market_value_usd: number; daily_pnl_usd: number; unrealized_pnl_usd: number; trade_count: number };

export function Ledger() {
  const fund = useFund();
  const { fund: f0 } = useApp();
  const [tab, setTab] = useState<'ibor' | 'tb' | 'journal' | 'lots'>('ibor');
  const [basis, setBasis] = useState<'US GAAP' | 'Tax' | 'IFRS 9'>('US GAAP');
  const [method, setMethod] = useState<'FIFO' | 'LIFO' | 'HIFO'>('FIFO');
  const pos = useGet<Pos[]>(tab === 'ibor' ? `accounting/positions?${fq(f0)}` : null);
  const tb = useGet<TB>(tab === 'tb' ? `accounting/trial-balance?${fq(fund)}&basis=${encodeURIComponent(basis)}` : null);
  const je = useGet<JE[]>(tab === 'journal' ? `accounting/journal?${fq(fund)}&basis=${encodeURIComponent(basis)}` : null);
  const lots = useGet<{ lots: Lot[] }>(tab === 'lots' ? `accounting/lots?method=${method}&${fq(f0)}` : null);
  const cmp = useGet<Cmp[]>(tab === 'lots' ? `accounting/lot-comparison?${fq(f0)}` : null);
  return (
    <div>
      <Tabs value={tab} onChange={setTab} tabs={[{ id: 'ibor', label: 'IBOR positions' }, { id: 'tb', label: 'Trial balance' }, { id: 'journal', label: 'Journal entries' }, { id: 'lots', label: 'Tax lots & relief methods' }]} />
      {tab === 'ibor' && (pos.data ? (
        <Card title={<span className="flex items-center gap-2">Investment book of record <Feature code="PT-01">Transaction-derived</Feature></span>} subtitle="Every position is rebuilt from the trade ledger: start-of-day + intraday, settled vs pending vs failed" pad={false}>
          <Table rows={pos.data} rowKey={(r) => r.fund + r.ticker} cols={[
            { key: 'fund', label: 'Fund', render: (r) => short(r.fund) }, { key: 'ticker', label: 'Security', render: (r) => <span><b>{r.ticker}</b> <span className="text-[#5C646B]">{r.name}</span></span> },
            { key: 'strategy', label: 'Strategy' },
            { key: 'sod', label: 'SOD qty', align: 'right', render: (r) => num(r.sod_quantity) },
            { key: 'intra', label: 'Intraday', align: 'right', render: (r) => r.intraday_quantity ? <span className="text-[#B06C49] font-semibold">{num(r.intraday_quantity)}</span> : '–' },
            { key: 'q', label: 'Position', align: 'right', render: (r) => <b>{num(r.quantity)}</b> },
            { key: 'set', label: 'Settled', align: 'right', render: (r) => num(r.settled_quantity) },
            { key: 'pend', label: 'Pending', align: 'right', render: (r) => r.pending_quantity ? num(r.pending_quantity) : '–' },
            { key: 'fail', label: 'Failed', align: 'right', render: (r) => r.failed_quantity ? <span className="text-[#DA291C] font-semibold">{num(r.failed_quantity)}</span> : '–' },
            { key: 'mv', label: 'MV (USD)', align: 'right', render: (r) => usd(r.market_value_usd) },
            { key: 'd', label: 'Day P&L', align: 'right', render: (r) => <Signed v={r.daily_pnl_usd}>{usd(r.daily_pnl_usd)}</Signed> },
            { key: 'u', label: 'Unrealised', align: 'right', render: (r) => <Signed v={r.unrealized_pnl_usd}>{usd(r.unrealized_pnl_usd)}</Signed> },
            { key: 'tc', label: 'Trades', align: 'right', render: (r) => r.trade_count },
          ]} />
        </Card>) : <Loading />)}
      {tab === 'tb' && (
        <div className="space-y-3">
          <div className="flex items-center gap-3"><Seg value={basis} onChange={setBasis} options={['US GAAP', 'Tax', 'IFRS 9'].map((b) => ({ id: b as typeof basis, label: b }))} /><Feature code="PA-01">Multi-basis GL</Feature></div>
          {tb.data ? (
            <Card title={`Trial balance — ${short(fund)} · ${tb.data.basis}`} subtitle={`${tb.data.basis_description} · lot relief ${tb.data.lot_method}`} actions={<Pill tone={tb.data.balanced ? 'ok' : 'bad'}>{tb.data.balanced ? 'In balance' : 'Out of balance'}</Pill>} pad={false}>
              <Table rows={tb.data.rows} rowKey={(r) => r.account} cols={[
                { key: 'account', label: 'Account' }, { key: 'name', label: 'Name', render: (r) => <span className="font-medium">{r.name}</span> }, { key: 'type', label: 'Type', render: (r) => <Pill tone="neutral">{r.type}</Pill> },
                { key: 'dr', label: 'Debit', align: 'right', render: (r) => r.debit ? usd(r.debit, 2) : '' }, { key: 'cr', label: 'Credit', align: 'right', render: (r) => r.credit ? usd(r.credit, 2) : '' },
              ]} foot={<tfoot><tr className="bg-[#F7F4EF] font-bold text-[11.5px]"><td colSpan={3} className="px-2.5 py-2">Totals · Net assets {usd(tb.data.net_assets, 2)}</td><td className="px-2.5 text-right tabular-nums">{usd(tb.data.total_debit, 2)}</td><td className="px-2.5 text-right tabular-nums">{usd(tb.data.total_credit, 2)}</td></tr></tfoot>} />
            </Card>) : <Loading />}
        </div>)}
      {tab === 'journal' && (je.data ? (
        <Card title={`Journal — ${short(fund)} · November–December 2026`} subtitle={`${je.data.length} entries auto-posted from trades, accruals, corporate actions and capital activity`} pad={false}>
          <div className="max-h-[640px] overflow-auto divide-y divide-[#EFE8DF]">
            {je.data.slice(0, 120).map((e, i) => (
              <div key={i} className="px-4 py-2 text-[11.5px]">
                <div className="flex items-center gap-2"><span className="tabular-nums text-[#5C646B] w-20">{e.date}</span><Pill tone="info">{e.source}</Pill><b>{e.ref}</b><span className="text-[#5C646B] truncate">{e.description}</span></div>
                <div className="ml-[88px] mt-1 grid grid-cols-[60px_1fr_110px_110px] gap-x-3 tabular-nums">
                  {e.legs.map((l, j) => (
                    <div key={j} className="contents"><span className="text-[#5C646B]">{l.account}</span><span className={l.credit ? 'pl-6' : ''}>{l.name}</span><span className="text-right">{l.debit ? usd(l.debit, 2) : ''}</span><span className="text-right">{l.credit ? usd(l.credit, 2) : ''}</span></div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </Card>) : <Loading />)}
      {tab === 'lots' && (
        <div className="space-y-4">
          {cmp.data && (
            <Card title={<span className="flex items-center gap-2">Relief-method comparison <Feature code="PA-01">Tax lots</Feature></span>} subtitle="Same trades, same total P&L — different realised / unrealised split and tax outcome" pad={false}>
              <Table rows={cmp.data} rowKey={(r) => r.method} onRow={(r) => setMethod(r.method as typeof method)} selected={method} cols={[
                { key: 'method', label: 'Method', render: (r) => <b>{r.method}</b> }, { key: 'r', label: 'Realised', align: 'right', render: (r) => usd(r.realized_usd) },
                { key: 'st', label: 'Short-term', align: 'right', render: (r) => usd(r.short_term_usd) }, { key: 'lt', label: 'Long-term', align: 'right', render: (r) => usd(r.long_term_usd) },
                { key: 'u', label: 'Unrealised', align: 'right', render: (r) => usd(r.unrealized_usd) }, { key: 't', label: 'Total P&L', align: 'right', render: (r) => <b>{usd(r.total_pnl_usd)}</b> },
                { key: 'tax', label: 'Est. tax', align: 'right', render: (r) => usd(r.est_tax_usd) }, { key: 'ol', label: 'Open lots', align: 'right', render: (r) => r.open_lots },
              ]} />
            </Card>)}
          <div className="flex items-center gap-3"><Seg value={method} onChange={setMethod} options={['FIFO', 'LIFO', 'HIFO'].map((m) => ({ id: m as typeof method, label: m }))} /><span className="text-[11px] text-[#5C646B]">Open lots under {method}</span></div>
          {lots.data ? (
            <Card pad={false}><Table maxH="max-h-[520px]" rows={lots.data.lots} rowKey={(r) => r.lot_id} cols={[
              { key: 'lot_id', label: 'Lot' }, { key: 'fund', label: 'Fund', render: (r) => short(r.fund) }, { key: 'ticker', label: 'Security', render: (r) => <b>{r.ticker}</b> },
              { key: 'open_date', label: 'Opened' }, { key: 'qty', label: 'Qty', align: 'right', render: (r) => num(r.qty) },
              { key: 'c', label: 'Cost px', align: 'right', render: (r) => num(r.cost_px_usd, 4) }, { key: 'm', label: 'Mkt px', align: 'right', render: (r) => num(r.market_px_usd, 4) },
              { key: 'cu', label: 'Cost (USD)', align: 'right', render: (r) => usd(r.cost_usd) }, { key: 'u', label: 'Unrealised', align: 'right', render: (r) => <Signed v={r.unrealized_usd}>{usd(r.unrealized_usd)}</Signed> },
              { key: 'hd', label: 'Days', align: 'right', render: (r) => r.holding_days }, { key: 'term', label: 'Term', render: (r) => <Pill tone={r.term === 'Long' ? 'ok' : 'neutral'}>{r.term}</Pill> },
            ]} /></Card>) : <Loading />}
        </div>)}
    </div>
  );
}

type Acct = { investor_id: string; name: string; share_class: string; feeder: string; contributions: number; redemptions: number; gross_pnl: number; mgmt_fees: number; incentive_accrued: number; ending_capital: number; series: string; ownership_pct: number; net_return_pct: number };
type InvT = { fund: string; accounts: Acct[]; activity: { activity_id: string; name: string; activity_type: string; effective_date: string; amount_usd: number; status: string; note: string }[]; structure: { entity_id: string; name: string; role: string; master_fund: string; ownership_pct: number; domicile: string; administrator: string; base_ccy: string }[] };
type LT = { feeder: string; capital: number; investors: number; ownership_pct: number; lookthrough: Record<string, number> };
type Stmt = { investor: { name: string; investor_type: string; domicile: string; share_class: string; mgmt_fee_pct: number; incentive_fee_pct: number }; account: Acct; activity: { effective_date: string; activity_type: string; amount_usd: number; status: string }[]; fund_perf: { mtd_pct: number; ytd_pct: number }; generated_at: string };

export function Investors() {
  const fund = useFund();
  const { data, error } = useGet<InvT>(`investors/capital-accounts?${fq(fund)}`);
  const lt = useGet<LT[]>('investors/lookthrough');
  const [stmt, setStmt] = useState<string | null>(null);
  const st = useGet<Stmt>(stmt ? `investors/statement/${stmt}` : null);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const tot = data.accounts.reduce((a, r) => ({ c: a.c + r.ending_capital, f: a.f + r.mgmt_fees, i: a.i + r.incentive_accrued, p: a.p + r.gross_pnl }), { c: 0, f: 0, i: 0, p: 0 });
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
        <Kpi label="Partners' capital" value={musd(tot.c)} sub={`${data.accounts.length} investors · ties to NAV`} />
        <Kpi label="Gross P&L allocated" value={musd(tot.p)} tone="pos" sub="Daily pro-rata by opening capital" />
        <Kpi label="Management fees" value={musd(tot.f)} sub="Accrued daily by share class" />
        <Kpi label="Incentive allocation" value={musd(tot.i)} sub="Above high-water mark, by series" />
      </div>
      <Card title={<span className="flex items-center gap-2">Investor capital accounts — {short(fund)} <Feature code="PA-03">Allocations</Feature></span>} subtitle="Click an investor to generate their capital statement" pad={false}>
        <Table rows={data.accounts} rowKey={(r) => r.investor_id} onRow={(r) => setStmt(r.investor_id)} cols={[
          { key: 'name', label: 'Investor', render: (r) => <span className="font-semibold">{r.name}</span> }, { key: 'share_class', label: 'Class' }, { key: 'series', label: 'Series' },
          { key: 'feeder', label: 'Feeder', render: (r) => <span className="text-[#5C646B]">{r.feeder || 'Direct'}</span> },
          { key: 'c', label: 'Contributions', align: 'right', render: (r) => usd(r.contributions) }, { key: 'rd', label: 'Redemptions', align: 'right', render: (r) => usd(r.redemptions) },
          { key: 'p', label: 'Gross P&L', align: 'right', render: (r) => <Signed v={r.gross_pnl}>{usd(r.gross_pnl)}</Signed> },
          { key: 'mf', label: 'Mgmt fee', align: 'right', render: (r) => usd(-r.mgmt_fees) }, { key: 'if', label: 'Incentive', align: 'right', render: (r) => usd(-r.incentive_accrued) },
          { key: 'e', label: 'Ending capital', align: 'right', render: (r) => <b>{usd(r.ending_capital)}</b> }, { key: 'o', label: 'Own %', align: 'right', render: (r) => pct(r.ownership_pct) },
          { key: 'n', label: 'Net return', align: 'right', render: (r) => <Signed v={r.net_return_pct}>{pct(r.net_return_pct, 2, true)}</Signed> },
        ]} />
      </Card>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title={<span className="flex items-center gap-2">Master-feeder structure <Feature code="PA-06">Look-through</Feature></span>} pad={false}>
          <Table rows={data.structure} rowKey={(r) => r.entity_id} cols={[
            { key: 'name', label: 'Entity', render: (r) => <span className="font-semibold">{r.name}</span> }, { key: 'role', label: 'Role', render: (r) => <Pill tone={r.role === 'Master' ? 'dark' : 'info'}>{r.role}</Pill> },
            { key: 'domicile', label: 'Domicile' }, { key: 'administrator', label: 'Administrator' }, { key: 'o', label: 'Own % of master', align: 'right', render: (r) => r.ownership_pct ? pct(r.ownership_pct) : '–' },
          ]} />
          {lt.data && <div className="p-3 space-y-2 border-t border-[#EFE8DF]">{lt.data.map((l) => (
            <div key={l.feeder} className="text-[11px]"><b>{l.feeder}</b> · {musd(l.capital)} ({pct(l.ownership_pct)}) look-through: {Object.entries(l.lookthrough).map(([k, v]) => `${k} ${musd(v)}`).join(' · ')}</div>
          ))}</div>}
        </Card>
        <Card title="Capital activity" pad={false}>
          <Table maxH="max-h-[300px]" rows={data.activity} rowKey={(r) => r.activity_id} cols={[
            { key: 'effective_date', label: 'Date' }, { key: 'name', label: 'Investor' }, { key: 'activity_type', label: 'Type' },
            { key: 'a', label: 'Amount', align: 'right', render: (r) => <Signed v={r.amount_usd}>{usd(r.amount_usd)}</Signed> }, { key: 's', label: '', render: (r) => <Pill>{r.status}</Pill> },
          ]} />
        </Card>
      </div>
      <Drawer open={!!stmt} onClose={() => setStmt(null)} title="Investor capital statement" subtitle={`${short(fund)} · period ended 1 Dec 2026`}>
        {st.data ? (
          <div className="space-y-4">
            <div className="flex items-center gap-3"><FileText className="w-8 h-8 text-[#D58A5D]" /><div><div className="font-serif-bj text-lg font-bold">{st.data.investor.name}</div><div className="text-[11px] text-[#5C646B]">{st.data.investor.investor_type} · {st.data.investor.domicile} · {st.data.investor.share_class}</div></div></div>
            <KV rows={[
              ['Contributions', usd(st.data.account.contributions, 2)], ['Redemptions', usd(st.data.account.redemptions, 2)], ['Gross P&L allocation', usd(st.data.account.gross_pnl, 2)],
              [`Management fee (${st.data.investor.mgmt_fee_pct}%)`, usd(-st.data.account.mgmt_fees, 2)], [`Incentive allocation (${st.data.investor.incentive_fee_pct}%)`, usd(-st.data.account.incentive_accrued, 2)],
              [<b key="e">Ending capital</b>, <b key="v">{usd(st.data.account.ending_capital, 2)}</b>], ['Net return (ITD)', pct(st.data.account.net_return_pct, 2, true)], ['Fund MTD / YTD', `${pct(st.data.fund_perf.mtd_pct)} / ${pct(st.data.fund_perf.ytd_pct)}`],
            ]} />
            <Table rows={st.data.activity} cols={[{ key: 'effective_date', label: 'Date' }, { key: 'activity_type', label: 'Activity' }, { key: 'a', label: 'Amount', align: 'right', render: (r) => usd(r.amount_usd, 2) }, { key: 's', label: '', render: (r) => <Pill>{r.status}</Pill> }]} />
            <div className="flex gap-2"><Btn onClick={() => window.print()} kind="ghost">Print / PDF</Btn></div>
            <Note>Generated {ts(st.data.generated_at)} from the same ledger that produced NAV — no spreadsheet hand-offs.</Note>
          </div>) : <Loading />}
      </Drawer>
    </div>
  );
}

type Perf = { stats: { mtd_pct: number; qtd_pct: number; ytd_pct: number; ann_return_pct: number; ann_vol_pct: number; sharpe: number; max_drawdown_pct: number; irr_pct: number; nav_usd: number };
  returns: { date: string; ret: number; cum: number }[];
  attribution: { total_pnl_usd: number; by_strategy: { strategy: string; pnl_usd: number; contribution_bps: number }[];
    brinson: { sector: string; port_weight_pct: number; bench_weight_pct: number; port_return_pct: number; bench_return_pct: number; allocation_bps: number; selection_bps: number; interaction_bps: number; pnl_usd: number }[];
    top: { ticker: string; name: string; pnl_usd: number; contribution_bps: number }[]; bottom: { ticker: string; name: string; pnl_usd: number; contribution_bps: number }[] } };

export function Performance() {
  const fund = useFund();
  const { data, error } = useGet<Perf>(`performance?${fq(fund)}`);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const s = data.stats;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-3 xl:grid-cols-8 gap-3">
        {[['MTD', pct(s.mtd_pct, 2, true)], ['QTD', pct(s.qtd_pct, 2, true)], ['YTD', pct(s.ytd_pct, 2, true)], ['Ann. return', pct(s.ann_return_pct)], ['Ann. vol', pct(s.ann_vol_pct)], ['Sharpe', s.sharpe.toFixed(2)], ['Max drawdown', pct(s.max_drawdown_pct)], ['IRR (MWR)', pct(s.irr_pct)]].map(([l, v]) => <Kpi key={l} label={l} value={v} />)}
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card className="xl:col-span-2" title={<span className="flex items-center gap-2">Cumulative time-weighted return <Feature code="PA-05">Performance</Feature></span>}>
          <div className="h-[240px]"><ResponsiveContainer><LineChart data={data.returns}>
            <CartesianGrid stroke="#EFE8DF" vertical={false} /><XAxis dataKey="date" tick={{ fontSize: 10 }} tickFormatter={(d: string) => d.slice(5)} minTickGap={40} />
            <YAxis tick={{ fontSize: 10 }} tickFormatter={(v: number) => `${(v * 100).toFixed(1)}%`} width={44} /><Tooltip contentStyle={{ fontSize: 11 }} formatter={(v) => `${(Number(v) * 100).toFixed(2)}%`} />
            <Line dataKey="cum" stroke={C.ochre} strokeWidth={2} dot={false} name="Cumulative" />
          </LineChart></ResponsiveContainer></div>
        </Card>
        <Card title="Contribution by strategy" subtitle={`Total P&L ${musd(data.attribution.total_pnl_usd)} YTD`}>
          <div className="h-[240px]"><ResponsiveContainer><BarChart data={data.attribution.by_strategy} layout="vertical" margin={{ left: 10 }}>
            <XAxis type="number" tick={{ fontSize: 10 }} unit="bp" /><YAxis type="category" dataKey="strategy" tick={{ fontSize: 10 }} width={120} />
            <Tooltip contentStyle={{ fontSize: 11 }} /><RBar dataKey="contribution_bps" name="bp">{data.attribution.by_strategy.map((r) => <Cell key={r.strategy} fill={r.contribution_bps >= 0 ? C.eucalypt : C.neg} />)}</RBar>
          </BarChart></ResponsiveContainer></div>
        </Card>
      </div>
      <Card title={<span className="flex items-center gap-2">Brinson-Fama sector attribution vs benchmark <Feature code="PA-05">Attribution</Feature></span>} pad={false}>
        <Table rows={data.attribution.brinson} rowKey={(r) => r.sector} cols={[
          { key: 'sector', label: 'Sector', render: (r) => <b>{r.sector}</b> }, { key: 'pw', label: 'Port wt', align: 'right', render: (r) => pct(r.port_weight_pct) }, { key: 'bw', label: 'Bench wt', align: 'right', render: (r) => pct(r.bench_weight_pct) },
          { key: 'pr', label: 'Port ret', align: 'right', render: (r) => pct(r.port_return_pct) }, { key: 'br', label: 'Bench ret', align: 'right', render: (r) => pct(r.bench_return_pct) },
          { key: 'a', label: 'Allocation', align: 'right', render: (r) => <Signed v={r.allocation_bps}>{r.allocation_bps.toFixed(1)} bp</Signed> },
          { key: 's', label: 'Selection', align: 'right', render: (r) => <Signed v={r.selection_bps}>{r.selection_bps.toFixed(1)} bp</Signed> },
          { key: 'i', label: 'Interaction', align: 'right', render: (r) => <Signed v={r.interaction_bps}>{r.interaction_bps.toFixed(1)} bp</Signed> },
          { key: 'p', label: 'P&L', align: 'right', render: (r) => usd(r.pnl_usd) },
        ]} />
      </Card>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        {(['top', 'bottom'] as const).map((k) => (
          <Card key={k} title={k === 'top' ? 'Top contributors' : 'Top detractors'} pad={false}>
            <Table rows={data.attribution[k]} rowKey={(r) => r.ticker} cols={[{ key: 'ticker', label: 'Security', render: (r) => <span><b>{r.ticker}</b> <span className="text-[#5C646B]">{r.name}</span></span> },
              { key: 'p', label: 'P&L', align: 'right', render: (r) => <Signed v={r.pnl_usd}>{usd(r.pnl_usd)}</Signed> }, { key: 'c', label: 'Contribution', align: 'right', render: (r) => `${r.contribution_bps.toFixed(1)} bp` }]} />
          </Card>))}
      </div>
    </div>
  );
}


