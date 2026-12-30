import { useState } from 'react';
import { Link } from 'react-router-dom';
import { CalendarRange, Send } from 'lucide-react';
import { getWeeklyReport, postWeeklyReport } from '../api/client';
import { Avatar, ErrorState, GameIcon, Segmented, Skeleton, Spinner } from './ui/basics';
import { dateOnly, duration, fmtNum, fmtRating } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';

const MEDAL = ['#FFC42E', '#C9CDD6', '#E39B62'];

export function WeeklyReport() {
  const [week, setWeek] = useState<'last' | 'current'>('last');
  const st = useApi(() => getWeeklyReport(week), [week]);
  const toast = useToast();
  const [posting, setPosting] = useState(false);
  const d = st.data;

  const post = async () => {
    setPosting(true);
    try {
      await postWeeklyReport();
      toast.success('Weekly report posted');
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not post the report');
    } finally {
      setPosting(false);
    }
  };

  return (
    <section className="glass relative overflow-hidden p-4 sm:p-5" aria-labelledby="wr-h">
      <header className="relative flex flex-wrap items-center gap-3">
        <span className="icon-tile h-9 w-9" style={{ background: 'rgba(126,140,244,0.18)', color: '#9AA3FF' }}><CalendarRange className="h-4 w-4" /></span>
        <div className="min-w-0 flex-1">
          <h2 id="wr-h" className="h-section">Weekly report</h2>
          <p className="text-xs text-muted">{d ? `${dateOnly(d.start)} – ${dateOnly(d.end - 1)}` : 'Loading…'} · posted automatically every Monday{d?.channel_id ? '' : ' once a report channel is set'}</p>
        </div>
        <Segmented label="Week" value={week} onChange={setWeek} options={[{ value: 'last', label: 'Last week' }, { value: 'current', label: 'This week' }]} />
        {d?.channel_id
          ? <button type="button" className="btn btn-sm btn-primary" onClick={post} disabled={posting}>{posting ? <Spinner /> : <Send className="h-3.5 w-3.5" />}Post last week now</button>
          : <Link to="/settings?section=community" className="btn btn-sm">Set report channel</Link>}
      </header>
      {st.error && !d ? <ErrorState compact error={st.error} onRetry={st.reload} /> : !d ? <Skeleton className="relative mt-4 h-40" /> : (
        <div className="relative mt-4 grid gap-4 lg:grid-cols-[1fr_1.2fr]">
          <dl className="grid grid-cols-2 gap-2">
            {([
              ['Tickets opened', fmtNum(d.opened)],
              ['Carries done', fmtNum(d.completed)],
              ['Vouches', fmtNum(d.vouches)],
              ['Average rating', d.average_rating ? `${fmtRating(d.average_rating)}★` : '—'],
              ['Avg time to claim', duration(d.avg_claim_seconds)],
              ['Games played', fmtNum(d.games.length)],
            ] as [string, string][]).map(([k, v]) => (
              <div key={k} className="rounded-xl bg-black/15 px-3 py-2.5">
                <dt className="text-[11px] text-muted">{k}</dt>
                <dd className="tnum text-lg font-bold">{v}</dd>
              </div>
            ))}
          </dl>
          <div className="flex flex-col gap-3">
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-muted">Helpers of the week</p>
            {d.top_helpers.length === 0 ? <p className="text-sm text-muted">No vouches in this week.</p> : (
              <ol className="flex flex-col gap-1.5">
                {d.top_helpers.map((h, i) => (
                  <li key={h.helper_id} className="flex items-center gap-3 rounded-xl bg-black/10 px-3 py-2">
                    <span className="tnum w-5 text-center text-sm font-bold" style={{ color: MEDAL[i] ?? '#9AA3B8' }}>{i + 1}</span>
                    <Avatar user={h.helper} size={26} helper />
                    <Link to={`/helpers/${h.helper_id}`} className="min-w-0 flex-1 truncate text-sm font-medium hover:underline">{h.helper?.display_name ?? h.helper_id}</Link>
                    <span className="tnum text-sm font-semibold">{h.vouches}</span>
                    <span className="tnum w-12 text-right text-xs text-gold">{fmtRating(h.average)}★</span>
                  </li>
                ))}
              </ol>
            )}
            {d.games.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {d.games.map((g) => <span key={g.game} className="inline-flex items-center gap-1.5 rounded-full bg-white/[0.05] px-2 py-1 text-xs"><GameIcon code={g.game} size={14} />{g.completed}</span>)}
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
