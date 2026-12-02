import { useState } from 'react';
import { Bar as RBar, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { ArrowDownUp, FileCode, Plus, Send } from 'lucide-react';
import { fq, get, musd, num, pct, post, short, usd, useAction, useApp, useGet } from '../lib';
import { Bar, Btn, C, Card, Drawer, ErrorBox, Feature, Field, inputCls, Kpi, Loading, Note, Pill, Signed, Table } from '../ui';

type Ladder = { opening_usd: number; by_fund_opening: Record<string, number>; ladder: { date: string; label: string; inflow_usd: number; outflow_usd: number; closing_usd: number }[];
  flows: { date: string; fund: string; type: string; ref: string; amount_usd: number }[]; min_projected_usd: number; buffer_usd: number; sweepable_usd: number; sweep_pickup_usd_pa: number; mmf_yield_pct: number; pb_credit_pct: number };

export function CashLadder() {
  const { fund } = useApp();
  const { data, error } = useGet<Ladder>(`treasury/ladder?${fq(fund)}`);
  const { busy, run } = useAction();
  const [amt, setAmt] = useState('');
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const chart = data.ladder.map((l) => ({ ...l, outflow_neg: -l.outflow_usd }));
  const sweepFund = fund === 'ALL' ? 'Meridian Global Macro' : fund;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 xl:grid-cols-5 gap-3">
        <Kpi label="Opening cash" value={musd(data.opening_usd)} sub="All accounts, USD equiv." />
        <Kpi label="Minimum projected" value={musd(data.min_projected_usd)} sub="Lowest point T+0..T+10" />
        <Kpi label="Liquidity buffer" value={musd(data.buffer_usd)} sub="Policy: 5% NAV + margin headroom" />
        <Kpi label="Sweepable" value={musd(data.sweepable_usd)} tone="pos" sub="Idle cash above buffer" />
        <Kpi label="Sweep pickup" value={`${musd(data.sweep_pickup_usd_pa)}/yr`} tone="pos" sub={`MMF ${data.mmf_yield_pct}% vs PB credit ${data.pb_credit_pct}%`} />
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card className="xl:col-span-2" title={<span className="flex items-center gap-2">Projected cash ladder <Feature code="TR-01">Cash forecast</Feature></span>} subtitle="Built from pending settlements, corporate-action receivables, capital activity, derivative cashflows, margin calls and payments">
          <div className="h-[280px]"><ResponsiveContainer><ComposedChart data={chart}>
            <CartesianGrid stroke="#EFE8DF" vertical={false} /><XAxis dataKey="label" tick={{ fontSize: 10 }} />
            <YAxis yAxisId="f" tick={{ fontSize: 10 }} tickFormatter={(v: number) => `${(v / 1e6).toFixed(0)}m`} width={44} />
            <YAxis yAxisId="c" orientation="right" tick={{ fontSize: 10 }} tickFormatter={(v: number) => `${(v / 1e6).toFixed(0)}m`} width={44} />
            <Tooltip contentStyle={{ fontSize: 11 }} formatter={(v) => musd(Math.abs(Number(v)))} />
            <ReferenceLine yAxisId="f" y={0} stroke="#E0D2C0" />
            <RBar yAxisId="f" dataKey="inflow_usd" name="Inflows" fill={C.eucalypt} /><RBar yAxisId="f" dataKey="outflow_neg" name="Outflows" fill={C.ochre} />
            <Line yAxisId="c" dataKey="closing_usd" name="Projected closing" stroke={C.onyx} strokeWidth={2} dot />
          </ComposedChart></ResponsiveContainer></div>
        </Card>
        <Card title={<span className="flex items-center gap-2">MMF sweep <Feature code="TR-01">Sweeps</Feature></span>} subtitle="Requires second approver (Treasury) before release">
          <div className="space-y-3">
            {Object.entries(data.by_fund_opening).map(([f, v]) => <div key={f} className="flex justify-between text-xs"><span>{short(f)}</span><span className="tabular-nums font-semibold">{musd(v)}</span></div>)}
            <Field label={`Sweep amount (${short(sweepFund)})`}><input className={inputCls} placeholder={String(Math.round(data.sweepable_usd / 2e6) * 1e6)} value={amt} onChange={(e) => setAmt(e.target.value)} /></Field>
            <Btn kind="accent" icon={<ArrowDownUp className="w-3.5 h-3.5" />} busy={busy === 's'} onClick={() => run('s', () => post<{ approval?: { approval_id: string } }>('treasury/sweep', { amount: Number(amt) || Math.round(data.sweepable_usd / 2e6) * 1e6, fund: sweepFund }), (r) => `Sweep submitted — ${r.approval?.approval_id || 'approval'} awaiting second approver`)}>Request sweep to MMF</Btn>
            <Note>Sign in as <b>David Nguyen</b> (Treasury) to request; <b>Lena Okafor</b> approves in the Approvals queue.</Note>
          </div>
        </Card>
      </div>
      <Card title="Projected flows" pad={false}>
        <Table maxH="max-h-[320px]" rows={data.flows} cols={[{ key: 'date', label: 'Value date' }, { key: 'fund', label: 'Fund', render: (r) => short(r.fund) }, { key: 'type', label: 'Type', render: (r) => <Pill tone="info">{r.type}</Pill> }, { key: 'ref', label: 'Reference' }, { key: 'a', label: 'Amount', align: 'right', render: (r) => <Signed v={r.amount_usd}>{usd(r.amount_usd)}</Signed> }]} />
      </Card>
    </div>
  );
}

