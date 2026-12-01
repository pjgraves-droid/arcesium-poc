import { useEffect, useState } from 'react';
import { Database, Play, Layers, ArrowRight } from 'lucide-react';
import { apiGet, apiPost } from '../api';

interface CatalogTable {
  table_name: string;
  domain: string;
  row_count: number;
  upstream: string;
  downstream: string;
  description: string;
  columns: Array<{ name: string; type: string }>;
}

interface SampleQuery {
  name: string;
  sql: string;
}

interface QueryResult {
  columns: string[];
  rows: Record<string, unknown>[];
  row_count: number;
  elapsed_ms: number;
}

export function AquataTab() {
  const [catalog, setCatalog] = useState<CatalogTable[]>([]);
  const [samples, setSamples] = useState<SampleQuery[]>([]);
  const [selectedTable, setSelectedTable] = useState<CatalogTable | null>(null);
  const [sql, setSql] = useState('');
  const [result, setResult] = useState<QueryResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    apiGet<{ catalog: CatalogTable[]; sample_queries: SampleQuery[] }>('/api/aquata/catalog').then((res) => {
      setCatalog(res.catalog);
      setSamples(res.sample_queries);
      if (res.catalog.length > 0) setSelectedTable(res.catalog[0]);
      if (res.sample_queries.length > 0) {
        setSql(res.sample_queries[0].sql);
        runSql(res.sample_queries[0].sql);
      }
    });
  }, []);

  const runSql = async (queryText: string) => {
    setRunning(true);
    setError(null);
    try {
      const res = await apiPost<QueryResult>('/api/aquata/query', { sql: queryText });
      setResult(res);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
      setResult(null);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      {/* Left: Governed Data Catalog */}
      <div className="lg:col-span-4 space-y-3">
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs">
          <div className="flex items-center gap-2 mb-3">
            <Database className="w-4 h-4 text-teal-700" />
            <h2 className="text-sm font-semibold text-slate-900">Aquata Governed Data Catalog</h2>
          </div>
          <div className="space-y-2">
            {catalog.map((t) => (
              <button
                key={t.table_name}
                onClick={() => setSelectedTable(t)}
                className={`w-full text-left p-2.5 rounded-lg border transition ${
                  selectedTable?.table_name === t.table_name
                    ? 'border-teal-500 bg-teal-50/50'
                    : 'border-slate-200 hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs font-semibold text-slate-900">{t.table_name}</span>
                  <span className="text-[11px] text-slate-500 tabular-nums">{t.row_count} rows</span>
                </div>
                <div className="text-[11px] text-teal-700 mt-0.5">{t.domain}</div>
              </button>
            ))}
          </div>
        </div>

        {selectedTable && (
          <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase text-slate-500 flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-teal-700" />
                Lineage & Schema: {selectedTable.table_name}
              </h3>
            </div>
            <p className="text-xs text-slate-600">{selectedTable.description}</p>
            <div className="text-[11px] bg-slate-50 border border-slate-200 rounded-lg p-2.5 space-y-1">
              <div className="text-slate-500">
                Upstream: <span className="text-slate-800 font-medium">{selectedTable.upstream}</span>
              </div>
              <div className="text-slate-500 flex items-center gap-1">
                <ArrowRight className="w-3 h-3 text-teal-600" />
                Downstream: <span className="text-slate-800 font-medium">{selectedTable.downstream}</span>
              </div>
            </div>
            <div className="max-h-48 overflow-y-auto divide-y divide-slate-100 text-[11px] font-mono">
              {selectedTable.columns.map((c) => (
                <div key={c.name} className="py-1 flex items-center justify-between">
                  <span className="text-slate-800">{c.name}</span>
                  <span className="text-slate-400">{c.type}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Right: DuckDB SQL Workbench */}
      <div className="lg:col-span-8 space-y-4">
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">DuckDB Analytical SQL Workbench</h2>
              <p className="text-xs text-slate-500">
                Direct read-only SQL over the harmonized investment tables (mirrors Arcesium's DuckDB / Snowflake Direct Share layer).
              </p>
            </div>
            <button
              onClick={() => runSql(sql)}
              disabled={running}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium bg-teal-700 hover:bg-teal-800 text-white rounded-lg disabled:opacity-50"
            >
              <Play className="w-3.5 h-3.5" />
              {running ? 'Running...' : 'Execute SQL'}
            </button>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {samples.map((s) => (
              <button
                key={s.name}
                onClick={() => {
                  setSql(s.sql);
                  runSql(s.sql);
                }}
                className="px-2.5 py-1 text-[11px] font-medium bg-slate-100 hover:bg-teal-50 hover:text-teal-800 text-slate-700 rounded-md border border-slate-200 transition"
              >
                {s.name}
              </button>
            ))}
          </div>

          <textarea
            rows={6}
            value={sql}
            onChange={(e) => setSql(e.target.value)}
            className="w-full font-mono text-xs bg-slate-950 text-emerald-300 rounded-lg p-3.5 focus:outline-none focus:ring-2 focus:ring-teal-500"
          />

          {error && (
            <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
              {error}
            </div>
          )}
        </div>

        {result && (
          <div className="bg-white border border-slate-200 rounded-xl overflow-hidden shadow-xs">
            <div className="px-4 py-2.5 bg-slate-50 border-b border-slate-200 flex items-center justify-between text-xs text-slate-600">
              <span>{result.row_count} rows returned</span>
              <span className="font-mono text-teal-700 font-medium">DuckDB · {result.elapsed_ms} ms</span>
            </div>
            <div className="overflow-x-auto max-h-96">
              <table className="w-full text-xs">
                <thead className="bg-slate-50/80 border-b border-slate-200 text-slate-500">
                  <tr>
                    {result.columns.map((c) => (
                      <th key={c} className="px-3 py-2 text-left font-mono font-medium">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {result.rows.map((row, idx) => (
                    <tr key={idx} className="hover:bg-slate-50">
                      {result.columns.map((c) => (
                        <td key={c} className="px-3 py-2 font-mono text-[11px] text-slate-800 whitespace-nowrap">
                          {row[c] === null || row[c] === undefined ? 'NULL' : String(row[c])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
