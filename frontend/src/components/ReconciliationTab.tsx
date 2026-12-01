import { useEffect, useState } from 'react';
import { Play, Upload, CheckCircle2, AlertOctagon, X, Sparkles } from 'lucide-react';
import { apiGet, apiPost, fmtCompactUsd, fmtNum, fmtUsd } from '../api';

interface ReconBreak {
  break_id: string;
  run_id: string;
  break_type: string;
  severity: string;
  status: string;
  fund: string;
  counterparty_id: string;
  sec_id: string;
  ticker: string;
  internal_qty: number;
  external_qty: number;
  internal_price: number;
  external_price: number;
  internal_mv_usd: number;
  external_mv_usd: number;
  variance_usd: number;
  suggested_reason: string;
  assigned_to: string;
  resolution_note: string | null;
  updated_at: string;
}

interface ReconSummary {
  total_positions: number;
  total_breaks: number;
  open_breaks: number;
  resolved_breaks: number;
  match_rate_pct: number;
  open_abs_variance_usd: number;
}

const SAMPLE_CSV = `fund,counterparty_id,sec_id,ext_quantity,ext_price,ext_cash_impact_usd,source_system
Meridian Multi-Strat LP,GS-PB,SEC-001,320000,142.85,0,GS-PB Intraday Restated Feed
Meridian Multi-Strat LP,GS-PB,SEC-002,91500,436.20,0,GS-PB Intraday Restated Feed`;

