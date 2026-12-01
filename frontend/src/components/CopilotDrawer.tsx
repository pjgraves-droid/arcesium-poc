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
    <div className="fixed inset-0 bg-[#2A3037]/45 z-50 flex justify-end">
      <div className="bg-white w-full max-w-md h-full shadow-2xl flex flex-col border-l border-[#E0D2C0]">
        <div className="px-4 py-3.5 bg-[#333F48] text-white flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-[#D58A5D]" />
            <div>
              <div className="font-serif-bj text-sm font-bold">Aquata Ops Copilot</div>
              <div className="text-[11px] text-[#E0D2C0]">Live DuckDB Context · Arcesium Intelligence POC</div>
            </div>
          </div>
          <button onClick={onClose} className="text-[#E0D2C0] hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-3 border-b border-[#E0D2C0] flex flex-wrap gap-1.5 bg-[#F7F4EF]">
          {PRESETS.map((p) => (
            <button
              key={p}
              onClick={() => sendPrompt(p)}
              className="text-[11px] px-2.5 py-1 rounded-full bg-white border border-[#E0D2C0] hover:border-[#B06C49] text-[#2A3037]"
            >
              {p}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {messages.map((m, idx) => (
            <div
              key={idx}
              className={`rounded-md px-3.5 py-2.5 text-xs leading-relaxed whitespace-pre-wrap ${
                m.role === 'user'
                  ? 'bg-[#333F48] text-white ml-8'
                  : 'bg-[#F7F4EF] text-[#2A3037] mr-4 border border-[#E0D2C0]'
              }`}
            >
              {m.text}
              {m.mode && (
                <div className="mt-1.5 text-[10px] text-[#8C8C8C] uppercase tracking-wider">
                  Engine: {m.mode}
                </div>
              )}
            </div>
          ))}
          {loading && <div className="text-xs text-[#8C8C8C] italic">Querying live DuckDB operational state...</div>}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendPrompt(input);
          }}
          className="p-3 border-t border-[#E0D2C0] flex items-center gap-2 bg-white"
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about breaks, P&L, margin, financing..."
            className="flex-1 text-xs border border-[#E0D2C0] rounded-md px-3 py-2 focus:outline-none focus:border-[#B06C49]"
          />
          <button
            type="submit"
            disabled={loading}
            className="p-2 bg-[#D58A5D] hover:bg-[#c87d50] text-[#2A3037] rounded-md disabled:opacity-50"
          >
            <Send className="w-4 h-4" />
          </button>
        </form>
      </div>
    </div>
  );
}
