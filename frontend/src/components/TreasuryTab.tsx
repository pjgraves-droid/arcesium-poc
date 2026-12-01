import { useEffect, useState } from 'react';
import { ArrowRight, Calculator, CheckCircle2, Sparkles } from 'lucide-react';
import { apiGet, apiPost, fmtCompactUsd, fmtUsd } from '../api';

interface Agreement {
  counterparty_id: string;
  counterparty_name: string;
  agreement_type: string;
  base_rate_name: string;
  base_rate_bps: number;
  equity_spread_bps: number;
  credit_spread_bps: number;
  deriv_spread_bps: number;
  equity_margin_pct: number;
  credit_margin_pct: number;
  deriv_margin_pct: number;
  cash_balance_usd: number;
  credit_limit_usd: number;
  collateral_posted_usd: number;
  gross_exposure_usd: number;
  margin_req_usd: number;
  excess_collateral_usd: number;
  annual_financing_usd: number;
  position_count: number;
  utilization_pct: number;
}

interface Opportunity {
  position_id: string;
  ticker: string;
  asset_class: string;
  market_value_usd: number;
  from_counterparty: string;
  to_counterparty: string;
  current_bps: number;
  target_bps: number;
  bps_saving: number;
  annual_saving_usd: number;
  margin_delta_usd: number;
}

interface SimResult {
  position_id: string;
  ticker: string;
  asset_class: string;
  market_value_usd: number;
  from_counterparty: string;
  to_counterparty: string;
  current_bps: number;
  target_bps: number;
  current_annual_cost_usd: number;
  target_annual_cost_usd: number;
  annual_saving_usd: number;
  current_margin_usd: number;
  target_margin_usd: number;
  margin_release_usd: number;
  applied: boolean;
}

interface PositionLite {
  position_id: string;
  ticker: string;
  counterparty_id: string;
  asset_class: string;
  market_value_usd: number;
}

