import { useMemo, useState } from 'react';
import { Area, AreaChart, Bar, BarChart, CartesianGrid, LabelList, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Download } from 'lucide-react';
import { getAnalytics } from '../api/client';
import { EmptyState, ErrorState, PageHeader, Segmented, Skeleton } from '../components/ui/basics';
import { activeDot, AreaGradient, axisProps, barCursor, barGap, CHART, ChartTooltip, crosshair, Donut, Legend, RATING_COLORS, Ring, seq, SEQ_GRADIENT, SERIES } from '../components/ui/chart';
import { cn, downloadCsv, fmtNum, fromDateInput, nowUnix, shortDay, startOfDay, toDateInput } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useGames } from '../lib/games';
import { WeeklyReport } from '../components/WeeklyReport';

type Range = '7' | '30' | '90' | 'custom';
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

function ChartCard({ title, sub, csv, csvName, empty, children, className, legend }: {
  title: string; sub?: React.ReactNode; csv?: Record<string, unknown>[]; csvName: string; empty?: boolean; children: React.ReactNode; className?: string; legend?: React.ReactNode;
}) {
  return (
    <section className={cn('glass flex min-w-0 flex-col gap-4 p-4 sm:p-5', className)}>
      <header className="flex flex-wrap items-start gap-x-3 gap-y-2">
        <div className="min-w-0">
          <h2 className="h-section">{title}</h2>
          {sub && <p className="mt-0.5 text-xs text-muted">{sub}</p>}
        </div>
        <div className="flex-1" />
        {csv && <button type="button" className="btn btn-xs" onClick={() => downloadCsv(`${csvName}.csv`, csv)} disabled={!csv.length} aria-label={`Export ${title} as CSV`}><Download className="h-3.5 w-3.5" />CSV</button>}
        {legend && <div className="w-full">{legend}</div>}
      </header>
      {empty ? <EmptyState title="No data in this range" className="py-8" /> : children}
    </section>
  );
}

const mins = (s: number | null) => (s === null ? null : Math.round((s / 60) * 10) / 10);

