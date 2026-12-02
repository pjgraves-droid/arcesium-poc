import { useState } from 'react';
import { AlertTriangle, Plus, ShieldCheck, Zap } from 'lucide-react';
import { fq, musd, num, post, short, ts, usd, useAction, useApp, useGet } from '../lib';
import { Btn, Card, Drawer, ErrorBox, Feature, Field, inputCls, KV, Kpi, Loading, Note, Pill, Signed, Table } from '../ui';

type Trade = { trade_id: string; version: number; status: string; fund: string; strategy: string; counterparty_id: string; sec_id: string; side: string; quantity: number; price: number; fx_rate: number; commission: number; trade_date: string; settle_date: string; settle_status: string; trader: string; source: string; confirm_status: string; note: string; ticker: string; sec_name: string; asset_class: string; currency: string; notional_usd?: number };
type Check = { rule_id: string; name: string; outcome: string; detail: string; severity: string; before?: number; after?: number; threshold?: number };
type PreTrade = { overall: 'Pass' | 'Warn' | 'Block'; results: Check[]; notional_usd: number };
type Golden = { sec_id: string; ticker: string; asset_class: string; golden_price: number };

export function Blotter() {
  const { fund } = useApp();
  const [status, setStatus] = useState('');
  const { data, error } = useGet<Trade[]>(`trades?${fq(fund)}${status ? `&status=${status}` : ''}`);
  const [sel, setSel] = useState<Trade | null>(null);
  const [newOpen, setNewOpen] = useState(false);
  const hist = useGet<{ version: number; changed_at: string; changed_by: string; change_type: string; reason: string; snapshot: string }[]>(sel ? `trades/${sel.trade_id}/history` : null);
  const { busy, run } = useAction();
  const [form, setForm] = useState({ fund: 'Meridian Multi-Strat LP', sec_id: 'SEC-001', side: 'BUY', quantity: '30000', price: '142.85', counterparty_id: 'GS-PB', strategy: 'Long/Short Equity' });
  const [checks, setChecks] = useState<PreTrade | null>(null);
  const secs = useGet<{ golden: Golden[] }>(newOpen ? 'platform/pricing' : null);
  const comp = useGet<{ restricted: { sec_id: string }[] }>(newOpen ? 'compliance' : null);
  const restricted = new Set((comp.data?.restricted || []).map((r) => r.sec_id));
  const tradable = (secs.data?.golden || []).filter((g) => g.asset_class === 'Equities' || g.asset_class === 'Fixed Income');
  const [amend, setAmend] = useState({ quantity: '', price: '', reason: '' });
  if (error) return <ErrorBox error={error} />;
  const payload = { ...form, quantity: Number(form.quantity), price: Number(form.price) };
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 flex-wrap">
        {['', 'Pending', 'Failed', 'Settled'].map((s) => <Btn key={s} small kind={status === s ? 'primary' : 'ghost'} onClick={() => setStatus(s)}>{s || 'All trades'}</Btn>)}
        <div className="flex-1" />
        <Feature code="PT-01">Trade capture & IBOR</Feature>
        <Btn icon={<Plus className="w-3.5 h-3.5" />} kind="accent" onClick={() => { setNewOpen(true); setChecks(null); }}>New trade</Btn>
      </div>
      {!data ? <Loading /> : (
        <Card pad={false} title={`${data.length} trades`} subtitle="Click a trade for versions, amend / cancel and affirmation">
          <Table maxH="max-h-[640px]" rows={data} rowKey={(r) => r.trade_id} onRow={setSel} selected={sel?.trade_id} cols={[
            { key: 'trade_id', label: 'Trade', render: (r) => <span className="font-semibold">{r.trade_id}{r.version > 1 && <span className="ml-1 text-[10px] text-[#B06C49]">v{r.version}</span>}</span> },
            { key: 'trade_date', label: 'Trade dt' }, { key: 'settle_date', label: 'Settle dt' }, { key: 'fund', label: 'Fund', render: (r) => short(r.fund) },
            { key: 'side', label: 'Side', render: (r) => <span className={r.side.startsWith('BUY') ? 'text-[#00883C] font-semibold' : 'text-[#DA291C] font-semibold'}>{r.side}</span> },
            { key: 'ticker', label: 'Security', render: (r) => <b>{r.ticker}</b> }, { key: 'q', label: 'Qty', align: 'right', render: (r) => num(r.quantity) },
            { key: 'p', label: 'Price', align: 'right', render: (r) => num(r.price, 4) }, { key: 'ccy', label: 'Ccy', render: (r) => r.currency },
            { key: 'n', label: 'Notional USD', align: 'right', render: (r) => usd(r.notional_usd ?? r.quantity * r.price * r.fx_rate) },
            { key: 'cp', label: 'Broker', render: (r) => r.counterparty_id }, { key: 'src', label: 'Source', render: (r) => <span className="text-[#5C646B]">{r.source}</span> },
            { key: 'c', label: 'Confirm', render: (r) => <Pill>{r.confirm_status}</Pill> }, { key: 's', label: 'Settlement', render: (r) => <Pill>{r.settle_status}</Pill> },
            { key: 'st', label: 'Status', render: (r) => r.status === 'Cancelled' ? <Pill tone="neutral">Cancelled</Pill> : r.version > 1 ? <Pill tone="info">Amended</Pill> : '' },
          ]} />
        </Card>)}
      <Drawer open={newOpen} onClose={() => setNewOpen(false)} title="New trade" subtitle="Pre-trade compliance runs against the live IBOR before the order is booked">
        <div className="grid grid-cols-2 gap-3">
          <Field label="Fund"><select className={inputCls} value={form.fund} onChange={(e) => setForm({ ...form, fund: e.target.value })}>{['Meridian Multi-Strat LP', 'Meridian Global Macro', 'Meridian Private Credit I'].map((f) => <option key={f}>{f}</option>)}</select></Field>
          <Field label="Security"><select className={inputCls} value={form.sec_id} onChange={(e) => { const g = tradable.find((s) => s.sec_id === e.target.value); setChecks(null); setForm({ ...form, sec_id: e.target.value, price: g ? String(g.golden_price) : form.price }); }}>
            {tradable.length === 0 && <option value={form.sec_id}>Loading security master…</option>}
            {tradable.map((g) => <option key={g.sec_id} value={g.sec_id}>{g.ticker} · {g.asset_class}{restricted.has(g.sec_id) ? ' (restricted)' : ''}</option>)}</select></Field>
          <Field label="Side"><select className={inputCls} value={form.side} onChange={(e) => setForm({ ...form, side: e.target.value })}>{['BUY', 'SELL', 'SELL SHORT', 'BUY TO COVER'].map((s) => <option key={s}>{s}</option>)}</select></Field>
          <Field label="Broker"><select className={inputCls} value={form.counterparty_id} onChange={(e) => setForm({ ...form, counterparty_id: e.target.value })}>{['GS-PB', 'MS-PB', 'JPM-CLR'].map((s) => <option key={s}>{s}</option>)}</select></Field>
          <Field label="Quantity"><input className={inputCls} value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} /></Field>
          <Field label="Price"><input className={inputCls} value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })} /></Field>
        </div>
        <div className="flex gap-2 mt-4">
          <Btn kind="ghost" icon={<ShieldCheck className="w-3.5 h-3.5" />} busy={busy === 'pre'} onClick={() => run('pre', () => post<PreTrade>('trades/pretrade', payload)).then((r) => r && setChecks(r))}>Run pre-trade check</Btn>
          <Btn busy={busy === 'book'} onClick={() => run('book', () => post<{ trade: Trade }>('trades', payload), (r) => `Booked ${r.trade.trade_id} — IBOR, lots, GL and NAV updated`).then((r) => r && setNewOpen(false))}>Book trade</Btn>
        </div>
        {checks && (
          <div className="mt-4 space-y-2">
            <div className={`p-2.5 rounded-md text-xs font-semibold ${checks.overall === 'Block' ? 'bg-[#DA291C]/10 text-[#B42318]' : checks.overall === 'Warn' ? 'bg-[#CB9B45]/15 text-[#8A5A00]' : 'bg-[#00883C]/10 text-[#00683A]'}`}>{checks.overall === 'Block' ? 'Hard block — order would breach a mandate rule' : checks.overall === 'Warn' ? 'Soft warning — order can be booked; nearing a mandate limit' : 'Pre-trade compliance passed — order can be booked'}</div>
            <Table rows={checks.results} rowKey={(r) => r.rule_id} cols={[{ key: 'rule_id', label: 'Rule', render: (r) => <span><b>{r.rule_id}</b> {r.name}<div className="text-[10px] text-[#5C646B]">{r.detail}</div></span> }, { key: 'ba', label: 'Before → after', align: 'right', render: (r) => r.before != null && r.after != null ? <span className="tabular-nums">{num(r.before, 2)} → <b>{num(r.after, 2)}</b></span> : '–' }, { key: 'th', label: 'Limit', align: 'right', render: (r) => r.threshold != null ? num(r.threshold, 2) : '–' }, { key: 's', label: '', render: (r) => <Pill tone={r.outcome === 'Block' ? 'bad' : r.outcome === 'Warn' ? 'warn' : 'ok'}>{r.outcome}</Pill> }]} />
          </div>)}
        <div className="mt-4"><Note>Signed-in persona must hold <b>trade.book</b> (Portfolio Manager). Switch to <b>Alex Kim</b> in the top-right to book; other roles receive a 403 entitlement error.</Note></div>
      </Drawer>
      <Drawer open={!!sel} onClose={() => setSel(null)} title={sel ? `${sel.trade_id} · ${sel.side} ${num(sel.quantity)} ${sel.ticker}` : ''} subtitle={sel ? `${sel.fund} · ${sel.strategy} · ${sel.trader}` : ''}>
        {sel && (
          <div className="space-y-4">
            <KV rows={[['Trade / settle', `${sel.trade_date} → ${sel.settle_date}`], ['Price', `${num(sel.price, 4)} ${sel.currency}`], ['Commission', usd(sel.commission, 2)], ['Broker', sel.counterparty_id], ['Confirmation', <Pill key="c">{sel.confirm_status}</Pill>], ['Settlement', <Pill key="s">{sel.settle_status}</Pill>], ['Source', sel.source], ['Note', sel.note || '–']]} />
            {sel.status !== 'Cancelled' && (
              <Card title="Amend trade" subtitle="Creates a new version; prior versions remain queryable (bitemporal)">
                <div className="grid grid-cols-3 gap-2">
                  <Field label="Quantity"><input className={inputCls} placeholder={String(sel.quantity)} value={amend.quantity} onChange={(e) => setAmend({ ...amend, quantity: e.target.value })} /></Field>
                  <Field label="Price"><input className={inputCls} placeholder={String(sel.price)} value={amend.price} onChange={(e) => setAmend({ ...amend, price: e.target.value })} /></Field>
                  <Field label="Reason"><input className={inputCls} value={amend.reason} onChange={(e) => setAmend({ ...amend, reason: e.target.value })} placeholder="Broker allocation" /></Field>
                </div>
                <div className="flex gap-2 mt-3">
                  <Btn small busy={busy === 'am'} onClick={() => run('am', () => post(`trades/${sel.trade_id}/amend`, { changes: { ...(amend.quantity ? { quantity: Number(amend.quantity) } : {}), ...(amend.price ? { price: Number(amend.price) } : {}) }, reason: amend.reason || 'Correction' }), 'Trade amended — new version recorded').then(() => setSel(null))}>Save amendment</Btn>
                  {sel.confirm_status !== 'Matched' && <Btn small kind="ghost" busy={busy === 'af'} onClick={() => run('af', () => post(`trades/${sel.trade_id}/affirm`), 'Trade affirmed').then(() => setSel(null))}>Affirm confirm</Btn>}
                  <Btn small kind="danger" busy={busy === 'cx'} onClick={() => run('cx', () => post(`trades/${sel.trade_id}/cancel`, { reason: 'Cancelled by ops' }), 'Trade cancelled').then(() => setSel(null))}>Cancel trade</Btn>
                </div>
              </Card>)}
            <Card title="Version history" pad={false}>
              <Table rows={hist.data || []} cols={[{ key: 'version', label: 'v' }, { key: 'change_type', label: 'Change' }, { key: 'changed_by', label: 'By' }, { key: 'changed_at', label: 'Recorded at', render: (r) => ts(r.changed_at) }, { key: 'reason', label: 'Reason' }]} />
            </Card>
          </div>)}
      </Drawer>
    </div>
  );
}

