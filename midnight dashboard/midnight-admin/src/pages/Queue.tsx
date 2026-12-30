import { useEffect, useMemo, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { Clock, Eye, EyeOff, Hourglass, LayoutGrid, Rocket, UserPlus, Users, Zap } from 'lucide-react';
import { assignTicket, getQueue } from '../api/client';
import type { QueueColumn, Ticket } from '../api/types';
import { Avatar, BoosterBadge, PriorityBadge, EmptyState, ErrorState, GameIcon, PageHeader, Skeleton } from '../components/ui/basics';
import { Drawer, Modal } from '../components/ui/overlays';
import { HelperPicker } from '../components/ui/pickers';
import { CarryPriority } from '../components/CarryPriority';
import { TicketDetailView } from '../components/TicketDetail';
import { cn, duration } from '../lib/format';
import { useApi, useFlash, useNow } from '../lib/hooks';
import { useLiveEvent, useLiveStatus } from '../lib/live';
import { useGames } from '../lib/games';
import { useToast } from '../lib/toast';
import { rememberTickets } from '../lib/ticketGames';

const LONG_WAIT = 15 * 60;
const PREF = 'midnight:queue-view';

function loadPref(): { game: string; hideEmpty: boolean } {
  try {
    return { game: 'all', hideEmpty: false, ...JSON.parse(localStorage.getItem(PREF) ?? '{}') };
  } catch {
    return { game: 'all', hideEmpty: false };
  }
}

function waitTone(wait: number) {
  const r = wait / LONG_WAIT;
  return r < 0.5 ? '#199e70' : r < 1 ? '#c98500' : '#e66767';
}

function QueueCard({ t, onAssign, onOpen }: { t: Ticket; onAssign: () => void; onOpen: () => void }) {
  const now = useNow();
  const wait = now - t.created_at;
  const late = wait > LONG_WAIT;
  const flash = useFlash(t.queue_position);
  const first = t.queue_position === 1;
  const tone = waitTone(wait);
  return (
    <article
      className={cn(
        'group relative flex animate-fade-up flex-col gap-3 overflow-hidden rounded-[18px] border p-3.5 transition-all duration-300 hover:-translate-y-0.5',
        'bg-gradient-to-b from-white/[0.07] to-white/[0.025] shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_14px_30px_-18px_rgba(0,0,0,0.8)]',
        t.is_booster ? 'border-st-booster/35 shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_0_0_1px_rgba(191,140,255,0.12),0_14px_34px_-16px_rgba(191,140,255,0.45)]' : late ? 'border-danger/40' : 'border-white/[0.09]',
        flash && 'animate-flash',
      )}
    >
      <div className="flex items-center gap-2.5">
        <span className={cn('tnum flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-[12px] font-bold',
          first ? 'bg-gradient-to-b from-[#FFE27A] to-[#E9B23A] text-[#2A1E00] shadow-[0_4px_12px_-4px_rgba(241,196,90,0.8)]' : 'bg-white/[0.09] text-white ring-1 ring-inset ring-white/10')}
          title="Queue position">{t.queue_position ?? '–'}</span>
        <Avatar user={t.customer} size={30} />
        <div className="flex min-w-0 flex-1 flex-col leading-tight">
          <span className="truncate text-[13px] font-semibold text-white">{t.customer.display_name}</span>
          <span className="tnum flex items-center gap-1.5 truncate text-[11px] text-muted">
            #{t.id} · {t.runs} run{t.runs > 1 ? 's' : ''}
            {t.roblox && <a href={t.roblox.profile_url} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()} className="truncate rounded bg-[#199e70]/15 px-1.5 text-[10.5px] font-medium text-[#5FD3A6] hover:underline">{t.roblox.username}</a>}
          </span>
        </div>
        <PriorityBadge until={t.priority_until} />{t.is_booster && <BoosterBadge />}
      </div>
      {t.notes && <p className="line-clamp-2 rounded-xl bg-black/20 px-2.5 py-2 text-[11.5px] leading-relaxed text-[#B4BCCD]">{t.notes}</p>}
      <div className="flex flex-col gap-1.5">
        <div className="flex items-center justify-between text-[11px]">
          <span className="tnum inline-flex items-center gap-1 font-semibold" style={{ color: tone }}><Clock className="h-3 w-3" />waiting {duration(wait, { seconds: false })}</span>
          {late && <span className="text-danger-soft">over {LONG_WAIT / 60} min</span>}
        </div>
        <span className="h-1 overflow-hidden rounded-full bg-white/[0.07]">
          <span className="block h-full rounded-full transition-all duration-700" style={{ width: `${Math.min(100, (wait / LONG_WAIT) * 100)}%`, background: tone }} />
        </span>
      </div>
      <div className="flex items-center gap-1.5">
        <button type="button" className="btn btn-xs flex-1" onClick={onOpen}><Eye className="h-3 w-3" />Details</button>
        <button type="button" className="btn btn-xs btn-primary flex-1" onClick={onAssign}><UserPlus className="h-3 w-3" />Assign</button>
      </div>
    </article>
  );
}

