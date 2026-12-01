import { useState } from 'react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Download, GitBranch, Play, Plus, Webhook } from 'lucide-react';
import { musd, num, pct, post, short, ts, usd, useAction, useGet } from '../lib';
import { Btn, C, Card, Drawer, ErrorBox, Feature, Field, inputCls, KV, Kpi, Loading, Note, Pill, Signed, Table, Tabs } from '../ui';

type Run = { run_id: string; started_at: string; duration_ms: number; rows_in: number; rows_loaded: number; rows_rejected: number; status: string; message: string };
type Conn = { connector_id: string; name: string; provider: string; protocol: string; format: string; dataset: string; schedule: string; sla: string; status: string; owner: string; last_run: Run | null; success_rate_pct: number; avg_latency_ms: number; history: { started_at: string; status: string; rows: number }[]; mappings: { source_field: string; canonical_field: string; transform: string }[] };

export function Connectors() {
  const { data, error } = useGet<Conn[]>('platform/connectors');
  const { busy, run } = useAction();
  const [sel, setSel] = useState<Conn | null>(null);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
        <Kpi label="Connectors" value={data.length} sub="Prime brokers, custodians, admin, market data, banks, OMS" />
        <Kpi label="Healthy" value={data.filter((c) => c.status === 'Healthy').length} tone="pos" sub={`${data.filter((c) => c.status !== 'Healthy').length} degraded / failed`} />
        <Kpi label="Avg success rate" value={pct(data.reduce((a, c) => a + c.success_rate_pct, 0) / data.length, 1)} sub="Last 14 runs" />
        <Kpi label="Field mappings" value={data.reduce((a, c) => a + c.mappings.length, 0)} sub="Source → canonical model" />
      </div>
      <Card title={<span className="flex items-center gap-2">Connector registry <Feature code="DP-02">Ingestion</Feature></span>} subtitle="Click a connector to view mappings and run history" pad={false}>
        <Table rows={data} rowKey={(r) => r.connector_id} onRow={setSel} cols={[
          { key: 'name', label: 'Connector', render: (r) => <span><b>{r.name}</b><div className="text-[10.5px] text-[#5C646B]">{r.connector_id}</div></span> }, { key: 'protocol', label: 'Protocol' }, { key: 'format', label: 'Format' }, { key: 'dataset', label: 'Target', render: (r) => <code className="text-[10.5px]">{r.dataset}</code> },
          { key: 'schedule', label: 'Schedule' }, { key: 'sla', label: 'SLA' },
          { key: 'h', label: 'Last 14 runs', render: (r) => <div className="flex gap-[2px]">{r.history.map((h, i) => <span key={i} title={`${h.started_at} ${h.status} ${h.rows} rows`} className="w-[6px] h-4 rounded-sm" style={{ background: h.status === 'Success' ? C.eucalypt : h.status === 'Warning' ? C.banksia : C.neg }} />)}</div> },
          { key: 'lr', label: 'Last run', render: (r) => r.last_run ? <span className="text-[11px]">{num(r.last_run.rows_loaded)} rows · {r.last_run.rows_rejected} rej · {r.last_run.duration_ms}ms</span> : '–' },
          { key: 's', label: '', render: (r) => <Pill>{r.status}</Pill> },
          { key: 'x', label: '', render: (r) => <Btn small kind="ghost" icon={<Play className="w-3 h-3" />} busy={busy === r.connector_id} onClick={() => run(r.connector_id, () => post<Run & { recon?: { breaks: number; match_rate_pct: number } }>(`platform/connectors/${r.connector_id}/run`), (x) => `${x.run_id}: ${x.message}${x.recon ? ` · ${x.recon.breaks} breaks, ${x.recon.match_rate_pct}% matched` : ''}`)}>Run now</Btn> },
        ]} />
      </Card>
      <Drawer open={!!sel} onClose={() => setSel(null)} title={sel?.name || ''} subtitle={sel ? `${sel.provider} · ${sel.protocol} · ${sel.format}` : ''}>
        {sel && (
          <div className="space-y-4">
            <KV rows={[['Target dataset', sel.dataset], ['Schedule / SLA', `${sel.schedule} / ${sel.sla}`], ['Owner', sel.owner], ['Success rate', pct(sel.success_rate_pct, 1)], ['Avg latency', `${num(sel.avg_latency_ms)} ms`], ['Last message', sel.last_run?.message || '–']]} />
            <Card title="Source → canonical mappings" pad={false}><Table rows={sel.mappings} cols={[{ key: 'source_field', label: 'Source field', render: (m) => <code>{m.source_field}</code> }, { key: 'canonical_field', label: 'Canonical', render: (m) => <code className="text-[#B06C49]">{m.canonical_field}</code> }, { key: 'transform', label: 'Transform' }]} /></Card>
          </div>)}
      </Drawer>
    </div>
  );
}

