import { useState } from 'react';
import { Award, BookOpen, Brain, Cake, Crown, Flame, Gift, Lightbulb, Lock, MessageSquareQuote, PartyPopper, Send, Star, Trophy, Zap, type LucideIcon } from 'lucide-react';
import { portal } from '../api/client';
import type { Achievement, FunBoard, FunState, SuggestionStatus } from '../api/types';
import { Avatar, EmptyState, Panel, RelTime, Skeleton, Spinner } from '../components/ui/basics';
import { cn } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';
import { WordBoard } from './WordBoard';

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const ICONS: Record<string, LucideIcon> = {
  first_carry: Star, regular: Zap, veteran: Crown, reviewer: MessageSquareQuote, streak_7: Flame, streak_30: Flame,
  wordsmith: BookOpen, lexicon: BookOpen, big_brain: Brain, ideas: Lightbulb, lucky: Gift, party: PartyPopper,
};
const SUGGESTION_STYLE: Record<SuggestionStatus, [string, string]> = {
  open: ['Voting', 'bg-brand/15 text-brand-soft'], accepted: ['Accepted', 'bg-st-open/15 text-st-open'],
  declined: ['Declined', 'bg-danger/15 text-danger-soft'], done: ['Done', 'bg-st-open/15 text-st-open'],
};

function Tile({ icon: Icon, color, title, children, className }: { icon: LucideIcon; color: string; title: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={cn('glass relative flex flex-col gap-3 overflow-hidden p-4 sm:p-5', className)}>
      <span aria-hidden="true" className="pointer-events-none absolute -right-10 -top-12 h-32 w-32 rounded-full opacity-50 blur-2xl" style={{ background: `radial-gradient(closest-side, ${color}55, transparent)` }} />
      <div className="relative flex items-center gap-2.5">
        <span className="icon-tile h-8 w-8 ring-1 ring-inset ring-white/10" style={{ background: `linear-gradient(180deg, ${color}38, ${color}12)`, color }}><Icon className="h-4 w-4" /></span>
        <h2 className="text-sm font-semibold">{title}</h2>
      </div>
      <div className="relative flex flex-1 flex-col gap-3">{children}</div>
    </section>
  );
}

