import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { CheckCheck, CheckCircle2, Clock, Flag, Hourglass, ListOrdered, Megaphone, PauseCircle, PlayCircle, Star, Ticket, Timer, Users, type LucideIcon } from 'lucide-react';
import { useMe } from '../lib/auth';
import { getOverview, patchSettings, resolveAlert } from '../api/client';
import { rememberTickets, useTicketGames } from '../lib/ticketGames';
import type { Alert, Overview as OverviewData, QueueSummary, TicketEvent } from '../api/types';
import { AsyncBlock, Avatar, EmptyState, ErrorState, GameIcon, Panel, RelTime, Skeleton, SkeletonRows, Stars, StatCard, Trend } from '../components/ui/basics';
import { axisProps, barCursor, barGap, CHART, ChartTooltip, Legend, RATING_COLORS, Ring } from '../components/ui/chart';
import { ConfirmDialog } from '../components/ui/overlays';
import { ALERT_META } from '../components/alerts';
import { eventMeta, actorName, eventDetail } from '../components/events';
import { cn, duration, fmtNum, fmtRating, shortDay } from '../lib/format';
import { useApi, useNow } from '../lib/hooks';
import { useLiveEvent } from '../lib/live';
import { useGames } from '../lib/games';
import { useToast } from '../lib/toast';

const LONG_WAIT = 15 * 60;

const KPIS: { key: keyof OverviewData['kpis']; label: string; dot: string; icon: LucideIcon; fmt: (v: number | null) => string; invert?: boolean }[] = [
  { key: 'open', label: 'Open tickets', dot: '#199e70', icon: Ticket, fmt: (v) => fmtNum(v), invert: true },
  { key: 'in_progress', label: 'In progress', dot: '#c98500', icon: Hourglass, fmt: (v) => fmtNum(v) },
  { key: 'completed_today', label: 'Completed today', dot: '#3987e5', icon: CheckCircle2, fmt: (v) => fmtNum(v) },
  { key: 'avg_claim_seconds_today', label: 'Avg wait to claim', dot: '#64D2FF', icon: Clock, fmt: (v) => duration(v), invert: true },
  { key: 'avg_carry_seconds_today', label: 'Avg carry duration', dot: '#d95926', icon: Timer, fmt: (v) => duration(v, { seconds: false }), invert: true },
  { key: 'vouches_today', label: 'Vouches today', dot: '#F1C45A', icon: Star, fmt: (v) => fmtNum(v) },
  { key: 'avg_rating_7d', label: 'Avg rating · 7d', dot: '#F1C45A', icon: Star, fmt: (v) => fmtRating(v) },
  { key: 'helpers_active_now', label: 'Helpers active now', dot: '#9085e9', icon: Users, fmt: (v) => fmtNum(v) },
];

function KpiRow({ data }: { data: OverviewData | undefined }) {
  return (
    <section aria-label="Key metrics" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {KPIS.map((k) => (
        <StatCard
          key={k.key}
          label={k.label}
          icon={k.icon}
          color={k.dot}
          loading={!data}
          value={data ? k.fmt(data.kpis[k.key] as number | null) : null}
          trend={data && <Trend value={data.kpis.trends[k.key]} invert={k.invert} />}
        />
      ))}
    </section>
  );
}

