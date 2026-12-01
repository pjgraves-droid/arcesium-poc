import { useEffect, useRef, useState } from 'react';
import { Bot, Send, Sparkles, Wrench } from 'lucide-react';
import { post, useApp } from '../lib';
import { Drawer, Pill } from '../ui';

type Answer = { answer: string; mode: string; model: string; tools: { tool: string; input?: Record<string, unknown>; sql?: string; rows?: number }[]; citations: string[]; ai_audit_id: string; latency_ms: number };
type Msg = { role: 'user' | 'ai'; text: string; meta?: Answer };

const SUGGESTED = [
  'Which reconciliation breaks are open and what is the likely root cause?',
  'Are any compliance rules in breach or warning?',
  'How much idle cash can we sweep and what is the pickup?',
  'Where does our margin replication disagree with the brokers?',
  'Which exceptions are past SLA?',
  'Summarise NAV and performance for each fund',
];

function Md({ text }: { text: string }) {
  return (
    <div className="space-y-1">
      {text.split('\n').map((l, i) => {
        const html = l
          .replace(/&/g, '&amp;').replace(/</g, '&lt;')
          .replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')
          .replace(/`([^`]+)`/g, '<code class="px-1 rounded bg-[#EFE8DF] text-[#B06C49] text-[10.5px] font-semibold">$1</code>');
        const bullet = /^\s*[-•]\s/.test(l);
        return <p key={i} className={bullet ? 'pl-3 relative before:content-["•"] before:absolute before:left-0 before:text-[#D58A5D]' : ''}
          dangerouslySetInnerHTML={{ __html: bullet ? html.replace(/^\s*[-•]\s/, '') : html }} />;
      })}
    </div>
  );
}

export function CopilotDrawer({ open, initial, onClose }: { open: boolean; initial?: string; onClose: () => void }) {
  const { meta } = useApp();
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [q, setQ] = useState('');
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const ask = async (question: string) => {
    if (!question.trim()) return;
    setMsgs((m) => [...m, { role: 'user', text: question }]);
    setQ('');
    setBusy(true);
    try {
      const r = await post<Answer>('ai/copilot', { question });
      setMsgs((m) => [...m, { role: 'ai', text: r.answer, meta: r }]);
    } catch (e) {
      setMsgs((m) => [...m, { role: 'ai', text: `Error: ${(e as Error).message}` }]);
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    if (open && initial) ask(initial);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initial]);
  useEffect(() => {
    end.current?.scrollIntoView({ behavior: 'smooth' });
  }, [msgs, busy]);
  return (
    <Drawer open={open} onClose={onClose} width="w-[620px]" title={<span className="flex items-center gap-2"><Sparkles className="w-4 h-4 text-[#D58A5D]" />Ops Copilot</span>}
      subtitle={`Grounded in platform tools · entitlements of ${meta?.user.name} · every answer logged to the AI audit trail`}>
      <div className="flex flex-col h-full -m-5">
        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {msgs.length === 0 && (
            <div>
              <div className="text-xs text-[#5C646B] mb-3">The Copilot plans which platform tools to call (ledger, recs, compliance, treasury, risk, SQL), executes them under your entitlements and cites the records it used.</div>
              <div className="grid grid-cols-1 gap-2">
                {SUGGESTED.map((s) => (
                  <button key={s} onClick={() => ask(s)} className="text-left text-xs px-3 py-2 rounded-md border border-[#E0D2C0] hover:border-[#D58A5D] hover:bg-[#D58A5D]/5">{s}</button>
                ))}
              </div>
            </div>
          )}
          {msgs.map((m, i) => m.role === 'user' ? (
            <div key={i} className="flex justify-end"><div className="max-w-[85%] px-3.5 py-2 rounded-lg bg-[#333F48] text-white text-xs">{m.text}</div></div>
          ) : (
            <div key={i} className="flex gap-2.5">
              <div className="w-7 h-7 rounded-full bg-[#D58A5D] flex items-center justify-center shrink-0"><Bot className="w-4 h-4 text-[#2A3037]" /></div>
              <div className="flex-1 min-w-0 text-xs leading-relaxed text-[#2A3037]">
                <Md text={m.text} />
                {m.meta && (
                  <div className="mt-2.5 p-2.5 rounded-md bg-[#F7F4EF] border border-[#EFE8DF] space-y-1.5">
                    <div className="flex items-center gap-1.5 flex-wrap text-[10px] text-[#5C646B]">
                      <Wrench className="w-3 h-3" /> Tools:
                      {m.meta.tools.map((t, j) => <Pill key={j} tone="info">{t.tool}</Pill>)}
                      <span className="ml-auto">{m.meta.mode} · {m.meta.latency_ms} ms · <b>{m.meta.ai_audit_id}</b></span>
                    </div>
                    {m.meta.tools.filter((t) => t.sql).map((t, j) => <pre key={j} className="text-[10px] bg-white border border-[#E0D2C0] rounded p-2 overflow-x-auto">{t.sql}</pre>)}
                    {m.meta.citations.length > 0 && (
                      <div className="flex items-center gap-1 flex-wrap text-[10px] text-[#5C646B]">Cited: {m.meta.citations.map((c) => <Pill key={c} tone="neutral">{c}</Pill>)}</div>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}
          {busy && <div className="text-xs text-[#5C646B] flex items-center gap-2"><Sparkles className="w-3.5 h-3.5 animate-pulse text-[#D58A5D]" />Planning tool calls…</div>}
          <div ref={end} />
        </div>
        <div className="border-t border-[#E0D2C0] p-3 flex gap-2 bg-white">
          <input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && ask(q)} placeholder="Ask about breaks, NAV, cash, margin, compliance… or 'sql: SELECT …'"
            className="flex-1 px-3 py-2 text-xs border border-[#E0D2C0] rounded-md focus:outline-none focus:ring-2 focus:ring-[#D58A5D]/40" data-testid="copilot-input" />
          <button onClick={() => ask(q)} disabled={busy} className="px-3 rounded-md bg-[#333F48] text-white disabled:opacity-50"><Send className="w-4 h-4" /></button>
        </div>
      </div>
    </Drawer>
  );
}
