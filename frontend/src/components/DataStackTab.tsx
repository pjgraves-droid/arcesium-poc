import { useEffect, useState } from 'react';
import { RefreshCw, Search, ShieldAlert, CheckCircle2, AlertTriangle } from 'lucide-react';
import { apiGet, apiPost, fmtCompactUsd, fmtNum, fmtUsd } from '../api';

interface PositionItem {
  position_id: string;
  fund: string;
  strategy: string;
  counterparty_id: string;
  counterparty_name: string;
  sec_id: string;
  ticker: string;
  name: string;
  asset_class: string;
  currency: string;
  quantity: number;
  avg_cost: number;
  market_price: number;
  stale_flag: boolean;
  financing_bps: number;
  market_value_usd: number;
  daily_pnl_usd: number;
  total_pnl_usd: number;
  margin_req_usd: number;
}

interface SecurityItem {
  sec_id: string;
  ticker: string;
  name: string;
  isin: string | null;
  cusip: string | null;
  asset_class: string;
  sub_class: string;
  currency: string;
  pricing_source: string;
  market_price: number;
  prev_close: number;
  daily_change_pct: number;
  stale_flag: boolean;
  base_haircut_pct: number;
}

interface DqRule {
  rule_id: string;
  rule_name: string;
  dataset: string;
  dimension: string;
  severity: string;
  description: string;
  status: string;
  failed_count: number;
  total_checked: number;
  last_run_at: string;
}