function QueueCards({ queue }: { queue: QueueSummary[] | undefined }) {
  const { get } = useGames();
  const now = useNow();
  return (
    <section aria-labelledby="q-h" className="flex flex-col gap-2.5">
      <div className="flex items-center gap-2.5">
        <h2 id="q-h" className="h-section">Live queue</h2>
        <span className="flex items-center gap-1.5 text-[11px] text-st-open"><span className="h-1.5 w-1.5 animate-pulse rounded-full bg-st-open" />live</span>
        <div className="flex-1" />
        <Link to="/queue" className="text-xs font-medium text-brand-orange hover:text-[#9EDBFF]">Queue board →</Link>
      </div>
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-[repeat(auto-fill,minmax(168px,1fr))]">
        {!queue && Array.from({ length: 7 }, (_, i) => <Skeleton key={i} className="h-[112px] rounded-2xl" />)}
        {queue?.map((q) => {
          const g = get(q.game);
          const longest = q.longest_wait_seconds === null ? null : q.longest_wait_seconds + (now - loadedAt(q));
          const tone = longest === null ? null : longest < LONG_WAIT / 2 ? '#199e70' : longest < LONG_WAIT ? '#c98500' : '#e66767';
          return (
            <Link key={q.game} to={`/queue#${q.game}`} className={cn('glass relative flex flex-col gap-2.5 overflow-hidden p-3.5', !q.waiting && 'opacity-70 hover:opacity-100')}>
              <span aria-hidden="true" className="absolute inset-x-0 top-0 h-[2px] opacity-80" style={{ background: `linear-gradient(90deg, transparent, ${g.color}, transparent)` }} />
              <span className="flex items-center gap-2 text-xs font-semibold"><GameIcon code={q.game} size={22} /><span className="truncate">{g.name}</span></span>
              <span className="flex items-baseline gap-1.5"><span className="tnum text-[26px] font-bold leading-none text-white">{q.waiting}</span><span className="text-[11px] text-muted">waiting</span>
                {q.boosters > 0 && <span className="tnum ml-auto rounded-full bg-st-booster/15 px-1.5 text-[10px] font-bold text-st-booster">{q.boosters} boost</span>}</span>
              <span className="flex flex-col gap-1">
                <span className="tnum text-[11px] font-semibold" style={{ color: tone ?? undefined }}>{longest === null ? <span className="font-normal text-muted">nobody waiting</span> : `longest ${duration(longest, { seconds: false })}`}</span>
                <span className="h-1 overflow-hidden rounded-full bg-white/[0.07]"><span className="block h-full rounded-full" style={{ width: `${longest === null ? 0 : Math.min(100, (longest / LONG_WAIT) * 100)}%`, background: tone ?? 'transparent' }} /></span>
              </span>
            </Link>
          );
        })}
      </div>
    </section>
  );
}
const loadedTimes = new WeakMap<object, number>();
function loadedAt(o: object) {
  if (!loadedTimes.has(o)) loadedTimes.set(o, Math.floor(Date.now() / 1000));
  return loadedTimes.get(o)!;
}

