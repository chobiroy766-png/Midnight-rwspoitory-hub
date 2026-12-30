import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Award, ArrowRight, CheckCircle2, Crown, ListOrdered, PauseCircle, Sparkles, Star, Trophy, Users } from 'lucide-react';
import { portal } from '../api/client';
import type { Vouch } from '../api/types';
import { Avatar, EmptyState, ErrorState, GameIcon, Panel, Skeleton } from '../components/ui/basics';
import { useAccess, useMe } from '../lib/auth';
import { cn, duration, fmtNum, fmtRating } from '../lib/format';
import { useApi } from '../lib/hooks';
import { StatTile, usePoll, VouchDialog, VouchTile } from './parts';
import { FastestHours } from './FastestHours';
import { CommunityFun } from './Fun';

const PLACE = { 1: '#FFC42E', 2: '#C9CDD6', 3: '#E39B62' } as Record<number, string>;

const monthName = (m: string) => new Intl.DateTimeFormat(undefined, { month: 'long' }).format(new Date(`${m}-01T12:00:00Z`));

function waitText(s: number | null) {
  if (!s) return null;
  const m = Math.max(1, Math.round(s / 60));
  return m < 60 ? `~${m} min` : `~${Math.floor(m / 60)}h ${m % 60 ? `${m % 60}m` : ''}`.trim();
}

