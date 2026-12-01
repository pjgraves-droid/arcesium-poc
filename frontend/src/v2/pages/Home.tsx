import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { AlertTriangle, ArrowRight, Banknote, ClipboardCheck, Gauge, ShieldAlert } from 'lucide-react';
import { musd, pct, short, useApp, useGet } from '../lib';
import { Bar, C, Card, ErrorBox, Kpi, Loading, Pill, SERIES, Table } from '../ui';

type FundStat = { fund: string; mtd_pct: number; qtd_pct: number; ytd_pct: number; ann_vol_pct: number; sharpe: number; max_drawdown_pct: number; irr_pct: number; nav_usd: number };
type HomeT = {
  funds: FundStat[]; total_nav_usd: number; nav_series: Record<string, number | string>[];
  exceptions: { active: number; sla_breached: number; at_risk: number; aging: Record<string, number>; by_category: Record<string, number> };
  compliance: { rule_id: string; name: string; fund: string; status: string; metric: number; threshold: number; unit: string; detail: string }[];
  cash: { opening_usd: number; min_projected_usd: number; sweepable_usd: number; sweep_pickup_usd_pa: number };
  var: { fund: string; hist_var_99_usd: number; var_99_pct_nav: number }[];
  approvals_pending: number; close: { fund: string; complete: number; total: number; ready: boolean }[];
  settlement: { by_status: Record<string, { count: number; notional_usd: number }>; confirms: Record<string, number> };
};

