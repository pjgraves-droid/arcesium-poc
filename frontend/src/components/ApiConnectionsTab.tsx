import { useEffect, useState } from 'react';
import {
  CheckCircle2,
  Clock,
  ExternalLink,
  Plug,
  RefreshCw,
  Settings2,
  ShieldCheck,
  X,
  Zap,
} from 'lucide-react';
import { apiGet, apiPost, fmtNum } from '../api';

interface ApiEndpointSpec {
  method: string;
  path: string;
  purpose: string;
}

interface ApiConnection {
  connection_id: string;
  provider: string;
  category: string;
  description: string;
  base_url: string;
  docs_url: string;
  auth_method: string;
  health_endpoint: string;
  endpoints: ApiEndpointSpec[];
  account_or_org: string;
  api_key_masked: string;
  sync_schedule: string;
  enabled: boolean;
  status: string;
  last_tested_at: string | null;
  last_sync_at: string | null;
  last_latency_ms: number | null;
  records_synced: number;
  last_status_note: string | null;
}

interface ConnectionsResponse {
  items: ApiConnection[];
  summary: {
    total: number;
    connected: number;
    ready_to_configure: number;
    total_endpoints: number;
    total_records_synced: number;
  };
}

const PROVIDER_BADGE: Record<string, { abbr: string; bg: string; fg: string }> = {
  'conn-confluence': { abbr: 'CF', bg: '#7E98AB', fg: '#FFFFFF' },
  'conn-snowflake': { abbr: 'SF', bg: '#7E98AB', fg: '#FFFFFF' },
  'conn-spglobal': { abbr: 'SP', bg: '#88859E', fg: '#FFFFFF' },
  'conn-bloomberg': { abbr: 'BB', bg: '#333F48', fg: '#FFFFFF' },
  'conn-factset': { abbr: 'FS', bg: '#7F9B88', fg: '#FFFFFF' },
  'conn-aws': { abbr: 'AWS', bg: '#D58A5D', fg: '#2A3037' },
};

const METHOD_BADGE: Record<string, string> = {
  GET: 'bg-[#7F9B88]/20 text-[#2A3037] border-[#7F9B88]/50',
  POST: 'bg-[#D58A5D]/20 text-[#B06C49] border-[#D58A5D]/50',
  PUT: 'bg-[#7E98AB]/20 text-[#333F48] border-[#7E98AB]/50',
};

function statusStyle(status: string): string {
  if (status === 'Connected') {
    return 'bg-[#00883C]/10 text-[#00883C] border-[#00883C]/30';
  }
  if (status === 'Paused') {
    return 'bg-[#EFE8DF] text-[#5C646B] border-[#E0D2C0]';
  }
  if (status === 'Error') {
    return 'bg-[#DA291C]/10 text-[#DA291C] border-[#DA291C]/30';
  }
  return 'bg-[#CB9B45]/15 text-[#8A641E] border-[#CB9B45]/40';
}