type SettleT = { by_status: Record<string, { count: number; notional_usd: number }>; fails: (Trade & { penalty_usd?: number; days_failed?: number })[]; confirms: Record<string, number>;
  ssi: { ssi_id: string; counterparty_id: string; asset_class: string; currency: string; custodian_bic: string; account: string; pset: string; status: string; last_verified: string }[]; unmatched_confirms: Trade[] };

export function Settlements() {
  const { fund } = useApp();
  const { data, error } = useGet<SettleT>(`settlement?${fq(fund)}`);
  const { busy, run } = useAction();
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 xl:grid-cols-5 gap-3">
        {['Pending', 'Failed', 'Settled'].map((k) => <Kpi key={k} label={`${k} settlements`} value={data.by_status[k]?.count || 0} tone={k === 'Failed' ? 'neg' : undefined} sub={musd(data.by_status[k]?.notional_usd || 0)} />)}
        <Kpi label="Confirms matched" value={`${data.confirms.Matched || 0}`} tone="pos" sub={`${data.confirms.Unmatched || 0} unmatched · ${data.confirms.Alleged || 0} alleged`} />
        <Kpi label="SSIs verified" value={`${data.ssi.filter((s) => s.status === 'Verified').length}/${data.ssi.length}`} sub="Golden SSI master" />
      </div>
      <Card title={<span className="flex items-center gap-2"><AlertTriangle className="w-3.5 h-3.5 text-[#DA291C]" />Settlement fails queue <Feature code="PT-05">CSDR penalties</Feature></span>} pad={false}>
        <Table rows={data.fails} rowKey={(r) => r.trade_id} cols={[
          { key: 'trade_id', label: 'Trade', render: (r) => <b>{r.trade_id}</b> }, { key: 'fund', label: 'Fund', render: (r) => short(r.fund) }, { key: 'ticker', label: 'Security', render: (r) => <b>{r.ticker}</b> },
          { key: 'side', label: 'Side' }, { key: 'q', label: 'Qty', align: 'right', render: (r) => num(r.quantity) }, { key: 'settle_date', label: 'Intended SD' }, { key: 'cp', label: 'CP', render: (r) => r.counterparty_id },
          { key: 'pen', label: 'Est. penalty', align: 'right', render: (r) => r.penalty_usd !== undefined ? <span className="text-[#DA291C]">{usd(r.penalty_usd, 2)}</span> : '–' },
          { key: 'note', label: 'Reason', render: (r) => <span className="text-[#5C646B]">{r.note}</span> },
          { key: 'a', label: '', render: (r) => r.settle_status === 'Failed' ? <div className="flex gap-1"><Btn small busy={busy === r.trade_id + 'r'} onClick={() => run(r.trade_id + 'r', () => post(`trades/${r.trade_id}/fail-action`, { action: 'Resettle' }), `${r.trade_id} re-instructed for T+1`)}>Resettle</Btn><Btn small kind="ghost" busy={busy === r.trade_id + 'b'} onClick={() => run(r.trade_id + 'b', () => post(`trades/${r.trade_id}/fail-action`, { action: 'Buy-in' }), `Buy-in initiated for ${r.trade_id}`)}>Buy-in</Btn></div> : <Pill>{r.settle_status}</Pill> },
        ]} />
      </Card>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title="Confirmation matching (CTM / MT54x)" subtitle="Unmatched & alleged confirms" pad={false}>
          <Table rows={data.unmatched_confirms} rowKey={(r) => r.trade_id} cols={[{ key: 'trade_id', label: 'Trade', render: (r) => <b>{r.trade_id}</b> }, { key: 'ticker', label: 'Sec' }, { key: 'counterparty_id', label: 'CP' },
            { key: 'c', label: 'Status', render: (r) => <Pill>{r.confirm_status}</Pill> }, { key: 'note', label: 'Mismatch', render: (r) => <span className="text-[#5C646B]">{r.note}</span> },
            { key: 'a', label: '', render: (r) => <Btn small kind="ghost" busy={busy === r.trade_id} onClick={() => run(r.trade_id, () => post(`trades/${r.trade_id}/affirm`), `${r.trade_id} affirmed`)}>Affirm</Btn> }]} />
        </Card>
        <Card title="Standing settlement instructions" pad={false}>
          <Table rows={data.ssi} rowKey={(r) => r.ssi_id} cols={[{ key: 'counterparty_id', label: 'CP' }, { key: 'asset_class', label: 'Asset' }, { key: 'currency', label: 'Ccy' }, { key: 'custodian_bic', label: 'BIC' }, { key: 'pset', label: 'PSET' }, { key: 's', label: '', render: (r) => <Pill tone={r.status === 'Verified' ? 'ok' : 'warn'}>{r.status}</Pill> }]} />
        </Card>
      </div>
    </div>
  );
}

