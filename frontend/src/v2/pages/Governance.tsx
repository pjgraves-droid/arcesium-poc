import { useState } from 'react';
import { Bot, CheckCircle2, FileUp, Hash, ShieldCheck, ThumbsDown, ThumbsUp, XCircle } from 'lucide-react';
import { fq, get, post, short, ts, usd, useAction, useApp, useGet } from '../lib';
import { Btn, Card, ErrorBox, Feature, Field, inputCls, KV, Kpi, Loading, Note, Pill, Table, Tabs } from '../ui';

type Sug = { break_id: string; ticker: string; fund: string; counterparty_id: string; break_type: string; variance_usd: number; root_cause: string; confidence: number; alternatives: { root_cause: string; p: number }[]; evidence: string[]; suggested_fix: string; model: string };
type AIAudit = { ai_id: string; ts: string; user_id: string; feature: string; prompt: string; model: string; mode: string; tools: { tool: string }[]; answer: string; latency_ms: number };
type Doc = { doc_id: string; doc_type: string; filename: string; uploaded_by: string; uploaded_at: string; extracted: Record<string, unknown>; target_broker?: string; status: string; mode: string; target: string };
type Extract = { doc_id: string; doc_type: string; fields: Record<string, unknown>; confidence: Record<string, number>; mode: string; target: string };