type Golden = { sec_id: string; ticker: string; asset_class: string; golden_price: number; golden_source: string; waterfall: string[]; quotes: { source: string; price: number; ts: string; dev_pct: number }[]; dispersion_pct: number; stale: boolean; status: string };
type PxT = { golden: Golden[]; challenges: { challenge_id: string; ticker: string; source: string; vendor_price: number; proposed_price: number; reason: string; status: string; raised_by: string; raised_at: string }[]; waterfall: { asset_class: string; rank: number; source: string }[] };

export function Pricing() {
  const { data, error } = useGet<PxT>('platform/pricing');
  const [sel, setSel] = useState<Golden | null>(null);
  const hist = useGet<{ date: string; close: number }[]>(sel ? `platform/pricing/${sel.sec_id}/history` : null);
  const [ov, setOv] = useState({ price: '', reason: '' });
  const { busy, run } = useAction();
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const byClass = data.waterfall.reduce<Record<string, string[]>>((a, w) => ({ ...a, [w.asset_class]: [...(a[w.asset_class] || []), w.source] }), {});
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
        <Kpi label="Golden prices" value={data.golden.length} sub="Securities priced today" />
        <Kpi label="Validated" value={data.golden.filter((g) => g.status === 'Validated').length} tone="pos" />
        <Kpi label="Exceptions" value={data.golden.filter((g) => g.status !== 'Validated').length} tone="warn" sub="Stale or dispersion > tolerance" />
        <Kpi label="Open challenges" value={data.challenges.filter((c) => c.status !== 'Resolved').length} sub="With vendors" />
      </div>
      <Card title={<span className="flex items-center gap-2">Golden-copy price waterfall <Feature code="DP-03">Security master</Feature></span>} subtitle="Highest-priority fresh source wins; dispersion across vendors drives price exceptions · click a row to challenge or override" pad={false}>
        <Table rows={data.golden} rowKey={(r) => r.sec_id} onRow={(r) => { setSel(r); setOv({ price: String(r.golden_price), reason: '' }); }} cols={[
          { key: 'ticker', label: 'Security', render: (r) => <b>{r.ticker}</b> }, { key: 'asset_class', label: 'Class' }, { key: 'g', label: 'Golden price', align: 'right', render: (r) => <b>{num(r.golden_price, 4)}</b> }, { key: 'golden_source', label: 'Source' },
          { key: 'q', label: 'Vendor quotes', render: (r) => <span className="text-[10.5px] text-[#5C646B]">{r.quotes.map((q) => `${q.source} ${num(q.price, 3)} (${q.dev_pct > 0 ? '+' : ''}${q.dev_pct}%)`).join(' · ')}</span> },
          { key: 'd', label: 'Dispersion', align: 'right', render: (r) => <span className={r.dispersion_pct > 1 ? 'text-[#DA291C] font-semibold' : ''}>{pct(r.dispersion_pct, 2)}</span> }, { key: 'st', label: '', render: (r) => r.stale ? <Pill tone="warn">Stale</Pill> : '' }, { key: 's', label: '', render: (r) => <Pill>{r.status}</Pill> },
        ]} />
      </Card>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title="Price challenges" pad={false}><Table rows={data.challenges} rowKey={(r) => r.challenge_id} cols={[{ key: 'challenge_id', label: 'ID', render: (r) => <b>{r.challenge_id}</b> }, { key: 'ticker', label: 'Sec' }, { key: 'source', label: 'Vendor' }, { key: 'v', label: 'Vendor px', align: 'right', render: (r) => num(r.vendor_price, 4) }, { key: 'p', label: 'Proposed', align: 'right', render: (r) => num(r.proposed_price, 4) }, { key: 'reason', label: 'Reason', render: (r) => <span className="text-[#5C646B]">{r.reason}</span> }, { key: 's', label: '', render: (r) => <Pill>{r.status}</Pill> }]} /></Card>
        <Card title="Source hierarchy by asset class"><div className="space-y-1.5">{Object.entries(byClass).map(([k, v]) => <div key={k} className="text-xs"><b className="inline-block w-28">{k}</b>{v.map((s, i) => <span key={s}>{i > 0 && <span className="text-[#C9BFB2] mx-1">→</span>}<Pill tone={i === 0 ? 'dark' : 'neutral'}>{s}</Pill></span>)}</div>)}</div></Card>
      </div>
      <Drawer open={!!sel} onClose={() => setSel(null)} title={sel ? `${sel.ticker} · ${num(sel.golden_price, 4)}` : ''} subtitle={sel ? `${sel.asset_class} · ${sel.golden_source}` : ''}>
        {sel && (
          <div className="space-y-4">
            <div className="h-[160px]">{hist.data && <ResponsiveContainer><LineChart data={hist.data}><CartesianGrid stroke="#EFE8DF" vertical={false} /><XAxis dataKey="date" tick={{ fontSize: 9 }} minTickGap={40} /><YAxis tick={{ fontSize: 9 }} domain={['auto', 'auto']} width={48} /><Tooltip contentStyle={{ fontSize: 11 }} /><Line dataKey="close" stroke={C.ochre} dot={false} /></LineChart></ResponsiveContainer>}</div>
            <Table rows={sel.quotes} cols={[{ key: 'source', label: 'Vendor' }, { key: 'p', label: 'Price', align: 'right', render: (q) => num(q.price, 4) }, { key: 'd', label: 'Dev', align: 'right', render: (q) => `${q.dev_pct}%` }, { key: 'ts', label: 'Time', render: (q) => ts(q.ts) }]} />
            <div className="grid grid-cols-2 gap-3"><Field label="Price"><input className={inputCls} value={ov.price} onChange={(e) => setOv({ ...ov, price: e.target.value })} /></Field><Field label="Reason"><input className={inputCls} value={ov.reason} onChange={(e) => setOv({ ...ov, reason: e.target.value })} placeholder="Broker quote / evaluated price" /></Field></div>
            <div className="flex gap-2">
              <Btn busy={busy === 'o'} onClick={() => run('o', () => post<{ approval_id?: string }>(`platform/pricing/${sel.sec_id}/override`, { price: Number(ov.price), reason: ov.reason || 'Manual override' }), (r) => `Override submitted — ${r.approval_id || 'approval'} requires a second Fund Controller`).then(() => setSel(null))}>Request override (four-eyes)</Btn>
              <Btn kind="ghost" busy={busy === 'c'} onClick={() => run('c', () => post(`platform/pricing/${sel.sec_id}/challenge`, { source: sel.golden_source, proposed: Number(ov.price), reason: ov.reason || 'Price outside tolerance vs peers' }), 'Challenge sent to vendor').then(() => setSel(null))}>Challenge vendor</Btn>
            </div>
          </div>)}
      </Drawer>
    </div>
  );
}