function ColumnHeader({ col }: { col: QueueColumn }) {
  const g = useGames().get(col.game);
  const now = useNow();
  const longest = col.tickets.length ? now - Math.min(...col.tickets.map((t) => t.created_at)) : null;
  return (
    <header className="flex flex-col gap-2.5 px-1 pb-1 pt-0.5">
      <div className="flex items-center gap-2.5">
        <GameIcon code={col.game} size={28} />
        <h2 className="min-w-0 flex-1 truncate text-[14px] font-semibold text-white">{g.name}</h2>
        <span className="tnum rounded-full bg-white/[0.1] px-2.5 py-0.5 text-[13px] font-bold ring-1 ring-inset ring-white/10">{col.tickets.length}</span>
      </div>
      <div className="tnum flex items-center justify-between gap-2 text-[11px]">
        <span className="inline-flex items-center gap-1" style={{ color: longest === null ? undefined : waitTone(longest) }}>
          <Hourglass className="h-3 w-3" />{longest === null ? <span className="text-muted">nobody waiting</span> : `longest ${duration(longest, { seconds: false })}`}
        </span>
        <span className={cn('inline-flex items-center gap-1 rounded-full px-2 py-0.5', col.online_helpers ? 'bg-[#199e70]/15 text-[#5FD3A6]' : 'bg-white/[0.06] text-muted')}>
          <Users className="h-3 w-3" />{col.online_helpers} online
        </span>
      </div>
    </header>
  );
}

function Column({ col, onAssign, onOpen }: { col: QueueColumn; onAssign: (t: Ticket) => void; onOpen: (t: Ticket) => void }) {
  const g = useGames().get(col.game);
  return (
    <section id={col.game} aria-label={`${g.name} queue`} className="glass relative flex w-[300px] shrink-0 scroll-mt-24 flex-col gap-3 overflow-hidden p-3">
      <span aria-hidden="true" className="absolute inset-x-0 top-0 h-[2px] opacity-80" style={{ background: `linear-gradient(90deg, transparent, ${g.color}, transparent)` }} />
      <ColumnHeader col={col} />
      {col.tickets.map((t) => <QueueCard key={t.id} t={t} onAssign={() => onAssign(t)} onOpen={() => onOpen(t)} />)}
      {col.tickets.length === 0 && <p className="rounded-2xl border border-dashed border-white/[0.12] px-3 py-8 text-center text-xs text-muted">Queue is clear</p>}
    </section>
  );
}

