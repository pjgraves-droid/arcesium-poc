import { useState, type ReactNode } from 'react';
import {
  LayoutDashboard,
  Layers,
  GitCompareArrows,
  Landmark,
  Database,
  Plug,
  Sparkles,
  Activity,
} from 'lucide-react';
import { OverviewTab } from './components/OverviewTab';
import { DataStackTab } from './components/DataStackTab';
import { ReconciliationTab } from './components/ReconciliationTab';
import { TreasuryTab } from './components/TreasuryTab';
import { AquataTab } from './components/AquataTab';
import { ApiConnectionsTab } from './components/ApiConnectionsTab';
import { CopilotDrawer } from './components/CopilotDrawer';

type TabId = 'overview' | 'datastack' | 'reconciliations' | 'treasury' | 'aquata' | 'connections';

const NAV_ITEMS: Array<{ id: TabId; label: string; group: string; icon: typeof LayoutDashboard }> = [
  { id: 'overview', label: 'Command Center', group: 'OPTERRA OPERATIONS', icon: LayoutDashboard },
  { id: 'datastack', label: 'Financial Data Stack', group: 'OPTERRA OPERATIONS', icon: Layers },
  { id: 'reconciliations', label: 'Reconciliations', group: 'OPTERRA OPERATIONS', icon: GitCompareArrows },
  { id: 'treasury', label: 'Treasury & Margin', group: 'OPTERRA OPERATIONS', icon: Landmark },
  { id: 'aquata', label: 'Aquata SQL & Catalog', group: 'AQUATA DATA PLATFORM', icon: Database },
  { id: 'connections', label: 'API Connections', group: 'AQUATA DATA PLATFORM', icon: Plug },
];

const TITLES: Record<TabId, { title: string; subtitle: string }> = {
  overview: {
    title: 'Investment Lifecycle Command Center',
    subtitle: 'Unified front-to-back NAV, P&L, reconciliation gates, and counterparty risk',
  },
  datastack: {
    title: 'Opterra Financial Data Stack',
    subtitle: 'Golden-source Security Master, PositionService live book, and automated DQ rules',
  },
  reconciliations: {
    title: 'Opterra Any-to-Any Reconciliations',
    subtitle: 'Automated internal vs. prime broker/custodian matching, break triage, and live CSV feed ingestion',
  },
  treasury: {
    title: 'Opterra Treasury & Margin Optimization',
    subtitle: 'Counterparty financing spreads, collateral tracking, and interactive what-if reallocation simulator',
  },
  aquata: {
    title: 'Aquata Data Platform & DuckDB Workbench',
    subtitle: 'Governed financial data catalog, lineage metadata, and sub-5ms analytical SQL querying',
  },
  connections: {
    title: 'External API Connections & Data Feeds',
    subtitle: 'Publicly documented REST connectors for Confluence, Snowflake, S&P Global Market Intelligence, Bloomberg, FactSet, and AWS',
  },
};