type DQRule = { rule_id: string; name: string; dataset: string; dimension: string; severity: string; sql_check: string; description: string; owner: string; active: boolean; created_by: string; trend: { run_at: string; failed: number }[]; last: { failed: number; total: number; status: string } | null };
type Contract = { dataset: string; owner: string; producer: string; freshness_sla_hours: number; last_loaded_at: string; schema_version: string; consumers: string; age_hours: number; freshness: string };

export function DataQuality() {
  const { data, error } = useGet<{ rules: DQRule[]; contracts: Contract[] }>('platform/dq');
  const { busy, run } = useAction();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ name: 'Trades with zero commission from prime brokers', dataset: 'v2_trades', dimension: 'Validity', severity: 'Medium', sql_check: "SELECT trade_id, counterparty_id FROM v2_trades WHERE commission = 0 AND counterparty_id LIKE '%PB'", description: 'Zero-commission PB trades usually indicate a booking error' });
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  return (
    <div className="space-y-4">
      <Card title={<span className="flex items-center gap-2">User-defined data-quality rules <Feature code="DP-04">DQ builder</Feature></span>} subtitle="Each rule is a read-only SQL query; any returned row is a failure · write statements are rejected"
        actions={<><Btn kind="ghost" icon={<Plus className="w-3.5 h-3.5" />} onClick={() => setOpen(true)}>New rule</Btn><Btn icon={<Play className="w-3.5 h-3.5" />} busy={busy === 'r'} onClick={() => run('r', () => post<{ run_id: string; results: { status: string }[] }>('platform/dq/run'), (r) => `${r.run_id}: ${r.results.filter((x) => x.status === 'Pass').length}/${r.results.length} rules passed`)}>Run all rules</Btn></>} pad={false}>
        <Table rows={data.rules} rowKey={(r) => r.rule_id} cols={[
          { key: 'rule_id', label: 'Rule', render: (r) => <b>{r.rule_id}</b> }, { key: 'name', label: 'Name' }, { key: 'dataset', label: 'Dataset', render: (r) => <code className="text-[10.5px]">{r.dataset}</code> }, { key: 'dimension', label: 'Dimension' }, { key: 'severity', label: 'Sev', render: (r) => <Pill>{r.severity}</Pill> },
          { key: 't', label: 'Trend', render: (r) => <div className="flex items-end gap-[2px] h-4">{r.trend.map((t, i) => <span key={i} className="w-[5px] rounded-sm" style={{ height: `${Math.min(100, 20 + t.failed * 20)}%`, background: t.failed ? C.ochre : C.eucalypt }} />)}</div> },
          { key: 'l', label: 'Last result', render: (r) => r.last ? <span className="flex items-center gap-1.5"><Pill>{r.last.status}</Pill><span className="text-[10.5px] text-[#5C646B]">{r.last.failed} failing</span></span> : '–' }, { key: 'owner', label: 'Owner' },
        ]} />
      </Card>
      <Card title={<span className="flex items-center gap-2">Data contracts & freshness SLAs <Feature code="DP-04">Data contracts</Feature></span>} pad={false}>
        <Table rows={data.contracts} rowKey={(r) => r.dataset} cols={[{ key: 'dataset', label: 'Dataset', render: (r) => <code className="text-[11px] font-semibold">{r.dataset}</code> }, { key: 'producer', label: 'Producer' }, { key: 'owner', label: 'Owner' }, { key: 'schema_version', label: 'Schema' }, { key: 'sla', label: 'Freshness SLA', align: 'right', render: (r) => `${r.freshness_sla_hours}h` }, { key: 'age', label: 'Age', align: 'right', render: (r) => `${r.age_hours}h` }, { key: 'consumers', label: 'Consumers', render: (r) => <span className="text-[10.5px] text-[#5C646B]">{r.consumers}</span> }, { key: 's', label: '', render: (r) => <Pill>{r.freshness}</Pill> }]} />
      </Card>
      <Drawer open={open} onClose={() => setOpen(false)} title="New data-quality rule" subtitle="SQL is validated as a single read-only SELECT / WITH statement">
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <Field label="Name"><input className={inputCls} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
            <Field label="Dataset"><input className={inputCls} value={f.dataset} onChange={(e) => setF({ ...f, dataset: e.target.value })} /></Field>
            <Field label="Dimension"><select className={inputCls} value={f.dimension} onChange={(e) => setF({ ...f, dimension: e.target.value })}>{['Validity', 'Completeness', 'Timeliness', 'Consistency', 'Uniqueness', 'Accuracy'].map((x) => <option key={x}>{x}</option>)}</select></Field>
            <Field label="Severity"><select className={inputCls} value={f.severity} onChange={(e) => setF({ ...f, severity: e.target.value })}>{['Critical', 'High', 'Medium', 'Low'].map((x) => <option key={x}>{x}</option>)}</select></Field>
          </div>
          <Field label="SQL check (rows returned = failures)"><textarea rows={5} className={`${inputCls} font-mono`} value={f.sql_check} onChange={(e) => setF({ ...f, sql_check: e.target.value })} /></Field>
          <Btn busy={busy === 's'} onClick={() => run('s', () => post('platform/dq/rules', f), 'Rule saved').then((x) => x && setOpen(false))}>Validate & save</Btn>
          <Note>Try changing the SQL to <code>DELETE FROM v2_trades</code> — the platform rejects it.</Note>
        </div>
      </Drawer>
    </div>
  );
}

