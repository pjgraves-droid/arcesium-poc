import { useEffect, useState } from 'react';
import { Sparkles, Send, X } from 'lucide-react';
import { apiPost } from '../api';

interface Message {
  role: 'user' | 'assistant';
  text: string;
  mode?: string;
}

const PRESETS = [
  'What is blocking NAV sign-off right now?',
  'Where can we cut prime broker financing costs?',
  'Explain today’s top P&L drivers across funds',
];

export function CopilotDrawer({
  open,
  initialPrompt,
  onClose,
}: {
  open: boolean;
  initialPrompt: string | null;
  onClose: () => void;
}) {
  const [messages, setMessages] = useState<Message[]>([
    {
      role: 'assistant',
      text: 'Ask me about live portfolio P&L attribution, open reconciliation breaks, or prime broker financing optimization.',
    },
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);

  const sendPrompt = async (prompt: string) => {
    const trimmed = prompt.trim();
    if (!trimmed || loading) return;
    setMessages((prev) => [...prev, { role: 'user', text: trimmed }]);
    setInput('');
    setLoading(true);
    try {
      const res = await apiPost<{ answer: string; mode: string }>('/api/copilot/ask', { prompt: trimmed });
      setMessages((prev) => [...prev, { role: 'assistant', text: res.answer, mode: res.mode }]);
    } catch (e: unknown) {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: `Error: ${e instanceof Error ? e.message : String(e)}` },
      ]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open && initialPrompt) {
      sendPrompt(initialPrompt);
    }
  }, [open, initialPrompt]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 bg-slate-900/40 z-50 flex justify-end">
      <div className="bg-white w-full max-w-md h-full shadow-2xl flex flex-col">
        <div className="px-4 py-3.5 bg-slate-950 text-white flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-teal-400" />
            <div>
              <div className="text-sm font-semibold">Aquata Ops Copilot</div>
              <div className="text-[11px] text-slate-400">Live DuckDB Context · Arcesium Intelligence POC</div>
            </div>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-3 border-b border-slate-200 flex flex-wrap gap-1.5 bg-slate-50">
          {PRESETS.map((p) => (
            <button
              key={p}
              onClick={() => sendPrompt(p)}
              className="text-[11px] px-2.5 py-1 rounded-full bg-white border border-slate-200 hover:border-teal-500 text-slate-700"
            >
              {p}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {messages.map((m, idx) => (
            <div
              key={idx}
              className={`rounded-xl px-3.5 py-2.5 text-xs leading-relaxed whitespace-pre-wrap ${
                m.role === 'user'
                  ? 'bg-teal-700 text-white ml-8'
                  : 'bg-slate-100 text-slate-800 mr-4 border border-slate-200'
              }`}
            >
              {m.text}
              {m.mode && (
                <div className="mt-1.5 text-[10px] text-slate-400 uppercase tracking-wider">
                  Engine: {m.mode}
                </div>
              )}
            </div>
          ))}
          {loading && <div className="text-xs text-slate-400 italic">Querying live DuckDB operational state...</div>}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendPrompt(input);
          }}
          className="p-3 border-t border-slate-200 flex items-center gap-2"
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about breaks, P&L, margin, financing..."
            className="flex-1 text-xs border border-slate-300 rounded-lg px-3 py-2 focus:outline-none focus:border-teal-500"
          />
          <button
            type="submit"
            disabled={loading}
            className="p-2 bg-teal-700 hover:bg-teal-800 text-white rounded-lg disabled:opacity-50"
          >
            <Send className="w-4 h-4" />
          </button>
        </form>
      </div>
    </div>
  );
}