function Streak({ fun, onChange }: { fun: FunState; onChange: (f: FunState) => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const d = fun.daily;
  const claim = async () => {
    setBusy(true);
    try {
      const r = await portal.claimDaily();
      onChange({ ...fun, daily: r.daily, next_reset: r.next_reset });
      toast.success(`Day ${r.daily.streak} 🔥`, r.lost ? 'You missed a day, so the streak started over.' : 'Come back tomorrow to keep it going.');
    } catch (e) {
      toast.apiError(e, 'Could not claim');
    } finally {
      setBusy(false);
    }
  };
  const week = Array.from({ length: 7 }, (_, i) => i < (d.streak % 7 || (d.streak ? 7 : 0)));
  return (
    <Tile icon={Flame} color="#FF9F0A" title="Daily streak">
      <div className="flex items-baseline gap-2">
        <span className="tnum text-[34px] font-bold leading-none text-white">{d.streak}</span>
        <span className="text-xs text-muted">day{d.streak === 1 ? '' : 's'} · best {d.best}</span>
      </div>
      <div className="flex gap-1.5" aria-label="This week">
        {week.map((on, i) => <span key={i} className={cn('h-2 flex-1 rounded-full', on ? 'bg-gradient-to-r from-[#FFB340] to-[#FF6B2C]' : 'bg-white/[0.08]')} />)}
      </div>
      {d.claimed_today ? (
        <p className="text-xs text-muted">Claimed ✓ · next one <RelTime unix={fun.next_reset} /></p>
      ) : (
        <button type="button" className="btn btn-sm btn-primary mt-auto" onClick={claim} disabled={busy}>{busy ? <Spinner /> : <Flame className="h-3.5 w-3.5" />}Claim today</button>
      )}
    </Tile>
  );
}

function Birthday({ fun, onChange }: { fun: FunState; onChange: (f: FunState) => void }) {
  const toast = useToast();
  const [month, setMonth] = useState(fun.birthday?.month ?? 1);
  const [day, setDay] = useState(fun.birthday?.day ?? 1);
  const [editing, setEditing] = useState(!fun.birthday);
  const [busy, setBusy] = useState(false);
  const save = async (clear = false) => {
    setBusy(true);
    try {
      const r = await portal.setBirthday(clear ? null : month, clear ? null : day);
      onChange({ ...fun, birthday: r.birthday });
      setEditing(!r.birthday);
      toast.success(r.birthday ? 'Birthday saved 🎂' : 'Birthday removed');
    } catch (e) {
      toast.apiError(e, 'Could not save');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Tile icon={Cake} color="#FF6B8A" title="Birthday">
      {fun.birthday && !editing ? (
        <>
          <p className="text-[22px] font-bold leading-tight text-white">{fun.birthday.day}. {MONTHS[fun.birthday.month - 1]}</p>
          <p className="text-xs text-muted">The bot wishes you a happy birthday in the server on the day.</p>
          <div className="mt-auto flex gap-2"><button type="button" className="btn btn-xs" onClick={() => setEditing(true)}>Change</button><button type="button" className="btn btn-xs" onClick={() => save(true)} disabled={busy}>Remove</button></div>
        </>
      ) : (
        <>
          <p className="text-xs text-muted">Get a shoutout from the whole server on your day.</p>
          <div className="mt-auto flex gap-2">
            <label className="sr-only" htmlFor="bd-d">Day</label>
            <select id="bd-d" className="input h-8 w-20" value={day} onChange={(e) => setDay(Number(e.target.value))}>{Array.from({ length: 31 }, (_, i) => <option key={i} value={i + 1}>{i + 1}</option>)}</select>
            <label className="sr-only" htmlFor="bd-m">Month</label>
            <select id="bd-m" className="input h-8 min-w-0 flex-1" value={month} onChange={(e) => setMonth(Number(e.target.value))}>{MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</select>
            <button type="button" className="btn btn-sm btn-primary" onClick={() => save()} disabled={busy}>{busy ? <Spinner /> : 'Save'}</button>
          </div>
        </>
      )}
    </Tile>
  );
}

function WordStats({ fun }: { fun: FunState }) {
  const w = fun.word;
  return (
    <Tile icon={BookOpen} color="#64D2FF" title="Word game">
      {w.words === 0 ? <p className="text-xs leading-relaxed text-muted">Find the longest word that contains the letters the bot posts in general. Join the next round there.</p> : (
        <>
          <div className="flex items-baseline gap-2"><span className="tnum text-[34px] font-bold leading-none text-white">{w.points}</span><span className="text-xs text-muted">points{w.rank ? ` · #${w.rank}` : ''}</span></div>
          <p className="text-xs text-muted"><b className="text-white">{w.wins}</b> wins · {w.words} rounds played</p>
          {w.best_word && <p className="mt-auto truncate rounded-xl bg-black/25 px-3 py-2 text-xs text-[#C5CCDB]">Best word <b className="text-white">{w.best_word}</b> ({w.best_len})</p>}
        </>
      )}
    </Tile>
  );
}

function Badge({ a }: { a: Achievement }) {
  const Icon = ICONS[a.key] ?? Award;
  return (
    <li className={cn('relative flex items-center gap-3 rounded-2xl border px-3 py-2.5 transition', a.unlocked ? 'border-[#F1C45A]/30 bg-gradient-to-b from-[#F1C45A]/[0.10] to-transparent' : 'border-white/[0.07] bg-white/[0.02]')}
      title={a.description}>
      <span className={cn('flex h-10 w-10 shrink-0 items-center justify-center rounded-full', a.unlocked ? 'text-[#2A1E00]' : 'bg-white/[0.06] text-muted')}
        style={a.unlocked ? { background: 'radial-gradient(circle at 35% 30%, #FFE27A, #C88A17 85%)', boxShadow: '0 6px 16px -6px rgba(241,196,90,0.8)' } : undefined}>
        {a.unlocked ? <Icon className="h-[18px] w-[18px]" strokeWidth={2.3} /> : <Lock className="h-4 w-4" />}
      </span>
      <div className="min-w-0 flex-1">
        <p className={cn('truncate text-[13px] font-semibold', a.unlocked ? 'text-white' : 'text-[#B4BCCD]')}>{a.name}</p>
        {a.unlocked ? <p className="truncate text-[11px] text-muted">{a.description}</p> : (
          <div className="mt-1 flex items-center gap-2">
            <span className="h-1 flex-1 overflow-hidden rounded-full bg-white/[0.07]"><span className="block h-full rounded-full bg-brand" style={{ width: `${(a.progress / a.goal) * 100}%` }} /></span>
            <span className="tnum text-[10px] text-muted">{a.progress}/{a.goal}</span>
          </div>
        )}
      </div>
    </li>
  );
}

export function FunSection({ fun, onChange }: { fun: FunState; onChange: (f: FunState) => void }) {
  const e = fun.enabled;
  if (!e.daily && !e.birthdays && !e.word_game && e.achievements === false) return null;
  const unlocked = fun.achievements.filter((a) => a.unlocked).length;
  const sorted = [...fun.achievements].sort((a, b) => Number(b.unlocked) - Number(a.unlocked) || b.progress / b.goal - a.progress / a.goal);
  return (
    <>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {fun.enabled.daily && <Streak fun={fun} onChange={onChange} />}
        {fun.enabled.birthdays && <Birthday fun={fun} onChange={onChange} />}
        {fun.enabled.word_game && <WordStats fun={fun} />}
      </div>
      {fun.enabled.achievements !== false && <Panel title="Achievements" id="ach" actions={<span className="tnum flex items-center gap-2 text-xs text-muted"><Trophy className="h-3.5 w-3.5 text-gold" />{unlocked} / {fun.achievements.length} unlocked</span>}>
        <div className="mb-4 h-1.5 overflow-hidden rounded-full bg-white/[0.06]"><span className="block h-full rounded-full bg-gradient-to-r from-[#F1C45A] to-[#FF9F0A] transition-all duration-700" style={{ width: `${(unlocked / Math.max(1, fun.achievements.length)) * 100}%` }} /></div>
        <ul className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">{sorted.map((a) => <Badge key={a.key} a={a} />)}</ul>
      </Panel>}
    </>
  );
}

function SuggestBox({ onPosted }: { onPosted: () => void }) {
  const toast = useToast();
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const send = async () => {
    setBusy(true);
    try {
      await portal.suggest(text.trim());
      setText('');
      toast.success('Suggestion posted', 'Others can vote on it in Discord now.');
      onPosted();
    } catch (e) {
      toast.apiError(e, 'Could not post');
    } finally {
      setBusy(false);
    }
  };
  return (
    <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim().length >= 10) send(); }}>
      <label htmlFor="sg" className="sr-only">Your idea</label>
      <input id="sg" className="input h-9 flex-1 rounded-full px-4" maxLength={800} placeholder="Got an idea for the server? (10+ characters)" value={text} onChange={(e) => setText(e.target.value)} />
      <button type="submit" className="btn btn-sm btn-primary rounded-full" disabled={busy || text.trim().length < 10}>{busy ? <Spinner /> : <Send className="h-3.5 w-3.5" />}Suggest</button>
    </form>
  );
}