export function AIStudio() {
  const { askCopilot, userId } = useApp();
  const [tab, setTab] = useState<'breaks' | 'docs' | 'audit'>('breaks');
  const sug = useGet<Sug[]>(tab === 'breaks' ? 'ai/break-suggestions' : null);
  const docs = useGet<{ documents: Doc[]; samples: Record<string, { filename: string; text: string }> }>(tab === 'docs' ? 'ai/documents' : null);
  const aud = useGet<AIAudit[]>(tab === 'audit' ? 'ai/audit' : null);
  const { busy, run } = useAction();
  const [text, setText] = useState('');
  const [fname, setFname] = useState('');
  const [ext, setExt] = useState<Extract | null>(null);
  const [fields, setFields] = useState<Record<string, string>>({});
  const onFile = (f: File) => {
    setFname(f.name);
    if (f.name.toLowerCase().endsWith('.pdf')) {
      const r = new FileReader();
      r.onload = () => run('x', () => post<Extract>('ai/documents/extract', { filename: f.name, pdf_base64: String(r.result).split(',')[1] }), 'Fields extracted').then((x) => x && (setExt(x), setFields(Object.fromEntries(Object.entries(x.fields).map(([k, v]) => [k, v == null ? '' : String(v)])))));
      r.readAsDataURL(f);
    } else f.text().then(setText);
  };
  const extract = () => run('x', () => post<Extract>('ai/documents/extract', { filename: fname || 'document.txt', text }), (x) => `${x.doc_id}: ${x.doc_type} detected`).then((x) => x && (setExt(x), setFields(Object.fromEntries(Object.entries(x.fields).map(([k, v]) => [k, v == null ? '' : Array.isArray(v) ? v.join(', ') : String(v)])))));
  return (
    <div>
      <Tabs value={tab} onChange={setTab} tabs={[{ id: 'breaks', label: 'Break root-cause AI' }, { id: 'docs', label: 'Document extraction' }, { id: 'audit', label: 'AI audit log' }]} />
      {tab === 'breaks' && (!sug.data ? <Loading /> : (
        <div className="space-y-3">
          <Note><b>Human-in-the-loop:</b> a classifier trained on {`>`}600 historical resolved breaks proposes a root cause with calibrated confidence, the evidence it used and a suggested fix. Analysts accept or override — every decision is logged for model-risk review (SR 11-7).</Note>
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
            {sug.data.map((s) => (
              <Card key={s.break_id} title={<span className="flex items-center gap-2"><Bot className="w-3.5 h-3.5 text-[#D58A5D]" />{s.break_id} · {s.ticker} <Feature code="AI-02">Root cause</Feature></span>} subtitle={`${short(s.fund)} · ${s.counterparty_id} · ${s.break_type} · ${usd(s.variance_usd)}`}
                actions={<div className="text-right"><div className="text-[10px] text-[#5C646B]">Confidence</div><div className={`font-serif-bj text-lg font-bold ${s.confidence >= 85 ? 'text-[#00883C]' : 'text-[#B06C49]'}`}>{s.confidence}%</div></div>}>
                <div className="text-sm font-semibold mb-1">{s.root_cause}</div>
                <div className="text-[11px] text-[#5C646B] mb-2">Alternatives: {s.alternatives.map((a) => `${a.root_cause} ${a.p}%`).join(' · ')}</div>
                <ul className="text-[11px] space-y-0.5 mb-2">{s.evidence.map((e) => <li key={e} className="pl-3 relative before:content-['•'] before:absolute before:left-0 before:text-[#D58A5D]">{e}</li>)}</ul>
                <div className="text-[11px] bg-[#F7F4EF] rounded px-2.5 py-1.5 mb-3"><b>Suggested fix:</b> {s.suggested_fix}</div>
                <div className="flex gap-2 items-center">
                  <Btn small icon={<ThumbsUp className="w-3 h-3" />} busy={busy === s.break_id} onClick={() => run(s.break_id, () => post(`ai/break-suggestions/${s.break_id}/accept`), `Accepted — root cause set on ${s.break_id}`)}>Accept</Btn>
                  <Btn small kind="ghost" icon={<ThumbsDown className="w-3 h-3" />} onClick={() => askCopilot(`Why might break ${s.break_id} on ${s.ticker} not be ${s.root_cause}?`)}>Challenge with Copilot</Btn>
                  <span className="ml-auto text-[10px] text-[#8C8C8C]">{s.model}</span>
                </div>
              </Card>))}
          </div>
        </div>))}
      {tab === 'docs' && (!docs.data ? <Loading /> : (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
          <Card title={<span className="flex items-center gap-2"><FileUp className="w-3.5 h-3.5" />Upload a document <Feature code="AI-03">Extraction</Feature></span>} subtitle="CSA / ISDA, capital call notices, margin statements, trade confirms — PDF or text">
            <div className="space-y-3">
              <div className="flex flex-wrap gap-1.5">{Object.entries(docs.data.samples).map(([k, s]) => <Btn key={k} small kind="ghost" onClick={() => { setText(s.text); setFname(s.filename); setExt(null); }}>{s.filename}</Btn>)}</div>
              <input type="file" accept=".pdf,.txt" onChange={(e) => e.target.files?.[0] && onFile(e.target.files[0])} className="text-xs" />
              <Field label={fname || 'Document text'}><textarea rows={12} className={`${inputCls} font-mono text-[10.5px]`} value={text} onChange={(e) => setText(e.target.value)} /></Field>
              <Btn busy={busy === 'x'} disabled={!text.trim()} onClick={extract}>Extract fields</Btn>
            </div>
          </Card>
          <Card title="Review & approve" subtitle={ext ? `${ext.doc_id} · ${ext.doc_type} → ${ext.target} · ${ext.mode}` : 'Extracted fields appear here for human review'}>
            {!ext ? <Note>Choose a sample above (e.g. the GS CSA) and click Extract. Low-confidence fields are highlighted for review before anything is written to the book of record.</Note> : (
              <div className="space-y-2.5">
                {Object.keys(fields).map((k) => (
                  <div key={k} className="grid grid-cols-[150px_1fr_54px] gap-2 items-center">
                    <span className="text-[11px] text-[#5C646B]">{k}</span>
                    <input className={`${inputCls} ${(ext.confidence[k] ?? 0) < 70 ? 'border-[#CB9B45] bg-[#CB9B45]/5' : ''}`} value={fields[k]} onChange={(e) => setFields({ ...fields, [k]: e.target.value })} />
                    <Pill tone={(ext.confidence[k] ?? 0) >= 85 ? 'ok' : (ext.confidence[k] ?? 0) >= 70 ? 'warn' : 'bad'}>{`${ext.confidence[k] ?? 0}%`}</Pill>
                  </div>))}
                <Btn busy={busy === 'ap'} onClick={() => run('ap', () => post(`ai/documents/${ext.doc_id}/approve`, { fields }), `Approved — written to ${ext.target}`).then(() => setExt(null))}>Approve & write to {ext.target}</Btn>
                <Note>Four-eyes: a second person with the target permission (Treasury for CSA / margin, Fund Controller for capital calls / confirms) approves from the document list.</Note>
              </div>)}
            <div className="mt-4"><Table rows={docs.data.documents} rowKey={(d) => d.doc_id} cols={[{ key: 'doc_id', label: 'Doc', render: (d) => <b>{d.doc_id}</b> }, { key: 'filename', label: 'File' }, { key: 'doc_type', label: 'Type' }, { key: 'uploaded_by', label: 'By' }, { key: 'v', label: 'Values to approve', render: (d) => d.status === 'Pending Review' ? <div className="text-[10px] leading-tight min-w-[180px]">{d.target_broker && <div><span className="text-[#5C646B]">writes to:</span> <b>{d.target_broker}</b></div>}{Object.entries(d.extracted || {}).map(([k, v]) => <div key={k}><span className="text-[#5C646B]">{k}:</span> <b>{v == null || v === '' ? 'not extracted' : k.endsWith('_usd') && !isNaN(Number(String(v).replace(/,/g, ''))) ? Number(String(v).replace(/,/g, '')).toLocaleString('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: 2 }) : String(v)}</b></div>)}</div> : <span className="text-[10px] text-[#8C8C8C]">applied</span> }, { key: 's', label: '', render: (d) => d.status === 'Pending Review' && d.uploaded_by !== userId ? <Btn small busy={busy === d.doc_id} onClick={() => run(d.doc_id, () => post(`ai/documents/${d.doc_id}/approve`, { fields: d.extracted }), `${d.doc_id} approved — written to ${d.target}`)}>Approve</Btn> : <Pill>{d.status}</Pill> }]} /></div>
          </Card>
        </div>))}
      {tab === 'audit' && (!aud.data ? <Loading /> : (
        <Card title={<span className="flex items-center gap-2">AI interaction log <Feature code="AI-01">Model governance</Feature></span>} subtitle="Every prompt, tool call, model, latency and answer — retained for model-risk and compliance review" pad={false}>
          <Table rows={aud.data} rowKey={(r) => r.ai_id} cols={[{ key: 'ai_id', label: 'ID', render: (r) => <b>{r.ai_id}</b> }, { key: 'ts', label: 'Time', render: (r) => ts(r.ts) }, { key: 'user_id', label: 'User' }, { key: 'feature', label: 'Feature', render: (r) => <Pill tone="info">{r.feature}</Pill> }, { key: 'prompt', label: 'Prompt', render: (r) => <span className="block max-w-[320px] truncate">{r.prompt}</span> }, { key: 't', label: 'Tools', render: (r) => <span className="text-[10.5px]">{(r.tools || []).map((t) => t.tool).join(', ')}</span> }, { key: 'model', label: 'Model' }, { key: 'latency_ms', label: 'ms', align: 'right' }]} />
        </Card>))}
    </div>
  );
}

type Appr = { approval_id: string; kind: string; entity_id: string; summary: string; amount_usd: number | null; requested_by: string; requested_at: string; status: string; decided_by: string | null; decided_at: string | null; comment: string | null; outcome: string | null };

export function Approvals() {
  const { meta } = useApp();
  const { data, error } = useGet<Appr[]>('approvals');
  const { busy, run } = useAction();
  const [comment, setComment] = useState('');
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const pending = data.filter((a) => a.status === 'Pending');
  const label = (k: string) => (meta as unknown as { approval_kinds?: Record<string, { label: string; approve_perm: string }> })?.approval_kinds?.[k];
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
        <Kpi label="Pending" value={pending.length} tone={pending.length ? 'warn' : undefined} /><Kpi label="Approved" value={data.filter((a) => a.status === 'Approved').length} tone="pos" />
        <Kpi label="Rejected" value={data.filter((a) => a.status === 'Rejected').length} /><Kpi label="Signed in as" value={meta?.user.name.split(' ')[0] || ''} sub={meta?.user.role} />
      </div>
      <Note><b>Four-eyes control (<Feature code="AI-05">Maker-checker</Feature>):</b> the requester can never approve their own item, and the approver must hold the specific permission (e.g. <code>payment.approve</code>). Switch persona in the top-right to act as the checker.</Note>
      <Card title="Approval queue" pad={false}>
        <Table rows={data} rowKey={(a) => a.approval_id} empty="Nothing awaiting approval — create one by requesting a sweep, payment, price override, waiver or override lock" cols={[
          { key: 'approval_id', label: 'ID', render: (a) => <b>{a.approval_id}</b> }, { key: 'kind', label: 'Type', render: (a) => <span><Pill tone="info">{a.kind}</Pill><div className="text-[10px] text-[#5C646B] mt-0.5">needs {label(a.kind)?.approve_perm || 'approver'}</div></span> },
          { key: 'summary', label: 'Summary', render: (a) => <span className="block max-w-[360px]">{a.summary}</span> }, { key: 'amt', label: 'Amount', align: 'right', render: (a) => a.amount_usd ? usd(a.amount_usd) : '–' },
          { key: 'requested_by', label: 'Maker', render: (a) => <span>{a.requested_by}<div className="text-[10px] text-[#5C646B]">{ts(a.requested_at)}</div></span> }, { key: 'decided_by', label: 'Checker', render: (a) => a.decided_by ? <span>{a.decided_by}<div className="text-[10px] text-[#5C646B]">{ts(a.decided_at)}</div></span> : '–' },
          { key: 's', label: 'Status', render: (a) => <span><Pill>{a.status}</Pill>{a.outcome && <div className="text-[10px] text-[#5C646B] mt-0.5 max-w-[200px]">{a.outcome}</div>}</span> },
          { key: 'x', label: '', render: (a) => a.status === 'Pending' ? <div className="flex gap-1">
            <Btn small icon={<CheckCircle2 className="w-3 h-3" />} busy={busy === a.approval_id + 'A'} onClick={() => run(a.approval_id + 'A', () => post(`approvals/${a.approval_id}/decide`, { decision: 'Approved', comment }), `${a.approval_id} approved and executed`)}>Approve</Btn>
            <Btn small kind="danger" icon={<XCircle className="w-3 h-3" />} busy={busy === a.approval_id + 'R'} onClick={() => run(a.approval_id + 'R', () => post(`approvals/${a.approval_id}/decide`, { decision: 'Rejected', comment: comment || 'Rejected' }), `${a.approval_id} rejected`)}>Reject</Btn></div> : '' },
        ]} />
        <div className="p-3 border-t border-[#EFE8DF]"><Field label="Approver comment"><input className={inputCls} value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Checked SSI and value date" /></Field></div>
      </Card>
    </div>
  );
}

type Chain = { rows: { seq: number; ts: string; actor: string; action: string; entity_type: string; entity_id: string; details: string; prev_hash: string; hash: string }[]; verification: { valid: boolean; records: number; head_hash: string; broken_at_seq: number | null; message: string } };
type Evidence = { fund: string; generated_at: string; generated_by: string; framework: string; controls: { control: string; evidence: string; status: string }[]; audit_chain: Chain['verification']; approvals: Appr[]; periods: { period_date: string; status: string; locked_by: string }[] };

export function AuditControls() {
  const { fund, meta } = useApp();
  const [tab, setTab] = useState<'chain' | 'evidence' | 'rbac'>('chain');
  const c = useGet<Chain>(tab === 'chain' ? 'audit?limit=200' : null);
  const [ver, setVer] = useState<Chain['verification'] | null>(null);
  const [ev, setEv] = useState<Evidence | null>(null);
  const { busy, run } = useAction();
  const f = fund === 'ALL' ? meta?.user.funds[0] || '' : fund;
  return (
    <div>
      <Tabs value={tab} onChange={setTab} tabs={[{ id: 'chain', label: 'Tamper-evident audit trail' }, { id: 'evidence', label: 'Control evidence pack' }, { id: 'rbac', label: 'Roles & entitlements' }]} />
      {tab === 'chain' && (!c.data ? <Loading /> : (
        <div className="space-y-4">
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-3">
            <Kpi label="Audit records" value={c.data.verification.records} sub="SHA-256 hash chained" />
            <Kpi label="Chain integrity" value={(ver || c.data.verification).valid ? 'Verified' : 'Broken'} tone={(ver || c.data.verification).valid ? 'pos' : 'neg'} sub={(ver || c.data.verification).message} />
            <Kpi label="Head hash" value={<span className="text-sm font-mono">{c.data.verification.head_hash.slice(0, 16)}…</span>} />
          </div>
          <Card title={<span className="flex items-center gap-2"><Hash className="w-3.5 h-3.5" />Hash-chained audit log <Feature code="AI-06">Tamper evidence</Feature></span>} subtitle="Each record’s hash covers its content and the previous hash — any edit breaks the chain from that point"
            actions={<><Btn small kind="ghost" busy={busy === 'v'} onClick={() => run('v', () => post<Chain['verification']>('audit/verify'), (r) => r.message).then((r) => r && setVer(r))}>Verify chain</Btn><Btn small kind="danger" busy={busy === 't'} onClick={() => run('t', () => post<Chain['verification']>('audit/verify', { simulate_tamper_seq: Math.max(1, Math.floor(c.data!.rows.length / 2)) }), (r) => r.message).then((r) => r && setVer(r))}>Simulate tamper</Btn></>} pad={false}>
            <Table maxH="max-h-[560px]" rows={c.data.rows} rowKey={(r) => String(r.seq)} cols={[{ key: 'seq', label: '#', align: 'right' }, { key: 'ts', label: 'Time', render: (r) => ts(r.ts) }, { key: 'actor', label: 'Actor' }, { key: 'action', label: 'Action', render: (r) => <code className="text-[10.5px] font-semibold">{r.action}</code> }, { key: 'entity', label: 'Entity', render: (r) => `${r.entity_type} ${r.entity_id}` }, { key: 'details', label: 'Details', render: (r) => <span className="block max-w-[300px] truncate text-[#5C646B]">{r.details}</span> }, { key: 'hash', label: 'Hash', render: (r) => <code className={`text-[10px] ${ver && ver.broken_at_seq !== null && r.seq >= ver.broken_at_seq ? 'text-[#DA291C]' : 'text-[#8C8C8C]'}`}>{r.hash.slice(0, 12)}</code> }]} />
          </Card>
        </div>))}
      {tab === 'evidence' && (
        <Card title={<span className="flex items-center gap-2"><ShieldCheck className="w-3.5 h-3.5" />SOC 1 / ISAE 3402 evidence pack <Feature code="AI-06">Controls</Feature></span>} subtitle={`${f} — requires audit.export (Compliance Officer / Fund Controller)`}
          actions={<Btn busy={busy === 'e'} onClick={() => run('e', () => get<Evidence>(`evidence?${fq(f)}`), 'Evidence pack generated').then((r) => r && setEv(r))}>Generate evidence pack</Btn>}>
          {!ev ? <Note>Generates a point-in-time bundle: control results, close checklist, audit-chain verification, four-eyes approvals and period locks.</Note> : (
            <div className="space-y-4">
              <KV rows={[['Framework', ev.framework], ['Generated', `${ts(ev.generated_at)} by ${ev.generated_by}`], ['Audit chain', `${ev.audit_chain.valid ? 'Verified' : 'Broken'} · ${ev.audit_chain.records} records`], ['Locked periods', ev.periods.map((p) => p.period_date).join(', ')]]} />
              <Table rows={ev.controls} cols={[{ key: 'control', label: 'Control', render: (r) => <b>{r.control}</b> }, { key: 'evidence', label: 'Evidence', render: (r) => <span className="text-[#5C646B]">{r.evidence}</span> }, { key: 's', label: '', render: (r) => <Pill tone={r.status === 'Effective' ? 'ok' : 'warn'}>{r.status}</Pill> }]} />
              <Btn kind="ghost" onClick={() => { const b = new Blob([JSON.stringify(ev, null, 2)], { type: 'application/json' }); const u = URL.createObjectURL(b); const a = document.createElement('a'); a.href = u; a.download = `evidence_${ev.fund.replace(/\s/g, '_')}.json`; a.click(); }}>Download JSON</Btn>
            </div>)}
        </Card>)}
      {tab === 'rbac' && meta && (
        <div className="space-y-4">
          <Card title={<span className="flex items-center gap-2">SSO & identity <Feature code="AI-04">RBAC</Feature></span>}><KV rows={Object.entries(meta.sso).map(([k, v]) => [k.toUpperCase(), v])} /></Card>
          <Card title="Users, roles & fund entitlements" pad={false}>
            <Table rows={meta.users} rowKey={(u) => u.user_id} cols={[{ key: 'name', label: 'User', render: (u) => <b>{u.name}</b> }, { key: 'title', label: 'Title' }, { key: 'role', label: 'Role', render: (u) => <Pill tone="info">{u.role}</Pill> }, { key: 'funds', label: 'Fund entitlements', render: (u) => u.funds.map(short).join(', ') }, { key: 'p', label: 'Permissions', render: (u) => <span className="text-[10.5px] text-[#5C646B]">{(meta.roles[u.role] || []).join(' · ')}</span> }]} />
          </Card>
        </div>)}
    </div>
  );
}
