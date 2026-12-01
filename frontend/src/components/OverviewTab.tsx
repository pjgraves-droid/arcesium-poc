import { useEffect, useState } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts';
import {
  TrendingUp,
  AlertTriangle,
  ShieldCheck,
  Landmark,
  Wallet,
  Clock,
  ArrowUpRight,
} from 'lucide-react';
import { apiGet, fmtCompactUsd, fmtUsd } from '../api';

interface OverviewData {
  kpis: {
    total_nav_usd: number;
    gross_market_value_usd: number;
    cash_balance_usd: number;
    daily_pnl_usd: number;
    daily_pnl_pct: number;
    unrealized_pnl_usd: number;
    open_breaks: number;
    critical_breaks: number;
    match_rate_pct: number;
    dq_score_pct: number;
    collateral_posted_usd: number;
    credit_utilization_pct: number;
  };
  asset_breakdown: Array<{
    asset_class: string;
    market_value_usd: number;
    daily_pnl_usd: number;
    positions: number;
  }>;
  fund_breakdown: Array<{
    fund: string;
    market_value_usd: number;
    daily_pnl_usd: number;
    total_pnl_usd: number;
  }>;
  counterparty_exposure: Array<{
    counterparty_id: string;
    counterparty_name: string;
    gross_exposure_usd: number;
    cash_balance_usd: number;
    credit_limit_usd: number;
    utilization_pct: number;
  }>;
  recent_audit: Array<{
    audit_id: number;
    entity_type: string;
    entity_id: string;
    action: string;
    actor: string;
    details: string;
    created_at: string;
  }>;
}