export default function V1App({ switcher }: { switcher?: ReactNode }) {
  const [tab, setTab] = useState<TabId>('overview');
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [copilotPrompt, setCopilotPrompt] = useState<string | null>(null);

  const openCopilotWith = (prompt?: string) => {
    setCopilotPrompt(prompt ?? null);
    setCopilotOpen(true);
  };

  return (
    <div className="min-h-screen flex bg-[#F7F4EF] text-[#2A3037]">
      {/* Onyx Sidebar */}
      <aside className="w-64 bg-[#333F48] text-[#F7F4EF] flex flex-col shrink-0 border-r border-[#2A3037]">
        <div className="px-5 py-5 border-b border-white/10">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded bg-[#D58A5D] text-[#2A3037] flex items-center justify-center font-serif-bj font-bold text-base">
              M
            </div>
            <div>
              <div className="font-serif-bj text-base font-bold text-white tracking-tight leading-tight">
                Meridian Ops
              </div>
              <div className="text-[10px] text-[#D58A5D] uppercase tracking-widest font-medium mt-0.5">
                Arcesium-Class POC
              </div>
            </div>
          </div>
        </div>

        <nav className="flex-1 px-3 py-5 space-y-6">
          {['OPTERRA OPERATIONS', 'AQUATA DATA PLATFORM'].map((group) => (
            <div key={group}>
              <div className="px-2.5 mb-2 text-[10px] font-semibold tracking-widest text-[#E0D2C0]/70">
                {group}
              </div>
              <div className="space-y-1">
                {NAV_ITEMS.filter((i) => i.group === group).map((item) => {
                  const Icon = item.icon;
                  const active = tab === item.id;
                  return (
                    <button
                      key={item.id}
                      onClick={() => setTab(item.id)}
                      className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-md text-xs font-medium transition ${
                        active
                          ? 'bg-[#D58A5D] text-[#2A3037] font-semibold'
                          : 'text-[#F7F4EF]/85 hover:bg-white/10 hover:text-white'
                      }`}
                    >
                      <Icon className="w-4 h-4 shrink-0" />
                      {item.label}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="p-3.5 border-t border-white/10">
          <button
            onClick={() => openCopilotWith()}
            className="w-full flex items-center justify-center gap-2 px-3 py-2.5 rounded-md bg-[#D58A5D] hover:bg-[#c87d50] text-[#2A3037] text-xs font-semibold transition"
          >
            <Sparkles className="w-4 h-4" />
            Aquata Ops Copilot
          </button>
          <div className="mt-3 px-1 flex items-center justify-between text-[10px] text-[#E0D2C0]/75">
            <span className="flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 rounded-full bg-[#00883C]" />
              DuckDB Engine Live
            </span>
            <a
              href="https://devin-gtm.devinenterprise.com/sessions/c0c14a0d957340b09b046505490c4d44"
              target="_blank"
              rel="noreferrer"
              className="text-[#E0D2C0] hover:text-white underline underline-offset-2"
            >
              Request changes
            </a>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="bg-white border-b border-[#E0D2C0] px-6 py-4 flex items-center justify-between gap-4">
          <div>
            <h1 className="font-serif-bj text-xl font-bold text-[#2A3037] leading-tight">
              {TITLES[tab].title}
            </h1>
            <p className="text-xs text-[#5C646B] mt-0.5">{TITLES[tab].subtitle}</p>
          </div>
          <div className="flex items-center gap-3">
            {switcher}
            <span className="hidden sm:inline-flex items-center gap-1.5 text-xs text-[#2A3037] bg-[#F7F4EF] border border-[#E0D2C0] px-3 py-1 rounded-full">
              <Activity className="w-3.5 h-3.5 text-[#B06C49]" />
              3 Funds · 4 Counterparties · 18 Positions
            </span>
            <button
              onClick={() => openCopilotWith()}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold bg-[#333F48] hover:bg-[#2A3037] text-white rounded-md transition"
            >
              <Sparkles className="w-3.5 h-3.5 text-[#D58A5D]" />
              Ask Copilot
            </button>
          </div>
        </header>

        <main className="flex-1 p-6 overflow-y-auto">
          {tab === 'overview' && <OverviewTab onNavigate={(t) => setTab(t as TabId)} />}
          {tab === 'datastack' && <DataStackTab />}
          {tab === 'reconciliations' && <ReconciliationTab onOpenCopilot={(p) => openCopilotWith(p)} />}
          {tab === 'treasury' && <TreasuryTab onOpenCopilot={(p) => openCopilotWith(p)} />}
          {tab === 'aquata' && <AquataTab />}
          {tab === 'connections' && <ApiConnectionsTab />}
        </main>
      </div>

      <CopilotDrawer
        open={copilotOpen}
        initialPrompt={copilotPrompt}
        onClose={() => {
          setCopilotOpen(false);
          setCopilotPrompt(null);
        }}
      />
    </div>
  );
}
