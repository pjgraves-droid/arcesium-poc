import { useEffect, useState } from 'react';
import { Bar as RBar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Ban, Play, Plus } from 'lucide-react';
import { fq, musd, num, pct, post, short, ts, usd, useAction, useApp, useGet } from '../lib';
import { Bar, Btn, C, Card, Drawer, ErrorBox, Feature, Field, inputCls, Kpi, Loading, Note, Pill, Signed, Table, Tabs } from '../ui';

type Res = { rule_id: string; name: string; fund: string; severity: string; metric: number; threshold: number; unit: string; status: string; detail: string; description: string; headroom: number; rule_type: string };
type Rule = { rule_id: string; name: string; rule_type: string; scope_fund: string; param: string | null; threshold: number; warn_pct: number; severity: string; description: string; active: boolean };
type Breach = { breach_id: string; rule_id: string; fund: string; detected_at: string; metric: number; threshold: number; status: string; note: string; updated_by: string };
type CompT = { results: Res[]; rules: Rule[]; breaches: Breach[]; restricted: { sec_id: string; ticker: string; name: string; reason: string; restriction: string; added_by: string; added_at: string }[] };

export function Compliance() {
  const { data, error } = useGet<CompT>('compliance');
  const { busy, run } = useAction();
  const [open, setOpen] = useState(false);
  const [r, setR] = useState({ name: 'Single issuer ≤ 12% NAV', rule_type: 'issuer_concentration', param: '', threshold: '12', warn_pct: '85', severity: 'Hard', scope_fund: 'ALL_FUNDS', description: 'Tighter issuer cap for UCITS-style sleeve' });
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const cnt = (s: string) => data.results.filter((x) => x.status === s).length;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 xl:grid-cols-5 gap-3">
        <Kpi label="Rule evaluations" value={data.results.length} sub={`${data.rules.length} active rules × entitled funds`} />
        <Kpi label="Pass" value={cnt('Pass')} tone="pos" /><Kpi label="Warning" value={cnt('Warning')} tone="warn" /><Kpi label="Breach" value={cnt('Breach')} tone={cnt('Breach') ? 'neg' : 'pos'} />
        <Kpi label="Restricted list" value={data.restricted.length} sub="Hard-blocked at pre-trade" />
      </div>
      <Card title={<span className="flex items-center gap-2">Post-trade compliance results <Feature code="RC-01">Rules engine</Feature></span>} subtitle="Issuer, sector, leverage, liquidity, cash, borrow, ESG and restricted-list rules — evaluated on the live IBOR"
        actions={<><Btn kind="ghost" icon={<Plus className="w-3.5 h-3.5" />} onClick={() => setOpen(true)}>New rule</Btn><Btn icon={<Play className="w-3.5 h-3.5" />} busy={busy === 'run'} onClick={() => run('run', () => post<{ breaches: number }>('compliance/run'), (x) => `Post-trade run complete — ${x.breaches ?? 0} new breach records`)}>Run post-trade</Btn></>} pad={false}>
        <Table rows={data.results} rowKey={(x) => x.rule_id + x.fund} cols={[
          { key: 'rule_id', label: 'Rule', render: (x) => <b>{x.rule_id}</b> }, { key: 'name', label: 'Name' }, { key: 'fund', label: 'Fund', render: (x) => short(x.fund) }, { key: 'sev', label: 'Type', render: (x) => <Pill tone={x.severity === 'Hard' ? 'dark' : 'neutral'}>{x.severity}</Pill> },
          { key: 'm', label: 'Value', align: 'right', render: (x) => `${x.metric}${x.unit}` }, { key: 't', label: 'Limit', align: 'right', render: (x) => `${x.threshold}${x.unit}` },
          { key: 'u', label: 'Utilisation', render: (x) => <div className="w-28"><Bar value={x.metric} max={x.threshold} /></div> }, { key: 'detail', label: 'Detail', render: (x) => <span className="text-[#5C646B]">{x.detail}</span> }, { key: 's', label: '', render: (x) => <Pill>{x.status}</Pill> },
        ]} />
      </Card>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title="Breach workflow" subtitle="Acknowledge → escalate → resolve, or request a four-eyes waiver" pad={false}>
          <Table rows={data.breaches} rowKey={(x) => x.breach_id} empty="No recorded breaches — run post-trade to record" cols={[
            { key: 'breach_id', label: 'Breach', render: (x) => <b>{x.breach_id}</b> }, { key: 'rule_id', label: 'Rule' }, { key: 'fund', label: 'Fund', render: (x) => short(x.fund) }, { key: 'm', label: 'Value', align: 'right', render: (x) => `${x.metric} / ${x.threshold}` }, { key: 'detected_at', label: 'Detected', render: (x) => ts(x.detected_at) }, { key: 's', label: '', render: (x) => <Pill>{x.status}</Pill> },
            { key: 'a', label: '', render: (x) => ['Resolved', 'Waived'].includes(x.status) ? '' : <div className="flex gap-1">{['Acknowledge', 'Escalate', 'Request Waiver'].map((a) => <Btn key={a} small kind="ghost" busy={busy === x.breach_id + a} onClick={() => run(x.breach_id + a, () => post(`compliance/breaches/${x.breach_id}/action`, { action: a }), `${x.breach_id}: ${a}`)}>{a}</Btn>)}</div> },
          ]} />
        </Card>
        <Card title={<span className="flex items-center gap-2"><Ban className="w-3.5 h-3.5 text-[#DA291C]" />Restricted list</span>} pad={false}>
          <Table rows={data.restricted} rowKey={(x) => x.sec_id} cols={[{ key: 'ticker', label: 'Security', render: (x) => <span><b>{x.ticker}</b> <span className="text-[#5C646B]">{x.name}</span></span> }, { key: 'restriction', label: 'Restriction', render: (x) => <Pill tone="bad">{x.restriction}</Pill> }, { key: 'reason', label: 'Reason' }, { key: 'added_by', label: 'Added by' }]} />
          <div className="p-3"><Note>Try booking META in the Trade Blotter as Alex Kim — the pre-trade check hard-blocks it.</Note></div>
        </Card>
      </div>
      <Card title="Rule library" pad={false}>
        <Table rows={data.rules} rowKey={(x) => x.rule_id} cols={[{ key: 'rule_id', label: 'ID', render: (x) => <b>{x.rule_id}</b> }, { key: 'name', label: 'Name' }, { key: 'rule_type', label: 'Type', render: (x) => <code className="text-[10.5px]">{x.rule_type}</code> }, { key: 'scope_fund', label: 'Scope', render: (x) => x.scope_fund === 'ALL_FUNDS' ? 'All funds' : short(x.scope_fund) }, { key: 'threshold', label: 'Limit', align: 'right' }, { key: 'warn_pct', label: 'Warn at %', align: 'right' }, { key: 'severity', label: 'Severity', render: (x) => <Pill tone={x.severity === 'Hard' ? 'dark' : 'neutral'}>{x.severity}</Pill> }, { key: 'description', label: 'Description', render: (x) => <span className="text-[#5C646B]">{x.description}</span> }]} />
      </Card>
      <Drawer open={open} onClose={() => setOpen(false)} title="New compliance rule" subtitle="Requires compliance.manage (Rosa Alvarez)">
        <div className="grid grid-cols-2 gap-3">
          <Field label="Name"><input className={inputCls} value={r.name} onChange={(e) => setR({ ...r, name: e.target.value })} /></Field>
          <Field label="Rule type"><select className={inputCls} value={r.rule_type} onChange={(e) => setR({ ...r, rule_type: e.target.value })}>{Object.entries(RULE_TYPES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
          {r.rule_type === 'sector_concentration' && <Field label="Sector"><input className={inputCls} placeholder="e.g. Technology" value={r.param} onChange={(e) => setR({ ...r, param: e.target.value })} /></Field>}
          <Field label="Limit"><input className={inputCls} value={r.threshold} onChange={(e) => setR({ ...r, threshold: e.target.value })} /></Field>
          <Field label="Warn at % of limit"><input className={inputCls} value={r.warn_pct} onChange={(e) => setR({ ...r, warn_pct: e.target.value })} /></Field>
          <Field label="Severity"><select className={inputCls} value={r.severity} onChange={(e) => setR({ ...r, severity: e.target.value })}><option>Hard</option><option>Soft</option></select></Field>
          <Field label="Description"><input className={inputCls} value={r.description} onChange={(e) => setR({ ...r, description: e.target.value })} /></Field>
        </div>
        <div className="mt-4"><Btn busy={busy === 'nr'} onClick={() => run('nr', () => post('compliance/rules', { ...r, param: r.param || null, threshold: Number(r.threshold), warn_pct: Number(r.warn_pct) }), 'Rule saved and active').then((x) => x && setOpen(false))}>Save rule</Btn></div>
      </Drawer>
    </div>
  );
}

const RULE_TYPES: Record<string, string> = {
  issuer_concentration: 'Issuer concentration (% NAV)',
  sector_concentration: 'Sector concentration (% NAV)',
  gross_leverage: 'Gross leverage (x NAV)',
  counterparty_concentration: 'Counterparty concentration (% gross)',
  liquidity_floor: 'Liquidity floor (% NAV ≤5d)',
  short_exposure: 'Gross short exposure (% NAV)',
  min_cash: 'Minimum cash (% NAV)',
  esg_exclusion: 'ESG exclusion (thermal coal %)',
};

type VarF = { fund: string; nav_usd: number; hist_var_99_usd: number; hist_var_95_usd: number; es_975_usd: number; param_var_99_usd: number; var_99_pct_nav: number; pnl_distribution: { bucket: number; count: number }[]; backtest_exceptions: number; backtest_days: number; component_var: { ticker: string; component_var_usd: number; market_value_usd: number }[] };
type Sc = { id: string; name: string; equity: number; rates_bp: number; credit_bp: number; usd: number; by_fund: Record<string, { pnl_usd: number; pct_nav: number }>; total_pnl_usd: number; pct_nav: number };
type Sens = { fund: string; ticker: string; asset_class: string; market_value_usd: number; beta_adj_delta_usd: number; dv01_usd: number; cs01_usd: number; fx_delta_usd: number; vega_usd: number; gamma_usd: number };

export function MarketRisk() {
  const { fund } = useApp();
  const [tab, setTab] = useState<'var' | 'stress' | 'sens'>('var');
  const v = useGet<{ method: string; funds: VarF[] }>(`risk/var?${fq(fund)}`);
  const s = useGet<Sens[]>(tab === 'sens' ? `risk/sensitivities?${fq(fund)}` : null);
  const [sc, setSc] = useState<Sc[] | null>(null);
  const [custom, setCustom] = useState({ equity: -15, rates_bp: 75, credit_bp: 150, usd: 5 });
  const { busy, run } = useAction();
  const stress = (withCustom: boolean) => run('st', () => post<{ scenarios: Sc[] }>('risk/stress', { fund: fund === 'ALL' ? undefined : fund, custom: withCustom ? { equity: custom.equity / 100, rates_bp: custom.rates_bp, credit_bp: custom.credit_bp, usd: custom.usd / 100 } : undefined })).then((r) => r && setSc(r.scenarios));
  useEffect(() => { if (tab === 'stress' && !sc) stress(false); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [tab]);
  if (v.error) return <ErrorBox error={v.error} />;
  return (
    <div>
      <Tabs value={tab} onChange={setTab} tabs={[{ id: 'var', label: 'VaR & expected shortfall' }, { id: 'stress', label: 'Stress scenarios' }, { id: 'sens', label: 'Sensitivities' }]} />
      {tab === 'var' && (!v.data ? <Loading /> : (
        <div className="space-y-4">
          <Note>{v.data.method}</Note>
          {v.data.funds.map((f) => (
            <Card key={f.fund} title={<span className="flex items-center gap-2">{f.fund} <Feature code="RC-02">VaR</Feature></span>}>
              <div className="grid grid-cols-1 xl:grid-cols-4 gap-4">
                <div className="space-y-2.5">
                  {[['Historical VaR 99% (1d)', f.hist_var_99_usd], ['Historical VaR 95% (1d)', f.hist_var_95_usd], ['Expected shortfall 97.5%', f.es_975_usd], ['Parametric VaR 99%', f.param_var_99_usd]].map(([l, x]) => (
                    <div key={l as string} className="flex justify-between text-xs"><span className="text-[#5C646B]">{l}</span><b className="tabular-nums">{musd(x as number)}</b></div>))}
                  <div className="flex justify-between text-xs"><span className="text-[#5C646B]">VaR 99% / NAV</span><b>{pct(f.var_99_pct_nav)}</b></div>
                  <div className="flex justify-between text-xs"><span className="text-[#5C646B]">{`Backtest exceptions (${f.backtest_days}d, out-of-sample)`}</span><Pill tone={f.backtest_exceptions <= 4 ? 'ok' : 'warn'}>{`${f.backtest_exceptions} · ${f.backtest_exceptions <= 4 ? 'Green zone' : 'Amber zone'}`}</Pill></div>
                </div>
                <div className="xl:col-span-2 h-[180px]">
                  <ResponsiveContainer><BarChart data={f.pnl_distribution}><CartesianGrid stroke="#EFE8DF" vertical={false} /><XAxis dataKey="bucket" tick={{ fontSize: 9 }} tickFormatter={(x: number) => `${(x / 1e6).toFixed(1)}m`} /><YAxis tick={{ fontSize: 9 }} width={24} /><Tooltip contentStyle={{ fontSize: 11 }} labelFormatter={(x) => musd(Number(x))} />
                    <RBar dataKey="count" name="Days">{f.pnl_distribution.map((d) => <Cell key={d.bucket} fill={d.bucket <= -f.hist_var_99_usd ? C.neg : d.bucket < 0 ? C.ochre : C.eucalypt} />)}</RBar></BarChart></ResponsiveContainer>
                </div>
                <div><div className="text-[10px] uppercase tracking-wider font-semibold text-[#5C646B] mb-1.5">Component VaR</div>
                  {f.component_var.slice(0, 6).map((c) => <div key={c.ticker} className="grid grid-cols-[70px_1fr_60px] gap-2 items-center text-[11px] mb-1"><b>{c.ticker}</b><Bar value={c.component_var_usd} max={f.component_var[0].component_var_usd} tone={C.ochre} /><span className="text-right tabular-nums">{musd(c.component_var_usd, 1)}</span></div>)}</div>
              </div>
            </Card>))}
        </div>))}
      {tab === 'stress' && (
        <div className="space-y-4">
          <Card title={<span className="flex items-center gap-2">Custom shock <Feature code="RC-02">Stress testing</Feature></span>}>
            <div className="grid grid-cols-2 xl:grid-cols-5 gap-3 items-end">
              {([['equity', 'Equity %'], ['rates_bp', 'Rates (bp)'], ['credit_bp', 'Credit spread (bp)'], ['usd', 'USD %']] as const).map(([k, l]) => <Field key={k} label={l}><input className={inputCls} type="number" value={custom[k]} onChange={(e) => setCustom({ ...custom, [k]: Number(e.target.value) })} /></Field>)}
              <Btn busy={busy === 'st'} onClick={() => stress(true)}>Run scenarios</Btn>
            </div>
          </Card>
          {!sc ? <Loading /> : (
            <Card pad={false}>
              <Table rows={sc} rowKey={(x) => x.id} cols={[
                { key: 'name', label: 'Scenario', render: (x) => <b>{x.name}</b> }, { key: 'sh', label: 'Shocks', render: (x) => <span className="text-[#5C646B] text-[11px]">Eq {pct(x.equity * 100, 0, true)} · Rates {x.rates_bp > 0 ? '+' : ''}{x.rates_bp}bp · Credit {x.credit_bp > 0 ? '+' : ''}{x.credit_bp}bp · USD {pct(x.usd * 100, 0, true)}</span> },
                ...Object.keys(sc[0]?.by_fund || {}).map((f) => ({ key: f, label: short(f), align: 'right' as const, render: (x: Sc) => <Signed v={x.by_fund[f].pnl_usd}>{musd(x.by_fund[f].pnl_usd)} <span className="text-[10px]">({pct(x.by_fund[f].pct_nav, 1)})</span></Signed> })),
                { key: 't', label: 'Total', align: 'right', render: (x) => <b><Signed v={x.total_pnl_usd}>{musd(x.total_pnl_usd)}</Signed></b> }, { key: 'p', label: '% NAV', align: 'right', render: (x) => <Signed v={x.pct_nav}>{pct(x.pct_nav)}</Signed> },
              ]} />
            </Card>)}
        </div>)}
      {tab === 'sens' && (!s.data ? <Loading /> : (
        <Card title={<span className="flex items-center gap-2">Position sensitivities <Feature code="RC-02">Greeks / DV01 / CS01</Feature></span>} pad={false}>
          <Table rows={s.data} rowKey={(x) => x.fund + x.ticker} cols={[{ key: 'fund', label: 'Fund', render: (x) => short(x.fund) }, { key: 'ticker', label: 'Position', render: (x) => <b>{x.ticker}</b> }, { key: 'asset_class', label: 'Asset class' }, { key: 'mv', label: 'MV', align: 'right', render: (x) => usd(x.market_value_usd) },
            ...(['beta_adj_delta_usd', 'dv01_usd', 'cs01_usd', 'fx_delta_usd', 'vega_usd', 'gamma_usd'] as const).map((k) => ({ key: k, label: k.replace('_usd', '').replace('beta_adj_delta', 'β-delta').toUpperCase(), align: 'right' as const, render: (x: Sens) => x[k] ? <Signed v={x[k]}>{usd(x[k])}</Signed> : <span className="text-[#C9BFB2]">–</span> }))]}
            foot={<tfoot><tr className="bg-[#F7F4EF] font-bold text-[11.5px]"><td colSpan={4} className="px-2.5 py-2">Total</td>{(['beta_adj_delta_usd', 'dv01_usd', 'cs01_usd', 'fx_delta_usd', 'vega_usd', 'gamma_usd'] as const).map((k) => <td key={k} className="px-2.5 text-right tabular-nums">{usd(s.data!.reduce((a, x) => a + x[k], 0))}</td>)}</tr></tfoot>} />
        </Card>))}
    </div>
  );
}

type RegT = { '13f': { period: string; manager: string; cik: string; total_value_usd: number; rows: { issuer: string; class: string; cusip: string; value_usd: number; shares: number; discretion: string; voting_sole: number; value_thousands: number }[]; lineage: string[] };
  short_positions: { fund: string; ticker: string; name: string; short_qty: number; short_value_usd: number; pct_shares_outstanding: number; regime: string; threshold: string; reportable: boolean; due: string }[];
  form_pf: { fund: string; section: string; gav_usd: number; nav_usd: number; borrowings_usd: number; gross_leverage_x: number; commitment_leverage_x: number; top_counterparties: string[] | string; liquidity_profile: Record<string, number> | string; aifmd_annex_iv: Record<string, unknown> | string }[];
  calendar: { report: string; due: string; status: string }[] };

export function Regulatory() {
  const { data, error } = useGet<RegT>('regulatory');
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const f = data['13f'];
  const j = (v: unknown) => (typeof v === 'string' ? v : Array.isArray(v) ? v.join(', ') : Object.entries(v as Record<string, unknown>).map(([k, x]) => `${k}: ${typeof x === 'number' ? x.toLocaleString() : String(x)}`).join(' · '));
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 xl:grid-cols-4 gap-4">
        <Card className="xl:col-span-3" title={<span className="flex items-center gap-2">Form 13F-HR · {f.period} <Feature code="RC-03">Regulatory</Feature></span>} subtitle={`${f.manager} · CIK ${f.cik} · total ${musd(f.total_value_usd)}`} pad={false}>
          <Table rows={f.rows} rowKey={(r) => r.cusip} cols={[{ key: 'issuer', label: 'Name of issuer', render: (r) => <b>{r.issuer}</b> }, { key: 'class', label: 'Class' }, { key: 'cusip', label: 'CUSIP' }, { key: 'value_thousands', label: 'Value ($000)', align: 'right', render: (r) => num(r.value_thousands) }, { key: 'shares', label: 'Shares', align: 'right', render: (r) => num(r.shares) }, { key: 'discretion', label: 'Discretion' }, { key: 'voting_sole', label: 'Voting (sole)', align: 'right', render: (r) => num(r.voting_sole) }]} />
          <div className="px-3 py-2 text-[11px] text-[#5C646B] border-t border-[#EFE8DF]">Lineage: {f.lineage.join(' → ')}</div>
        </Card>
        <Card title="Reporting calendar" pad={false}>
          <Table rows={data.calendar} cols={[{ key: 'report', label: 'Report' }, { key: 'due', label: 'Due' }, { key: 's', label: '', render: (r) => <Pill>{r.status}</Pill> }]} />
        </Card>
      </div>
      <Card title="Short-position disclosure monitor" subtitle="EU SSR / UK FCA / ASIC thresholds" pad={false}>
        <Table rows={data.short_positions} rowKey={(r) => r.fund + r.ticker} cols={[{ key: 'fund', label: 'Fund', render: (r) => short(r.fund) }, { key: 'ticker', label: 'Security', render: (r) => <span><b>{r.ticker}</b> <span className="text-[#5C646B]">{r.name}</span></span> }, { key: 'q', label: 'Short qty', align: 'right', render: (r) => num(r.short_qty) }, { key: 'v', label: 'Value', align: 'right', render: (r) => usd(r.short_value_usd) }, { key: 'p', label: '% issued', align: 'right', render: (r) => pct(r.pct_shares_outstanding, 3) }, { key: 'regime', label: 'Regime' }, { key: 'threshold', label: 'Threshold' }, { key: 'r', label: '', render: (r) => <Pill tone={r.reportable ? 'bad' : 'ok'}>{r.reportable ? `Report by ${r.due}` : 'Below threshold'}</Pill> }]} />
      </Card>
      <Card title="Form PF / AIFMD Annex IV data" pad={false}>
        <Table rows={data.form_pf} rowKey={(r) => r.fund} cols={[{ key: 'fund', label: 'Fund', render: (r) => <b>{short(r.fund)}</b> }, { key: 'section', label: 'Section' }, { key: 'g', label: 'GAV', align: 'right', render: (r) => musd(r.gav_usd) }, { key: 'n', label: 'NAV', align: 'right', render: (r) => musd(r.nav_usd) }, { key: 'b', label: 'Borrowings', align: 'right', render: (r) => musd(r.borrowings_usd) }, { key: 'gl', label: 'Gross lev.', align: 'right', render: (r) => `${r.gross_leverage_x}x` }, { key: 'cl', label: 'Commit. lev.', align: 'right', render: (r) => `${r.commitment_leverage_x}x` }, { key: 'tc', label: 'Top counterparties', render: (r) => <span className="text-[11px]">{j(r.top_counterparties)}</span> }, { key: 'lp', label: 'Liquidity profile', render: (r) => <span className="text-[10.5px] text-[#5C646B]">{j(r.liquidity_profile)}</span> }]} />
      </Card>
    </div>
  );
}

type CP = { counterparty_id: string; name: string; agreement: string; gross_exposure_usd: number; pfe_addon_usd: number; collateral_posted_usd: number; cash_balance_usd: number; credit_exposure_usd: number; limit_usd: number; usage_pct: number; status: string };
type ESG = { fund: string; coverage_pct: number; weighted_rating: string; score: number; waci_tco2e_per_musd: number; sfdr: string; flags: { ticker: string; issue: string }[]; holdings: { ticker: string; rating: string; carbon: number; weight_pct: number }[] };

export function Counterparty() {
  const cp = useGet<CP[]>('risk/counterparty');
  const esg = useGet<ESG[]>('esg');
  if (cp.error) return <ErrorBox error={cp.error} />;
  if (!cp.data || !esg.data) return <Loading />;
  return (
    <div className="space-y-4">
      <Card title={<span className="flex items-center gap-2">Counterparty credit exposure vs limits <Feature code="RC-04">Counterparty limits</Feature></span>} subtitle="Exposure = net MV + PFE add-on − collateral − cash · alerts at 80% / 100%" pad={false}>
        <Table rows={cp.data} rowKey={(r) => r.counterparty_id} cols={[{ key: 'name', label: 'Counterparty', render: (r) => <b>{r.name}</b> }, { key: 'agreement', label: 'Agreement' }, { key: 'g', label: 'Gross exposure', align: 'right', render: (r) => musd(r.gross_exposure_usd) }, { key: 'pfe', label: 'PFE add-on', align: 'right', render: (r) => musd(r.pfe_addon_usd) }, { key: 'c', label: 'Collateral', align: 'right', render: (r) => musd(r.collateral_posted_usd) }, { key: 'ce', label: 'Credit exposure', align: 'right', render: (r) => <b>{musd(r.credit_exposure_usd)}</b> }, { key: 'l', label: 'Limit', align: 'right', render: (r) => musd(r.limit_usd) }, { key: 'u', label: 'Usage', render: (r) => <div className="flex items-center gap-2 w-36"><Bar value={r.usage_pct} /><span className="tabular-nums text-[11px] w-9 text-right">{pct(r.usage_pct, 0)}</span></div> }, { key: 's', label: '', render: (r) => <Pill>{r.status}</Pill> }]} />
      </Card>
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {esg.data.map((e) => (
          <Card key={e.fund} title={<span className="flex items-center gap-2">{short(e.fund)} <Feature code="RC-05">ESG</Feature></span>} actions={<Pill tone="info">{e.sfdr}</Pill>}>
            <div className="grid grid-cols-3 gap-2 text-center mb-3">
              <div className="bg-[#F7F4EF] rounded p-2"><div className="text-[10px] text-[#5C646B]">MSCI-style rating</div><div className="font-serif-bj text-lg font-bold">{e.weighted_rating}</div></div>
              <div className="bg-[#F7F4EF] rounded p-2"><div className="text-[10px] text-[#5C646B]">WACI tCO₂e/$m</div><div className="font-serif-bj text-lg font-bold">{e.waci_tco2e_per_musd}</div></div>
              <div className="bg-[#F7F4EF] rounded p-2"><div className="text-[10px] text-[#5C646B]">Coverage</div><div className="font-serif-bj text-lg font-bold">{pct(e.coverage_pct, 0)}</div></div>
            </div>
            <Table rows={e.holdings} rowKey={(h) => h.ticker} cols={[{ key: 'ticker', label: 'Holding', render: (h) => <b>{h.ticker}</b> }, { key: 'rating', label: 'Rating', render: (h) => <Pill tone={['AAA', 'AA', 'A'].includes(h.rating) ? 'ok' : ['B', 'CCC'].includes(h.rating) ? 'bad' : 'neutral'}>{h.rating}</Pill> }, { key: 'carbon', label: 'Carbon', align: 'right' }, { key: 'w', label: 'Weight', align: 'right', render: (h) => pct(h.weight_pct, 1) }]} />
            {e.flags.length > 0 && <div className="mt-2 space-y-1">{e.flags.map((fl) => <div key={fl.ticker + fl.issue} className="text-[11px] text-[#B42318]">⚑ <b>{fl.ticker}</b> — {fl.issue}</div>)}</div>}
          </Card>))}
      </div>
    </div>
  );
}