export function ApiConnectionsTab() {
  const [data, setData] = useState<ConnectionsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);
  const [liveProbe, setLiveProbe] = useState(false);

  const [editing, setEditing] = useState<ApiConnection | null>(null);
  const [formBaseUrl, setFormBaseUrl] = useState('');
  const [formAccount, setFormAccount] = useState('');
  const [formApiKey, setFormApiKey] = useState('');
  const [formSchedule, setFormSchedule] = useState('Every 15 min');
  const [formEnabled, setFormEnabled] = useState(true);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const load = async () => {
    try {
      const res = await apiGet<ConnectionsResponse>('/api/connections');
      setData(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const openConfig = (c: ApiConnection) => {
    setEditing(c);
    setFormBaseUrl(c.base_url);
    setFormAccount(c.account_or_org);
    setFormApiKey('');
    setFormSchedule(c.sync_schedule);
    setFormEnabled(c.enabled);
    setFormError(null);
  };

  const handleSave = async () => {
    if (!editing) return;
    setSaving(true);
    setFormError(null);
    try {
      await apiPost(`/api/connections/${editing.connection_id}/configure`, {
        base_url: formBaseUrl,
        account_or_org: formAccount,
        api_key: formApiKey || null,
        sync_schedule: formSchedule,
        enabled: formEnabled,
      });
      setBanner(`Saved API configuration for ${editing.provider}.`);
      setEditing(null);
      await load();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to save configuration');
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async (c: ApiConnection) => {
    setBusyId(c.connection_id);
    setBanner(null);
    try {
      const res = await apiPost<{ note: string; latency_ms: number }>(
        `/api/connections/${c.connection_id}/test`,
        { live_probe: liveProbe }
      );
      setBanner(`${c.provider}: ${res.note}`);
      await load();
    } catch (err) {
      setBanner(err instanceof Error ? err.message : 'Connection test failed');
    } finally {
      setBusyId(null);
    }
  };

  const handleSync = async (c: ApiConnection) => {
    setBusyId(c.connection_id);
    setBanner(null);
    try {
      const res = await apiPost<{ records_added: number; latency_ms: number }>(
        `/api/connections/${c.connection_id}/sync`,
        {}
      );
      setBanner(
        `${c.provider}: Synced ${fmtNum(res.records_added)} records in ${res.latency_ms}ms and logged to the audit trail.`
      );
      await load();
    } catch (err) {
      setBanner(err instanceof Error ? err.message : 'Sync failed');
    } finally {
      setBusyId(null);
    }
  };

  if (loading || !data) {
    return (
      <div className="bg-white border border-[#E0D2C0] rounded-md p-8 text-sm text-[#5C646B]">
        Loading institutional API connectors...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* KPI Summary Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white border border-[#E0D2C0] rounded-md p-4">
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#5C646B]">
            <span>Active Connectors</span>
            <Plug className="w-4 h-4 text-[#B06C49]" />
          </div>
          <div className="mt-2 font-serif-bj text-2xl font-bold text-[#2A3037]">
            {data.summary.connected} / {data.summary.total}
          </div>
          <div className="mt-1 text-xs text-[#5C646B]">
            {data.summary.ready_to_configure} awaiting API credentials
          </div>
        </div>

        <div className="bg-white border border-[#E0D2C0] rounded-md p-4">
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#5C646B]">
            <span>Documented Endpoints</span>
            <ShieldCheck className="w-4 h-4 text-[#7F9B88]" />
          </div>
          <div className="mt-2 font-serif-bj text-2xl font-bold text-[#2A3037]">
            {data.summary.total_endpoints}
          </div>
          <div className="mt-1 text-xs text-[#5C646B]">
            Built from official vendor REST specs
          </div>
        </div>

        <div className="bg-white border border-[#E0D2C0] rounded-md p-4">
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#5C646B]">
            <span>Records Synced</span>
            <RefreshCw className="w-4 h-4 text-[#7E98AB]" />
          </div>
          <div className="mt-2 font-serif-bj text-2xl font-bold text-[#2A3037]">
            {fmtNum(data.summary.total_records_synced)}
          </div>
          <div className="mt-1 text-xs text-[#5C646B]">
            Normalized into Aquata DuckDB tables
          </div>
        </div>

        <div className="bg-white border border-[#E0D2C0] rounded-md p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#5C646B]">
            <span>Connection Test Mode</span>
            <Zap className="w-4 h-4 text-[#D58A5D]" />
          </div>
          <label className="mt-2 flex items-center gap-2.5 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={liveProbe}
              onChange={(e) => setLiveProbe(e.target.checked)}
              className="w-4 h-4 accent-[#D58A5D] rounded"
            />
            <span className="text-xs font-medium text-[#2A3037]">
              Live HTTP HEAD probe
            </span>
          </label>
          <div className="mt-1 text-[11px] text-[#5C646B]">
            {liveProbe
              ? 'Sends live HTTPS reachability check to Base URL'
              : 'Validates public API spec & credential format'}
          </div>
        </div>
      </div>

      {banner && (
        <div className="bg-[#EFE8DF] border border-[#D58A5D] rounded-md px-4 py-2.5 text-xs text-[#2A3037] flex items-center justify-between gap-3">
          <span className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-[#00883C] shrink-0" />
            {banner}
          </span>
          <button
            onClick={() => setBanner(null)}
            className="text-[#5C646B] hover:text-[#2A3037]"
            aria-label="Dismiss notification"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* 6 Connector Cards */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {data.items.map((c) => {
          const badge = PROVIDER_BADGE[c.connection_id] ?? {
            abbr: c.provider.slice(0, 2).toUpperCase(),
            bg: '#333F48',
            fg: '#FFFFFF',
          };
          const isBusy = busyId === c.connection_id;
          return (
            <div
              key={c.connection_id}
              className="bg-white border border-[#E0D2C0] rounded-md p-5 flex flex-col justify-between gap-4"
            >
              <div className="space-y-3.5">
                {/* Header */}
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-3 min-w-0">
                    <div
                      className="w-10 h-10 rounded-md flex items-center justify-center font-serif-bj font-bold text-sm shrink-0"
                      style={{ backgroundColor: badge.bg, color: badge.fg }}
                    >
                      {badge.abbr}
                    </div>
                    <div className="min-w-0">
                      <h2 className="font-serif-bj text-base font-bold text-[#B06C49] leading-tight truncate">
                        {c.provider}
                      </h2>
                      <div className="text-[11px] text-[#5C646B] mt-0.5">{c.category}</div>
                    </div>
                  </div>
                  <span
                    className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full border shrink-0 ${statusStyle(
                      c.status
                    )}`}
                  >
                    {c.status}
                  </span>
                </div>

                <p className="text-xs text-[#2A3037] leading-relaxed">{c.description}</p>

                {/* Connection Details Grid */}
                <div className="bg-[#F7F4EF] border border-[#E0D2C0] rounded-md p-3 space-y-1.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[#5C646B] shrink-0">Base URL</span>
                    <code className="text-[11px] text-[#2A3037] font-mono truncate">
                      {c.base_url}
                    </code>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[#5C646B] shrink-0">Auth Scheme</span>
                    <span className="text-[#2A3037] font-medium text-right truncate">
                      {c.auth_method}
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[#5C646B] shrink-0">Credentials</span>
                    <span className="text-[#2A3037] font-mono text-[11px]">{c.api_key_masked}</span>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[#5C646B] shrink-0">Tenant / Scope</span>
                    <span className="text-[#2A3037] truncate">{c.account_or_org}</span>
                  </div>
                </div>

                {/* Public Documented Endpoints */}
                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-[#5C646B]">
                      Public REST Endpoints
                    </span>
                    <a
                      href={c.docs_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#B06C49] hover:text-[#2A3037] underline underline-offset-2"
                    >
                      Official API Docs
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  </div>
                  <div className="space-y-1">
                    {c.endpoints.map((ep, idx) => (
                      <div
                        key={idx}
                        className="flex items-center gap-2 text-[11px] py-1 border-b border-[#EFE8DF] last:border-b-0"
                      >
                        <span
                          className={`px-1.5 py-0.5 rounded border font-mono font-semibold text-[10px] shrink-0 ${
                            METHOD_BADGE[ep.method] ?? 'bg-[#EFE8DF] text-[#2A3037] border-[#E0D2C0]'
                          }`}
                        >
                          {ep.method}
                        </span>
                        <code className="font-mono text-[#2A3037] truncate max-w-[44%]">
                          {ep.path}
                        </code>
                        <span className="text-[#5C646B] truncate ml-auto text-right">
                          {ep.purpose}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* Footer Telemetry + Actions */}
              <div className="pt-3 border-t border-[#EFE8DF] space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#5C646B]">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="w-3 h-3 text-[#B06C49]" />
                    Schedule: <strong className="text-[#2A3037]">{c.sync_schedule}</strong>
                  </span>
                  <span>
                    Synced: <strong className="text-[#2A3037]">{fmtNum(c.records_synced)}</strong>
                    {c.last_latency_ms != null && ` · ${c.last_latency_ms}ms`}
                  </span>
                </div>

                {c.last_status_note && (
                  <div className="text-[11px] text-[#5C646B] bg-[#F7F4EF] px-2.5 py-1.5 rounded border border-[#EFE8DF]">
                    {c.last_status_note}
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-2 pt-0.5">
                  <button
                    onClick={() => openConfig(c)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold bg-[#D58A5D] hover:bg-[#c87d50] text-[#2A3037] rounded-md transition"
                  >
                    <Settings2 className="w-3.5 h-3.5" />
                    Configure
                  </button>
                  <button
                    disabled={isBusy}
                    onClick={() => handleTest(c)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold bg-[#333F48] hover:bg-[#2A3037] disabled:opacity-50 text-white rounded-md transition"
                  >
                    <Zap className="w-3.5 h-3.5 text-[#D58A5D]" />
                    {isBusy ? 'Testing...' : 'Test Connection'}
                  </button>
                  <button
                    disabled={isBusy || !c.enabled}
                    onClick={() => handleSync(c)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold bg-white hover:bg-[#EFE8DF] disabled:opacity-50 text-[#2A3037] border border-[#E0D2C0] rounded-md transition ml-auto"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${isBusy ? 'animate-spin' : ''}`} />
                    Sync Now
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Configure Modal */}
      {editing && (
        <div className="fixed inset-0 z-50 bg-[#2A3037]/50 flex items-center justify-center p-4">
          <div className="bg-white border border-[#E0D2C0] rounded-md max-w-lg w-full p-6 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h3 className="font-serif-bj text-lg font-bold text-[#B06C49]">
                  Configure {editing.provider} API
                </h3>
                <p className="text-xs text-[#5C646B] mt-0.5">
                  Auth: {editing.auth_method}
                </p>
              </div>
              <button
                onClick={() => setEditing(null)}
                className="text-[#5C646B] hover:text-[#2A3037]"
                aria-label="Close modal"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {formError && (
              <div className="text-xs text-[#DA291C] bg-[#DA291C]/10 border border-[#DA291C]/30 rounded-md px-3 py-2">
                {formError}
              </div>
            )}

            <div className="space-y-3 text-xs">
              <div>
                <label className="block font-semibold text-[#2A3037] mb-1">API Base URL</label>
                <input
                  type="url"
                  value={formBaseUrl}
                  onChange={(e) => setFormBaseUrl(e.target.value)}
                  className="w-full px-3 py-2 bg-[#F7F4EF] border border-[#E0D2C0] rounded-md font-mono text-xs text-[#2A3037] focus:outline-none focus:border-[#D58A5D]"
                />
              </div>

              <div>
                <label className="block font-semibold text-[#2A3037] mb-1">
                  Account / Workspace / Bucket
                </label>
                <input
                  type="text"
                  value={formAccount}
                  onChange={(e) => setFormAccount(e.target.value)}
                  className="w-full px-3 py-2 bg-[#F7F4EF] border border-[#E0D2C0] rounded-md text-xs text-[#2A3037] focus:outline-none focus:border-[#D58A5D]"
                />
              </div>

              <div>
                <label className="block font-semibold text-[#2A3037] mb-1">
                  API Key / OAuth Token / Access Key
                </label>
                <input
                  type="password"
                  value={formApiKey}
                  onChange={(e) => setFormApiKey(e.target.value)}
                  placeholder={`Leave blank to keep current (${editing.api_key_masked})`}
                  className="w-full px-3 py-2 bg-[#F7F4EF] border border-[#E0D2C0] rounded-md font-mono text-xs text-[#2A3037] focus:outline-none focus:border-[#D58A5D]"
                />
                <p className="text-[11px] text-[#5C646B] mt-1">
                  Stored masked in DuckDB for POC demonstration; never echoed in full.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-[#2A3037] mb-1">Sync Schedule</label>
                  <select
                    value={formSchedule}
                    onChange={(e) => setFormSchedule(e.target.value)}
                    className="w-full px-3 py-2 bg-[#F7F4EF] border border-[#E0D2C0] rounded-md text-xs text-[#2A3037] focus:outline-none focus:border-[#D58A5D]"
                  >
                    <option value="Event-Driven (S3)">Event-Driven (S3)</option>
                    <option value="Intraday (15 min)">Intraday (15 min)</option>
                    <option value="Every 15 min">Every 15 min</option>
                    <option value="Every 60 min">Every 60 min</option>
                    <option value="Daily 06:00 UTC">Daily 06:00 UTC</option>
                    <option value="Daily 22:00 UTC">Daily 22:00 UTC</option>
                    <option value="Manual Only">Manual Only</option>
                  </select>
                </div>

                <div className="flex items-end pb-2">
                  <label className="flex items-center gap-2 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={formEnabled}
                      onChange={(e) => setFormEnabled(e.target.checked)}
                      className="w-4 h-4 accent-[#D58A5D]"
                    />
                    <span className="font-semibold text-[#2A3037]">Connector Enabled</span>
                  </label>
                </div>
              </div>
            </div>

            <div className="flex items-center justify-between pt-3 border-t border-[#EFE8DF]">
              <a
                href={editing.docs_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#B06C49] hover:text-[#2A3037] underline underline-offset-2"
              >
                View {editing.provider} Docs
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setEditing(null)}
                  className="px-3 py-1.5 text-xs font-semibold text-[#2A3037] bg-[#EFE8DF] hover:bg-[#E0D2C0] rounded-md transition"
                >
                  Cancel
                </button>
                <button
                  disabled={saving}
                  onClick={handleSave}
                  className="px-4 py-1.5 text-xs font-semibold bg-[#D58A5D] hover:bg-[#c87d50] disabled:opacity-50 text-[#2A3037] rounded-md transition"
                >
                  {saving ? 'Saving...' : 'Save Configuration'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