export function CommunityFun({ enabled }: { enabled: { word_game: boolean; suggestions: boolean; birthdays: boolean } }) {
  const st = useApi(portal.fun, []);
  const canSuggest = enabled.suggestions;
  if (!enabled.word_game && !enabled.suggestions && !enabled.birthdays) return null;
  const d: FunBoard | undefined = st.data;
  return (
    <div className="flex flex-wrap items-start gap-4">
      {enabled.word_game && <WordBoard d={d} />}
      {enabled.suggestions && <Panel title="Suggestions" id="sgl" className="flex-[2_1_420px]" actions={<span className="text-xs text-muted">vote with 👍 👎 in Discord</span>}>
        <div className="flex flex-col gap-3">
          {canSuggest && <SuggestBox onPosted={st.reload} />}
          {!d ? <Skeleton className="h-32" /> : d.suggestions.length === 0 ? <EmptyState title="No suggestions yet" body="Be the first!" className="py-6" /> : (
            <ul className="flex flex-col gap-2">
              {d.suggestions.slice(0, 6).map((s) => {
                const [label, cls] = SUGGESTION_STYLE[s.status];
                const total = s.up + s.down;
                return (
                  <li key={s.id} className="rounded-2xl border border-white/[0.07] bg-white/[0.03] px-3.5 py-3">
                    <div className="flex items-start gap-3">
                      <p className="min-w-0 flex-1 text-[13px] leading-relaxed text-[#E6EAF2]">{s.text}</p>
                      <span className={cn('shrink-0 rounded-full px-2 py-0.5 text-[10.5px] font-semibold', cls)}>{label}</span>
                    </div>
                    <div className="mt-2 flex items-center gap-3 text-[11px] text-muted">
                      <span className="inline-flex items-center gap-1.5"><Avatar user={s.user} size={16} />{s.user?.display_name ?? 'Unknown'}</span>
                      <span className="tnum">👍 {s.up} · 👎 {s.down}</span>
                      {total > 0 && <span className="h-1 w-20 overflow-hidden rounded-full bg-danger/30"><span className="block h-full bg-st-open" style={{ width: `${(s.up / total) * 100}%` }} /></span>}
                      <RelTime unix={s.created_at} className="ml-auto" />
                    </div>
                    {s.note && <p className="mt-2 rounded-xl bg-black/25 px-3 py-1.5 text-[11.5px] text-[#C5CCDB]"><b className="text-white">Team:</b> {s.note}</p>}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </Panel>}
      {enabled.birthdays && d && d.birthdays.length > 0 && (
        <Panel title="Upcoming birthdays" id="bdy" className="flex-[1_1_260px]">
          <ul className="flex flex-col gap-2">
            {d.birthdays.map((b, i) => (
              <li key={b.user?.id ?? i} className="flex items-center gap-3">
                <Avatar user={b.user} size={28} />
                <span className="min-w-0 flex-1 truncate text-[13px] font-medium">{b.user?.display_name ?? 'Unknown'}</span>
                <span className={cn('tnum rounded-full px-2 py-0.5 text-[11px]', b.in_days === 0 ? 'bg-[#FF6B8A]/20 font-bold text-[#FF8FA6]' : 'bg-white/[0.06] text-muted')}>
                  {b.in_days === 0 ? '🎂 today' : `${b.day}. ${MONTHS[b.month - 1].slice(0, 3)} · ${b.in_days}d`}
                </span>
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </div>
  );
}