type CA = { ca_id: string; sec_id: string; ticker: string; sec_name: string; event_type: string; description: string; ex_date: string; pay_date: string; rate: number | null; ratio: string | null; currency: string; status: string; election_required: boolean; election_deadline: string | null; election_choice: string | null; sources: { vendor: string; value: string }[] | string; golden_status: string; impacted_funds: number; net_usd: number };
type Ent = { fund: string; qty: number; gross_amount: number; withholding: number; net_amount: number; currency: string; net_usd: number; status: string; note: string };

export function CorpActions() {
  const { data, error } = useGet<CA[]>('corporate-actions');
  const [sel, setSel] = useState<string | null>(null);
  const det = useGet<{ event: CA; entitlements: Ent[] }>(sel ? `corporate-actions/${sel}` : null);
  const { busy, run } = useAction();
  const canElect = !!useApp().meta?.user.permissions.includes('trade.book');
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  return (
    <div className="space-y-4">
      <Card title={<span className="flex items-center gap-2">Corporate action events <Feature code="PT-02">Golden copy</Feature></span>} subtitle="Multi-vendor scrubbed events → entitlements from settled positions on record date → receivables & GL" pad={false}>
        <Table rows={data} rowKey={(r) => r.ca_id} onRow={(r) => setSel(r.ca_id)} selected={sel} cols={[
          { key: 'ca_id', label: 'Event', render: (r) => <b>{r.ca_id}</b> }, { key: 'event_type', label: 'Type', render: (r) => <Pill tone="info">{r.event_type}</Pill> }, { key: 'ticker', label: 'Security', render: (r) => <b>{r.ticker}</b> },
          { key: 'description', label: 'Description', render: (r) => <span className="text-[#5C646B]">{r.description}</span> }, { key: 'ex_date', label: 'Ex-date' }, { key: 'pay_date', label: 'Pay date' },
          { key: 'g', label: 'Golden copy', render: (r) => <span className="text-[11px]">{r.golden_status}</span> }, { key: 'n', label: 'Net (USD)', align: 'right', render: (r) => usd(r.net_usd) },
          { key: 'e', label: 'Election', render: (r) => r.election_required ? <Pill tone={r.election_choice ? 'ok' : 'warn'}>{r.election_choice || `Due ${r.election_deadline}`}</Pill> : '' }, { key: 'status', label: 'Status', render: (r) => <Pill>{r.status}</Pill> },
        ]} />
      </Card>
      <Drawer open={!!sel} onClose={() => setSel(null)} title={det.data ? `${det.data.event.ca_id} · ${det.data.event.description}` : '…'} subtitle={det.data ? `${det.data.event.event_type} · ex ${det.data.event.ex_date} · pay ${det.data.event.pay_date}` : ''}>
        {det.data && (
          <div className="space-y-4">
            <Card title="Vendor scrubbing" pad={false}>
              <Table rows={typeof det.data.event.sources === 'string' ? JSON.parse(det.data.event.sources) : det.data.event.sources} cols={[{ key: 'vendor', label: 'Vendor' }, { key: 'value', label: 'Terms' }]} />
              <div className="px-3 py-2 text-[11px] text-[#5C646B]">{det.data.event.golden_status}</div>
            </Card>
            <Card title="Entitlements by fund" pad={false}>
              <Table rows={det.data.entitlements} rowKey={(r) => r.fund} cols={[{ key: 'fund', label: 'Fund', render: (r) => short(r.fund) }, { key: 'qty', label: 'Record qty', align: 'right', render: (r) => num(r.qty) },
                { key: 'g', label: 'Gross', align: 'right', render: (r) => `${usd(r.gross_amount, 2)} ${r.currency}` }, { key: 'w', label: 'WHT', align: 'right', render: (r) => usd(r.withholding, 2) },
                { key: 'n', label: 'Net USD', align: 'right', render: (r) => <Signed v={r.net_usd}>{usd(r.net_usd, 2)}</Signed> }, { key: 'note', label: '', render: (r) => <span className="text-[10.5px] text-[#5C646B]">{r.note}</span> }]} />
            </Card>
            {det.data.event.election_required && !['Processed', 'Processing'].includes(det.data.event.status) && !canElect && <Note>Elections are a Portfolio Manager decision – switch to a PM persona covering every holding fund.</Note>}
            {det.data.event.election_required && !['Processed', 'Processing'].includes(det.data.event.status) && canElect && (
              <div className="flex gap-2">{['Tender', 'Do not tender'].filter((c) => c !== det.data?.event.election_choice).map((c) => <Btn key={c} kind="ghost" busy={busy === c} onClick={() => run(c, () => post(`corporate-actions/${sel}/elect`, { choice: c }), `Election recorded: ${c}`)}>{c}</Btn>)}</div>)}
            {!['Processed', 'Scheduled'].includes(det.data.event.status) && !(det.data.event.election_required && !det.data.event.election_choice) && (
              <Btn icon={<Zap className="w-3.5 h-3.5" />} busy={busy === 'proc'} onClick={() => run('proc', () => post<{ message?: string }>(`corporate-actions/${sel}/process`), (r) => r.message || 'Processed — receivable booked, lots adjusted, linked breaks resolved').then(() => setSel(null))}>Process event</Btn>)}
            <Note>Processing books the receivable/income journal, adjusts lots for splits, links the cash to the bank statement and auto-resolves any reconciliation break caused by the event.</Note>
          </div>)}
      </Drawer>
    </div>
  );
}