export default function Analytics() {
  const [range, setRange] = useState<Range>('30');
  const [from, setFrom] = useState(toDateInput(nowUnix() - 30 * 86400));
  const [to, setTo] = useState(toDateInput(nowUnix()));
  const bounds = useMemo(() => {
    if (range === 'custom') return { from: fromDateInput(from) ?? nowUnix() - 30 * 86400, to: fromDateInput(to, true) ?? nowUnix() };
    return { from: startOfDay(new Date(Date.now() - (Number(range) - 1) * 86400000)), to: nowUnix() };
  }, [range, from, to]);
  const st = useApi(() => getAnalytics(bounds.from, bounds.to), [bounds.from, bounds.to]);
  const { games, get } = useGames();
  const d = st.data;
  const color = useMemo(() => Object.fromEntries(games.map((g, i) => [g.code, SERIES[i % SERIES.length]])), [games]);

  const durations = useMemo(() => d?.durations.map((x) => ({ date: x.date, claim: mins(x.avg_claim_seconds), carry: mins(x.avg_carry_seconds) })) ?? [], [d]);
  const heatMax = Math.max(1, ...(d?.heatmap.map((h) => h.count) ?? [1]));
  const total = d ? d.booster.booster + d.booster.regular : 0;
  const rates = d?.completion_rate.filter((x) => x.rate > 0) ?? [];
  const completion = rates.length ? rates.reduce((a, x) => a + x.rate, 0) / rates.length : null;
  const ratingsSorted = d ? [...d.ratings].sort((a, b) => a.rating - b.rating) : [];
  const vouchCount = ratingsSorted.reduce((a, r) => a + r.count, 0);
  const avgRating = vouchCount ? ratingsSorted.reduce((a, r) => a + r.rating * r.count, 0) / vouchCount : null;
  const peak = d?.heatmap.reduce((best, h) => (h.count > (best?.count ?? 0) ? h : best), null as null | { weekday: number; hour: number; count: number });

  return (
    <>
      <PageHeader
        title="Analytics"
        subtitle="Trends across tickets, helpers and ratings"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Segmented label="Range" value={range} onChange={setRange} options={[{ value: '7', label: '7 d' }, { value: '30', label: '30 d' }, { value: '90', label: '90 d' }, { value: 'custom', label: 'Custom' }]} />
            {range === 'custom' && (
              <>
                <label className="sr-only" htmlFor="an-from">From</label>
                <input id="an-from" type="date" className="input h-8 w-auto" value={from} max={to} onChange={(e) => setFrom(e.target.value)} />
                <span className="text-muted">→</span>
                <label className="sr-only" htmlFor="an-to">To</label>
                <input id="an-to" type="date" className="input h-8 w-auto" value={to} min={from} onChange={(e) => setTo(e.target.value)} />
              </>
            )}
          </div>
        }
      />
      <WeeklyReport />

      {st.error && !d ? <div className="glass"><ErrorState error={st.error} onRetry={st.reload} /></div> : !d ? (
        <div className="grid gap-4 lg:grid-cols-2">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-[300px] rounded-2xl" />)}</div>
      ) : (
        <div className={cn('flex flex-col gap-4 transition-opacity', st.loading && 'opacity-60')}>
          <section aria-label="Summary" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <div className="glass flex items-center gap-4 px-5 py-4">
              <div className="min-w-0 flex-1">
                <p className="text-[12px] font-medium text-muted">Tickets</p>
                <p className="tnum text-[30px] font-bold leading-tight text-white">{fmtNum(total)}</p>
                <p className="text-[11px] text-muted"><span className={cn(d.unclaimed > 0 && 'text-danger-soft')}>{fmtNum(d.unclaimed)} closed unclaimed</span> · {fmtNum(d.auto_closed)} auto-closed</p>
              </div>
            </div>
            <div className="glass flex items-center gap-4 px-5 py-4">
              <Ring value={completion} color={CHART.aqua} size={76} stroke={8} />
              <div className="min-w-0"><p className="text-[12px] font-medium text-muted">Completion rate</p><p className="text-[11px] text-muted">average per day</p></div>
            </div>
            <div className="glass flex items-center gap-4 px-5 py-4">
              <Ring value={total ? d.booster.booster / total : null} color={CHART.blurple} size={76} stroke={8} />
              <div className="min-w-0"><p className="text-[12px] font-medium text-muted">Booster share</p><p className="tnum text-[11px] text-muted">{fmtNum(d.booster.booster)} of {fmtNum(total)} tickets</p></div>
            </div>
            <div className="glass flex items-center gap-4 px-5 py-4">
              <Ring value={avgRating ? (avgRating - 1) / 4 : null} color={CHART.blue} size={76} stroke={8} label={avgRating ? avgRating.toFixed(2) : '—'} sub="of 5" />
              <div className="min-w-0"><p className="text-[12px] font-medium text-muted">Average rating</p><p className="tnum text-[11px] text-muted">{fmtNum(vouchCount)} vouches</p></div>
            </div>
          </section>

          <div className="grid gap-4 lg:grid-cols-2">
            <ChartCard title="Tickets per day" sub="Stacked by game" csvName="tickets_per_day" csv={d.tickets_per_day} empty={total === 0} className="lg:col-span-2"
              legend={<Legend items={games.map((g) => ({ label: g.name, color: color[g.code] }))} />}>
              <div className="h-[280px]" role="img" aria-label="Stacked bar chart of tickets per day by game">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={d.tickets_per_day} margin={{ left: -18, right: 4, top: 6 }} barCategoryGap="18%">
                    <CartesianGrid stroke={CHART.grid} vertical={false} />
                    <XAxis dataKey="date" tickFormatter={shortDay} {...axisProps} minTickGap={18} />
                    <YAxis {...axisProps} allowDecimals={false} />
                    <Tooltip cursor={barCursor} content={<ChartTooltip labelFormatter={shortDay} />} />
                    {games.map((g, i) => <Bar key={g.code} dataKey={g.code} name={g.name} stackId="g" fill={color[g.code]} {...barGap} radius={i === games.length - 1 ? [4, 4, 0, 0] : 0} />)}
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard title="Completion rate" sub="Share of tickets that ended with a finished carry" csvName="completion_rate" csv={d.completion_rate} empty={d.completion_rate.every((x) => !x.rate)}>
              <div className="h-[230px]" role="img" aria-label="Area chart of completion rate per day">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={d.completion_rate} margin={{ left: -12, right: 8, top: 8 }}>
                    <defs><AreaGradient id="g-rate" color={CHART.aqua} /></defs>
                    <CartesianGrid stroke={CHART.grid} vertical={false} />
                    <XAxis dataKey="date" tickFormatter={shortDay} {...axisProps} minTickGap={18} />
                    <YAxis {...axisProps} domain={[0, 1]} tickFormatter={(v) => `${Math.round(v * 100)}%`} />
                    <Tooltip cursor={crosshair} content={<ChartTooltip labelFormatter={shortDay} valueFormatter={(v) => `${Math.round(v * 100)}%`} />} />
                    <Area type="monotone" dataKey="rate" name="Completed" stroke={CHART.aqua} strokeWidth={2} fill="url(#g-rate)" activeDot={activeDot} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard title="Wait & carry time" sub="Average minutes per day" csvName="durations" csv={d.durations} empty={durations.every((x) => x.claim === null && x.carry === null)}
              legend={<Legend items={[{ label: 'Wait to claim', color: CHART.blue }, { label: 'Carry duration', color: CHART.orange }]} />}>
              <div className="h-[230px]" role="img" aria-label="Line chart of average wait to claim and carry duration in minutes">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={durations} margin={{ left: -18, right: 8, top: 8 }}>
                    <CartesianGrid stroke={CHART.grid} vertical={false} />
                    <XAxis dataKey="date" tickFormatter={shortDay} {...axisProps} minTickGap={18} />
                    <YAxis {...axisProps} />
                    <Tooltip cursor={crosshair} content={<ChartTooltip labelFormatter={shortDay} valueFormatter={(v) => `${v} min`} />} />
                    <Line type="monotone" dataKey="claim" name="Wait to claim" stroke={CHART.blue} strokeWidth={2} dot={false} activeDot={activeDot} connectNulls />
                    <Line type="monotone" dataKey="carry" name="Carry duration" stroke={CHART.orange} strokeWidth={2} dot={false} activeDot={activeDot} connectNulls />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard title="Peak hours" sub={peak && peak.count ? <>Busiest: <b className="text-white">{DAYS[peak.weekday]} {String(peak.hour).padStart(2, '0')}:00</b> with {peak.count} tickets (UTC)</> : 'Tickets opened by weekday and hour (UTC)'}
              csvName="heatmap" csv={d.heatmap.map((h) => ({ weekday: DAYS[h.weekday], hour: h.hour, count: h.count }))} empty={total === 0} className="lg:col-span-2">
              <div className="overflow-x-auto">
                <div className="grid min-w-[640px] gap-[4px]" style={{ gridTemplateColumns: '38px repeat(24, minmax(0, 1fr))' }} role="table" aria-label="Heatmap of tickets opened by weekday and hour">
                  <span />
                  {Array.from({ length: 24 }, (_, h) => <span key={h} className="tnum text-center text-[9px] text-muted" role="columnheader">{h % 3 === 0 ? `${String(h).padStart(2, '0')}` : ''}</span>)}
                  {DAYS.map((day, wd) => (
                    <div key={day} className="contents" role="row">
                      <span className="flex items-center text-[11px] text-muted" role="rowheader">{day}</span>
                      {Array.from({ length: 24 }, (_, h) => {
                        const c = d.heatmap.find((x) => x.weekday === wd && x.hour === h)?.count ?? 0;
                        return (
                          <span key={h} role="cell" title={`${day} ${String(h).padStart(2, '0')}:00 · ${c} ticket${c === 1 ? '' : 's'}`}
                            className="aspect-square min-h-[16px] rounded-[5px] transition hover:scale-110 hover:ring-2 hover:ring-white/60"
                            style={{ background: c ? seq(c / heatMax) : 'rgba(255,255,255,0.045)' }} />
                        );
                      })}
                    </div>
                  ))}
                </div>
              </div>
              <div className="flex items-center justify-end gap-2 text-[10px] text-muted">fewer <span className="h-2 w-28 rounded-full" style={{ background: SEQ_GRADIENT }} /> more</div>
            </ChartCard>

            <ChartCard title="Ratings" sub={avgRating ? <>Average <b className="text-white">{avgRating.toFixed(2)}★</b> from {fmtNum(vouchCount)} vouches</> : undefined} csvName="ratings" csv={d.ratings} empty={!vouchCount}>
              <div className="h-[230px]" role="img" aria-label="Bar chart of vouch ratings">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={ratingsSorted.map((r) => ({ ...r, fill: RATING_COLORS[r.rating] }))} margin={{ left: -18, right: 4, top: 22 }} barCategoryGap="26%">
                    <CartesianGrid stroke={CHART.grid} vertical={false} />
                    <XAxis dataKey="rating" tickFormatter={(r) => `${r}★`} {...axisProps} />
                    <YAxis {...axisProps} allowDecimals={false} />
                    <Tooltip cursor={barCursor} content={<ChartTooltip labelFormatter={(l) => `${l} stars`} />} />
                    <Bar dataKey="count" name="Vouches" radius={[4, 4, 0, 0]}>
                      <LabelList dataKey="count" position="top" fill="#C5CCDB" fontSize={11} />
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard title="Share by game" csvName="by_game" csv={d.by_game} empty={d.by_game.length === 0}>
              <div className="flex flex-wrap items-center gap-5">
                <div className="min-w-[200px] flex-1">
                  <Donut total={total} unit="tickets" data={d.by_game.map((g) => ({ name: get(g.game).name, value: g.count, color: color[g.game] ?? SERIES[7] }))} />
                </div>
                <ul className="flex min-w-[190px] flex-1 flex-col gap-2.5 text-xs">
                  {[...d.by_game].sort((a, b) => b.count - a.count).map((g) => {
                    const pct = (g.count / Math.max(1, total)) * 100;
                    return (
                      <li key={g.game} className="flex flex-col gap-1">
                        <div className="flex items-center gap-2">
                          <span className="h-2.5 w-2.5 rounded-[3px]" style={{ background: color[g.game] }} />
                          <span className="min-w-0 flex-1 truncate text-[#E6EAF2]">{get(g.game).name}</span>
                          <span className="tnum text-muted">{g.count} · {Math.round(pct)}%</span>
                        </div>
                        <span className="h-1 overflow-hidden rounded-full bg-white/[0.06]"><span className="block h-full rounded-full" style={{ width: `${pct}%`, background: color[g.game] }} /></span>
                      </li>
                    );
                  })}
                </ul>
              </div>
            </ChartCard>

            <ChartCard title="Booster vs regular" csvName="booster" csv={[d.booster]} empty={total === 0}>
              <div className="flex flex-col gap-4 py-1">
                <div className="flex h-3.5 gap-[2px] overflow-hidden rounded-full" role="img" aria-label={`${d.booster.booster} booster tickets and ${d.booster.regular} regular tickets`}>
                  {d.booster.booster > 0 && <span className="h-full" style={{ width: `${(d.booster.booster / total) * 100}%`, background: CHART.blurple }} />}
                  {d.booster.regular > 0 && <span className="h-full" style={{ width: `${(d.booster.regular / total) * 100}%`, background: CHART.blue }} />}
                </div>
                <div className="grid grid-cols-2 gap-3">
                  {([['Booster', d.booster.booster, CHART.blurple], ['Regular', d.booster.regular, CHART.blue]] as const).map(([k, v, c]) => (
                    <div key={k} className="rounded-2xl border border-white/[0.07] bg-white/[0.03] px-4 py-3">
                      <p className="flex items-center gap-1.5 text-[11px] text-muted"><span className="h-2.5 w-2.5 rounded-[3px]" style={{ background: c }} />{k}</p>
                      <p className="tnum mt-1 text-2xl font-bold text-white">{fmtNum(v)}</p>
                      <p className="tnum text-[11px] text-muted">{Math.round((v / Math.max(1, total)) * 100)}%</p>
                    </div>
                  ))}
                </div>
              </div>
            </ChartCard>

            <ChartCard title="Helper workload" sub="Finished carries per helper" csvName="helper_workload" csv={d.helper_workload.map((h) => ({ helper: h.helper.name, helper_id: h.helper.id, carries: h.carries }))} empty={d.helper_workload.length === 0}>
              <div style={{ height: Math.max(190, d.helper_workload.length * 30) }} role="img" aria-label="Bar chart of completed carries per helper">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart layout="vertical" data={d.helper_workload.map((h) => ({ name: h.helper.display_name, carries: h.carries }))} margin={{ left: 8, right: 30 }}>
                    <CartesianGrid stroke={CHART.grid} horizontal={false} />
                    <XAxis type="number" {...axisProps} allowDecimals={false} />
                    <YAxis type="category" dataKey="name" {...axisProps} width={84} />
                    <Tooltip cursor={barCursor} content={<ChartTooltip />} />
                    <Bar dataKey="carries" name="Carries" fill={CHART.blue} radius={[0, 4, 4, 0]} barSize={14}>
                      <LabelList dataKey="carries" position="right" fill="#C5CCDB" fontSize={11} />
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>
          </div>
        </div>
      )}
    </>
  );
}