type BT = { value: { price: number; recorded_at: string; source: string; reason: string } | null; versions: { price: number; recorded_at: string; source: string; reason: string }[] };
type Diff = { changes: { fund: string; ticker: string; qty_a: number; qty_b: number; price_a: number; price_b: number; mv_change_usd: number }[]; total_mv_a: number; total_mv_b: number };

export function TimeTravel() {
  const [vd, setVd] = useState('2026-11-25');
  const [ka, setKa] = useState('2026-11-20T00:00');
  const [kb, setKb] = useState('2026-12-01T23:59');
  const [sec, setSec] = useState('SEC-011');
  const [known, setKnown] = useState('');
  const corr = useGet<{ sec_id: string; ticker: string; valid_date: string; original: number; corrected: number; recorded_at: string; reason: string; source: string }[]>('platform/corrections');
  const bt = useGet<BT>(`platform/bitemporal?sec_id=${sec}&valid_date=${corr.data?.find((c) => c.sec_id === sec)?.valid_date || '2026-11-27'}${known ? `&known_at=${known}:00Z` : ''}`);
  const diff = useGet<Diff>(`platform/asof-diff?valid_date=${vd}&known_a=${ka}:00Z&known_b=${kb}:00Z`);
  return (
    <div className="space-y-4">
      <Note><b>Bitemporal model:</b> every price and trade carries a <i>valid time</i> (the business date it applies to) and a <i>record time</i> (when we learned it). Corrections never overwrite history — you can reproduce exactly what any report showed at the time it was produced.</Note>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title={<span className="flex items-center gap-2">Late corrections <Feature code="DP-01">Bitemporal</Feature></span>} subtitle="Click a correction to inspect its version history" pad={false}>
          {corr.data ? <Table rows={corr.data} rowKey={(r) => r.sec_id + r.valid_date} onRow={(r) => setSec(r.sec_id)} selected={sec} cols={[{ key: 'ticker', label: 'Security', render: (r) => <b>{r.ticker}</b> }, { key: 'valid_date', label: 'Valid date' }, { key: 'o', label: 'Original', align: 'right', render: (r) => num(r.original, 4) }, { key: 'c', label: 'Corrected', align: 'right', render: (r) => num(r.corrected, 4) }, { key: 'recorded_at', label: 'Recorded', render: (r) => ts(r.recorded_at) }, { key: 'reason', label: 'Reason', render: (r) => <span className="text-[#5C646B]">{r.reason}</span> }]} /> : <Loading />}
        </Card>
        <Card title="Point-in-time lookup" subtitle={`${sec} — what did we know as of…`} actions={<input type="datetime-local" className={inputCls} value={known} onChange={(e) => setKnown(e.target.value)} />}>
          {bt.data ? (
            <div className="space-y-3">
              <div className="flex items-baseline gap-3"><span className="font-serif-bj text-2xl font-bold">{bt.data.value ? num(bt.data.value.price, 4) : '–'}</span><span className="text-[11px] text-[#5C646B]">{bt.data.value ? `${bt.data.value.source} · recorded ${ts(bt.data.value.recorded_at)} · ${bt.data.value.reason}` : 'Not yet known at that time'}</span></div>
              <Table rows={bt.data.versions} cols={[{ key: 'recorded_at', label: 'Record time', render: (v) => ts(v.recorded_at) }, { key: 'p', label: 'Price', align: 'right', render: (v) => num(v.price, 4) }, { key: 'source', label: 'Source' }, { key: 'reason', label: 'Reason' }]} />
              <div className="flex gap-2">{['', '2026-11-28T12:00', '2026-12-02T12:00'].map((k) => <Btn key={k} small kind={known === k ? 'primary' : 'ghost'} onClick={() => setKnown(k)}>{k ? `Known at ${k.replace('T', ' ')}` : 'Latest'}</Btn>)}</div>
            </div>) : <Loading />}
        </Card>
      </div>
      <Card title="As-of reconstruction & diff" subtitle="Rebuild the book for one valid date as known at two different record times" actions={<div className="flex items-center gap-2"><Field label="Valid date"><input type="date" className={inputCls} value={vd} onChange={(e) => setVd(e.target.value)} /></Field><Field label="Known at A"><input type="datetime-local" className={inputCls} value={ka} onChange={(e) => setKa(e.target.value)} /></Field><Field label="Known at B"><input type="datetime-local" className={inputCls} value={kb} onChange={(e) => setKb(e.target.value)} /></Field></div>} pad={false}>
        {diff.data ? (<>
          <div className="px-4 py-2 text-xs flex gap-6 border-b border-[#EFE8DF]"><span>MV as known at A: <b>{usd(diff.data.total_mv_a)}</b></span><span>MV as known at B: <b>{usd(diff.data.total_mv_b)}</b></span><span>Restatement: <b><Signed v={diff.data.total_mv_b - diff.data.total_mv_a}>{usd(diff.data.total_mv_b - diff.data.total_mv_a)}</Signed></b></span></div>
          <Table rows={diff.data.changes} empty="No differences between the two record times" cols={[{ key: 'fund', label: 'Fund', render: (r) => short(r.fund) }, { key: 'ticker', label: 'Security', render: (r) => <b>{r.ticker}</b> }, { key: 'qa', label: 'Qty A', align: 'right', render: (r) => num(r.qty_a) }, { key: 'qb', label: 'Qty B', align: 'right', render: (r) => num(r.qty_b) }, { key: 'pa', label: 'Price A', align: 'right', render: (r) => num(r.price_a, 4) }, { key: 'pb', label: 'Price B', align: 'right', render: (r) => num(r.price_b, 4) }, { key: 'm', label: 'MV change', align: 'right', render: (r) => <Signed v={r.mv_change_usd}>{usd(r.mv_change_usd)}</Signed> }]} />
        </>) : <Loading />}
      </Card>
    </div>
  );
}