export function DataStackTab() {
  const [subTab, setSubTab] = useState<'positions' | 'securities' | 'dq'>('positions');
  const [positions, setPositions] = useState<PositionItem[]>([]);
  const [posSummary, setPosSummary] = useState({ total_mv_usd: 0, total_daily_pnl_usd: 0, total_margin_req_usd: 0 });
  const [securities, setSecurities] = useState<SecurityItem[]>([]);
  const [dqRules, setDqRules] = useState<DqRule[]>([]);

  const [fundFilter, setFundFilter] = useState('All');
  const [assetFilter, setAssetFilter] = useState('All');
  const [search, setSearch] = useState('');
  const [runningDq, setRunningDq] = useState(false);

  const loadPositions = () => {
    const params = new URLSearchParams();
    if (fundFilter !== 'All') params.set('fund', fundFilter);
    if (assetFilter !== 'All') params.set('asset_class', assetFilter);
    if (search.trim()) params.set('q', search.trim());
    apiGet<{ items: PositionItem[]; summary: typeof posSummary }>(`/api/positions?${params}`).then((res) => {
      setPositions(res.items);
      setPosSummary(res.summary);
    });
  };

  const loadSecurities = () => {
    const params = new URLSearchParams();
    if (assetFilter !== 'All') params.set('asset_class', assetFilter);
    if (search.trim()) params.set('q', search.trim());
    apiGet<{ items: SecurityItem[] }>(`/api/securities?${params}`).then((res) => setSecurities(res.items));
  };

  const loadDq = () => {
    apiGet<{ rules: DqRule[] }>('/api/dq').then((res) => setDqRules(res.rules));
  };

  useEffect(() => {
    loadPositions();
    loadSecurities();
    loadDq();
  }, [fundFilter, assetFilter, search]);

  const handleRunDq = async () => {
    setRunningDq(true);
    try {
      const res = await apiPost<{ rules: DqRule[] }>('/api/dq/run');
      setDqRules(res.rules);
    } finally {
      setRunningDq(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-md bg-[#EFE8DF] border border-[#E0D2C0] p-1">
          {[
            { id: 'positions', label: 'PositionService (Live Book)' },
            { id: 'securities', label: 'Security Master' },
            { id: 'dq', label: 'Data Quality Rules' },
          ].map((t) => (
            <button
              key={t.id}
              onClick={() => setSubTab(t.id as typeof subTab)}
              className={`px-3.5 py-1.5 text-xs font-medium rounded transition ${
                subTab === t.id
                  ? 'bg-[#333F48] text-white'
                  : 'text-[#2A3037] hover:bg-white/60'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {subTab !== 'dq' && (
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-[#8C8C8C] absolute left-2.5 top-2.5" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter ticker, name, strategy..."
                className="pl-8 pr-3 py-1.5 text-xs bg-white border border-[#E0D2C0] rounded-md focus:outline-none focus:border-[#B06C49] w-52"
              />
            </div>
            {subTab === 'positions' && (
              <select
                value={fundFilter}
                onChange={(e) => setFundFilter(e.target.value)}
                className="px-2.5 py-1.5 text-xs bg-white border border-[#E0D2C0] rounded-md"
              >
                <option value="All">All Funds</option>
                <option value="Meridian Multi-Strat LP">Meridian Multi-Strat LP</option>
                <option value="Meridian Global Macro">Meridian Global Macro</option>
                <option value="Meridian Private Credit I">Meridian Private Credit I</option>
              </select>
            )}
            <select
              value={assetFilter}
              onChange={(e) => setAssetFilter(e.target.value)}
              className="px-2.5 py-1.5 text-xs bg-white border border-[#E0D2C0] rounded-md"
            >
              <option value="All">All Asset Classes</option>
              <option value="Equities">Equities</option>
              <option value="Fixed Income">Fixed Income</option>
              <option value="Derivatives">Derivatives</option>
              <option value="Private Markets">Private Markets</option>
            </select>
          </div>
        )}
      </div>

      {subTab === 'positions' && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="bg-white border border-[#E0D2C0] rounded-md p-3.5">
              <div className="text-[11px] font-semibold tracking-wider text-[#5C646B]">FILTERED MARKET VALUE</div>
              <div className="font-serif-bj text-xl font-bold text-[#2A3037] tabular-nums mt-0.5">
                {fmtUsd(posSummary.total_mv_usd)}
              </div>
            </div>
            <div className="bg-white border border-[#E0D2C0] rounded-md p-3.5">
              <div className="text-[11px] font-semibold tracking-wider text-[#5C646B]">FILTERED DAILY P&L</div>
              <div
                className={`font-serif-bj text-xl font-bold tabular-nums mt-0.5 ${
                  posSummary.total_daily_pnl_usd >= 0 ? 'text-[#00883C]' : 'text-[#DA291C]'
                }`}
              >
                {fmtUsd(posSummary.total_daily_pnl_usd, true)}
              </div>
            </div>
            <div className="bg-white border border-[#E0D2C0] rounded-md p-3.5">
              <div className="text-[11px] font-semibold tracking-wider text-[#5C646B]">EST. MARGIN REQUIREMENT</div>
              <div className="font-serif-bj text-xl font-bold text-[#2A3037] tabular-nums mt-0.5">
                {fmtUsd(posSummary.total_margin_req_usd)}
              </div>
            </div>
          </div>

          <div className="bg-white border border-[#E0D2C0] rounded-md overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-[#EFE8DF] border-b border-[#E0D2C0] text-[#333F48] uppercase tracking-wider">
                  <tr>
                    <th className="px-4 py-3 text-left">Instrument</th>
                    <th className="px-3 py-3 text-left">Fund / Strategy</th>
                    <th className="px-3 py-3 text-left">Counterparty</th>
                    <th className="px-3 py-3 text-right">Quantity</th>
                    <th className="px-3 py-3 text-right">Price</th>
                    <th className="px-3 py-3 text-right">Market Value</th>
                    <th className="px-3 py-3 text-right">Daily P&L</th>
                    <th className="px-3 py-3 text-right">Fin. Rate</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E0D2C0]/60">
                  {positions.map((p) => (
                    <tr key={p.position_id} className="hover:bg-[#F7F4EF]">
                      <td className="px-4 py-2.5">
                        <div className="font-semibold text-[#2A3037] flex items-center gap-1.5">
                          {p.ticker}
                          {p.stale_flag && (
                            <span className="text-[10px] bg-[#EFE8DF] border border-[#CB9B45] text-[#2A3037] px-1.5 py-0.5 rounded font-semibold">
                              STALE
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-[#5C646B]">{p.name} · {p.asset_class}</div>
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="text-[#2A3037] font-medium">{p.fund}</div>
                        <div className="text-[11px] text-[#5C646B]">{p.strategy}</div>
                      </td>
                      <td className="px-3 py-2.5 text-[#333F48] font-semibold">{p.counterparty_id}</td>
                      <td className="px-3 py-2.5 text-right tabular-nums text-[#2A3037]">{fmtNum(p.quantity, 0)}</td>
                      <td className="px-3 py-2.5 text-right tabular-nums text-[#2A3037]">
                        {fmtNum(p.market_price, 2)} <span className="text-[#8C8C8C]">{p.currency}</span>
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums font-semibold text-[#2A3037]">
                        {fmtCompactUsd(p.market_value_usd)}
                      </td>
                      <td
                        className={`px-3 py-2.5 text-right tabular-nums font-semibold ${
                          p.daily_pnl_usd >= 0 ? 'text-[#00883C]' : 'text-[#DA291C]'
                        }`}
                      >
                        {fmtCompactUsd(p.daily_pnl_usd, true)}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums text-[#5C646B]">{p.financing_bps} bps</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {subTab === 'securities' && (
        <div className="bg-white border border-[#E0D2C0] rounded-md overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-[#EFE8DF] border-b border-[#E0D2C0] text-[#333F48] uppercase tracking-wider">
                <tr>
                  <th className="px-4 py-3 text-left">Sec ID / Ticker</th>
                  <th className="px-3 py-3 text-left">ISIN / CUSIP</th>
                  <th className="px-3 py-3 text-left">Asset Class</th>
                  <th className="px-3 py-3 text-left">Pricing Source</th>
                  <th className="px-3 py-3 text-right">Market Price</th>
                  <th className="px-3 py-3 text-right">1D Change</th>
                  <th className="px-3 py-3 text-right">Haircut</th>
                  <th className="px-3 py-3 text-center">Freshness</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E0D2C0]/60">
                {securities.map((s) => (
                  <tr key={s.sec_id} className="hover:bg-[#F7F4EF]">
                    <td className="px-4 py-2.5">
                      <div className="font-semibold text-[#2A3037]">{s.ticker}</div>
                      <div className="text-[11px] text-[#5C646B]">{s.sec_id} · {s.name}</div>
                    </td>
                    <td className="px-3 py-2.5 font-mono text-[11px] text-[#5C646B]">
                      <div>{s.isin || <span className="text-[#B06C49] font-medium">Missing ISIN</span>}</div>
                      <div className="text-[#8C8C8C]">{s.cusip || '—'}</div>
                    </td>
                    <td className="px-3 py-2.5">
                      <span className="px-2 py-0.5 rounded bg-[#EFE8DF] text-[#2A3037] font-medium">{s.asset_class}</span>
                      <div className="text-[11px] text-[#5C646B] mt-0.5">{s.sub_class}</div>
                    </td>
                    <td className="px-3 py-2.5 text-[#2A3037]">{s.pricing_source}</td>
                    <td className="px-3 py-2.5 text-right tabular-nums font-semibold text-[#2A3037]">
                      {fmtNum(s.market_price, 3)} {s.currency}
                    </td>
                    <td
                      className={`px-3 py-2.5 text-right tabular-nums font-semibold ${
                        s.daily_change_pct >= 0 ? 'text-[#00883C]' : 'text-[#DA291C]'
                      }`}
                    >
                      {s.daily_change_pct >= 0 ? '+' : ''}
                      {s.daily_change_pct}%
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums text-[#5C646B]">{s.base_haircut_pct}%</td>
                    <td className="px-3 py-2.5 text-center">
                      {s.stale_flag ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#EFE8DF] border border-[#CB9B45] text-[#2A3037] text-[11px] font-medium">
                          Stale (&gt;24h)
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#00883C]/10 text-[#00883C] text-[11px] font-semibold">
                          Verified
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === 'dq' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between bg-white border border-[#E0D2C0] rounded-md p-4">
            <div>
              <h3 className="font-serif-bj text-base font-bold text-[#B06C49]">Automated Financial Data Quality Suite</h3>
              <p className="text-xs text-[#5C646B]">Continuously validates reference data, pricing freshness, and NAV sign-off gates.</p>
            </div>
            <button
              onClick={handleRunDq}
              disabled={runningDq}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold bg-[#333F48] hover:bg-[#2A3037] text-white rounded-md disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${runningDq ? 'animate-spin' : ''}`} />
              Re-run DQ Suite
            </button>
          </div>

          <div className="grid grid-cols-1 gap-3">
            {dqRules.map((r) => (
              <div key={r.rule_id} className="bg-white border border-[#E0D2C0] rounded-md p-4 flex items-start justify-between gap-4">
                <div className="flex items-start gap-3">
                  {r.status === 'Pass' ? (
                    <CheckCircle2 className="w-5 h-5 text-[#00883C] mt-0.5 shrink-0" />
                  ) : r.status === 'Fail' ? (
                    <ShieldAlert className="w-5 h-5 text-[#DA291C] mt-0.5 shrink-0" />
                  ) : (
                    <AlertTriangle className="w-5 h-5 text-[#CB9B45] mt-0.5 shrink-0" />
                  )}
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-mono text-[#8C8C8C]">{r.rule_id}</span>
                      <span className="text-sm font-semibold text-[#2A3037]">{r.rule_name}</span>
                      <span className="text-[11px] px-2 py-0.5 rounded bg-[#EFE8DF] text-[#333F48]">{r.dataset}</span>
                      <span className="text-[11px] px-2 py-0.5 rounded bg-[#F7F4EF] border border-[#E0D2C0] text-[#5C646B]">
                        {r.dimension}
                      </span>
                    </div>
                    <p className="text-xs text-[#5C646B] mt-1">{r.description}</p>
                  </div>
                </div>
                <div className="text-right shrink-0">
                  <span
                    className={`inline-block px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                      r.status === 'Pass'
                        ? 'bg-[#00883C]/10 text-[#00883C]'
                        : r.status === 'Fail'
                        ? 'bg-[#DA291C]/10 text-[#DA291C]'
                        : 'bg-[#CB9B45]/20 text-[#2A3037]'
                    }`}
                  >
                    {r.status}
                  </span>
                  <div className="text-xs text-[#5C646B] mt-1 tabular-nums">
                    {r.failed_count} exceptions / {r.total_checked} checked
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