type Stmt = { stmt_id: string; account_id: string; value_date: string; amount: number; currency: string; bank_ref: string; narrative: string; matched_entry_ids: string | null; match_status: string; match_rule: string | null; confidence: number | null; fund: string };
type CashT = { statement: Stmt[]; ledger: { entry_id: string; fund: string; account_id: string; value_date: string; amount: number; currency: string; category: string; reference: string; description: string; status: string }[]; matched: number; total: number; unmatched_value_usd: number };

export function CashRecon() {
  const { data, error } = useGet<CashT>('cash-recon');
  const { busy, run } = useAction();
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
        <Kpi label="Statement lines" value={data.total} sub="camt.053 · 4 banks" />
        <Kpi label="Matched" value={`${data.matched}/${data.total}`} tone={data.matched === data.total ? 'pos' : 'warn'} sub={`${data.total ? Math.round((data.matched / data.total) * 100) : 0}% auto-match rate`} />
        <Kpi label="Unmatched value" value={musd(data.unmatched_value_usd)} tone={data.unmatched_value_usd ? 'neg' : 'pos'} />
        <Kpi label="Ledger entries" value={data.ledger.length} sub="Expected cash from IBOR" />
      </div>
      <Card title={<span className="flex items-center gap-2">Bank statement vs cash ledger <Feature code="PT-03">Cash recs</Feature></span>} subtitle="Rules: exact (ref + amount), tolerance (±$1, ±2 days), many-to-one aggregation"
        actions={<Btn kind="accent" icon={<Zap className="w-3.5 h-3.5" />} busy={busy === 'm'} onClick={() => run('m', () => post<{ matched: number }>('cash-recon/run', { tolerance: 1 }), (r) => `Matching engine run — ${r.matched} lines matched`)}>Run matching engine</Btn>} pad={false}>
        <Table rows={data.statement} rowKey={(r) => r.stmt_id} cols={[
          { key: 'stmt_id', label: 'Line', render: (r) => <b>{r.stmt_id}</b> }, { key: 'value_date', label: 'Value dt' }, { key: 'fund', label: 'Fund', render: (r) => short(r.fund) }, { key: 'bank_ref', label: 'Bank ref' },
          { key: 'narrative', label: 'Narrative', render: (r) => <span className="text-[#5C646B]">{r.narrative}</span> }, { key: 'a', label: 'Amount', align: 'right', render: (r) => <Signed v={r.amount}>{usd(r.amount, 2)} {r.currency}</Signed> },
          { key: 'rule', label: 'Rule', render: (r) => r.match_rule ? <Pill tone="info">{r.match_rule}</Pill> : '' }, { key: 'm', label: 'Matched to', render: (r) => <span className="text-[10.5px]">{r.matched_entry_ids || ''}</span> },
          { key: 'cf', label: 'Conf.', align: 'right', render: (r) => r.confidence ? `${r.confidence}%` : '' }, { key: 's', label: '', render: (r) => <Pill>{r.match_status}</Pill> },
          { key: 'x', label: '', render: (r) => r.match_status === 'Unmatched' ? <Btn small kind="ghost" busy={busy === r.stmt_id} onClick={() => run(r.stmt_id, () => post(`cash-recon/${r.stmt_id}/exception`), 'Cash exception raised to workbench')}>Raise</Btn> : '' },
        ]} />
      </Card>
    </div>
  );
}

