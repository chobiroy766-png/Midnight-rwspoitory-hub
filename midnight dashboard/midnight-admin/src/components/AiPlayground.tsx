import { useState } from 'react';
import { Bot, KeyRound, Send, Sparkles } from 'lucide-react';
import { getAiStatus, testAi } from '../api/client';
import { GameIcon, Skeleton, Spinner } from './ui/basics';
import { cn, fmtNum } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useGames } from '../lib/games';
import { useToast } from '../lib/toast';

const EXAMPLES = ['How long do I have to wait?', 'Wie funktioniert ein Carry?', 'Can you carry me?', 'Someone asked for my password'];

export function AiStatusBar({ dirty }: { dirty: boolean }) {
  const st = useApi(getAiStatus, []);
  const d = st.data;
  if (!d) return <Skeleton className="h-16" />;
  if (!d.configured) {
    return (
      <div className="flex items-start gap-3 rounded-xl border border-st-progress/30 bg-st-progress/[0.07] px-4 py-3">
        <KeyRound className="mt-0.5 h-4 w-4 shrink-0 text-st-progress" />
        <div className="text-[13px] leading-relaxed">
          <p className="font-semibold">No Gemini API key yet</p>
          <p className="text-muted">Create a key in Google AI Studio and add it as <code className="text-white">GEMINI_API_KEY</code> to the bot’s environment. The assistant starts by itself after the restart. Never paste the key anywhere else.</p>
        </div>
      </div>
    );
  }
  const pct = d.daily_limit ? Math.min(100, Math.round((d.today.requests / d.daily_limit) * 100)) : 0;
  return (
    <div className="grid gap-2.5 sm:grid-cols-4">
      {([
        ['Status', <span key="s" className={cn('inline-flex items-center gap-1.5', d.enabled ? 'text-st-open' : 'text-muted')}><span className={cn('h-2 w-2 rounded-full', d.enabled ? 'bg-st-open' : 'bg-white/30')} />{d.enabled ? 'Active' : 'Turned off'}{dirty ? ' · unsaved' : ''}</span>],
        ['Answers today', <span key="t" className="tnum">{fmtNum(d.today.requests)}{d.daily_limit ? <span className="text-xs font-normal text-muted"> / {fmtNum(d.daily_limit)}</span> : null}</span>],
        ['Tickets helped', <span key="h" className="tnum">{fmtNum(d.tickets_helped)}</span>],
        ['Model', <span key="m" className="truncate text-sm">{d.model}</span>],
      ] as [string, React.ReactNode][]).map(([k, v]) => (
        <div key={k} className="min-w-0 rounded-xl border border-white/[0.06] bg-black/15 px-3.5 py-2.5">
          <p className="text-[11px] text-muted">{k}</p>
          <p className="truncate text-base font-semibold">{v}</p>
          {k === 'Answers today' && d.daily_limit > 0 && <span className="mt-1.5 block h-1 overflow-hidden rounded bg-white/[0.07]"><span className="block h-full rounded bg-brand-orange" style={{ width: `${pct}%` }} /></span>}
        </div>
      ))}
    </div>
  );
}

export function AiPlayground({ name }: { name: string }) {
  const { games } = useGames();
  const toast = useToast();
  const [game, setGame] = useState(games[0]?.code ?? 'BF');
  const [q, setQ] = useState('');
  const [busy, setBusy] = useState(false);
  const [chat, setChat] = useState<{ q: string; a: string; s: number }[]>([]);
  const ask = async (question = q) => {
    if (!question.trim()) return;
    setBusy(true);
    try {
      const r = await testAi(game, question.trim());
      setChat((c) => [...c, { q: question.trim(), a: r.answer, s: r.seconds }].slice(-4));
      setQ('');
    } catch (e) {
      toast.apiError(e, 'The assistant could not answer');
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-white/[0.07] bg-black/10 p-3.5">
      <div className="flex flex-wrap items-center gap-2">
        <Sparkles className="h-4 w-4 text-brand-orange" />
        <p className="flex-1 text-sm font-medium">Try it <span className="text-xs font-normal text-muted">· uses the saved settings, counts toward the daily limit</span></p>
        <label htmlFor="ai-game" className="sr-only">Game</label>
        <select id="ai-game" className="input h-8 w-auto text-xs" value={game} onChange={(e) => setGame(e.target.value)}>
          {games.map((g) => <option key={g.code} value={g.code}>{g.name}</option>)}
        </select>
      </div>
      {chat.length > 0 && (
        <ul className="flex flex-col gap-2.5">
          {chat.map((m, i) => (
            <li key={i} className="flex flex-col gap-1.5">
              <p className="self-end rounded-2xl rounded-br-md bg-brand/20 px-3 py-2 text-[13px]">{m.q}</p>
              <div className="flex max-w-[90%] items-start gap-2">
                <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#5865F2]/25 text-[#9AA3FF]"><Bot className="h-3.5 w-3.5" /></span>
                <div className="rounded-2xl rounded-tl-md bg-white/[0.06] px-3 py-2 text-[13px]">
                  <p className="whitespace-pre-wrap leading-relaxed">{m.a}</p>
                  <p className="mt-1 text-[10px] text-muted">{name} · {m.s}s</p>
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
      {chat.length === 0 && (
        <div className="flex flex-wrap gap-1.5">
          {EXAMPLES.map((e) => <button key={e} type="button" className="btn btn-xs" disabled={busy} onClick={() => ask(e)}>{e}</button>)}
        </div>
      )}
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); ask(); }}>
        <span className="mt-1.5 hidden sm:block"><GameIcon code={game} size={20} /></span>
        <label htmlFor="ai-q" className="sr-only">Question</label>
        <input id="ai-q" className="input h-9 flex-1" maxLength={1000} placeholder="Ask like a customer would…" value={q} onChange={(e) => setQ(e.target.value)} />
        <button type="submit" className="btn btn-primary btn-sm" disabled={busy || !q.trim()}>{busy ? <Spinner /> : <Send className="h-3.5 w-3.5" />}Ask</button>
      </form>
    </div>
  );
}
