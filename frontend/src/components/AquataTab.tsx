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
        <div className="bg-white border border-[#E0D2C0] rounded-md p-4">
          <div className="flex items-center gap-2 mb-3">
            <Database className="w-4 h-4 text-[#B06C49]" />
            <h2 className="font-serif-bj text-base font-bold text-[#B06C49]">Aquata Governed Data Catalog</h2>
          </div>
          <div className="space-y-2">
            {catalog.map((t) => (
              <button
                key={t.table_name}
                onClick={() => setSelectedTable(t)}
                className={`w-full text-left p-2.5 rounded-md border transition ${
                  selectedTable?.table_name === t.table_name
                    ? 'border-[#B06C49] bg-[#EFE8DF]'
                    : 'border-[#E0D2C0] hover:bg-[#F7F4EF]'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs font-semibold text-[#2A3037]">{t.table_name}</span>
                  <span className="text-[11px] text-[#5C646B] tabular-nums">{t.row_count} rows</span>
                </div>
                <div className="text-[11px] text-[#B06C49] font-medium mt-0.5">{t.domain}</div>
              </button>
            ))}
          </div>
        </div>

        {selectedTable && (
          <div className="bg-white border border-[#E0D2C0] rounded-md p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#5C646B] flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-[#B06C49]" />
                Lineage & Schema: {selectedTable.table_name}
              </h3>
            </div>
            <p className="text-xs text-[#5C646B]">{selectedTable.description}</p>
            <div className="text-[11px] bg-[#F7F4EF] border border-[#E0D2C0] rounded-md p-2.5 space-y-1">
              <div className="text-[#5C646B]">
                Upstream: <span className="text-[#2A3037] font-semibold">{selectedTable.upstream}</span>
              </div>
              <div className="text-[#5C646B] flex items-center gap-1">
                <ArrowRight className="w-3 h-3 text-[#B06C49]" />
                Downstream: <span className="text-[#2A3037] font-semibold">{selectedTable.downstream}</span>
              </div>
            </div>
            <div className="max-h-48 overflow-y-auto divide-y divide-[#E0D2C0]/50 text-[11px] font-mono">
              {selectedTable.columns.map((c) => (
                <div key={c.name} className="py-1 flex items-center justify-between">
                  <span className="text-[#2A3037]">{c.name}</span>
                  <span className="text-[#8C8C8C]">{c.type}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Right: DuckDB SQL Workbench */}
      <div className="lg:col-span-8 space-y-4">
        <div className="bg-white border border-[#E0D2C0] rounded-md p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-serif-bj text-base font-bold text-[#B06C49]">DuckDB Analytical SQL Workbench</h2>
              <p className="text-xs text-[#5C646B]">
                Direct read-only SQL over the harmonized investment tables (mirrors Arcesium's DuckDB / Snowflake Direct Share layer).
              </p>
            </div>
            <button
              onClick={() => runSql(sql)}
              disabled={running}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold bg-[#D58A5D] hover:bg-[#c87d50] text-[#2A3037] rounded-md disabled:opacity-50"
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
                className="px-2.5 py-1 text-[11px] font-medium bg-[#F7F4EF] hover:bg-[#EFE8DF] text-[#2A3037] rounded border border-[#E0D2C0] transition"
              >
                {s.name}
              </button>
            ))}
          </div>

          <textarea
            rows={6}
            value={sql}
            onChange={(e) => setSql(e.target.value)}
            className="w-full font-mono text-xs bg-[#2A3037] text-[#F7F4EF] rounded-md p-3.5 focus:outline-none focus:ring-2 focus:ring-[#D58A5D]"
          />

          {error && (
            <div className="text-xs text-[#DA291C] bg-[#DA291C]/10 border border-[#DA291C]/30 rounded-md px-3 py-2">
              {error}
            </div>
          )}
        </div>

        {result && (
          <div className="bg-white border border-[#E0D2C0] rounded-md overflow-hidden">
            <div className="px-4 py-2.5 bg-[#EFE8DF] border-b border-[#E0D2C0] flex items-center justify-between text-xs text-[#2A3037]">
              <span>{result.row_count} rows returned</span>
              <span className="font-mono text-[#B06C49] font-semibold">DuckDB · {result.elapsed_ms} ms</span>
            </div>
            <div className="overflow-x-auto max-h-96">
              <table className="w-full text-xs">
                <thead className="bg-[#F7F4EF] border-b border-[#E0D2C0] text-[#5C646B]">
                  <tr>
                    {result.columns.map((c) => (
                      <th key={c} className="px-3 py-2 text-left font-mono font-semibold">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E0D2C0]/50">
                  {result.rows.map((row, idx) => (
                    <tr key={idx} className="hover:bg-[#F7F4EF]">
                      {result.columns.map((c) => (
                        <td key={c} className="px-3 py-2 font-mono text-[11px] text-[#2A3037] whitespace-nowrap">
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
