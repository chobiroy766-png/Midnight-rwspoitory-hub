import { Link, useSearchParams } from 'react-router-dom';
import { Crown, Trophy } from 'lucide-react';
import { portal } from '../api/client';
import type { LeaderboardPeriod } from '../api/types';
import { AsyncBlock, Avatar, EmptyState, GameIcon, PageHeader, Segmented, Skeleton } from '../components/ui/basics';
import { useMe } from '../lib/auth';
import { cn, fmtNum, fmtRating } from '../lib/format';
import { useApi } from '../lib/hooks';
import { HelperRow, usePoll } from './parts';

const PERIODS: { value: LeaderboardPeriod; label: string }[] = [
  { value: 'day', label: '24 h' }, { value: 'week', label: '7 d' }, { value: 'month', label: '30 d' }, { value: 'all', label: 'All time' },
];
const COLOR = { 1: '#FFC42E', 2: '#C9CDD6', 3: '#E39B62' } as Record<number, string>;

export default function Leaderboard() {
  const me = useMe();
  const [sp, setSp] = useSearchParams();
  const raw = sp.get('period') as LeaderboardPeriod | null;
  const period = PERIODS.some((p) => p.value === raw) ? raw! : 'week';
  const st = useApi(() => portal.leaderboard(period), [period]);
  usePoll(st.reload, 60000);
  const mine = st.data?.find((h) => h.user.id === me.id);

  return (
    <>
      <PageHeader title="Top helpers" subtitle="Ranked by vouches, ties broken by rating" actions={<Segmented label="Period" value={period} onChange={(v) => setSp(v === 'week' ? {} : { period: v }, { replace: true })} options={PERIODS} />} />
      {mine && (
        <div className="glass flex items-center gap-3 border-brand/30 px-4 py-3 text-sm">
          <Trophy className="h-4 w-4 text-gold" />
          You’re <b className="tnum">#{mine.position}</b> in this period with <b className="tnum">{mine.period_vouches}</b> vouches.
        </div>
      )}
      <AsyncBlock
        state={st}
        skeleton={<Skeleton className="h-[320px] rounded-2xl" />}
        empty={(d) => (d.length === 0 ? <div className="glass"><EmptyState icon={<Trophy className="h-5 w-5" />} title="No vouches in this period" body="Pick a longer period to see more helpers." /></div> : null)}
      >
        {(d) => (
          <>
            <div className="grid gap-3 sm:grid-cols-3">
              {d.slice(0, 3).map((h) => (
                <Link key={h.user.id} to={`/helpers/${h.user.id}`} className="glass relative flex flex-col items-center gap-2 overflow-hidden px-4 pb-5 pt-6 text-center transition hover:border-white/20" style={{ borderTop: `3px solid ${COLOR[h.position]}` }}>
                  <span className="tnum absolute left-3 top-2 text-2xl font-bold" style={{ color: COLOR[h.position] }}>{h.position}</span>
                  {h.position === 1 && <Crown className="absolute right-3 top-3 h-5 w-5 text-gold" />}
                  <Avatar user={h.user} size={h.position === 1 ? 76 : 62} helper />
                  <p className="max-w-full truncate font-semibold">{h.user.display_name}</p>
                  <div className="flex gap-1">{h.games.map((g) => <GameIcon key={g} code={g} size={16} />)}</div>
                  <dl className="mt-1 grid w-full grid-cols-3 gap-2">
                    {[['Vouches', fmtNum(h.period_vouches)], ['Rating', `${fmtRating(h.period_rating)}★`], ['Carries', fmtNum(h.carries_completed)]].map(([k, v]) => (
                      <div key={k} className="rounded-lg bg-white/[0.04] py-1.5">
                        <dd className={cn('tnum text-sm font-bold', k === 'Rating' && 'text-gold')}>{v}</dd>
                        <dt className="text-[10px] text-muted">{k}</dt>
                      </div>
                    ))}
                  </dl>
                </Link>
              ))}
            </div>
            {d.length > 3 && (
              <ol className="glass divide-y divide-white/[0.05] overflow-hidden">
                {d.slice(3).map((h) => <li key={h.user.id} className={cn(h.user.id === me.id && 'bg-brand/[0.07]')}><HelperRow h={h} place={h.position} vouches={h.period_vouches} rating={h.period_rating} /></li>)}
              </ol>
            )}
          </>
        )}
      </AsyncBlock>
    </>
  );
}