type Rep = { counterparty_id: string; name: string; replicated_usd: number; reported_usd: number; difference_usd: number; difference_pct: number; statement_note: string; collateral_posted_usd: number; excess_deficit_usd: number; tolerance_breached: boolean; lines: { ticker: string; market_value_usd: number; rate_pct: number; requirement_usd: number; method: string }[] };
type Call = { call_id: string; counterparty_id: string; call_date: string; direction: string; amount_usd: number; replicated_usd: number; reported_usd: number; status: string; note: string; updated_by: string };
type CSA = { counterparty_id: string; agreement: string; threshold_usd: number; mta_usd: number; independent_amount_usd: number; valuation_agent: string; notification_time: string; source: string };
type Coll = { inventory: Record<string, number>; allocations: { counterparty_id: string; requirement_usd: number; allocation: { asset_type: string; collateral_value_usd: number }[]; shortfall_usd: number }[]; current_annual_cost_usd: number; optimised_annual_cost_usd: number; annual_savings_usd: number; carry_cost_bps: Record<string, number>; schedule: Record<string, Record<string, number>> };

export function Margin() {
  const m = useGet<{ replication: Rep[]; calls: Call[]; csa: CSA[] }>('treasury/margin');
  const c = useGet<Coll>('treasury/collateral');
  const { busy, run } = useAction();
  const [sel, setSel] = useState<Rep | null>(null);
  if (m.error) return <ErrorBox error={m.error} />;
  if (!m.data || !c.data) return <Loading />;
  const assets = Object.keys(c.data.inventory);
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
        <Kpi label="Replicated requirement" value={musd(m.data.replication.reduce((a, r) => a + r.replicated_usd, 0))} sub="Independent house-margin model" />
        <Kpi label="Broker-reported" value={musd(m.data.replication.reduce((a, r) => a + r.reported_usd, 0))} sub={`${m.data.replication.filter((r) => r.tolerance_breached).length} outside tolerance`} tone="warn" />
        <Kpi label="Collateral cost (current)" value={`${musd(c.data.current_annual_cost_usd)}/yr`} />
        <Kpi label="Optimiser savings" value={`${musd(c.data.annual_savings_usd)}/yr`} tone="pos" sub={`Optimised ${musd(c.data.optimised_annual_cost_usd)}/yr`} />
      </div>
      <Card title={<span className="flex items-center gap-2">Margin replication vs broker statements <Feature code="TR-02">Margin</Feature></span>} subtitle="Click a counterparty for line-level requirement"
        actions={<Btn kind="accent" busy={busy === 'g'} onClick={() => run('g', () => post<Call[]>('treasury/margin/generate'), (r) => `${Array.isArray(r) ? r.length : 0} margin calls generated from replication`)}>Generate margin calls</Btn>} pad={false}>
        <Table rows={m.data.replication} rowKey={(r) => r.counterparty_id} onRow={setSel} cols={[
          { key: 'name', label: 'Counterparty', render: (r) => <b>{r.name}</b> }, { key: 'rep', label: 'Replicated', align: 'right', render: (r) => usd(r.replicated_usd) }, { key: 'brk', label: 'Broker', align: 'right', render: (r) => usd(r.reported_usd) },
          { key: 'd', label: 'Difference', align: 'right', render: (r) => <Signed v={-Math.abs(r.difference_usd)}>{usd(r.difference_usd)} ({pct(r.difference_pct, 1)})</Signed> },
          { key: 'cp', label: 'Collateral posted', align: 'right', render: (r) => usd(r.collateral_posted_usd) }, { key: 'x', label: 'Excess / (deficit)', align: 'right', render: (r) => <Signed v={r.excess_deficit_usd}>{usd(r.excess_deficit_usd)}</Signed> },
          { key: 'n', label: 'Statement note', render: (r) => <span className="text-[#5C646B]">{r.statement_note}</span> }, { key: 's', label: '', render: (r) => <Pill tone={r.tolerance_breached ? 'bad' : 'ok'}>{r.tolerance_breached ? 'Investigate' : 'Within tolerance'}</Pill> },
        ]} />
      </Card>
      <Card title="Margin calls" subtitle="Agree / partial agree (undisputed amount) / dispute / settle — settlement updates collateral balances" pad={false}>
        <Table rows={m.data.calls} rowKey={(r) => r.call_id} empty="No calls yet — click ‘Generate margin calls’" cols={[
          { key: 'call_id', label: 'Call', render: (r) => <b>{r.call_id}</b> }, { key: 'counterparty_id', label: 'CP' }, { key: 'call_date', label: 'Date' }, { key: 'direction', label: 'Dir', render: (r) => <Pill tone={r.direction === 'Pay' ? 'warn' : 'info'}>{r.direction}</Pill> },
          { key: 'a', label: 'Amount', align: 'right', render: (r) => usd(r.amount_usd) }, { key: 'note', label: 'Note', render: (r) => <span className="text-[#5C646B]">{r.note}</span> }, { key: 's', label: 'Status', render: (r) => <Pill>{r.status}</Pill> },
          { key: 'act', label: '', render: (r) => ['Settled'].includes(r.status) ? '' : <div className="flex gap-1">{(r.status === 'Open' ? ['Agree', 'Partial Agree', 'Dispute'] : ['Settle']).map((a) => <Btn key={a} small kind={a === 'Dispute' ? 'danger' : 'ghost'} busy={busy === r.call_id + a} onClick={() => run(r.call_id + a, () => post(`treasury/margin/${r.call_id}/action`, { action: a }), `${r.call_id}: ${a}`)}>{a}</Btn>)}</div> },
        ]} />
      </Card>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title={<span className="flex items-center gap-2">Cheapest-to-deliver allocation <Feature code="TR-03">Collateral optimisation</Feature></span>} subtitle="Greedy allocation by post-haircut carry cost subject to each CSA’s eligibility schedule" pad={false}>
          <Table rows={c.data.allocations} rowKey={(r) => r.counterparty_id} cols={[
            { key: 'counterparty_id', label: 'CP', render: (r) => <b>{r.counterparty_id}</b> }, { key: 'req', label: 'Requirement', align: 'right', render: (r) => musd(r.requirement_usd) },
            ...assets.map((a) => ({ key: a, label: a.replace(' (non-USD)', '').replace(' (Large Cap)', ''), align: 'right' as const, render: (r: Coll['allocations'][number]) => { const l = r.allocation.find((x) => x.asset_type === a); return l ? musd(l.collateral_value_usd, 1) : '–'; } })),
          ]} />
          <div className="px-3 py-2 text-[11px] text-[#5C646B] border-t border-[#EFE8DF]">Carry cost (bp): {Object.entries(c.data.carry_cost_bps).map(([k, v]) => `${k} ${v}`).join(' · ')}</div>
        </Card>
        <Card title="CSA / margin agreement terms" subtitle="Extracted from agreements via AI Studio" pad={false}>
          <Table rows={m.data.csa} rowKey={(r) => r.counterparty_id} cols={[{ key: 'counterparty_id', label: 'CP', render: (r) => <b>{r.counterparty_id}</b> }, { key: 'agreement', label: 'Agreement' }, { key: 't', label: 'Threshold', align: 'right', render: (r) => musd(r.threshold_usd) }, { key: 'm', label: 'MTA', align: 'right', render: (r) => musd(r.mta_usd) }, { key: 'ia', label: 'IA', align: 'right', render: (r) => musd(r.independent_amount_usd) }, { key: 'notification_time', label: 'Notify by' }, { key: 'source', label: 'Source', render: (r) => <span className="text-[10.5px] text-[#5C646B]">{r.source}</span> }]} />
        </Card>
      </div>
      <Drawer open={!!sel} onClose={() => setSel(null)} title={sel?.name || ''} subtitle="Line-level replicated requirement">
        {sel && <Table rows={sel.lines} cols={[{ key: 'ticker', label: 'Position', render: (r) => <b>{r.ticker}</b> }, { key: 'mv', label: 'MV', align: 'right', render: (r) => usd(r.market_value_usd) }, { key: 'rate_pct', label: 'Rate %', align: 'right' }, { key: 'method', label: 'Method' }, { key: 'req', label: 'Requirement', align: 'right', render: (r) => usd(r.requirement_usd) }]} />}
      </Drawer>
    </div>
  );
}