export function TreasuryTab({ onOpenCopilot }: { onOpenCopilot: (prompt: string) => void }) {
  const [data, setData] = useState<{
    agreements: Agreement[];
    opportunities: Opportunity[];
    total_annual_financing_usd: number;
    total_potential_savings_usd: number;
    total_margin_req_usd: number;
    total_cash_usd: number;
  } | null>(null);
  const [positions, setPositions] = useState<PositionLite[]>([]);
  const [simPosId, setSimPosId] = useState('');
  const [simTargetCp, setSimTargetCp] = useState('MS-PB');
  const [simResult, setSimResult] = useState<SimResult | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const load = () => {
    apiGet<NonNullable<typeof data>>('/api/treasury/overview').then(setData);
    apiGet<{ items: PositionLite[] }>('/api/positions?page_size=50').then((res) => {
      setPositions(res.items);
      if (!simPosId && res.items.length > 0) setSimPosId(res.items[0].position_id);
    });
  };

  useEffect(() => {
    load();
  }, []);

  const runSim = async (posId: string, targetCp: string, applyTransfer = false) => {
    const res = await apiPost<SimResult>('/api/treasury/simulate', {
      position_id: posId,
      target_counterparty_id: targetCp,
      apply_transfer: applyTransfer,
    });
    setSimResult(res);
    if (applyTransfer) {
      setBanner(
        `Executed transfer of ${res.ticker} from ${res.from_counterparty} to ${res.to_counterparty} (${fmtUsd(res.annual_saving_usd)}/yr savings).`
      );
      load();
      setTimeout(() => setBanner(null), 4500);
    }
  };

  if (!data) return <div className="p-6 text-slate-500 text-sm">Loading Treasury & Margin engine...</div>;

  return (
    <div className="space-y-6">
      {banner && (
        <div className="bg-emerald-900 text-emerald-50 text-xs px-4 py-2.5 rounded-lg flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{banner}</span>
        </div>
      )}

      {/* Top KPIs */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <div className="text-[11px] uppercase text-slate-500">Annualized Financing Cost</div>
          <div className="text-2xl font-semibold text-slate-900 tabular-nums mt-1">
            {fmtCompactUsd(data.total_annual_financing_usd)}
          </div>
        </div>
        <div className="bg-white border border-emerald-200 bg-emerald-50/40 rounded-xl p-4">
          <div className="text-[11px] uppercase text-emerald-800">Identified PB Optimization Savings</div>
          <div className="text-2xl font-semibold text-emerald-700 tabular-nums mt-1">
            {fmtUsd(data.total_potential_savings_usd)}/yr
          </div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <div className="text-[11px] uppercase text-slate-500">Total Margin Required</div>
          <div className="text-2xl font-semibold text-slate-900 tabular-nums mt-1">
            {fmtCompactUsd(data.total_margin_req_usd)}
          </div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <div className="text-[11px] uppercase text-slate-500">Total Free Cash Liquidity</div>
          <div className="text-2xl font-semibold text-slate-900 tabular-nums mt-1">
            {fmtCompactUsd(data.total_cash_usd)}
          </div>
        </div>
      </div>

      {/* What-If Simulator */}
      <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
              <Calculator className="w-4 h-4 text-teal-700" />
              What-If Margin & Financing Reallocation Simulator
            </h2>
            <p className="text-xs text-slate-500">
              Simulate moving any position across Prime Brokers to compare SOFR spreads, margin haircuts, and annual funding impact.
            </p>
          </div>
          <button
            onClick={() => onOpenCopilot('Where can we save the most on prime broker financing costs right now?')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-indigo-50 text-indigo-700 hover:bg-indigo-100 border border-indigo-200 rounded-lg"
          >
            <Sparkles className="w-3.5 h-3.5" />
            Ask Treasury Copilot
          </button>
        </div>

        <div className="flex flex-wrap items-end gap-3">
          <div className="flex-1 min-w-56">
            <label className="block text-xs font-medium text-slate-600 mb-1">Select Position</label>
            <select
              value={simPosId}
              onChange={(e) => setSimPosId(e.target.value)}
              className="w-full px-3 py-2 text-xs bg-white border border-slate-300 rounded-lg"
            >
              {positions.map((p) => (
                <option key={p.position_id} value={p.position_id}>
                  {p.ticker} ({p.position_id}) — {p.counterparty_id} · {fmtCompactUsd(p.market_value_usd)}
                </option>
              ))}
            </select>
          </div>
          <div className="w-56">
            <label className="block text-xs font-medium text-slate-600 mb-1">Target Prime Broker</label>
            <select
              value={simTargetCp}
              onChange={(e) => setSimTargetCp(e.target.value)}
              className="w-full px-3 py-2 text-xs bg-white border border-slate-300 rounded-lg"
            >
              {data.agreements.map((a) => (
                <option key={a.counterparty_id} value={a.counterparty_id}>
                  {a.counterparty_name} ({a.counterparty_id})
                </option>
              ))}
            </select>
          </div>
          <button
            onClick={() => runSim(simPosId, simTargetCp, false)}
            className="px-4 py-2 text-xs font-medium bg-slate-900 hover:bg-slate-800 text-white rounded-lg"
          >
            Run Simulation
          </button>
          {simResult && simResult.from_counterparty !== simResult.to_counterparty && (
            <button
              onClick={() => runSim(simResult.position_id, simResult.to_counterparty, true)}
              className="px-4 py-2 text-xs font-medium bg-teal-700 hover:bg-teal-800 text-white rounded-lg"
            >
              Execute Live Transfer
            </button>
          )}
        </div>

        {simResult && (
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3 bg-slate-50 border border-slate-200 rounded-lg p-3.5 text-xs">
            <div>
              <div className="text-slate-500">Route</div>
              <div className="font-semibold text-slate-900 mt-0.5 flex items-center gap-1">
                {simResult.from_counterparty} <ArrowRight className="w-3 h-3" /> {simResult.to_counterparty}
              </div>
              <div className="text-[11px] text-slate-500">{simResult.ticker} ({fmtCompactUsd(simResult.market_value_usd)})</div>
            </div>
            <div>
              <div className="text-slate-500">Financing Rate</div>
              <div className="font-semibold text-slate-900 mt-0.5 tabular-nums">
                {simResult.current_bps} bps → {simResult.target_bps} bps
              </div>
            </div>
            <div>
              <div className="text-slate-500">Annualized Cost Impact</div>
              <div
                className={`font-semibold mt-0.5 tabular-nums ${
                  simResult.annual_saving_usd >= 0 ? 'text-emerald-700' : 'text-rose-700'
                }`}
              >
                {simResult.annual_saving_usd >= 0 ? 'Saves ' : 'Costs '}
                {fmtUsd(Math.abs(simResult.annual_saving_usd))}/yr
              </div>
            </div>
            <div>
              <div className="text-slate-500">Margin Release / (Increase)</div>
              <div
                className={`font-semibold mt-0.5 tabular-nums ${
                  simResult.margin_release_usd >= 0 ? 'text-emerald-700' : 'text-amber-700'
                }`}
              >
                {fmtUsd(simResult.margin_release_usd, true)}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Counterparty Agreements Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {data.agreements.map((a) => (
          <div key={a.counterparty_id} className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">{a.counterparty_name}</h3>
                <p className="text-xs text-slate-500">
                  {a.counterparty_id} · {a.agreement_type} · {a.position_count} positions
                </p>
              </div>
              <span className="text-xs font-medium px-2 py-0.5 rounded bg-slate-100 text-slate-700 tabular-nums">
                {a.utilization_pct}% limit used
              </span>
            </div>
            <div className="grid grid-cols-3 gap-3 mt-4 text-xs">
              <div>
                <div className="text-slate-500">Exposure</div>
                <div className="font-semibold text-slate-900 tabular-nums">{fmtCompactUsd(a.gross_exposure_usd)}</div>
              </div>
              <div>
                <div className="text-slate-500">Margin Req</div>
                <div className="font-semibold text-slate-900 tabular-nums">{fmtCompactUsd(a.margin_req_usd)}</div>
              </div>
              <div>
                <div className="text-slate-500">Excess Collateral</div>
                <div
                  className={`font-semibold tabular-nums ${
                    a.excess_collateral_usd >= 0 ? 'text-emerald-700' : 'text-rose-700'
                  }`}
                >
                  {fmtCompactUsd(a.excess_collateral_usd, true)}
                </div>
              </div>
            </div>
            <div className="mt-3 pt-3 border-t border-slate-100 flex items-center justify-between text-[11px] text-slate-500 tabular-nums">
              <span>
                Spreads ({a.base_rate_name} +{a.equity_spread_bps}eq / +{a.credit_spread_bps}cr / +{a.deriv_spread_bps}dv bps)
              </span>
              <span className="font-medium text-slate-700">Cost: {fmtCompactUsd(a.annual_financing_usd)}/yr</span>
            </div>
          </div>
        ))}
      </div>

      {/* Optimization Table */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden shadow-xs">
        <div className="px-4 py-3 border-b border-slate-200">
          <h3 className="text-sm font-semibold text-slate-900">Automated Yield & Financing Optimization Queue</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider border-b border-slate-200">
              <tr>
                <th className="px-4 py-2.5 text-left">Position</th>
                <th className="px-3 py-2.5 text-right">Market Value</th>
                <th className="px-3 py-2.5 text-left">Recommended Move</th>
                <th className="px-3 py-2.5 text-right">Rate Improvement</th>
                <th className="px-3 py-2.5 text-right">Est. Annual Savings</th>
                <th className="px-3 py-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.opportunities.map((o) => (
                <tr key={o.position_id} className="hover:bg-slate-50/80">
                  <td className="px-4 py-2.5 font-semibold text-slate-900">
                    {o.ticker} <span className="text-slate-400 font-normal">({o.asset_class})</span>
                  </td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{fmtCompactUsd(o.market_value_usd)}</td>
                  <td className="px-3 py-2.5 font-medium text-slate-700">
                    {o.from_counterparty} → {o.to_counterparty}
                  </td>
                  <td className="px-3 py-2.5 text-right tabular-nums text-emerald-700 font-medium">
                    -{o.bps_saving} bps ({o.current_bps} → {o.target_bps})
                  </td>
                  <td className="px-3 py-2.5 text-right tabular-nums font-semibold text-emerald-700">
                    {fmtUsd(o.annual_saving_usd)}/yr
                  </td>
                  <td className="px-3 py-2.5 text-right">
                    <button
                      onClick={() => {
                        setSimPosId(o.position_id);
                        setSimTargetCp(o.to_counterparty);
                        runSim(o.position_id, o.to_counterparty, true);
                      }}
                      className="px-2.5 py-1 text-xs font-medium bg-teal-50 text-teal-800 hover:bg-teal-100 border border-teal-200 rounded-md"
                    >
                      Apply Transfer
                    </button>
                  </td>
                </tr>
              ))}
              {data.opportunities.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                    All prime broker positions are optimally financed.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