export function ReconciliationTab({ onOpenCopilot }: { onOpenCopilot: (prompt: string) => void }) {
  const [breaks, setBreaks] = useState<ReconBreak[]>([]);
  const [summary, setSummary] = useState<ReconSummary | null>(null);
  const [statusFilter, setStatusFilter] = useState('All');
  const [selected, setSelected] = useState<ReconBreak | null>(null);
  const [note, setNote] = useState('');
  const [running, setRunning] = useState(false);
  const [showIngest, setShowIngest] = useState(false);
  const [csvText, setCsvText] = useState(SAMPLE_CSV);
  const [toast, setToast] = useState<string | null>(null);

  const load = () => {
    const params = new URLSearchParams();
    if (statusFilter !== 'All') params.set('status', statusFilter);
    apiGet<{ items: ReconBreak[]; summary: ReconSummary }>(`/api/reconciliation/breaks?${params}`).then((res) => {
      setBreaks(res.items);
      setSummary(res.summary);
    });
  };

  useEffect(() => {
    load();
  }, [statusFilter]);

  const showBanner = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 4000);
  };

  const handleRunRecon = async () => {
    setRunning(true);
    try {
      const res = await apiPost<{ run_id: string; matched: number; breaks: number }>('/api/reconciliation/run', {
        qty_tolerance: 0.0001,
        price_tolerance_pct: 0.25,
      });
      load();
      showBanner(`Run ${res.run_id} completed: ${res.matched} matched, ${res.breaks} breaks.`);
    } finally {
      setRunning(false);
    }
  };

  const handleBreakAction = async (action: 'Resolved' | 'Escalated' | 'Waived') => {
    if (!selected) return;
    await apiPost(`/api/reconciliation/breaks/${selected.break_id}/action`, {
      action,
      note: note.trim() || `${action} by Middle Office Ops`,
    });
    setSelected(null);
    setNote('');
    load();
    showBanner(`${selected.break_id} marked ${action} and logged to audit trail.`);
  };

  const handleIngest = async () => {
    try {
      const res = await apiPost<{ rows_ingested: number; reconciliation: { match_rate_pct: number; breaks: number } }>(
        '/api/reconciliation/ingest',
        { csv_text: csvText }
      );
      setShowIngest(false);
      load();
      showBanner(
        `Ingested ${res.rows_ingested} feed rows. New match rate: ${res.reconciliation.match_rate_pct}% (${res.reconciliation.breaks} breaks).`
      );
    } catch (e: unknown) {
      showBanner(`Ingest error: ${e instanceof Error ? e.message : String(e)}`);
    }
  };

  return (
    <div className="space-y-5">
      {toast && (
        <div className="bg-[#333F48] text-[#F7F4EF] border border-[#D58A5D] text-xs px-4 py-2.5 rounded-md flex items-center justify-between">
          <span>{toast}</span>
          <button onClick={() => setToast(null)}>
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="bg-white border border-[#E0D2C0] rounded-md p-3.5">
          <div className="text-[11px] font-semibold tracking-wider text-[#5C646B] uppercase">Match Rate</div>
          <div className="font-serif-bj text-2xl font-bold text-[#2A3037] tabular-nums mt-0.5">
            {summary ? `${summary.match_rate_pct}%` : '—'}
          </div>
        </div>
        <div className="bg-white border border-[#E0D2C0] rounded-md p-3.5">
          <div className="text-[11px] font-semibold tracking-wider text-[#5C646B] uppercase">Open Breaks</div>
          <div className="font-serif-bj text-2xl font-bold text-[#B06C49] tabular-nums mt-0.5">
            {summary?.open_breaks ?? 0}
          </div>
        </div>
        <div className="bg-white border border-[#E0D2C0] rounded-md p-3.5">
          <div className="text-[11px] font-semibold tracking-wider text-[#5C646B] uppercase">Resolved / Waived</div>
          <div className="font-serif-bj text-2xl font-bold text-[#00883C] tabular-nums mt-0.5">
            {summary?.resolved_breaks ?? 0}
          </div>
        </div>
        <div className="bg-white border border-[#E0D2C0] rounded-md p-3.5">
          <div className="text-[11px] font-semibold tracking-wider text-[#5C646B] uppercase">Open Abs Variance</div>
          <div className="font-serif-bj text-2xl font-bold text-[#DA291C] tabular-nums mt-0.5">
            {summary ? fmtCompactUsd(summary.open_abs_variance_usd) : '—'}
          </div>
        </div>
      </div>

      {/* Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-md bg-[#EFE8DF] border border-[#E0D2C0] p-1">
          {['All', 'Open', 'Escalated', 'Resolved', 'Waived'].map((s) => (
            <button
              key={s}
              onClick={() => setStatusFilter(s)}
              className={`px-3 py-1.5 text-xs font-medium rounded transition ${
                statusFilter === s ? 'bg-[#333F48] text-white' : 'text-[#2A3037] hover:bg-white/60'
              }`}
            >
              {s}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => onOpenCopilot('What are the open reconciliation breaks blocking NAV sign-off and how should we triage them?')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold bg-[#EFE8DF] text-[#2A3037] hover:bg-[#E0D2C0] border border-[#E0D2C0] rounded-md"
          >
            <Sparkles className="w-3.5 h-3.5 text-[#B06C49]" />
            AI Break Triage
          </button>
          <button
            onClick={() => setShowIngest(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold bg-white border border-[#333F48] hover:bg-[#EFE8DF] text-[#2A3037] rounded-md"
          >
            <Upload className="w-3.5 h-3.5" />
            Ingest Counterparty CSV
          </button>
          <button
            onClick={handleRunRecon}
            disabled={running}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold bg-[#D58A5D] hover:bg-[#c87d50] text-[#2A3037] rounded-md disabled:opacity-50"
          >
            <Play className="w-3.5 h-3.5" />
            {running ? 'Matching...' : 'Run Any-to-Any Recon'}
          </button>
        </div>
      </div>

      {/* Break Queue Table */}
      <div className="bg-white border border-[#E0D2C0] rounded-md overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-[#EFE8DF] border-b border-[#E0D2C0] text-[#333F48] uppercase tracking-wider">
              <tr>
                <th className="px-4 py-3 text-left">Break / Instrument</th>
                <th className="px-3 py-3 text-left">Type & Severity</th>
                <th className="px-3 py-3 text-left">Counterparty</th>
                <th className="px-3 py-3 text-right">Internal vs External</th>
                <th className="px-3 py-3 text-right">Variance (USD)</th>
                <th className="px-3 py-3 text-left">Suggested Reason</th>
                <th className="px-3 py-3 text-center">Status</th>
                <th className="px-3 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E0D2C0]/60">
              {breaks.map((b) => (
                <tr key={b.break_id} className="hover:bg-[#F7F4EF]">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-[#2A3037]">
                      {b.break_id} · {b.ticker}
                    </div>
                    <div className="text-[11px] text-[#5C646B]">{b.fund}</div>
                  </td>
                  <td className="px-3 py-3">
                    <div className="font-medium text-[#2A3037]">{b.break_type}</div>
                    <span
                      className={`inline-block mt-0.5 text-[10px] font-semibold px-1.5 py-0.5 rounded ${
                        b.severity === 'Critical'
                          ? 'bg-[#DA291C]/10 text-[#DA291C]'
                          : b.severity === 'High'
                          ? 'bg-[#CB9B45]/20 text-[#2A3037]'
                          : 'bg-[#EFE8DF] text-[#5C646B]'
                      }`}
                    >
                      {b.severity}
                    </span>
                  </td>
                  <td className="px-3 py-3 font-semibold text-[#333F48]">{b.counterparty_id}</td>
                  <td className="px-3 py-3 text-right tabular-nums">
                    <div>
                      Qty: <span className="font-semibold">{fmtNum(b.internal_qty, 0)}</span> vs{' '}
                      <span className="font-semibold">{fmtNum(b.external_qty, 0)}</span>
                    </div>
                    <div className="text-[11px] text-[#5C646B]">
                      Px: {fmtNum(b.internal_price, 2)} vs {fmtNum(b.external_price, 2)}
                    </div>
                  </td>
                  <td
                    className={`px-3 py-3 text-right tabular-nums font-semibold ${
                      b.variance_usd < 0 ? 'text-[#DA291C]' : 'text-[#B06C49]'
                    }`}
                  >
                    {fmtUsd(b.variance_usd, true)}
                  </td>
                  <td className="px-3 py-3 max-w-xs text-[#5C646B]">{b.suggested_reason}</td>
                  <td className="px-3 py-3 text-center">
                    <span
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                        b.status === 'Open'
                          ? 'bg-[#EFE8DF] text-[#B06C49]'
                          : b.status === 'Escalated'
                          ? 'bg-[#DA291C]/10 text-[#DA291C]'
                          : 'bg-[#00883C]/10 text-[#00883C]'
                      }`}
                    >
                      {b.status === 'Resolved' || b.status === 'Waived' ? (
                        <CheckCircle2 className="w-3 h-3" />
                      ) : (
                        <AlertOctagon className="w-3 h-3" />
                      )}
                      {b.status}
                    </span>
                  </td>
                  <td className="px-3 py-3 text-right">
                    <button
                      onClick={() => {
                        setSelected(b);
                        setNote(b.resolution_note || '');
                      }}
                      className="px-2.5 py-1 text-xs font-semibold text-[#2A3037] hover:bg-[#EFE8DF] border border-[#E0D2C0] rounded-md"
                    >
                      Triage
                    </button>
                  </td>
                </tr>
              ))}
              {breaks.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-[#5C646B]">
                    No breaks matching this filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Triage Modal */}
      {selected && (
        <div className="fixed inset-0 bg-[#2A3037]/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white border border-[#E0D2C0] rounded-md max-w-lg w-full p-5 shadow-xl space-y-4">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="font-serif-bj text-lg font-bold text-[#2A3037]">
                  Triage {selected.break_id} — {selected.ticker}
                </h3>
                <p className="text-xs text-[#5C646B]">
                  {selected.fund} · {selected.counterparty_id} · {selected.break_type}
                </p>
              </div>
              <button onClick={() => setSelected(null)} className="text-[#8C8C8C] hover:text-[#2A3037]">
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3 bg-[#F7F4EF] border border-[#E0D2C0] p-3 rounded-md text-xs">
              <div>
                <div className="text-[#5C646B]">Internal Book MV</div>
                <div className="font-semibold text-[#2A3037] tabular-nums">{fmtUsd(selected.internal_mv_usd)}</div>
              </div>
              <div>
                <div className="text-[#5C646B]">Counterparty Feed MV</div>
                <div className="font-semibold text-[#2A3037] tabular-nums">{fmtUsd(selected.external_mv_usd)}</div>
              </div>
              <div className="col-span-2 pt-2 border-t border-[#E0D2C0]">
                <div className="text-[#5C646B]">ML / Rule Suggested Root Cause</div>
                <div className="text-[#2A3037] mt-0.5">{selected.suggested_reason}</div>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#2A3037] mb-1">Resolution / Audit Note</label>
              <textarea
                rows={3}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Document counterparty confirmation, ticket ID, or valuation override..."
                className="w-full text-xs border border-[#E0D2C0] rounded-md p-2.5 focus:outline-none focus:border-[#B06C49]"
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-1">
              <button
                onClick={() => handleBreakAction('Escalated')}
                className="px-3 py-1.5 text-xs font-semibold bg-[#DA291C]/10 text-[#DA291C] hover:bg-[#DA291C]/20 rounded-md"
              >
                Escalate to PB
              </button>
              <button
                onClick={() => handleBreakAction('Waived')}
                className="px-3 py-1.5 text-xs font-semibold bg-[#EFE8DF] text-[#2A3037] hover:bg-[#E0D2C0] rounded-md"
              >
                Waive (Immaterial)
              </button>
              <button
                onClick={() => handleBreakAction('Resolved')}
                className="px-3.5 py-1.5 text-xs font-semibold bg-[#333F48] hover:bg-[#2A3037] text-white rounded-md"
              >
                Mark Resolved
              </button>
            </div>
          </div>
        </div>
      )}

      {/* CSV Feed Ingest Modal */}
      {showIngest && (
        <div className="fixed inset-0 bg-[#2A3037]/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white border border-[#E0D2C0] rounded-md max-w-2xl w-full p-5 shadow-xl space-y-4">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="font-serif-bj text-lg font-bold text-[#2A3037]">Ingest Counterparty CSV Feed</h3>
                <p className="text-xs text-[#5C646B]">
                  Simulates an Aquata connector drop: updates external_feeds and re-runs the matching engine live.
                  The sample below resolves the NVDA break (SEC-001) and introduces a new MSFT quantity break (SEC-002).
                </p>
              </div>
              <button onClick={() => setShowIngest(false)} className="text-[#8C8C8C] hover:text-[#2A3037]">
                <X className="w-4 h-4" />
              </button>
            </div>
            <textarea
              rows={7}
              value={csvText}
              onChange={(e) => setCsvText(e.target.value)}
              className="w-full font-mono text-xs border border-[#E0D2C0] rounded-md p-3 bg-[#F7F4EF] focus:outline-none focus:border-[#B06C49]"
            />
            <div className="flex items-center justify-end gap-2">
              <button
                onClick={() => setShowIngest(false)}
                className="px-3 py-1.5 text-xs font-semibold text-[#5C646B] hover:bg-[#EFE8DF] rounded-md"
              >
                Cancel
              </button>
              <button
                onClick={handleIngest}
                className="px-4 py-1.5 text-xs font-semibold bg-[#D58A5D] hover:bg-[#c87d50] text-[#2A3037] rounded-md"
              >
                Ingest & Re-Match Live
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