export default function Home() {
  const me = useMe();
  const { level } = useAccess();
  const c = useApi(portal.community, []);
  const mine = useApi(portal.me, []);
  const board = useApi(() => portal.leaderboard('week'), []);
  const [open, setOpen] = useState<Vouch | null>(null);
  usePoll(() => { c.reload(); board.reload(); }, 30000);
  const d = c.data;
  const top = (board.data ?? []).slice(0, 3);

  return (
    <>
      <section className="glass relative overflow-hidden px-6 py-7 sm:px-8 sm:py-8">
        <div aria-hidden="true" className="absolute -right-24 -top-40 h-80 w-80 rounded-full" style={{ background: 'radial-gradient(closest-side, rgba(10,132,255,0.14), transparent)' }} />
        <p className="relative text-[13px] font-medium text-muted">Welcome back</p>
        <h1 className="relative mt-1 text-[28px] font-bold leading-tight tracking-tight text-[#F5F7FB] sm:text-[32px]">{me.display_name}</h1>
        <p className="relative mt-2 max-w-xl text-sm leading-relaxed text-[#B3BBCB]">
          {level === 'member' ? 'See who carries the community, read fresh vouches and check when you can open your next ticket.' : 'Your queue, your stats and your vouches in one place. Claim tickets for your games right from here.'}
        </p>
        <div className="relative mt-5 flex flex-wrap gap-2">
          {level !== 'member' && <Link to="/queue" className="btn btn-primary btn-sm"><ListOrdered className="h-4 w-4" />Open my queue</Link>}
          <Link to="/me" className="btn btn-sm">My carries <ArrowRight className="h-3.5 w-3.5" /></Link>
        </div>
      </section>

      {d?.tickets_paused && (
        <div className="glass flex items-center gap-3 border-st-progress/40 px-4 py-3" role="status">
          <span className="icon-tile h-9 w-9" style={{ background: 'rgba(233,200,106,0.14)', color: '#E9C86A' }}><PauseCircle className="h-4 w-4" /></span>
          <div className="min-w-0">
            <p className="text-sm font-semibold">New tickets are paused right now</p>
            <p className="text-xs text-muted">{d.pause_reason || 'Check back soon.'}</p>
          </div>
        </div>
      )}
      {c.error && !d ? <div className="glass"><ErrorState error={c.error} onRetry={c.reload} /></div> : (
        <section aria-label="Community stats" className="grid grid-cols-2 gap-2.5 md:grid-cols-4">
          {d ? (
            <>
              <StatTile icon={CheckCircle2} color="#7C86FF" label="Carries completed" value={fmtNum(d.carries_completed)} sub={`${fmtNum(d.carries_today)} today`} />
              <StatTile icon={Star} color="#FFC42E" label="Vouches" value={fmtNum(d.vouches)} sub={`${fmtNum(d.vouches_week)} this week`} />
              <StatTile icon={Trophy} color="#64D2FF" label="Average rating" value={<span className="text-gold">{fmtRating(d.average_rating)}★</span>} sub="across all vouches" />
              <StatTile icon={Users} color="#5ED39B" label="Helpers online" value={<>{fmtNum(d.helpers_online)}<span className="text-base font-medium text-muted"> / {fmtNum(d.helpers)}</span></>} sub={d.avg_claim_seconds_7d ? `claimed in ~${duration(d.avg_claim_seconds_7d)}` : 'avg claim time soon'} />
            </>
          ) : Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-[92px] rounded-[14px]" />)}
        </section>
      )}

      {d?.helper_of_month?.helper && (
        <Link to={`/helpers/${d.helper_of_month.helper.id}`} className="glass flex items-center gap-4 px-4 py-3.5 transition hover:bg-white/[0.03] sm:px-5">
          <span className="icon-tile h-10 w-10" style={{ background: 'rgba(255,196,46,0.14)', color: '#FFC42E' }}><Award className="h-5 w-5" /></span>
          <Avatar user={d.helper_of_month.helper} size={38} helper />
          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-gold">Helper of {monthName(d.helper_of_month.month)}</p>
            <p className="truncate font-semibold">{d.helper_of_month.helper.display_name}</p>
          </div>
          <span className="tnum text-xs text-muted">{d.helper_of_month.vouches} vouches</span>
        </Link>
      )}

      {d?.latest_update && (
        <section className="glass relative overflow-hidden p-5 sm:p-6" aria-labelledby="whats-new">
          <div className="relative flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-brand/15 px-2.5 py-0.5 text-[11px] font-bold text-brand-soft"><Sparkles className="h-3 w-3" />What’s new</span>
            <span className="text-xs text-muted">Version {d.latest_update.version}</span>
          </div>
          <h2 id="whats-new" className="relative mt-2 text-xl font-bold tracking-tight text-[#F5F7FB]">{d.latest_update.title}</h2>
          <p className="relative mt-1 max-w-2xl text-sm text-[#C5CCDB]">{d.latest_update.intro}</p>
          <div className="relative mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {d.latest_update.sections.map((s) => (
              <div key={s.title} className="rounded-xl border border-white/[0.07] bg-black/15 px-3.5 py-3">
                <p className="text-sm font-semibold">{s.title}</p>
                <p className="mt-1 line-clamp-3 text-xs text-muted">{s.points[0].replace(/\*\*/g, '').replace(/`/g, '')}</p>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="flex flex-wrap gap-4">
        <Panel title="Top helpers this week" id="top-h" className="flex-[3_1_480px]" actions={<Link to="/leaderboard" className="text-xs font-medium text-brand-orange hover:text-[#9EDBFF]">Full leaderboard</Link>}>
          {!board.data ? <Skeleton className="h-[220px]" /> : top.length === 0 ? <EmptyState icon={<Trophy className="h-5 w-5" />} title="No vouches this week yet" body="The first vouch of the week puts a helper on top." /> : (
            <div className="grid grid-cols-3 items-end gap-2 sm:gap-4">
              {[top[1], top[0], top[2]].map((h, i) => {
                if (!h) return <div key={i} />;
                const place = [2, 1, 3][i];
                return (
                  <Link key={h.user.id} to={`/helpers/${h.user.id}`} className="flex flex-col items-center gap-2 text-center">
                    {place === 1 && <Crown className="h-6 w-6 text-gold" />}
                    <Avatar user={h.user} size={place === 1 ? 72 : 56} helper />
                    <p className="max-w-full truncate text-sm font-semibold">{h.user.display_name}</p>
                    <p className="tnum text-xs text-muted">{h.period_vouches} vouches · <span className="text-gold">{fmtRating(h.period_rating)}★</span></p>
                    <div className={cn('glass flex w-full items-start justify-center rounded-b-none pt-3', { 1: 'h-[110px]', 2: 'h-[84px]', 3: 'h-[68px]' }[place])} style={{ borderTop: `3px solid ${PLACE[place]}` }}>
                      <span className="tnum text-3xl font-bold" style={{ color: PLACE[place] }}>{place}</span>
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </Panel>

        <Panel title="Live queue" id="q-h" className="flex-[2_1_300px]">
          {!d ? <Skeleton className="h-[220px]" /> : (
            <ul className="flex flex-col divide-y divide-white/[0.05]">
              {d.games.map((g) => (
                <li key={g.code} className="flex items-center gap-3 py-2.5">
                  <GameIcon code={g.code} size={22} />
                  <span className="min-w-0 flex-1 truncate text-sm font-medium">{g.name}</span>
                  <span className="tnum text-xs text-muted" title="Tickets waiting for a helper">{g.waiting} waiting</span>
                  {g.online_helpers > 0 && waitText(g.eta_seconds) && <span className="tnum hidden text-xs text-muted sm:inline" title="Estimated wait for a new ticket">{waitText(g.eta_seconds)}</span>}
                  <span className={cn('tnum inline-flex items-center gap-1.5 text-xs', g.online_helpers ? 'text-st-open' : 'text-muted')} title="Helpers online for this game">
                    <span className={cn('h-1.5 w-1.5 rounded-full', g.online_helpers ? 'bg-st-open' : 'bg-white/25')} />{g.online_helpers}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      {d?.claim_hours && d.claim_hours.some((h) => h.avg_seconds !== null) && <FastestHours hours={d.claim_hours} />}
      {mine.data?.fun && <CommunityFun enabled={mine.data.fun.enabled} />}

      <Panel title="Latest vouches" id="lv-h" actions={<Link to="/vouches" className="text-xs font-medium text-brand-orange hover:text-[#9EDBFF]">All vouches</Link>}>
        {!d ? <Skeleton className="h-[200px]" /> : d.recent_vouches.length === 0 ? <EmptyState title="No vouches yet" /> : (
          <div className="grid gap-3 sm:grid-cols-[repeat(auto-fill,minmax(240px,1fr))]">
            {d.recent_vouches.map((v) => <VouchTile key={v.id} v={v} onOpen={() => setOpen(v)} />)}
          </div>
        )}
      </Panel>
      <VouchDialog v={open} onClose={() => setOpen(null)} />
    </>
  );
}
