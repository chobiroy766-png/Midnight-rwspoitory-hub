import { useMemo } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowDown, ArrowUp, Crown, LayoutGrid, Rows3, Trophy } from 'lucide-react';
import { getHelpers, getLeaderboard } from '../api/client';
import type { HelperSummary, LeaderboardPeriod } from '../api/types';
import { AsyncBlock, Avatar, EmptyState, GameIcon, PageHeader, RelTime, Segmented, Skeleton, Stars, Tabs } from '../components/ui/basics';
import { cn, fmtNum, fmtRating, nowUnix } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useGames } from '../lib/games';
import { DutyBadge, HotmBadge, Milestones } from '../components/HelperBadges';
import { useLiveEvent } from '../lib/live';

const SORTS: { value: string; label: string }[] = [
  { value: 'vouches.week', label: 'Vouches · 7d' },
  { value: 'vouches.day', label: 'Vouches · 24h' },
  { value: 'vouches.total', label: 'Vouches · all' },
  { value: 'average_rating', label: 'Avg rating' },
  { value: 'carries_completed', label: 'Carries completed' },
  { value: 'active_tickets', label: 'Active tickets' },
  { value: 'last_active_at', label: 'Last active' },
  { value: 'user.display_name', label: 'Name' },
];

const INACTIVE_DAYS = 7;

export function ActivityStatus({ h }: { h: HelperSummary }) {
  if (h.active_tickets > 0) return <span className="inline-flex items-center gap-1.5 text-xs text-st-open"><span className="h-1.5 w-1.5 rounded-full bg-st-open" />Active now</span>;
  if (!h.last_active_at) return <span className="text-xs text-muted">Never active</span>;
  const days = Math.floor((nowUnix() - h.last_active_at) / 86400);
  if (days >= INACTIVE_DAYS) return <span className="inline-flex items-center gap-1.5 text-xs text-brand-soft"><span className="h-1.5 w-1.5 rounded-full bg-brand" />Inactive {days}d</span>;
  return <span className="inline-flex items-center gap-1.5 text-xs text-[#C5CCDB]"><span className="h-1.5 w-1.5 rounded-full bg-st-progress" />Active</span>;
}