type Exc = { exc_id: string; category: string; source: string; title: string; fund: string | null; entity_ref: string; amount_usd: number; severity: string; status: string; assignee: string; created_at: string; sla_due: string; root_cause: string | null; escalation_level: number; age_hours: number; sla_remaining_hours: number; sla_state: string; auto_rule: string | null };
type ExcT = { rows: Exc[]; aging: Record<string, number>; heatmap: Record<string, Record<string, number>>; sla_breached: number; at_risk: number; active: number; root_causes: { root_cause: string; count: number }[]; auto_closed: number; stp_rate_pct: number; sla_rules: { category: string; sla_hours: number; escalate_after_hours: number; default_owner: string; notify_channel: string }[] };
const RC = ['Timing / Settlement', 'Corporate Action', 'Stale / Vendor Pricing', 'Counterparty Mark Dispute', 'FX Rate Source', 'Trade Booking Error', 'Fee / Commission', 'Static Data / SSI'];

export function Exceptions() {
  const { fund } = useApp();
  const [cat, setCat] = useState('');
  const { data, error } = useGet<ExcT>(`exceptions?status=active&${fq(fund)}${cat ? `&category=${encodeURIComponent(cat)}` : ''}`);
  const [sel, setSel] = useState<Exc | null>(null);
  const [note, setNote] = useState('');
  const { busy, run } = useAction();
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const act = (action: string, extra: Record<string, string> = {}) => sel && run(action, () => post(`exceptions/${sel.exc_id}/action`, { action, note, ...extra }), `${sel.exc_id}: ${action}`).then(() => setSel(null));
  const buckets = Object.keys(data.aging);
  const maxH = Math.max(1, ...Object.values(data.heatmap).flatMap((r) => Object.values(r)));
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 xl:grid-cols-5 gap-3">
        <Kpi label="Active exceptions" value={data.active} /><Kpi label="Past SLA" value={data.sla_breached} tone="neg" /><Kpi label="At risk (<4h)" value={data.at_risk} tone="warn" />
        <Kpi label="Auto-closed" value={data.auto_closed} tone="pos" sub="Rule AUTO-01 timing breaks" /><Kpi label="STP rate" value={`${data.stp_rate_pct}%`} sub="Resolved without manual touch" />
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card className="xl:col-span-2" title={<span className="flex items-center gap-2">Aging heatmap <Feature code="PT-04">SLA & aging</Feature></span>}
          actions={<Btn small kind="ghost" busy={busy === 'auto'} onClick={() => run('auto', () => post<{ closed: string[]; left_open: string[] }>('exceptions/auto-close'), (r) => `Auto-close closed ${r.closed.length} timing break(s); ${r.left_open.length} left open (variance not explained by pending settlements)`)}>Run auto-close rules</Btn>}>
          <table className="w-full text-[11px]">
            <thead><tr><th className="text-left font-semibold text-[#5C646B] pb-1.5">Category</th>{buckets.map((b) => <th key={b} className="font-semibold text-[#5C646B] pb-1.5">{b}</th>)}</tr></thead>
            <tbody>{Object.entries(data.heatmap).map(([c, row]) => (
              <tr key={c} className="cursor-pointer" onClick={() => setCat(cat === c ? '' : c)}><td className={`py-0.5 pr-2 ${cat === c ? 'font-bold text-[#B06C49]' : ''}`}>{c}</td>
                {buckets.map((b) => <td key={b} className="p-0.5"><div className="h-7 rounded flex items-center justify-center font-semibold tabular-nums" style={{ background: row[b] ? `rgba(213,138,93,${0.15 + (row[b] / maxH) * 0.75})` : '#F7F4EF', color: row[b] / maxH > 0.6 ? '#fff' : '#2A3037' }}>{row[b] || ''}</div></td>)}</tr>))}</tbody>
          </table>
        </Card>
        <Card title="Root-cause taxonomy" subtitle="All-time, across categories">
          <div className="space-y-1.5">{data.root_causes.map((r) => (
            <div key={r.root_cause} className="flex justify-between text-xs"><span>{r.root_cause}</span><span className="tabular-nums font-semibold">{r.count}</span></div>))}</div>
        </Card>
      </div>
      <Card title={`Exception queue${cat ? ` · ${cat}` : ''}`} actions={cat && <Btn small kind="ghost" onClick={() => setCat('')}>Clear filter</Btn>} pad={false}>
        <Table rows={data.rows.filter((r) => r.status !== 'Resolved')} rowKey={(r) => r.exc_id} onRow={setSel} cols={[
          { key: 'exc_id', label: 'ID', render: (r) => <b>{r.exc_id}</b> }, { key: 'category', label: 'Category' }, { key: 'title', label: 'Title', render: (r) => <span className="truncate block max-w-[340px]">{r.title}</span> },
          { key: 'fund', label: 'Fund', render: (r) => r.fund ? short(r.fund) : 'Firm' }, { key: 'a', label: 'Amount', align: 'right', render: (r) => usd(r.amount_usd) }, { key: 'sev', label: 'Sev', render: (r) => <Pill>{r.severity}</Pill> },
          { key: 'assignee', label: 'Owner' }, { key: 'age', label: 'Age', align: 'right', render: (r) => `${r.age_hours}h` },
          { key: 'sla', label: 'SLA', render: (r) => <span className="flex items-center gap-1"><Pill>{r.sla_state}</Pill><span className="text-[10px] text-[#5C646B] tabular-nums">{r.sla_remaining_hours > 0 ? `${r.sla_remaining_hours}h left` : `${-r.sla_remaining_hours}h over`}</span></span> },
          { key: 'rc', label: 'Root cause', render: (r) => <span className="text-[#5C646B]">{r.root_cause || '–'}</span> }, { key: 's', label: 'Status', render: (r) => <Pill>{r.status}</Pill> },
        ]} />
      </Card>
      <Card title="SLA & routing policy" subtitle="Configurable per category — escalations notify Slack / Teams / email via webhooks" pad={false}>
        <Table rows={data.sla_rules} rowKey={(r) => r.category} cols={[{ key: 'category', label: 'Category' }, { key: 'sla_hours', label: 'SLA (h)', align: 'right' }, { key: 'escalate_after_hours', label: 'Escalate after (h)', align: 'right' }, { key: 'default_owner', label: 'Default owner' }, { key: 'notify_channel', label: 'Channel' }]} />
      </Card>
      <Drawer open={!!sel} onClose={() => setSel(null)} title={sel?.exc_id || ''} subtitle={sel?.title}>
        {sel && (
          <div className="space-y-4">
            <KV rows={[['Category', sel.category], ['Source', sel.source], ['Entity', sel.entity_ref], ['Amount', usd(sel.amount_usd, 2)], ['Owner', sel.assignee], ['Created', ts(sel.created_at)], ['SLA due', `${ts(sel.sla_due)} (${sel.sla_state})`], ['Escalation level', sel.escalation_level], ['Root cause', sel.root_cause || '–']]} />
            <Field label="Note"><textarea className={inputCls} rows={2} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
            <div className="flex flex-wrap gap-2">
              <Btn small onClick={() => act('Resolve')} busy={busy === 'Resolve'}>Resolve</Btn>
              <Btn small kind="ghost" onClick={() => act('Escalate')} busy={busy === 'Escalate'}>Escalate</Btn>
              {['m.chen', 's.patel', 'l.okafor'].map((a) => <Btn key={a} small kind="ghost" onClick={() => act('Assign', { assignee: a })}>Assign {a}</Btn>)}
            </div>
            <Field label="Set root cause"><select className={inputCls} defaultValue="" onChange={(e) => e.target.value && act('Set Root Cause', { root_cause: e.target.value })}><option value="">Choose…</option>{RC.map((r) => <option key={r}>{r}</option>)}</select></Field>
          </div>)}
      </Drawer>
    </div>
  );
}