type Node = { id: string; label: string; layer: string };
type Edge = { from: string; to: string; columns: string };
const LAYERS = ['source', 'raw', 'core', 'derived', 'report'];

export function Lineage() {
  const [tab, setTab] = useState<'lineage' | 'sharing'>('lineage');
  const g = useGet<{ nodes: Node[]; edges: Edge[] }>('platform/lineage');
  const [node, setNode] = useState<string | null>(null);
  const imp = useGet<{ impacted: { id: string; label: string }[] }>(node ? `platform/lineage/impact?node=${node}` : null);
  const ex = useGet<{ datasets: string[]; exports: { export_id: string; dataset: string; format: string; rows: number; bytes: number; created_by: string; created_at: string }[]; webhooks: { webhook_id: string; name: string; url: string; events: string; active: boolean }[]; deliveries: { delivery_id: string; webhook_id: string; topic: string; status: string; ts: string; http_status: number }[] }>(tab === 'sharing' ? 'platform/exports' : null);
  const { busy, run } = useAction();
  const [ds, setDs] = useState('v2_trades');
  const [fmt, setFmt] = useState('parquet');
  if (g.error) return <ErrorBox error={g.error} />;
  if (!g.data) return <Loading />;
  const impacted = new Set(imp.data?.impacted.map((i) => i.id) || []);
  const upstream = new Set(g.data.edges.filter((e) => e.to === node).map((e) => e.from));
  const sel = node ? g.data.edges.filter((e) => e.from === node || e.to === node) : [];
  return (
    <div>
      <Tabs value={tab} onChange={setTab} tabs={[{ id: 'lineage', label: 'Column-level lineage & impact' }, { id: 'sharing', label: 'Exports, APIs & webhooks' }]} />
      {tab === 'lineage' && (
        <div className="space-y-4">
          <Card title={<span className="flex items-center gap-2"><GitBranch className="w-3.5 h-3.5" />Source → report lineage <Feature code="DP-07">Lineage</Feature></span>} subtitle="Click any node to see everything downstream that would be affected by a change">
            <div className="grid grid-cols-5 gap-3">
              {LAYERS.map((l) => (
                <div key={l}>
                  <div className="text-[10px] uppercase tracking-wider font-bold text-[#5C646B] mb-2">{l}</div>
                  <div className="space-y-1.5">{g.data!.nodes.filter((n) => n.layer === l).map((n) => (
                    <button key={n.id} onClick={() => setNode(node === n.id ? null : n.id)}
                      className={`w-full text-left px-2.5 py-1.5 rounded-md border text-[11px] transition ${node === n.id ? 'bg-[#333F48] text-white border-[#333F48]' : impacted.has(n.id) ? 'bg-[#D58A5D]/15 border-[#D58A5D] font-semibold' : upstream.has(n.id) ? 'bg-[#7E98AB]/15 border-[#7E98AB]' : 'bg-white border-[#E0D2C0] hover:border-[#D58A5D]'}`}>
                      {n.label}<div className={`text-[9.5px] ${node === n.id ? 'text-white/60' : 'text-[#8C8C8C]'}`}>{n.id}</div>
                    </button>))}</div>
                </div>))}
            </div>
            {node && <div className="mt-3 text-[11px] text-[#5C646B]"><b className="text-[#B06C49]">{impacted.size} downstream assets impacted</b> · upstream in blue</div>}
          </Card>
          {node && <Card title={`Column mappings touching ${node}`} pad={false}><Table rows={sel} cols={[{ key: 'from', label: 'From', render: (e) => <code>{e.from}</code> }, { key: 'to', label: 'To', render: (e) => <code>{e.to}</code> }, { key: 'columns', label: 'Columns', render: (e) => <span className="text-[11px]">{e.columns}</span> }]} /></Card>}
        </div>)}
      {tab === 'sharing' && (!ex.data ? <Loading /> : (
        <div className="space-y-4">
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
            <Card title={<span className="flex items-center gap-2">Governed dataset export <Feature code="DP-06">Data sharing</Feature></span>}>
              <div className="space-y-2.5">
                <Field label="Dataset"><select className={inputCls} value={ds} onChange={(e) => setDs(e.target.value)}>{ex.data.datasets.map((d) => <option key={d}>{d}</option>)}</select></Field>
                <Field label="Format"><select className={inputCls} value={fmt} onChange={(e) => setFmt(e.target.value)}>{['parquet', 'csv', 'json'].map((d) => <option key={d}>{d}</option>)}</select></Field>
                <Btn icon={<Download className="w-3.5 h-3.5" />} busy={busy === 'e'} onClick={() => run('e', () => post<{ export_id: string; rows: number; download: string }>('platform/exports', { dataset: ds, format: fmt }), (r) => `${r.export_id}: ${r.rows} rows ready`).then((r) => r && window.open(r.download, '_blank'))}>Export & download</Btn>
                <Note>Snowflake / Databricks share targets and the REST API (<a className="underline" href="/docs" target="_blank" rel="noreferrer">OpenAPI docs</a>) expose the same governed datasets.</Note>
              </div>
            </Card>
            <Card className="xl:col-span-2" title="Export history" pad={false}><Table rows={ex.data.exports} empty="No exports yet" cols={[{ key: 'export_id', label: 'ID', render: (r) => <b>{r.export_id}</b> }, { key: 'dataset', label: 'Dataset' }, { key: 'format', label: 'Format' }, { key: 'rows', label: 'Rows', align: 'right' }, { key: 'b', label: 'Size', align: 'right', render: (r) => `${(r.bytes / 1024).toFixed(1)} KB` }, { key: 'created_by', label: 'By' }, { key: 'd', label: '', render: (r) => <a className="text-[11px] font-semibold text-[#B06C49]" href={`/api/v2/platform/exports/${r.export_id}/download`}>Download</a> }]} /></Card>
          </div>
          <Card title={<span className="flex items-center gap-2"><Webhook className="w-3.5 h-3.5" />Webhooks</span>} subtitle="Break escalations, NAV locks, approvals and compliance breaches are pushed to subscribers" actions={<Btn small kind="ghost" busy={busy === 'w'} onClick={() => run('w', () => post('platform/webhooks/test', { topic: 'recon.break.escalated' }), 'Test event dispatched')}>Send test event</Btn>} pad={false}>
            <Table rows={ex.data.webhooks} rowKey={(r) => r.webhook_id} cols={[{ key: 'name', label: 'Subscriber', render: (r) => <b>{r.name}</b> }, { key: 'url', label: 'Endpoint', render: (r) => <code className="text-[10.5px]">{r.url}</code> }, { key: 'events', label: 'Events', render: (r) => <span className="text-[10.5px] text-[#5C646B]">{r.events}</span> }, { key: 'a', label: '', render: (r) => <Pill tone={r.active ? 'ok' : 'neutral'}>{r.active ? 'Active' : 'Paused'}</Pill> }]} />
            {ex.data.deliveries.length > 0 && <div className="border-t border-[#EFE8DF]"><Table rows={ex.data.deliveries.slice(0, 10)} cols={[{ key: 'ts', label: 'Time', render: (r) => ts(r.ts) }, { key: 'webhook_id', label: 'Webhook' }, { key: 'topic', label: 'Topic' }, { key: 'http_status', label: 'HTTP' }, { key: 's', label: '', render: (r) => <Pill>{r.status}</Pill> }]} /></div>}
          </Card>
        </div>))}
    </div>
  );
}