type SF = { shorts: { fund: string; ticker: string; sec_id: string; short_qty: number; short_mv_usd: number; fee_bps: number; annual_cost_usd: number; htb: boolean; utilization_pct: number; recall_risk: string; lender: string }[];
  availability: { sec_id: string; available_qty: number; fee_bps: number; rebate_bps: number; htb: boolean; utilization_pct: number; recall_risk: string; ticker: string; name: string }[];
  locates: { locate_id: string; ticker: string; fund: string; qty: number; requested_by: string; status: string; approved_qty: number; fee_bps: number; lender: string }[]; total_borrow_cost_usd_pa: number };

export function SecFin() {
  const { data, error } = useGet<SF>('treasury/secfin');
  const { busy, run } = useAction();
  const [loc, setLoc] = useState({ sec_id: 'SEC-003', quantity: '20000', fund: 'Meridian Multi-Strat LP' });
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
        <Kpi label="Short book" value={musd(data.shorts.reduce((a, s) => a + Math.abs(s.short_mv_usd), 0))} sub={`${data.shorts.length} positions`} />
        <Kpi label="Borrow cost" value={`${musd(data.total_borrow_cost_usd_pa)}/yr`} sub="Accrued daily into financing P&L" />
        <Kpi label="Hard-to-borrow" value={data.availability.filter((a) => a.htb).length} tone="warn" sub="Names flagged by lenders" />
        <Kpi label="Locates today" value={data.locates.length} sub={`${data.locates.filter((l) => l.status === 'Approved').length} approved`} />
      </div>
      <Card title={<span className="flex items-center gap-2">Short positions & borrow <Feature code="TR-04">Securities finance</Feature></span>} pad={false}>
        <Table rows={data.shorts} rowKey={(r) => r.fund + r.ticker} cols={[{ key: 'fund', label: 'Fund', render: (r) => short(r.fund) }, { key: 'ticker', label: 'Security', render: (r) => <b>{r.ticker}</b> }, { key: 'q', label: 'Short qty', align: 'right', render: (r) => num(r.short_qty) }, { key: 'mv', label: 'MV', align: 'right', render: (r) => usd(r.short_mv_usd) }, { key: 'fee_bps', label: 'Fee (bp)', align: 'right' }, { key: 'c', label: 'Annual cost', align: 'right', render: (r) => usd(r.annual_cost_usd) }, { key: 'u', label: 'Utilisation', render: (r) => <div className="w-24"><Bar value={r.utilization_pct} /></div> }, { key: 'recall_risk', label: 'Recall risk', render: (r) => <Pill>{r.recall_risk}</Pill> }, { key: 'h', label: '', render: (r) => r.htb ? <Pill tone="bad">HTB</Pill> : '' }, { key: 'lender', label: 'Lender' }]} />
      </Card>
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card className="xl:col-span-2" title="Borrow availability" pad={false}>
          <Table rows={data.availability} rowKey={(r) => r.sec_id} cols={[{ key: 'ticker', label: 'Security', render: (r) => <span><b>{r.ticker}</b> <span className="text-[#5C646B]">{r.name}</span></span> }, { key: 'a', label: 'Available', align: 'right', render: (r) => num(r.available_qty) }, { key: 'fee_bps', label: 'Fee bp', align: 'right' }, { key: 'rebate_bps', label: 'Rebate bp', align: 'right' }, { key: 'u', label: 'Util.', align: 'right', render: (r) => pct(r.utilization_pct, 0) }, { key: 'h', label: '', render: (r) => r.htb ? <Pill tone="bad">HTB</Pill> : <Pill tone="ok">GC</Pill> }]} />
        </Card>
        <Card title="Request a locate" subtitle="Portfolio Manager (Alex Kim) permission">
          <div className="space-y-2.5">
            <Field label="Security"><select className={inputCls} value={loc.sec_id} onChange={(e) => setLoc({ ...loc, sec_id: e.target.value })}>{data.availability.map((a) => <option key={a.sec_id} value={a.sec_id}>{a.ticker}{a.htb ? ' (HTB)' : ''}</option>)}</select></Field>
            <Field label="Quantity"><input className={inputCls} value={loc.quantity} onChange={(e) => setLoc({ ...loc, quantity: e.target.value })} /></Field>
            <Btn busy={busy === 'l'} onClick={() => run('l', () => post<{ status: string; approved_qty: number }>('treasury/locates', loc), (r) => `Locate ${r.status}: ${num(r.approved_qty)} shares`)}>Request locate</Btn>
            <Table rows={data.locates} rowKey={(r) => r.locate_id} cols={[{ key: 'ticker', label: 'Sec' }, { key: 'q', label: 'Qty', align: 'right', render: (r) => num(r.qty) }, { key: 'aq', label: 'Approved', align: 'right', render: (r) => num(r.approved_qty) }, { key: 's', label: '', render: (r) => <Pill>{r.status}</Pill> }]} />
          </div>
        </Card>
      </div>
    </div>
  );
}