type DE = { event_id: string; sec_id: string; ticker: string; sec_name: string; event_type: string; event_date: string; description: string; est_cashflow_usd: number; status: string; fund: string; quantity: number; counterparty_id: string; days_to_event: number };

export function Derivatives() {
  const { data, error } = useGet<DE[]>('derivatives');
  const { busy, run } = useAction();
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  return (
    <Card title={<span className="flex items-center gap-2">OTC lifecycle calendar <Feature code="PT-06">OTC derivatives</Feature></span>} subtitle="Equity resets, CDS coupons & roll, option expiry and FX forward maturities — driven by trade terms" pad={false}>
      <Table rows={data} rowKey={(r) => r.event_id} cols={[
        { key: 'event_date', label: 'Date' }, { key: 'd', label: 'In', align: 'right', render: (r) => r.days_to_event >= 0 ? `${r.days_to_event}d` : 'past' }, { key: 'ticker', label: 'Instrument', render: (r) => <span><b>{r.ticker}</b> <span className="text-[#5C646B]">{r.sec_name}</span></span> },
        { key: 'event_type', label: 'Event', render: (r) => <Pill tone="info">{r.event_type}</Pill> }, { key: 'description', label: 'Description', render: (r) => <span className="text-[#5C646B]">{r.description}</span> },
        { key: 'fund', label: 'Fund', render: (r) => short(r.fund) }, { key: 'counterparty_id', label: 'CP' }, { key: 'c', label: 'Est. cashflow', align: 'right', render: (r) => <Signed v={r.est_cashflow_usd}>{usd(r.est_cashflow_usd)}</Signed> },
        { key: 's', label: '', render: (r) => <Pill>{r.status}</Pill> },
        { key: 'a', label: '', render: (r) => r.status === 'Upcoming' ? <Btn small kind="ghost" busy={busy === r.event_id} onClick={() => run(r.event_id, () => post(`derivatives/${r.event_id}/process`), `${r.event_id} processed — cashflow booked`)}>Process</Btn> : '' },
      ]} />
    </Card>
  );
}