function HelperCard({ h }: { h: HelperSummary }) {
  return (
    <Link to={`/helpers/${h.user.id}`} className="glass flex flex-col gap-3.5 p-4 transition hover:border-white/20">
      <div className="flex items-center gap-3">
        <Avatar user={h.user} size={44} helper />
        <div className="min-w-0 flex-1">
          <p className="truncate font-semibold">{h.user.display_name}</p>
          <span className="flex flex-wrap items-center gap-1.5"><ActivityStatus h={h} /><DutyBadge onDuty={h.on_duty} loaUntil={h.loa_until} /><HotmBadge months={h.helper_of_month} /></span>
        </div>
        {h.rank && <span className="tnum rounded-full bg-white/[0.07] px-2 py-0.5 text-[11px] font-semibold text-muted" title="Rank this week">#{h.rank}</span>}
      </div>
      <div className="flex flex-wrap items-center gap-1">{h.games.map((g) => <GameIcon key={g} code={g} size={18} />)}<span className="flex-1" /><Milestones reached={h.milestones} size="sm" /></div>
      <dl className="grid grid-cols-3 gap-2 text-center">
        {[['24h', h.vouches.day], ['7d', h.vouches.week], ['All', h.vouches.total]].map(([k, v]) => (
          <div key={k} className="rounded-lg bg-white/[0.04] py-1.5">
            <dd className="tnum text-base font-bold">{fmtNum(v as number)}</dd>
            <dt className="text-[10px] text-muted">vouches {k}</dt>
          </div>
        ))}
      </dl>
      <div className="flex items-center justify-between text-xs">
        <span className="flex items-center gap-1.5"><Stars rating={Math.round(h.average_rating ?? 0)} size={11} /><span className="tnum text-gold">{fmtRating(h.average_rating)}</span></span>
        <span className="tnum text-muted">{fmtNum(h.carries_completed)} carries · {h.active_tickets} active</span>
      </div>
    </Link>
  );
}

function HelpersTab() {
  const [sp, setSp] = useSearchParams();
  const layout = (sp.get('layout') as 'grid' | 'table') ?? 'grid';
  const sort = sp.get('sort') ?? '-vouches.week';
  const game = sp.get('game') ?? '';
  const st = useApi(() => getHelpers({ game: game || undefined, sort }), [game, sort]);
  const { games } = useGames();
  useLiveEvent('vouch.created', () => st.reload());

  const set = (k: string, v: string | null) => {
    const n = new URLSearchParams(sp);
    v ? n.set(k, v) : n.delete(k);
    setSp(n, { replace: true });
  };
  const sortKey = sort.replace(/^-/, '');
  const desc = sort.startsWith('-');
  const th = (label: string, k: string, cls?: string) => (
    <th className={cls} aria-sort={sortKey === k ? (desc ? 'descending' : 'ascending') : 'none'}>
      <button type="button" className={cn('inline-flex items-center gap-1 uppercase hover:text-white', sortKey === k && 'text-white')} onClick={() => set('sort', sortKey === k && desc ? k : `-${k}`)}>
        {label}{sortKey === k && (desc ? <ArrowDown className="h-3 w-3" /> : <ArrowUp className="h-3 w-3" />)}
      </button>
    </th>
  );

  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <label className="sr-only" htmlFor="h-game">Game</label>
        <select id="h-game" className="input w-auto min-w-[180px]" value={game} onChange={(e) => set('game', e.target.value || null)}>
          <option value="">All games</option>
          {games.map((g) => <option key={g.code} value={g.code}>{g.name}</option>)}
        </select>
        <label className="sr-only" htmlFor="h-sort">Sort by</label>
        <select id="h-sort" className="input w-auto min-w-[170px]" value={sortKey} onChange={(e) => set('sort', `${e.target.value === 'user.display_name' ? '' : '-'}${e.target.value}`)}>
          {SORTS.map((s) => <option key={s.value} value={s.value}>Sort: {s.label}</option>)}
        </select>
        <button type="button" className="btn btn-sm btn-icon" onClick={() => set('sort', desc ? sortKey : `-${sortKey}`)} aria-label={desc ? 'Sort ascending' : 'Sort descending'}>{desc ? <ArrowDown className="h-4 w-4" /> : <ArrowUp className="h-4 w-4" />}</button>
        <div className="flex-1" />
        <Segmented label="Layout" value={layout} onChange={(v) => set('layout', v === 'grid' ? null : v)} options={[{ value: 'grid', label: <><LayoutGrid className="h-3.5 w-3.5" />Grid</> }, { value: 'table', label: <><Rows3 className="h-3.5 w-3.5" />Table</> }]} />
      </div>
      <AsyncBlock
        state={st}
        skeleton={<div className="grid gap-3 sm:grid-cols-[repeat(auto-fill,minmax(260px,1fr))]">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-[210px] rounded-2xl" />)}</div>}
        empty={(d) => (d.length === 0 ? <div className="glass"><EmptyState title="No helpers" body={game ? 'No helpers have this game role.' : 'Approve applications to add helpers.'} /></div> : null)}
      >
        {(d) =>
          layout === 'grid' ? (
            <div className="grid gap-3 sm:grid-cols-[repeat(auto-fill,minmax(260px,1fr))]">{d.map((h) => <HelperCard key={h.user.id} h={h} />)}</div>
          ) : (
            <div className="glass overflow-x-auto">
              <table className="table-base min-w-[980px]">
                <thead>
                  <tr>
                    {th('Helper', 'user.display_name')}
                    <th>Games</th>
                    {th('24h', 'vouches.day', 'text-right')}
                    {th('7d', 'vouches.week', 'text-right')}
                    {th('All', 'vouches.total', 'text-right')}
                    {th('Rating', 'average_rating')}
                    {th('Carries', 'carries_completed', 'text-right')}
                    {th('Active', 'active_tickets', 'text-right')}
                    {th('Last active', 'last_active_at')}
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {d.map((h) => (
                    <tr key={h.user.id}>
                      <td><Link to={`/helpers/${h.user.id}`} className="inline-flex items-center gap-2.5 font-medium hover:underline"><Avatar user={h.user} size={28} helper />{h.user.display_name}</Link></td>
                      <td><span className="flex gap-1">{h.games.map((g) => <GameIcon key={g} code={g} size={16} />)}</span></td>
                      <td className="tnum text-right">{h.vouches.day}</td>
                      <td className="tnum text-right font-semibold">{h.vouches.week}</td>
                      <td className="tnum text-right">{fmtNum(h.vouches.total)}</td>
                      <td><span className="tnum text-gold">{fmtRating(h.average_rating)}★</span></td>
                      <td className="tnum text-right">{fmtNum(h.carries_completed)}</td>
                      <td className="tnum text-right">{h.active_tickets}</td>
                      <td className="text-muted"><RelTime unix={h.last_active_at} /></td>
                      <td><span className="flex items-center gap-1.5"><ActivityStatus h={h} /><DutyBadge onDuty={h.on_duty} loaUntil={h.loa_until} /><HotmBadge months={h.helper_of_month} /></span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        }
      </AsyncBlock>
    </>
  );
}

const PERIODS: { value: LeaderboardPeriod; label: string }[] = [
  { value: 'day', label: '24 h' }, { value: 'week', label: '7 d' }, { value: 'month', label: '30 d' }, { value: 'all', label: 'All' },
];

function LeaderboardTab() {
  const [sp, setSp] = useSearchParams();
  const period = (sp.get('period') as LeaderboardPeriod) ?? 'week';
  const st = useApi(() => getLeaderboard(period), [period]);
  useLiveEvent('vouch.created', () => st.reload());
  const key = period === 'all' ? 'total' : period;
  const podium = useMemo(() => (st.data ?? []).slice(0, 3), [st.data]);

  return (
    <>
      <div className="flex items-center gap-3">
        <Segmented label="Period" value={period} onChange={(v) => { const n = new URLSearchParams(sp); n.set('period', v); setSp(n, { replace: true }); }} options={PERIODS} />
      </div>
      <AsyncBlock
        state={st}
        skeleton={<Skeleton className="h-[260px] rounded-2xl" />}
        empty={(d) => (d.every((h) => h.vouches[key] === 0) ? <div className="glass"><EmptyState icon={<Trophy className="h-5 w-5" />} title="No vouches in this period" /></div> : null)}
      >
        {(d) => (
          <>
            <div className="grid grid-cols-3 items-end gap-2 sm:gap-4">
              {[podium[1], podium[0], podium[2]].map((h, i) => {
                if (!h) return <div key={i} />;
                const place = [2, 1, 3][i];
                const height = { 1: 'sm:h-[150px] h-[120px]', 2: 'sm:h-[115px] h-[92px]', 3: 'sm:h-[95px] h-[76px]' }[place];
                const color = { 1: '#FFC42E', 2: '#C9CDD6', 3: '#E39B62' }[place];
                return (
                  <Link key={h.user.id} to={`/helpers/${h.user.id}`} className="flex flex-col items-center gap-2 text-center">
                    {place === 1 && <Crown className="h-6 w-6 text-gold" />}
                    <Avatar user={h.user} size={place === 1 ? 72 : 56} helper />
                    <p className="max-w-full truncate text-sm font-semibold">{h.user.display_name}</p>
                    <p className="tnum text-xs text-muted">{h.vouches[key]} vouches · <span className="text-gold">{fmtRating(h.average_rating)}★</span></p>
                    <div className={cn('glass flex w-full items-start justify-center rounded-b-none pt-3', height)} style={{ borderTop: `3px solid ${color}` }}>
                      <span className="tnum text-3xl font-bold" style={{ color }}>{place}</span>
                    </div>
                  </Link>
                );
              })}
            </div>
            <ol className="glass divide-y divide-white/[0.05] overflow-hidden">
              {d.slice(3).map((h) => (
                <li key={h.user.id}>
                  <Link to={`/helpers/${h.user.id}`} className="flex items-center gap-3 px-4 py-2.5 hover:bg-white/[0.03]">
                    <span className="tnum w-6 text-sm font-semibold text-muted">{h.rank}</span>
                    <Avatar user={h.user} size={30} helper />
                    <span className="min-w-0 flex-1 truncate text-sm font-medium">{h.user.display_name}</span>
                    <span className="hidden gap-1 sm:flex">{h.games.map((g) => <GameIcon key={g} code={g} size={14} />)}</span>
                    <span className="tnum w-20 text-right text-sm font-semibold">{h.vouches[key]} <span className="text-[11px] font-normal text-muted">vouches</span></span>
                    <span className="tnum w-12 text-right text-xs text-gold">{fmtRating(h.average_rating)}★</span>
                  </Link>
                </li>
              ))}
            </ol>
          </>
        )}
      </AsyncBlock>
    </>
  );
}

export default function Helpers() {
  const [sp, setSp] = useSearchParams();
  const tab = sp.get('tab') === 'leaderboard' ? 'leaderboard' : 'helpers';
  return (
    <>
      <PageHeader title="Helpers" subtitle="Performance, activity and the vouch leaderboard" />
      <Tabs value={tab} onChange={(v) => setSp(v === 'helpers' ? {} : { tab: v })} tabs={[{ value: 'helpers', label: 'All helpers' }, { value: 'leaderboard', label: 'Leaderboard' }]} />
      {tab === 'helpers' ? <HelpersTab /> : <LeaderboardTab />}
    </>
  );
}