function GameFilter({ cols, value, onChange }: { cols: QueueColumn[]; value: string; onChange: (v: string) => void }) {
  const { get } = useGames();
  const total = cols.reduce((a, c) => a + c.tickets.length, 0);
  const item = (key: string, label: React.ReactNode, count: number, icon?: React.ReactNode) => (
    <button key={key} type="button" role="radio" aria-checked={value === key} onClick={() => onChange(key)}
      className={cn('flex shrink-0 items-center gap-2 rounded-full py-1.5 pl-2 pr-2.5 text-[13px] font-medium transition-all duration-200',
        value === key ? 'seg-active' : 'text-[#A3ABBE] hover:bg-white/[0.06] hover:text-white')}>
      {icon}
      <span className="whitespace-nowrap">{label}</span>
      <span className={cn('tnum min-w-[20px] rounded-full px-1.5 text-center text-[11px] font-bold leading-5',
        count ? (value === key ? 'bg-brand text-white' : 'bg-white/[0.12] text-white') : 'bg-white/[0.05] text-muted')}>{count}</span>
    </button>
  );
  return (
    <div role="radiogroup" aria-label="Game" className="glass-bar flex flex-wrap gap-1 rounded-[22px] p-1">
      {item('all', 'All games', total, <LayoutGrid className="ml-1 h-4 w-4 text-brand-soft" />)}
      {cols.map((c) => item(c.game, get(c.game).name, c.tickets.length, <GameIcon code={c.game} size={20} />))}
    </div>
  );
}

function Summary({ cols }: { cols: QueueColumn[] }) {
  const now = useNow();
  const tickets = cols.flatMap((c) => c.tickets);
  const oldest = tickets.length ? now - Math.min(...tickets.map((t) => t.created_at)) : null;
  const online = cols.reduce((a, c) => a + c.online_helpers, 0);
  const tiles: [React.ReactNode, string, React.ReactNode, string][] = [
    [<Hourglass key="w" className="h-4 w-4" />, 'Waiting', tickets.length, '#3987e5'],
    [<Rocket key="b" className="h-4 w-4" />, 'Boosters', tickets.filter((t) => t.is_booster).length, '#9085e9'],
    [<Clock key="l" className="h-4 w-4" />, 'Longest wait', oldest === null ? '—' : duration(oldest, { seconds: false }), oldest === null ? '#7a7a7a' : waitTone(oldest)],
    [<Zap key="o" className="h-4 w-4" />, 'Helpers online', online, '#199e70'],
  ];
  return (
    <section aria-label="Queue summary" className="grid grid-cols-2 gap-2.5 md:grid-cols-4">
      {tiles.map(([icon, label, value, color]) => (
        <div key={label} className="glass flex items-center gap-3 rounded-[18px] px-4 py-3">
          <span className="icon-tile h-9 w-9 ring-1 ring-inset ring-white/10" style={{ background: `linear-gradient(180deg, ${color}38, ${color}14)`, color }}>{icon}</span>
          <div className="min-w-0 leading-tight">
            <p className="text-[11px] text-muted">{label}</p>
            <p className="tnum text-lg font-bold text-white">{value}</p>
          </div>
        </div>
      ))}
    </section>
  );
}