type Pay = { payment_id: string; fund: string; beneficiary: string; beneficiary_bic: string; account: string; amount: number; currency: string; purpose: string; value_date: string; status: string; requested_by: string; approved_by: string | null; approval_id: string | null };

export function Payments() {
  const { data, error } = useGet<Pay[]>('treasury/payments');
  const { busy, run } = useAction();
  const [xml, setXml] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ fund: 'Meridian Multi-Strat LP', beneficiary: 'Goldman Sachs & Co. LLC — Margin', beneficiary_bic: 'GSCMUS33XXX', account: 'US33 0260 0959 3000 1144', amount: '2500000', currency: 'USD', purpose: 'Variation margin — GS-PB' });
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2"><Feature code="TR-05">Payments & four-eyes</Feature><div className="flex-1" /><Btn kind="accent" icon={<Plus className="w-3.5 h-3.5" />} onClick={() => setOpen(true)}>New payment</Btn></div>
      <Card title="Payment instructions" subtitle="Maker cannot approve their own payment · approved payments generate ISO 20022 pain.001" pad={false}>
        <Table rows={data} rowKey={(r) => r.payment_id} cols={[
          { key: 'payment_id', label: 'Payment', render: (r) => <b>{r.payment_id}</b> }, { key: 'fund', label: 'Fund', render: (r) => short(r.fund) }, { key: 'beneficiary', label: 'Beneficiary' }, { key: 'beneficiary_bic', label: 'BIC' },
          { key: 'a', label: 'Amount', align: 'right', render: (r) => `${usd(r.amount, 2)} ${r.currency}` }, { key: 'value_date', label: 'Value date' }, { key: 'purpose', label: 'Purpose', render: (r) => <span className="text-[#5C646B]">{r.purpose}</span> },
          { key: 'requested_by', label: 'Maker' }, { key: 'approved_by', label: 'Checker', render: (r) => r.approved_by || '–' }, { key: 's', label: 'Status', render: (r) => <Pill>{r.status}</Pill> },
          { key: 'x', label: '', render: (r) => <div className="flex gap-1">
            {r.status === 'Draft' && <Btn small icon={<Send className="w-3 h-3" />} busy={busy === r.payment_id} onClick={() => run(r.payment_id, () => post(`treasury/payments/${r.payment_id}/submit`), `${r.payment_id} submitted for approval`)}>Submit</Btn>}
            {r.status === 'Released' ? <Btn small kind="ghost" icon={<FileCode className="w-3 h-3" />} onClick={() => get<string>(`treasury/payments/${r.payment_id}/pain001`).then(setXml)}>pain.001</Btn> : <span className="text-[10px] text-[#8A9096]" title="pain.001 is generated after release">pain.001 after release</span>}</div> },
        ]} />
      </Card>
      <Drawer open={open} onClose={() => setOpen(false)} title="New payment instruction" subtitle="Validated against the SSI master; routed to the four-eyes queue">
        <div className="grid grid-cols-2 gap-3">
          {(['beneficiary', 'beneficiary_bic', 'account', 'amount', 'currency', 'purpose'] as const).map((k) => <Field key={k} label={k.replace('_', ' ')}><input className={inputCls} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></Field>)}
        </div>
        <div className="mt-4"><Btn busy={busy === 'np'} onClick={() => run('np', () => post<{ payment: Pay }>('treasury/payments', { ...f, amount: Number(f.amount) }), (r) => `${r.payment?.payment_id || 'Payment'} created — pending second approval`).then((r) => r && setOpen(false))}>Create & submit for approval</Btn></div>
      </Drawer>
      <Drawer open={!!xml} onClose={() => setXml(null)} title="ISO 20022 pain.001.001.09" subtitle="Customer Credit Transfer Initiation — ready for SWIFTNet / EBICS">
        <pre className="text-[10.5px] bg-[#2A3037] text-[#E0D2C0] p-4 rounded-md overflow-auto">{xml}</pre>
      </Drawer>
    </div>
  );
}