export function OverviewTab({ onNavigate }: { onNavigate: (tab: string) => void }) {
  const [data, setData] = useState<OverviewData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<OverviewData>('/api/overview').then(setData).catch((e) => setError(e.message));
  }, []);

  if (error) return <div className="p-6 text-red-600 text-sm">Failed to load overview: {error}</div>;
  if (!data) return <div className="p-6 text-slate-500 text-sm">Loading operational snapshot...</div>;

  const { kpis } = data;
  const barColors = ['#0f766e', '#1d4ed8', '#6366f1', '#b45309'];

  return (
    <div className="space-y-6">
      {/* KPI Strip */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-4">
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>TOTAL PLATFORM NAV</span>
            <Wallet className="w-4 h-4 text-teal-600" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-slate-900 tabular-nums">
            {fmtCompactUsd(kpis.total_nav_usd)}
          </div>
          <div className="mt-1 text-xs text-slate-500 tabular-nums">
            MV {fmtCompactUsd(kpis.gross_market_value_usd)} · Cash {fmtCompactUsd(kpis.cash_balance_usd)}
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>DAILY P&L (T+0)</span>
            <TrendingUp className="w-4 h-4 text-emerald-600" />
          </div>
          <div
            className={`mt-2 text-2xl font-semibold tabular-nums ${
              kpis.daily_pnl_usd >= 0 ? 'text-emerald-700' : 'text-rose-700'
            }`}
          >
            {fmtCompactUsd(kpis.daily_pnl_usd, true)}
          </div>
          <div className="mt-1 text-xs text-slate-500 tabular-nums">
            {kpis.daily_pnl_pct >= 0 ? '+' : ''}
            {kpis.daily_pnl_pct}% intraday · Unrealized {fmtCompactUsd(kpis.unrealized_pnl_usd, true)}
          </div>
        </div>

        <button
          onClick={() => onNavigate('reconciliations')}
          className="text-left bg-white border border-slate-200 hover:border-teal-400 rounded-xl p-4 shadow-xs transition"
        >
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>RECON MATCH RATE</span>
            <AlertTriangle className={`w-4 h-4 ${kpis.open_breaks > 0 ? 'text-amber-500' : 'text-emerald-600'}`} />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-semibold text-slate-900 tabular-nums">{kpis.match_rate_pct}%</span>
            <span className="text-xs font-medium text-amber-700 bg-amber-50 px-1.5 py-0.5 rounded">
              {kpis.open_breaks} open
            </span>
          </div>
          <div className="mt-1 text-xs text-slate-500 flex items-center gap-1">
            {kpis.critical_breaks} critical blocking NAV <ArrowUpRight className="w-3 h-3" />
          </div>
        </button>

        <button
          onClick={() => onNavigate('treasury')}
          className="text-left bg-white border border-slate-200 hover:border-teal-400 rounded-xl p-4 shadow-xs transition"
        >
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>CREDIT UTILIZATION</span>
            <Landmark className="w-4 h-4 text-blue-600" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-slate-900 tabular-nums">
            {kpis.credit_utilization_pct}%
          </div>
          <div className="mt-1 text-xs text-slate-500 tabular-nums">
            Collateral posted {fmtCompactUsd(kpis.collateral_posted_usd)}
          </div>
        </button>

        <button
          onClick={() => onNavigate('datastack')}
          className="text-left bg-white border border-slate-200 hover:border-teal-400 rounded-xl p-4 shadow-xs transition"
        >
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>DATA QUALITY GATE</span>
            <ShieldCheck className="w-4 h-4 text-teal-600" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-slate-900 tabular-nums">
            {kpis.dq_score_pct}%
          </div>
          <div className="mt-1 text-xs text-slate-500">Automated Financial Data Stack rules</div>
        </button>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Gross Exposure by Asset Class</h2>
              <p className="text-xs text-slate-500">Multi-asset unified book across Equities, Fixed Income, Derivatives, and Private Credit</p>
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.asset_breakdown} margin={{ top: 8, right: 16, left: 8, bottom: 8 }}>
                <XAxis dataKey="asset_class" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis
                  tickFormatter={(v) => `$${(v / 1_000_000).toFixed(0)}M`}
                  tick={{ fontSize: 12, fill: '#475569' }}
                />
                <Tooltip
                  formatter={(value: unknown) => [fmtUsd(Number(value)), 'Market Value']}
                  contentStyle={{ borderRadius: 8, borderColor: '#e2e8f0', fontSize: 12 }}
                />
                <Bar dataKey="market_value_usd" radius={[6, 6, 0, 0]} maxBarSize={68} isAnimationActive={false}>
                  {data.asset_breakdown.map((_, idx) => (
                    <Cell key={idx} fill={barColors[idx % barColors.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
          <h2 className="text-sm font-semibold text-slate-900">Fund P&L Summary</h2>
          <p className="text-xs text-slate-500 mb-4">Live intraday & unrealized attribution</p>
          <div className="space-y-3">
            {data.fund_breakdown.map((f) => (
              <div key={f.fund} className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-slate-900">{f.fund}</span>
                  <span className="text-xs font-medium text-slate-500 tabular-nums">
                    {fmtCompactUsd(f.market_value_usd)}
                  </span>
                </div>
                <div className="mt-2 flex items-center justify-between text-xs tabular-nums">
                  <span className={f.daily_pnl_usd >= 0 ? 'text-emerald-700 font-medium' : 'text-rose-700 font-medium'}>
                    Daily: {fmtCompactUsd(f.daily_pnl_usd, true)}
                  </span>
                  <span className="text-slate-600">
                    Unrealized: {fmtCompactUsd(f.total_pnl_usd, true)}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Counterparty Exposure + Audit Feed */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Prime Broker & Custodian Exposure</h2>
              <p className="text-xs text-slate-500">Gross holdings vs. master credit limits</p>
            </div>
            <button
              onClick={() => onNavigate('treasury')}
              className="text-xs font-medium text-teal-700 hover:text-teal-800"
            >
              Open Treasury →
            </button>
          </div>
          <div className="space-y-3.5">
            {data.counterparty_exposure.map((cp) => (
              <div key={cp.counterparty_id}>
                <div className="flex items-center justify-between text-xs mb-1">
                  <span className="font-medium text-slate-800">
                    {cp.counterparty_name}{' '}
                    <span className="text-slate-400 font-normal">({cp.counterparty_id})</span>
                  </span>
                  <span className="tabular-nums text-slate-600">
                    {fmtCompactUsd(cp.gross_exposure_usd)} / {fmtCompactUsd(cp.credit_limit_usd)} ({cp.utilization_pct}%)
                  </span>
                </div>
                <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full ${
                      cp.utilization_pct > 70 ? 'bg-amber-500' : 'bg-teal-600'
                    }`}
                    style={{ width: `${Math.min(cp.utilization_pct, 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Immutable Operations Audit Trail</h2>
              <p className="text-xs text-slate-500">Reconciliation runs, overrides, feed ingests, and treasury transfers</p>
            </div>
            <Clock className="w-4 h-4 text-slate-400" />
          </div>
          <div className="space-y-2.5 max-h-60 overflow-y-auto pr-1">
            {data.recent_audit.map((ev) => (
              <div key={ev.audit_id} className="text-xs border-l-2 border-teal-500 pl-3 py-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-800">
                    {ev.action} · <span className="text-teal-700">{ev.entity_id}</span>
                  </span>
                  <span className="text-slate-400 tabular-nums">{ev.created_at.slice(11, 19)} UTC</span>
                </div>
                <div className="text-slate-600 mt-0.5">{ev.details}</div>
                <div className="text-slate-400 mt-0.5">Actor: {ev.actor}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