function AlertsPanel({ alerts, onResolved }: { alerts: Alert[] | undefined; onResolved: (id: number) => void }) {
  const navigate = useNavigate();
  const toast = useToast();
  const [busy, setBusy] = useState<number | null>(null);
  const resolve = async (a: Alert) => {
    setBusy(a.id);
    onResolved(a.id);
    try {
      await resolveAlert(a.id);
      toast.success('Alert resolved');
    } catch (e) {
      toast.apiError(e, 'Could not resolve alert');
    } finally {
      setBusy(null);
    }
  };
  return (
    <Panel
      title="Alerts"
      id="alerts-h"
      className="flex-[1_1_380px]"
      actions={alerts && alerts.length > 0 ? <span className="tnum rounded-full bg-danger/20 px-2 py-0.5 text-[11px] font-bold text-danger-soft">{alerts.length} open</span> : undefined}
    >
      {!alerts ? <SkeletonRows rows={3} /> : alerts.length === 0 ? (
        <EmptyState title="All clear" body="No admin calls, long waits or failing transcripts." icon={<CheckCheck className="h-5 w-5" />} />
      ) : (
        <ul className="flex flex-col gap-2.5">
          {alerts.map((a) => {
            const m = ALERT_META[a.type];
            return (
              <li key={a.id} className="relative flex animate-fade-up gap-3 overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.035] p-3 pl-4">
                <span aria-hidden="true" className="absolute inset-y-0 left-0 w-[3px]" style={{ background: m.fg }} />
                <span className="flex h-[34px] w-[34px] shrink-0 items-center justify-center rounded-[10px]" style={{ background: m.bg, color: m.fg }}><m.icon className="h-4 w-4" /></span>
                <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <p className="flex flex-wrap items-center gap-x-2 text-[13px] font-semibold">
                    {m.label}
                    <span className="tnum text-[11px] font-normal text-muted">{a.ticket_id && `#${a.ticket_id} · `}<RelTime unix={a.created_at} /></span>
                  </p>
                  <p className="text-xs leading-relaxed text-muted">{a.message}</p>
                  <div className="mt-1.5 flex gap-2">
                    {a.ticket_id && <button type="button" className="btn btn-sm" onClick={() => navigate(`/tickets/${a.ticket_id}`)}>Go to ticket</button>}
                    <button type="button" className="btn btn-sm text-st-open" disabled={busy === a.id} onClick={() => resolve(a)}>Resolve</button>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}

function ActivityFeed({ events }: { events: TicketEvent[] | undefined }) {
  const { get } = useGames();
  const ids = useMemo(() => (events ?? []).map((e) => e.ticket_id), [events]);
  const games = useTicketGames(ids);

  return (
    <Panel title="Live activity" id="feed-h" className="flex-[1.3_1_420px]" actions={<span className="text-[11px] text-muted">latest 30</span>} bodyClass="pt-2">
      {!events ? <SkeletonRows rows={8} /> : events.length === 0 ? <EmptyState title="Quiet for now" body="New ticket events will stream in here." /> : (
        <ul className="relative -mx-1.5 flex max-h-[460px] flex-col overflow-y-auto before:absolute before:bottom-3 before:left-[21px] before:top-3 before:w-px before:bg-gradient-to-b before:from-white/10 before:via-white/[0.06] before:to-transparent">
          {events.map((e) => {
            const m = eventMeta(e.type);
            const detail = eventDetail(e);
            const game = games[e.ticket_id];
            return (
              <li key={e.id} className="animate-fade-up">
                <Link to={`/tickets/${e.ticket_id}`} className="relative flex items-center gap-3 rounded-xl px-1.5 py-2 transition hover:bg-white/[0.05]">
                  <span className="relative shrink-0">
                    <Avatar user={e.actor} size={30} />
                    {game && <span className="absolute -bottom-1 -right-1 rounded-[5px] ring-2 ring-[#0B1120]" title={get(game).name}><GameIcon code={game} size={14} /></span>}
                  </span>
                  <span className="min-w-0 flex-1 text-[13px] leading-snug">
                    <b className="font-semibold">{actorName(e)}</b> <span className="text-muted">{m.verb}</span> <b className="tnum font-semibold">#{e.ticket_id}</b>
                    {detail && <span className="block truncate text-xs text-muted sm:inline sm:pl-1">{detail}</span>}
                  </span>
                  <span className="h-2 w-2 shrink-0 rounded-full" style={{ background: m.color }} />
                  <RelTime unix={e.created_at} className="w-[72px] shrink-0 text-right text-[11px] text-muted" />
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}

function PauseControl({ paused, reason, onChange }: { paused: boolean; reason: string; onChange: (paused: boolean, reason: string) => void }) {
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const apply = async (next: boolean, why: string) => {
    setBusy(true);
    try {
      await patchSettings({ tickets: { paused: next, pause_reason: why } });
      onChange(next, why);
      toast.success(next ? 'Tickets paused' : 'Tickets open again', next ? 'Members see your reason when they try to open one.' : undefined);
    } catch (e) {
      toast.apiError(e, 'Could not change it');
      throw e;
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      {paused ? (
        <button type="button" className="btn border-st-open/40 text-st-open" onClick={() => apply(false, '')} disabled={busy}><PlayCircle className="h-4 w-4" />Resume tickets</button>
      ) : (
        <button type="button" className="btn" onClick={() => setAsking(true)} disabled={busy}><PauseCircle className="h-4 w-4" />Pause tickets</button>
      )}
      <ConfirmDialog
        open={asking}
        onClose={() => setAsking(false)}
        onConfirm={(why) => apply(true, why)}
        title="Pause new tickets?"
        body="Nobody can open a ticket until you resume. Open tickets keep working. Admins can still open tickets to test."
        reason="optional"
        reasonLabel="Reason shown to members"
        reasonPlaceholder="e.g. Maintenance, back in 30 minutes"
        confirmLabel="Pause tickets"
      />
      {paused && <span className="sr-only">{reason}</span>}
    </>
  );
}

export default function Overview() {
  const ov = useApi(getOverview, []);
  const me = useMe();
  const data = ov.data;
  const navigate = useNavigate();

  useLiveEvent('stats.updated', (d) => ov.setData((o) => (o ? { ...o, kpis: d.kpis } : o)));
  useLiveEvent('queue.updated', (cols) =>
    ov.setData((o) => o && {
      ...o,
      queue: cols.map((c) => ({
        game: c.game, waiting: c.tickets.length, boosters: c.tickets.filter((t) => t.is_booster).length,
        longest_wait_seconds: c.tickets.length ? Math.floor(Date.now() / 1000) - Math.min(...c.tickets.map((t) => t.created_at)) : null,
      })),
    }),
  );
  useLiveEvent('ticket.updated', (t) => rememberTickets([t]));
  useLiveEvent('ticket.event', (e) => ov.setData((o) => o && { ...o, activity: [e, ...o.activity.filter((x) => x.id !== e.id)].slice(0, 30) }));
  useLiveEvent(['alert.created', 'alert.resolved'], (a, ev) =>
    ov.setData((o) => o && { ...o, alerts: ev === 'alert.created' ? [a, ...o.alerts.filter((x) => x.id !== a.id)] : o.alerts.filter((x) => x.id !== a.id) }),
  );

  if (ov.error && !data) return <div className="glass"><ErrorState error={ov.error} onRetry={ov.reload} /></div>;

  const now = new Date();
  const today = new Intl.DateTimeFormat('en', { weekday: 'long', day: 'numeric', month: 'long' }).format(now);
  const h = now.getHours();
  const hello = h >= 5 && h < 12 ? 'Good morning' : h >= 12 && h < 18 ? 'Good afternoon' : h >= 18 && h < 23 ? 'Good evening' : 'Up late';
  const k = data?.kpis;
  const ratingTotal = data?.ratings_30d.reduce((a, r) => a + r.count, 0) ?? 0;
  const ratingAvg = ratingTotal ? data!.ratings_30d.reduce((a, r) => a + r.rating * r.count, 0) / ratingTotal : null;

  return (
    <>
      <section className="glass relative overflow-hidden px-5 py-6 sm:px-7 sm:py-7">
        <span aria-hidden="true" className="pointer-events-none absolute -right-24 -top-32 h-80 w-80 rounded-full bg-[#0A84FF] opacity-20 blur-3xl" />
        <span aria-hidden="true" className="pointer-events-none absolute -bottom-32 left-1/3 h-64 w-64 rounded-full bg-[#5E5CE6] opacity-15 blur-3xl" />
        <div className="relative flex flex-wrap items-end justify-between gap-5">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[13px] font-medium text-muted">
              <span className="relative flex h-2 w-2"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-st-open opacity-60" /><span className="relative inline-flex h-2 w-2 rounded-full bg-st-open" /></span>
              Live · {today}
            </p>
            <h1 className="mt-1.5 text-[28px] font-bold leading-tight tracking-[-0.02em] text-white sm:text-[34px]">{hello}, {me.display_name.split(/\s+/)[0]}</h1>
            <p className="mt-1.5 max-w-xl text-[13.5px] leading-relaxed text-[#B4BCCD]">
              {!k ? 'Loading the latest numbers…' : k.open ? <><b className="text-white">{k.open}</b> waiting for a helper, <b className="text-white">{k.in_progress}</b> carries running and <b className="text-white">{k.completed_today}</b> finished today.</> : <>The queue is clear. <b className="text-white">{k.completed_today}</b> carries finished today.</>}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {data && <PauseControl paused={data.tickets_paused} reason={data.pause_reason} onChange={(p, r) => ov.setData((o) => o && { ...o, tickets_paused: p, pause_reason: r })} />}
            <button type="button" className="btn" onClick={() => navigate('/queue')}><ListOrdered className="h-4 w-4" />Open queue</button>
            <button type="button" className="btn btn-primary" onClick={() => navigate('/settings?section=panel')}><Megaphone className="h-4 w-4" />Post carry panel</button>
          </div>
        </div>
      </section>
      {data?.tickets_paused && (
        <div className="glass flex flex-wrap items-center gap-3 border-st-progress/40 px-4 py-3" role="status">
          <span className="icon-tile h-9 w-9" style={{ background: 'rgba(233,200,106,0.14)', color: '#E9C86A' }}><PauseCircle className="h-4 w-4" /></span>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold">Tickets are paused</p>
            <p className="text-xs text-muted">{data.pause_reason ? `Members see: “${data.pause_reason}”` : 'Members can’t open new tickets right now.'}</p>
          </div>
        </div>
      )}
      {!!data?.open_reports && (
        <button type="button" onClick={() => navigate('/reports')} className="glass flex w-full items-center gap-3 border-[#F47FFF]/30 px-4 py-3 text-left">
          <span className="icon-tile h-9 w-9" style={{ background: 'rgba(244,127,255,0.14)', color: '#F47FFF' }}><Flag className="h-4 w-4" /></span>
          <span className="flex-1 text-sm"><b>{data.open_reports}</b> open report{data.open_reports === 1 ? '' : 's'} about helpers need a look</span>
          <span className="text-xs font-medium text-brand-orange">Review →</span>
        </button>
      )}
      <KpiRow data={data} />
      <QueueCards queue={data?.queue} />
      <div className="flex flex-wrap items-start gap-4">
        <AlertsPanel alerts={data?.alerts} onResolved={(id) => ov.setData((o) => o && { ...o, alerts: o.alerts.filter((a) => a.id !== id) })} />
        <ActivityFeed events={data?.activity} />
      </div>
      <div className="flex flex-wrap gap-4">
        <Panel title="Tickets · last 14 days" id="t14-h" className="flex-[2_1_460px]" actions={<Legend items={[{ label: 'Open', color: CHART.status.OPEN }, { label: 'In progress', color: CHART.status.IN_PROGRESS }, { label: 'Completed', color: CHART.status.COMPLETED }, { label: 'Closed', color: CHART.status.CLOSED }]} />}>
          <AsyncBlock state={ov} skeleton={<Skeleton className="h-[200px]" />} empty={(d) => (d.tickets_14d.every((x) => !x.OPEN && !x.IN_PROGRESS && !x.COMPLETED && !x.CLOSED) ? <EmptyState title="No tickets in the last 14 days" /> : null)}>
            {(d) => (
              <div className="h-[210px]" role="img" aria-label="Stacked bar chart of tickets per day by status over the last 14 days">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={d.tickets_14d} margin={{ left: -18, right: 4, top: 8 }} barCategoryGap="22%">
                    <CartesianGrid stroke={CHART.grid} vertical={false} />
                    <XAxis dataKey="date" tickFormatter={shortDay} {...axisProps} interval="preserveStartEnd" minTickGap={16} />
                    <YAxis {...axisProps} allowDecimals={false} />
                    <Tooltip cursor={barCursor} content={<ChartTooltip labelFormatter={shortDay} />} />
                    <Bar dataKey="COMPLETED" name="Completed" stackId="s" fill={CHART.status.COMPLETED} {...barGap} />
                    <Bar dataKey="CLOSED" name="Closed" stackId="s" fill={CHART.status.CLOSED} {...barGap} />
                    <Bar dataKey="IN_PROGRESS" name="In progress" stackId="s" fill={CHART.status.IN_PROGRESS} {...barGap} />
                    <Bar dataKey="OPEN" name="Open" stackId="s" fill={CHART.status.OPEN} {...barGap} radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </AsyncBlock>
        </Panel>

        <Panel title="Ratings · 30 days" id="r30-h" className="flex-[1_1_280px]">
          <AsyncBlock state={ov} skeleton={<SkeletonRows rows={5} />} empty={() => (ratingTotal === 0 ? <EmptyState title="No vouches yet" /> : null)}>
            {(d) => (
              <div className="flex items-center gap-5">
                <Ring value={ratingAvg !== null ? (ratingAvg - 1) / 4 : null} color={CHART.blue} size={92} stroke={9} label={ratingAvg?.toFixed(2)} sub={`${ratingTotal} vouches`} />
                <ul className="flex min-w-0 flex-1 flex-col gap-2.5" aria-label="Rating distribution">
                  {[...d.ratings_30d].sort((a, b) => b.rating - a.rating).map((r) => (
                    <li key={r.rating} className="flex items-center gap-2 text-xs" title={`${r.count} vouches with ${r.rating} stars`}>
                      <span className="tnum w-6 font-semibold text-[#C5CCDB]">{r.rating}★</span>
                      <span className="h-2 flex-1 overflow-hidden rounded-full bg-white/[0.06]"><span className="block h-full rounded-full" style={{ width: `${(r.count / Math.max(1, ...d.ratings_30d.map((x) => x.count))) * 100}%`, background: RATING_COLORS[r.rating] }} /></span>
                      <span className="tnum w-7 text-right text-muted">{r.count}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </AsyncBlock>
        </Panel>

        <Panel title="Top helpers · this week" id="th-h" className="flex-[1_1_300px]" actions={<Link to="/helpers?tab=leaderboard" className="text-xs font-medium text-brand-orange">Leaderboard →</Link>}>
          <AsyncBlock state={ov} skeleton={<SkeletonRows rows={5} />} empty={(d) => (d.top_helpers_week.length === 0 ? <EmptyState title="No vouches this week" /> : null)}>
            {(d) => (
              <ol className="-mx-1 flex flex-col gap-0.5">
                {d.top_helpers_week.map((h, i) => (
                  <li key={h.user.id}>
                    <Link to={`/helpers/${h.user.id}`} className="flex items-center gap-3 rounded-[10px] px-1 py-1.5 hover:bg-white/[0.04]">
                      <span className={cn('tnum flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold',
                        i === 0 ? 'bg-gradient-to-b from-[#FFE27A] to-[#E9B23A] text-[#2A1E00]' : i === 1 ? 'bg-gradient-to-b from-[#EEF1F6] to-[#AEB5C2] text-[#1B2030]' : i === 2 ? 'bg-gradient-to-b from-[#F0B07E] to-[#B9733F] text-[#2A1400]' : 'bg-white/[0.07] text-muted')}>{h.rank ?? i + 1}</span>
                      <Avatar user={h.user} size={32} helper />
                      <span className="min-w-0 flex-1 truncate text-[13px] font-medium">{h.user.display_name}</span>
                      <span className="tnum text-xs font-semibold" title="Vouches this week">{h.vouches.week}</span>
                      <span className="flex w-[74px] justify-end"><Stars rating={Math.round(h.average_rating ?? 0)} size={11} /></span>
                    </Link>
                  </li>
                ))}
              </ol>
            )}
          </AsyncBlock>
        </Panel>
      </div>
    </>
  );
}