type LiqF = { fund: string; nav_usd: number; buckets: { bucket: string; value_usd: number; pct_nav: number }[]; redemption_pct: number; redemption_usd: number; can_meet: boolean; days_to_meet: number; liquidation_order: string[]; illiquid_pct_before: number; illiquid_pct_after: number; positions: { ticker: string; market_value_usd: number; days_to_liquidate: number; bucket: string }[] };
type Hedge = { share_class_id: string; fund: string; share_class: string; ccy: string; hedge_notional_usd: number; target_ratio: number; forward_maturity: string; class_nav_usd: number; hedge_ratio_pct: number; drift_pct: number; status: string; spot: number; proposed_adjustment_usd: number; proposed_trade: string };

export function Liquidity() {
  const { fund } = useApp();
  const [red, setRed] = useState(25);
  const { data, error } = useGet<{ participation_pct: number; funds: LiqF[] }>(`treasury/liquidity?${fq(fund)}&redemption_pct=${red}`);
  const h = useGet<Hedge[]>('treasury/hedging');
  const { busy, run } = useAction();
  if (error) return <ErrorBox error={error} />;
  return (
    <div className="space-y-4">
      <Card title={<span className="flex items-center gap-2">Redemption stress <Feature code="TR-06">Liquidity risk</Feature></span>} subtitle={`Days-to-liquidate at ${data?.participation_pct ?? 20}% of ADV · SEC 22e-4 / AIFMD buckets`}
        actions={<div className="flex items-center gap-2 text-xs"><span className="text-[#5C646B]">Redemption shock</span><input type="range" min={5} max={60} step={5} value={red} onChange={(e) => setRed(Number(e.target.value))} className="accent-[#D58A5D]" /><b className="tabular-nums w-10">{red}%</b></div>}>
        {!data ? <Loading /> : (
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
            {data.funds.map((f) => (
              <div key={f.fund} className="border border-[#EFE8DF] rounded-md p-3">
                <div className="flex justify-between items-center"><b className="text-xs">{short(f.fund)}</b><Pill tone={f.can_meet ? 'ok' : 'bad'}>{f.can_meet ? `Met in ${f.days_to_meet}d` : 'Gated'}</Pill></div>
                <div className="text-[11px] text-[#5C646B] mt-0.5">Redeem {musd(f.redemption_usd)} of {musd(f.nav_usd)}</div>
                <div className="mt-2 space-y-1.5">{f.buckets.map((b) => <div key={b.bucket} className="grid grid-cols-[140px_1fr_44px] gap-2 items-center text-[11px]"><span>{b.bucket}</span><Bar value={b.pct_nav} tone={C.surf} /><span className="text-right tabular-nums">{pct(b.pct_nav, 0)}</span></div>)}</div>
                <div className="mt-2 text-[11px] text-[#5C646B]">Illiquid share {pct(f.illiquid_pct_before, 1)} → <b className={f.illiquid_pct_after > 15 ? 'text-[#DA291C]' : ''}>{pct(f.illiquid_pct_after, 1)}</b> post-redemption · sells {f.liquidation_order.slice(0, 4).join(', ')}</div>
              </div>))}
          </div>)}
      </Card>
      <Card title={<span className="flex items-center gap-2">Share-class FX hedging <Feature code="TR-07">Hedge monitor</Feature></span>} subtitle="Rebalance when hedge ratio drifts > ±2% from target" pad={false}>
        {!h.data ? <Loading /> : <Table rows={h.data} rowKey={(r) => r.share_class_id} cols={[
          { key: 'share_class', label: 'Share class', render: (r) => <b>{r.share_class}</b> }, { key: 'fund', label: 'Fund', render: (r) => short(r.fund) }, { key: 'n', label: 'Class NAV', align: 'right', render: (r) => usd(r.class_nav_usd) },
          { key: 'h', label: 'Hedge notional', align: 'right', render: (r) => usd(r.hedge_notional_usd) }, { key: 'r', label: 'Hedge ratio', align: 'right', render: (r) => pct(r.hedge_ratio_pct) }, { key: 'd', label: 'Drift', align: 'right', render: (r) => <Signed v={-Math.abs(r.drift_pct)}>{pct(r.drift_pct, 2, true)}</Signed> },
          { key: 'forward_maturity', label: 'Fwd maturity' }, { key: 'p', label: 'Proposed trade', render: (r) => <span className="text-[#5C646B]">{r.proposed_trade}</span> }, { key: 's', label: '', render: (r) => <Pill>{r.status}</Pill> },
          { key: 'x', label: '', render: (r) => r.status === 'Rebalance' ? <Btn small busy={busy === r.share_class_id} onClick={() => run(r.share_class_id, () => post(`treasury/hedging/${r.share_class_id}/roll`), 'Hedge adjustment booked as FX forward')}>Book roll</Btn> : '' },
        ]} />}
      </Card>
    </div>
  );
}
