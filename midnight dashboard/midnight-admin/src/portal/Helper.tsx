import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { ArrowLeft, Award, CheckCircle2, Clock, Heart, Star, Timer } from 'lucide-react';
import { portal } from '../api/client';
import type { Vouch } from '../api/types';
import { Avatar, EmptyState, ErrorState, GameTag, Panel, Skeleton, Spinner, Stars } from '../components/ui/basics';
import { activeDot, AreaGradient, CHART, ChartTooltip, crosshair } from '../components/ui/chart';
import { cn, duration, fmtNum, fmtRating, shortDay } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useMe } from '../lib/auth';
import { useToast } from '../lib/toast';
import { RatingBars, StatTile, VouchDialog, VouchTile } from './parts';
import { DutyBadge, Milestones } from '../components/HelperBadges';

export default function Helper() {
  const { id = '' } = useParams();
  const st = useApi(() => portal.helper(id), [id]);
  const [open, setOpen] = useState<Vouch | null>(null);
  const me = useMe();
  const toast = useToast();
  const mine = useApi(portal.me, []);
  const [favBusy, setFavBusy] = useState(false);
  const d = st.data;
  const s = d?.summary;
  const isFav = mine.data?.favorite?.id === id;
  const toggleFav = async () => {
    setFavBusy(true);
    try {
      const r = await portal.setFavorite(isFav ? null : id);
      mine.setData((x) => x && { ...x, favorite: r.favorite });
      toast.success(r.favorite ? `${r.favorite.display_name} is your favorite now` : 'Favorite removed', r.favorite ? 'They get pinged on your tickets when they’re on duty.' : undefined);
    } catch (e) {
      toast.apiError(e, 'Could not change your favorite');
    } finally {
      setFavBusy(false);
    }
  };

  if (st.error && !d) {
    return (
      <>
        <Link to="/leaderboard" className="btn btn-sm self-start"><ArrowLeft className="h-4 w-4" />Top helpers</Link>
        <div className="glass"><ErrorState error={st.error} onRetry={st.reload} /></div>
      </>
    );
  }

  return (
    <>
      <Link to="/leaderboard" className="btn btn-sm self-start"><ArrowLeft className="h-4 w-4" />Top helpers</Link>
      <section className="glass flex flex-wrap items-center gap-5 px-5 py-5 sm:px-6">
        {s ? <Avatar user={s.user} size={84} helper /> : <Skeleton className="h-[84px] w-[84px] rounded-full" />}
        <div className="flex min-w-0 flex-1 flex-col gap-2">
          {s ? (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="truncate text-2xl font-bold tracking-tight">{s.user.display_name}</h1>
                {s.rank && <span className="tnum rounded-full bg-gold/15 px-2 py-0.5 text-xs font-semibold text-gold">#{s.rank} all time</span>}
                {d && !d.is_helper && <span className="rounded-full bg-white/[0.07] px-2 py-0.5 text-xs text-muted">Former helper</span>}
                {d?.is_helper && <DutyBadge onDuty={s.on_duty} loaUntil={s.loa_until} />}
                {!!s.helper_of_month?.length && <span className="inline-flex items-center gap-1 rounded-full bg-gold/15 px-2 py-0.5 text-xs font-semibold text-gold"><Award className="h-3 w-3" />Helper of the month{s.helper_of_month.length > 1 ? ` ×${s.helper_of_month.length}` : ''}</span>}
              </div>
              <div>
                <Milestones reached={s.milestones} />
              </div>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm text-muted">
                <span className="flex items-center gap-1.5"><Stars rating={Math.round(s.average_rating ?? 0)} size={13} /><span className="tnum text-gold">{fmtRating(s.average_rating)}</span></span>
                {s.games.map((g) => <GameTag key={g} code={g} size={16} />)}
              </div>
            </>
          ) : <Skeleton className="h-12 w-64" />}
        </div>
        {d?.is_helper && me.id !== id && mine.data && mine.data.features?.favorite !== false && (
          <button type="button" className={cn('btn btn-sm', isFav && 'border-[#FF6B8A]/40 text-[#FF8FA6]')} onClick={toggleFav} disabled={favBusy} aria-pressed={isFav}>
            {favBusy ? <Spinner /> : <Heart className={cn('h-4 w-4', isFav && 'fill-current')} />}{isFav ? 'Your favorite' : 'Set as favorite'}
          </button>
        )}
      </section>

      <section aria-label="Helper stats" className="grid grid-cols-2 gap-2.5 md:grid-cols-4">
        {d && s ? (
          <>
            <StatTile icon={Star} color="#FFC42E" label="Vouches" value={fmtNum(s.vouches.total)} sub={`${s.vouches.week} this week`} />
            <StatTile icon={CheckCircle2} color="#7C86FF" label="Carries completed" value={fmtNum(s.carries_completed)} />
            <StatTile icon={Clock} color="#64D2FF" label="Avg time to claim" value={duration(d.avg_claim_seconds)} />
            <StatTile icon={Timer} color="#FF6B6E" label="Avg carry time" value={duration(d.avg_carry_seconds)} />
          </>
        ) : Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-[92px] rounded-[14px]" />)}
      </section>

      <div className="flex flex-wrap gap-4">
        <Panel title="Vouches · last 30 days" id="v30" className="flex-[2_1_460px]">
          {!d ? <Skeleton className="h-[190px]" /> : d.vouches_over_time.every((x) => !x.count) ? <EmptyState title="No vouches in 30 days" /> : (
            <div className="h-[190px]" role="img" aria-label="Daily vouches over the last 30 days">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={d.vouches_over_time} margin={{ left: -20, right: 6, top: 8 }}>
                  <defs>
                    <AreaGradient id="pvg" color={CHART.blue} />
                  </defs>
                  <CartesianGrid stroke={CHART.grid} vertical={false} />
                  <XAxis dataKey="date" tickFormatter={shortDay} tick={CHART.tick} axisLine={false} tickLine={false} minTickGap={24} />
                  <YAxis tick={CHART.tick} axisLine={false} tickLine={false} allowDecimals={false} />
                  <Tooltip cursor={crosshair} content={<ChartTooltip labelFormatter={shortDay} />} />
                  <Area type="monotone" dataKey="count" name="Vouches" stroke={CHART.blue} strokeWidth={2} fill="url(#pvg)" activeDot={activeDot} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>
        <Panel title="Ratings" id="rd" className="flex-[1_1_280px]">
          {!d ? <Skeleton className="h-[160px]" /> : <RatingBars dist={d.rating_distribution} />}
        </Panel>
      </div>

      <Panel title="Recent vouches" id="rv">
        {!d ? <Skeleton className="h-[200px]" /> : d.recent_vouches.length === 0 ? <EmptyState title="No vouches yet" /> : (
          <div className="grid gap-3 sm:grid-cols-[repeat(auto-fill,minmax(240px,1fr))]">
            {d.recent_vouches.map((v) => <VouchTile key={v.id} v={v} showHelper={false} onOpen={() => setOpen(v)} />)}
          </div>
        )}
      </Panel>
      <VouchDialog v={open} onClose={() => setOpen(null)} />
    </>
  );
}