type EntT = { entities: { entity_id: string; lei: string; legal_name: string; entity_type: string; jurisdiction: string; parent_id: string | null; ultimate_parent_id: string | null; exposure_usd: number; lei_valid: boolean }[]; accounts: { account_id: string; fund: string; provider: string; account_type: string; currency: string; status: string }[] };

export function Entities() {
  const { data, error } = useGet<EntT>('platform/entities');
  const [q, setQ] = useState('');
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const name = (id: string | null) => data.entities.find((e) => e.entity_id === id)?.legal_name || '–';
  const rows = data.entities.filter((e) => !q || `${e.legal_name} ${e.lei} ${e.entity_type}`.toLowerCase().includes(q.toLowerCase()));
  const parents = Object.entries(data.entities.reduce<Record<string, number>>((a, e) => (e.ultimate_parent_id ? { ...a, [e.ultimate_parent_id]: (a[e.ultimate_parent_id] || 0) + e.exposure_usd } : a), {})).sort((a, b) => b[1] - a[1]).slice(0, 6);
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
        <Kpi label="Legal entities" value={data.entities.length} /><Kpi label="Valid LEIs" value={`${data.entities.filter((e) => e.lei_valid).length}/${data.entities.length}`} tone="pos" sub="ISO 17442 checksum" />
        <Kpi label="Accounts" value={data.accounts.length} sub="Custody, prime, bank, clearing" /><Kpi label="Largest parent exposure" value={musd(parents[0]?.[1] || 0)} sub={name(parents[0]?.[0] || null)} />
      </div>
      <Card title={<span className="flex items-center gap-2">Entity & reference master <Feature code="DP-05">Entity master</Feature></span>} subtitle="Ultimate-parent roll-up feeds issuer-concentration compliance and counterparty limits" actions={<input className={inputCls} placeholder="Search name, LEI, type…" value={q} onChange={(e) => setQ(e.target.value)} />} pad={false}>
        <Table maxH="max-h-[460px]" rows={rows} rowKey={(r) => r.entity_id} cols={[{ key: 'legal_name', label: 'Legal name', render: (r) => <b>{r.legal_name}</b> }, { key: 'lei', label: 'LEI', render: (r) => <code className="text-[10.5px]">{r.lei}</code> }, { key: 'v', label: '', render: (r) => <Pill tone={r.lei_valid ? 'ok' : 'bad'}>{r.lei_valid ? 'Valid' : 'Invalid'}</Pill> }, { key: 'entity_type', label: 'Type' }, { key: 'jurisdiction', label: 'Jurisdiction' }, { key: 'p', label: 'Parent', render: (r) => <span className="text-[#5C646B]">{name(r.parent_id)}</span> }, { key: 'u', label: 'Ultimate parent', render: (r) => <span className="text-[#5C646B]">{name(r.ultimate_parent_id)}</span> }, { key: 'x', label: 'Exposure', align: 'right', render: (r) => r.exposure_usd ? usd(r.exposure_usd) : '–' }]} />
      </Card>
      <Card title="Accounts" pad={false}><Table rows={data.accounts} rowKey={(r) => r.account_id} cols={[{ key: 'account_id', label: 'Account', render: (r) => <b>{r.account_id}</b> }, { key: 'fund', label: 'Fund', render: (r) => short(r.fund) }, { key: 'provider', label: 'Provider' }, { key: 'account_type', label: 'Type' }, { key: 'currency', label: 'Ccy' }, { key: 's', label: '', render: (r) => <Pill tone="ok">{r.status}</Pill> }]} /></Card>
    </div>
  );
}