export function Home() {
  const { navigate } = useApp();
  const { data, error } = useGet<HomeT>('home');
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading label="Building positions, NAV and risk from 86 trades" />;
  const ytd = data.funds.reduce((a, f) => a + f.ytd_pct * f.nav_usd, 0) / data.total_nav_usd;
  const varTot = data.var.reduce((a, v) => a + v.hist_var_99_usd, 0);
  const breaches = data.compliance.filter((c) => c.status === 'Breach').length;
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 xl:grid-cols-6 gap-3">
        <Kpi label="Firm NAV" value={musd(data.total_nav_usd)} sub={`${data.funds.length} funds · ledger-derived`} />
        <Kpi label="YTD (NAV-weighted)" value={pct(ytd, 2, true)} tone={ytd >= 0 ? 'pos' : 'neg'} sub="Net of fees & accruals" />
        <Kpi label="1-day VaR 99%" value={musd(varTot)} sub={`${pct((varTot / data.total_nav_usd) * 100)} of NAV · historical`} />
        <Kpi label="Active exceptions" value={data.exceptions.active} tone={data.exceptions.sla_breached ? 'warn' : undefined} sub={`${data.exceptions.sla_breached} past SLA · ${data.exceptions.at_risk} at risk`} />
        <Kpi label="Compliance" value={breaches ? `${breaches} breach${breaches > 1 ? 'es' : ''}` : 'Clear'} tone={breaches ? 'neg' : 'pos'} sub={`${data.compliance.length - breaches} warnings`} />
        <Kpi label="Sweepable cash" value={musd(data.cash.sweepable_usd)} sub={`+${musd(data.cash.sweep_pickup_usd_pa)}/yr in MMF`} tone="pos" />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card className="xl:col-span-2" title="NAV by fund — daily, from the event-driven ledger" subtitle="Trades → lots → accruals → GL → NAV → investor allocations">
          <div className="h-[250px]">
            <ResponsiveContainer>
              <AreaChart data={data.nav_series}>
                <CartesianGrid stroke="#EFE8DF" vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 10 }} tickFormatter={(d: string) => d.slice(5)} minTickGap={40} />
                <YAxis tick={{ fontSize: 10 }} tickFormatter={(v: number) => `${(v / 1e6).toFixed(0)}m`} width={44} />
                <Tooltip formatter={(v) => musd(Number(v))} labelStyle={{ fontSize: 11 }} contentStyle={{ fontSize: 11 }} />
                {data.funds.map((f, i) => (
                  <Area key={f.fund} type="monotone" dataKey={f.fund} name={short(f.fund)} stackId="1" stroke={SERIES[i]} fill={SERIES[i]} fillOpacity={0.55} />
                ))}
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="Month-end close readiness" subtitle="Period 30 Nov 2026" actions={<button onClick={() => navigate('close')} className="text-[11px] font-semibold text-[#B06C49] flex items-center gap-1">Open close <ArrowRight className="w-3 h-3" /></button>}>
          <div className="space-y-3">
            {data.close.map((c) => (
              <div key={c.fund}>
                <div className="flex justify-between text-xs mb-1"><span className="font-semibold">{short(c.fund)}</span><span className="tabular-nums text-[#5C646B]">{c.complete}/{c.total} checks {c.ready ? <Pill>Ready</Pill> : null}</span></div>
                <Bar value={c.complete} max={c.total} tone={c.ready ? C.pos : C.ochre} />
              </div>
            ))}
            <div className="pt-2 border-t border-[#EFE8DF] grid grid-cols-2 gap-2 text-[11px]">
              <button onClick={() => navigate('approvals')} className="text-left p-2 rounded bg-[#F7F4EF] hover:bg-[#EFE8DF]"><div className="text-[#5C646B]">Pending approvals</div><div className="text-lg font-semibold font-serif-bj">{data.approvals_pending}</div></button>
              <button onClick={() => navigate('settlements')} className="text-left p-2 rounded bg-[#F7F4EF] hover:bg-[#EFE8DF]"><div className="text-[#5C646B]">Failed settlements</div><div className="text-lg font-semibold font-serif-bj text-[#DA291C]">{data.settlement.by_status.Failed?.count || 0}</div></button>
            </div>
          </div>
        </Card>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card title="Fund performance" pad={false}>
          <Table rows={data.funds} rowKey={(r) => r.fund} cols={[
            { key: 'fund', label: 'Fund', render: (r) => <span className="font-semibold">{short(r.fund)}</span> },
            { key: 'nav', label: 'NAV', align: 'right', render: (r) => musd(r.nav_usd) },
            { key: 'mtd', label: 'MTD', align: 'right', render: (r) => pct(r.mtd_pct, 2, true) },
            { key: 'ytd', label: 'YTD', align: 'right', render: (r) => <span className={r.ytd_pct >= 0 ? 'text-[#00883C]' : 'text-[#DA291C]'}>{pct(r.ytd_pct, 2, true)}</span> },
            { key: 'sh', label: 'Sharpe', align: 'right', render: (r) => r.sharpe.toFixed(2) },
          ]} />
          <div className="px-3 py-2 text-right"><button onClick={() => navigate('performance')} className="text-[11px] font-semibold text-[#B06C49]">Attribution →</button></div>
        </Card>
        <Card title={<span className="flex items-center gap-1.5"><ShieldAlert className="w-3.5 h-3.5 text-[#B06C49]" />Compliance monitor</span>} pad={false}>
          <Table rows={data.compliance} rowKey={(r) => r.rule_id + r.fund} onRow={() => navigate('compliance')} cols={[
            { key: 'rule', label: 'Rule', render: (r) => <span><b>{r.rule_id}</b> {r.name}</span> },
            { key: 'fund', label: 'Fund', render: (r) => short(r.fund) },
            { key: 'm', label: 'Value', align: 'right', render: (r) => `${r.metric}${r.unit}` },
            { key: 's', label: '', render: (r) => <Pill>{r.status}</Pill> },
          ]} />
        </Card>
        <Card title={<span className="flex items-center gap-1.5"><AlertTriangle className="w-3.5 h-3.5 text-[#B06C49]" />Exceptions by category</span>} actions={<button onClick={() => navigate('exceptions')} className="text-[11px] font-semibold text-[#B06C49]">Workbench →</button>}>
          <div className="space-y-2">
            {Object.entries(data.exceptions.by_category).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
              <div key={k} className="grid grid-cols-[130px_1fr_24px] items-center gap-2 text-xs">
                <span className="truncate">{k}</span><Bar value={v} max={Math.max(...Object.values(data.exceptions.by_category))} tone={C.surf} /><span className="text-right tabular-nums font-semibold">{v}</span>
              </div>
            ))}
          </div>
          <div className="mt-3 pt-3 border-t border-[#EFE8DF] flex gap-1.5 text-[10px]">
            {Object.entries(data.exceptions.aging).map(([k, v]) => (
              <div key={k} className="flex-1 text-center rounded bg-[#F7F4EF] py-1.5"><div className="text-[#5C646B]">{k}</div><div className="font-bold text-sm tabular-nums">{v}</div></div>
            ))}
          </div>
        </Card>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {[
          { icon: ClipboardCheck, t: 'Close the month', d: 'Process the BHP dividend and watch the shadow NAV tie out to Citco', p: 'close' },
          { icon: Banknote, t: 'Treasury cockpit', d: `Sweep ${musd(data.cash.sweepable_usd)} idle cash with four-eyes approval`, p: 'cash' },
          { icon: Gauge, t: 'Stress the book', d: 'Equity crash, rates shock, gilt crisis replay and custom shocks', p: 'risk' },
        ].map((x) => (
          <button key={x.p} onClick={() => navigate(x.p)} className="text-left p-4 rounded-lg border border-[#E0D2C0] bg-white hover:border-[#D58A5D] hover:shadow-sm transition group">
            <x.icon className="w-5 h-5 text-[#D58A5D]" />
            <div className="mt-2 text-sm font-semibold font-serif-bj">{x.t}</div>
            <div className="text-[11px] text-[#5C646B] mt-0.5">{x.d}</div>
          </button>
        ))}
      </div>
    </div>
  );
}