export default function Queue() {
  const st = useApi(getQueue, []);
  const { status } = useLiveStatus();
  const toast = useToast();
  const loc = useLocation();
  const [assign, setAssign] = useState<Ticket | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [pref, setPref] = useState(loadPref);
  const { get } = useGames();

  useEffect(() => {
    try {
      localStorage.setItem(PREF, JSON.stringify(pref));
    } catch {
      return;
    }
  }, [pref]);

  useLiveEvent('queue.updated', (cols) => {
    rememberTickets(cols.flatMap((c) => c.tickets));
    st.setData(cols);
  });

  useEffect(() => {
    if (st.data && loc.hash) {
      const code = loc.hash.slice(1);
      if (st.data.some((c) => c.game === code)) setPref((p) => ({ ...p, game: code }));
    }
  }, [st.data !== undefined, loc.hash]);

  const doAssign = async (helperId: string, name: string) => {
    const t = assign;
    if (!t) return;
    setAssign(null);
    st.setData((cols) => cols?.map((c) => ({ ...c, tickets: c.tickets.filter((x) => x.id !== t.id) })));
    try {
      await assignTicket(t.id, helperId);
      toast.success(`#${t.id} assigned to ${name}`);
    } catch (e) {
      toast.apiError(e, 'Could not assign');
      st.reload();
    }
  };

  const cols = st.data ?? [];
  const game = pref.game !== 'all' && cols.some((c) => c.game === pref.game) ? pref.game : 'all';
  const visible = useMemo(() => (game === 'all' ? cols : cols.filter((c) => c.game === game)).filter((c) => !pref.hideEmpty || c.tickets.length > 0 || game !== 'all'), [cols, game, pref.hideEmpty]);
  const single = game !== 'all' ? visible[0] : null;

  return (
    <>
      <PageHeader
        title={<span className="flex items-center gap-3">Queue board <span className={cn('inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset', status === 'open' ? 'bg-st-open/10 text-st-open ring-st-open/20' : 'bg-white/5 text-muted ring-white/10')}><span className={cn('h-1.5 w-1.5 rounded-full', status === 'open' ? 'animate-pulse bg-st-open' : 'bg-muted')} />{status === 'open' ? 'Live' : status === 'connecting' ? 'Connecting…' : 'Reconnecting…'}</span></span>}
        subtitle="Priority Carry and boosters go first. Within each group, the oldest request leads."
        actions={<CarryPriority onChange={st.reload} />}
      />
      {st.error && !st.data ? (
        <div className="glass"><ErrorState error={st.error} onRetry={st.reload} /></div>
      ) : !st.data ? (
        <div className="flex gap-3.5 overflow-hidden">{Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-[420px] w-[300px] shrink-0 rounded-2xl" />)}</div>
      ) : cols.length === 0 ? (
        <div className="glass"><EmptyState title="No games enabled" body="Enable games in Settings to see their queues." /></div>
      ) : (
        <>
          <Summary cols={cols} />
          <div className="flex flex-wrap items-center gap-2">
            <div className="min-w-0 max-w-full flex-1"><GameFilter cols={cols} value={game} onChange={(v) => setPref((p) => ({ ...p, game: v }))} /></div>
            {game === 'all' && (
              <button type="button" className={cn('chip', pref.hideEmpty && 'chip-on')} onClick={() => setPref((p) => ({ ...p, hideEmpty: !p.hideEmpty }))} aria-pressed={pref.hideEmpty}>
                {pref.hideEmpty ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}{pref.hideEmpty ? 'Empty queues hidden' : 'Hide empty queues'}
              </button>
            )}
          </div>

          {single ? (
            <section className="glass relative flex flex-col gap-4 overflow-hidden p-4 sm:p-5">
              <span aria-hidden="true" className="absolute inset-x-0 top-0 h-[2px] opacity-80" style={{ background: `linear-gradient(90deg, transparent, ${get(single.game).color}, transparent)` }} />
              <ColumnHeader col={single} />
              {single.tickets.length === 0 ? <EmptyState title="Queue is clear" body="Nobody is waiting for this game right now." className="py-10" /> : (
                <div className="grid gap-3 sm:grid-cols-[repeat(auto-fill,minmax(280px,1fr))]">
                  {single.tickets.map((t) => <QueueCard key={t.id} t={t} onAssign={() => setAssign(t)} onOpen={() => setOpen(t.id)} />)}
                </div>
              )}
            </section>
          ) : visible.length === 0 ? (
            <div className="glass"><EmptyState title="Every queue is clear" body="Nobody is waiting right now." /></div>
          ) : (
            <div className="-mx-4 overflow-x-auto px-4 pb-3 sm:-mx-7 sm:px-7">
              <div className="flex min-w-min items-start gap-3.5">
                {visible.map((c) => <Column key={c.game} col={c} onAssign={setAssign} onOpen={(t) => setOpen(t.id)} />)}
              </div>
            </div>
          )}
        </>
      )}

      <Modal open={!!assign} onClose={() => setAssign(null)} title={assign ? `Assign #${assign.id} · ${assign.customer.display_name}` : ''}>
        {assign && <HelperPicker game={assign.game} onPick={(h) => doAssign(h.user.id, h.user.display_name)} />}
      </Modal>
      <Drawer open={open !== null} onClose={() => setOpen(null)} label={`Ticket ${open}`}>
        {open !== null && <TicketDetailView key={open} id={open} onClose={() => setOpen(null)} />}
      </Drawer>
    </>
  );
}