type Deal = { deal_id: string; borrower: string; sector: string; commitment_usd: number; drawn_usd: number; spread_bps: number; floor_pct: number; pik_pct: number; maturity: string; internal_rating: string; ltv_pct: number; leverage_x: number; covenant_status: string; ticker: string; cashflows: { cf_id: string; cf_date: string; cf_type: string; amount_usd: number }[]; fair_value_usd: number; unfunded_usd: number; irr_pct: number; moic: number; dpi: number; tvpi: number };
type PMT = { deals: Deal[]; lps: { investor_id: string; name: string; investor_type: string; commitment_usd: number; called_usd: number; called_pct: number; unfunded_usd: number; distributed_usd: number }[]; fund_commitment_usd: number; fund_called_usd: number; fund_unfunded_usd: number; activity: { activity_id: string; investor_id: string; activity_type: string; effective_date: string; amount_usd: number; status: string; note: string }[] };

export function PrivateMarkets() {
  const { data, error } = useGet<PMT>('platform/private-markets');
  const { busy, run } = useAction();
  const [cp, setCp] = useState('5');
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 xl:grid-cols-5 gap-3">
        <Kpi label="LP commitments" value={musd(data.fund_commitment_usd)} sub="Meridian Private Credit I" /><Kpi label="Called" value={musd(data.fund_called_usd)} sub={pct((data.fund_called_usd / data.fund_commitment_usd) * 100, 0)} />
        <Kpi label="Unfunded" value={musd(data.fund_unfunded_usd)} /><Kpi label="Portfolio fair value" value={musd(data.deals.reduce((a, d) => a + d.fair_value_usd, 0))} /><Kpi label="Deals" value={data.deals.length} sub="Direct lending" />
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        {data.deals.map((d) => (
          <Card key={d.deal_id} title={<span className="flex items-center gap-2">{d.borrower} <Feature code="DP-08">Private credit</Feature></span>} subtitle={`${d.sector} · ${d.internal_rating} · S+${d.spread_bps}bp (floor ${d.floor_pct}%) · matures ${d.maturity}`} actions={<Pill>{d.covenant_status}</Pill>}>
            <div className="grid grid-cols-4 gap-2 text-center mb-3">{[['IRR', pct(d.irr_pct)], ['MOIC', `${d.moic.toFixed(2)}x`], ['DPI', `${d.dpi.toFixed(2)}x`], ['TVPI', `${d.tvpi.toFixed(2)}x`]].map(([l, v]) => <div key={l} className="bg-[#F7F4EF] rounded p-2"><div className="text-[10px] text-[#5C646B]">{l}</div><div className="font-serif-bj font-bold">{v}</div></div>)}</div>
            <div className="text-[11px] text-[#5C646B] mb-2">Commitment {musd(d.commitment_usd)} · drawn {musd(d.drawn_usd)} · unfunded {musd(d.unfunded_usd)} · LTV {pct(d.ltv_pct, 0)} · leverage {d.leverage_x}x</div>
            <Table maxH="max-h-[160px]" rows={d.cashflows} rowKey={(c) => c.cf_id} cols={[{ key: 'cf_date', label: 'Date' }, { key: 'cf_type', label: 'Type' }, { key: 'a', label: 'Amount', align: 'right', render: (c) => <Signed v={c.amount_usd}>{usd(c.amount_usd)}</Signed> }]} />
          </Card>))}
      </div>
      <Card title="LP commitments & capital calls" actions={<div className="flex items-center gap-2"><input className={`${inputCls} w-16`} value={cp} onChange={(e) => setCp(e.target.value)} /><span className="text-xs">% of commitment</span><Btn kind="accent" busy={busy === 'cc'} onClick={() => run('cc', () => post<{ call_id?: string; total_usd?: number }>('platform/private-markets/capital-call', { pct: Number(cp), purpose: 'Apex Cloud delayed-draw funding' }), (r) => `Capital call issued — ${musd(r.total_usd ?? 0)} pro-rata across LPs; notices generated`)}>Issue capital call</Btn></div>} pad={false}>
        <Table rows={data.lps} rowKey={(r) => r.investor_id} cols={[{ key: 'name', label: 'LP', render: (r) => <b>{r.name}</b> }, { key: 'investor_type', label: 'Type' }, { key: 'c', label: 'Commitment', align: 'right', render: (r) => usd(r.commitment_usd) }, { key: 'cd', label: 'Called', align: 'right', render: (r) => usd(r.called_usd) }, { key: 'cp', label: 'Called %', align: 'right', render: (r) => pct(r.called_pct, 0) }, { key: 'u', label: 'Unfunded', align: 'right', render: (r) => usd(r.unfunded_usd) }, { key: 'd', label: 'Distributed', align: 'right', render: (r) => usd(r.distributed_usd) }]} />
        <div className="border-t border-[#EFE8DF]"><Table maxH="max-h-[240px]" rows={data.activity} rowKey={(r) => r.activity_id} cols={[{ key: 'effective_date', label: 'Date' }, { key: 'investor_id', label: 'LP' }, { key: 'activity_type', label: 'Activity' }, { key: 'a', label: 'Amount', align: 'right', render: (r) => usd(r.amount_usd) }, { key: 'note', label: 'Note', render: (r) => <span className="text-[#5C646B]">{r.note}</span> }, { key: 's', label: '', render: (r) => <Pill>{r.status}</Pill> }]} /></div>
      </Card>
    </div>
  );
}
