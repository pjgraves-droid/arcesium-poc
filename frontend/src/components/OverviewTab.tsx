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

  if (error) return <div className="p-6 text-[#DA291C] text-sm">Failed to load overview: {error}</div>;
  if (!data) return <div className="p-6 text-[#5C646B] text-sm">Loading operational snapshot...</div>;

  const { kpis } = data;
  // Barrenjoey chart palette: Ochre, Surf, Eucalypt, Earth
  const barColors = ['#D58A5D', '#7E98AB', '#7F9B88', '#B06C49'];

  return (
    <div className="space-y-6">
      {/* KPI Strip */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-4">
        <div className="bg-white border border-[#E0D2C0] rounded-md p-4">
          <div className="flex items-center justify-between text-[11px] font-semibold tracking-wider text-[#5C646B]">
            <span>TOTAL PLATFORM NAV</span>
            <Wallet className="w-4 h-4 text-[#B06C49]" />
          </div>
          <div className="mt-2 font-serif-bj text-2xl font-bold text-[#2A3037] tabular-nums">
            {fmtCompactUsd(kpis.total_nav_usd)}
          </div>
          <div className="mt-1 text-xs text-[#5C646B] tabular-nums">
            MV {fmtCompactUsd(kpis.gross_market_value_usd)} · Cash {fmtCompactUsd(kpis.cash_balance_usd)}
          </div>
        </div>

        <div className="bg-white border border-[#E0D2C0] rounded-md p-4">
          <div className="flex items-center justify-between text-[11px] font-semibold tracking-wider text-[#5C646B]">
            <span>DAILY P&L (T+0)</span>
            <TrendingUp className="w-4 h-4 text-[#00883C]" />
          </div>
          <div
            className={`mt-2 font-serif-bj text-2xl font-bold tabular-nums ${
              kpis.daily_pnl_usd >= 0 ? 'text-[#00883C]' : 'text-[#DA291C]'
            }`}
          >
            {fmtCompactUsd(kpis.daily_pnl_usd, true)}
          </div>
          <div className="mt-1 text-xs text-[#5C646B] tabular-nums">
            {kpis.daily_pnl_pct >= 0 ? '+' : ''}
            {kpis.daily_pnl_pct}% intraday · Unrealized {fmtCompactUsd(kpis.unrealized_pnl_usd, true)}
          </div>
        </div>

        <button
          onClick={() => onNavigate('reconciliations')}
          className="text-left bg-white border border-[#E0D2C0] hover:border-[#B06C49] rounded-md p-4 transition"
        >
          <div className="flex items-center justify-between text-[11px] font-semibold tracking-wider text-[#5C646B]">
            <span>RECON MATCH RATE</span>
            <AlertTriangle className={`w-4 h-4 ${kpis.open_breaks > 0 ? 'text-[#CB9B45]' : 'text-[#00883C]'}`} />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="font-serif-bj text-2xl font-bold text-[#2A3037] tabular-nums">{kpis.match_rate_pct}%</span>
            <span className="text-[11px] font-semibold text-[#2A3037] bg-[#EFE8DF] border border-[#E0D2C0] px-1.5 py-0.5 rounded">
              {kpis.open_breaks} open
            </span>
          </div>
          <div className="mt-1 text-xs text-[#B06C49] font-medium flex items-center gap-1">
            {kpis.critical_breaks} critical blocking NAV <ArrowUpRight className="w-3 h-3" />
          </div>
        </button>

        <button
          onClick={() => onNavigate('treasury')}
          className="text-left bg-white border border-[#E0D2C0] hover:border-[#B06C49] rounded-md p-4 transition"
        >
          <div className="flex items-center justify-between text-[11px] font-semibold tracking-wider text-[#5C646B]">
            <span>CREDIT UTILIZATION</span>
            <Landmark className="w-4 h-4 text-[#7E98AB]" />
          </div>
          <div className="mt-2 font-serif-bj text-2xl font-bold text-[#2A3037] tabular-nums">
            {kpis.credit_utilization_pct}%
          </div>
          <div className="mt-1 text-xs text-[#5C646B] tabular-nums">
            Collateral posted {fmtCompactUsd(kpis.collateral_posted_usd)}
          </div>
        </button>

        <button
          onClick={() => onNavigate('datastack')}
          className="text-left bg-white border border-[#E0D2C0] hover:border-[#B06C49] rounded-md p-4 transition"
        >
          <div className="flex items-center justify-between text-[11px] font-semibold tracking-wider text-[#5C646B]">
            <span>DATA QUALITY GATE</span>
            <ShieldCheck className="w-4 h-4 text-[#7F9B88]" />
          </div>
          <div className="mt-2 font-serif-bj text-2xl font-bold text-[#2A3037] tabular-nums">
            {kpis.dq_score_pct}%
          </div>
          <div className="mt-1 text-xs text-[#5C646B]">Automated Financial Data Stack rules</div>
        </button>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 bg-white border border-[#E0D2C0] rounded-md p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="font-serif-bj text-base font-bold text-[#B06C49]">Gross Exposure by Asset Class</h2>
              <p className="text-xs text-[#5C646B]">Multi-asset unified book across Equities, Fixed Income, Derivatives, and Private Credit</p>
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.asset_breakdown} margin={{ top: 8, right: 16, left: 8, bottom: 8 }}>
                <XAxis dataKey="asset_class" tick={{ fontSize: 12, fill: '#2A3037' }} stroke="#E0D2C0" />
                <YAxis
                  tickFormatter={(v) => `$${(v / 1_000_000).toFixed(0)}M`}
                  tick={{ fontSize: 12, fill: '#5C646B' }}
                  stroke="#E0D2C0"
                />
                <Tooltip
                  formatter={(value: unknown) => [fmtUsd(Number(value)), 'Market Value']}
                  contentStyle={{ borderRadius: 6, borderColor: '#E0D2C0', fontSize: 12, backgroundColor: '#FFFFFF' }}
                />
                <Bar dataKey="market_value_usd" radius={[4, 4, 0, 0]} maxBarSize={68} isAnimationActive={false}>
                  {data.asset_breakdown.map((_, idx) => (
                    <Cell key={idx} fill={barColors[idx % barColors.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white border border-[#E0D2C0] rounded-md p-5">
          <h2 className="font-serif-bj text-base font-bold text-[#B06C49]">Fund P&L Summary</h2>
          <p className="text-xs text-[#5C646B] mb-4">Live intraday & unrealized attribution</p>
          <div className="space-y-3">
            {data.fund_breakdown.map((f) => (
              <div key={f.fund} className="p-3.5 rounded-md bg-[#F7F4EF] border border-[#E0D2C0]">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-[#2A3037]">{f.fund}</span>
                  <span className="text-xs font-semibold text-[#333F48] tabular-nums">
                    {fmtCompactUsd(f.market_value_usd)}
                  </span>
                </div>
                <div className="mt-2 flex items-center justify-between text-xs tabular-nums">
                  <span className={f.daily_pnl_usd >= 0 ? 'text-[#00883C] font-semibold' : 'text-[#DA291C] font-semibold'}>
                    Daily: {fmtCompactUsd(f.daily_pnl_usd, true)}
                  </span>
                  <span className="text-[#5C646B]">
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
        <div className="bg-white border border-[#E0D2C0] rounded-md p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="font-serif-bj text-base font-bold text-[#B06C49]">Prime Broker & Custodian Exposure</h2>
              <p className="text-xs text-[#5C646B]">Gross holdings vs. master credit limits</p>
            </div>
            <button
              onClick={() => onNavigate('treasury')}
              className="text-xs font-semibold text-[#333F48] hover:text-[#B06C49] underline underline-offset-2"
            >
              Open Treasury →
            </button>
          </div>
          <div className="space-y-4">
            {data.counterparty_exposure.map((cp) => (
              <div key={cp.counterparty_id}>
                <div className="flex items-center justify-between text-xs mb-1.5">
                  <span className="font-semibold text-[#2A3037]">
                    {cp.counterparty_name}{' '}
                    <span className="text-[#8C8C8C] font-normal">({cp.counterparty_id})</span>
                  </span>
                  <span className="tabular-nums text-[#5C646B]">
                    {fmtCompactUsd(cp.gross_exposure_usd)} / {fmtCompactUsd(cp.credit_limit_usd)} ({cp.utilization_pct}%)
                  </span>
                </div>
                <div className="w-full h-2 bg-[#EFE8DF] rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full ${
                      cp.utilization_pct > 70 ? 'bg-[#CB9B45]' : 'bg-[#D58A5D]'
                    }`}
                    style={{ width: `${Math.min(cp.utilization_pct, 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white border border-[#E0D2C0] rounded-md p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="font-serif-bj text-base font-bold text-[#B06C49]">Immutable Operations Audit Trail</h2>
              <p className="text-xs text-[#5C646B]">Reconciliation runs, overrides, feed ingests, and treasury transfers</p>
            </div>
            <Clock className="w-4 h-4 text-[#8C8C8C]" />
          </div>
          <div className="space-y-2.5 max-h-60 overflow-y-auto pr-1">
            {data.recent_audit.map((ev) => (
              <div key={ev.audit_id} className="text-xs border-l-2 border-[#D58A5D] pl-3 py-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-[#2A3037]">
                    {ev.action} · <span className="text-[#B06C49]">{ev.entity_id}</span>
                  </span>
                  <span className="text-[#8C8C8C] tabular-nums">{ev.created_at.slice(11, 19)} UTC</span>
                </div>
                <div className="text-[#5C646B] mt-0.5">{ev.details}</div>
                <div className="text-[#8C8C8C] mt-0.5">Actor: {ev.actor}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
