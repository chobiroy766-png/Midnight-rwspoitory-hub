import { useMemo } from 'react';
import { Panel } from '../components/ui/basics';
import { cn } from '../lib/format';

type Hour = { hour: number; avg_seconds: number | null; tickets: number };

const label = (h: number) => `${String(h).padStart(2, '0')}:00`;
const mins = (s: number) => (s < 60 ? '<1 min' : s < 3600 ? `${Math.round(s / 60)} min` : `${Math.floor(s / 3600)}h ${Math.round((s % 3600) / 60)}m`);

export function FastestHours({ hours }: { hours: Hour[] }) {
  const { local, best, worst } = useMemo(() => {
    const offset = Math.round(-new Date().getTimezoneOffset() / 60);
    const local = Array.from({ length: 24 }, (_, h) => hours.find((x) => x.hour === (((h - offset) % 24) + 24) % 24) ?? { hour: h, avg_seconds: null, tickets: 0 })
      .map((x, h) => ({ ...x, hour: h }));
    const known = local.filter((x) => x.avg_seconds !== null) as (Hour & { avg_seconds: number })[];
    const sorted = [...known].sort((a, b) => a.avg_seconds - b.avg_seconds);
    return { local, best: new Set(sorted.slice(0, 3).map((x) => x.hour)), worst: Math.max(1, ...known.map((x) => x.avg_seconds)) };
  }, [hours]);
  const top = local.filter((x) => best.has(x.hour)).sort((a, b) => (a.avg_seconds ?? 0) - (b.avg_seconds ?? 0));

  return (
    <Panel title="When you get helped fastest" id="fh" actions={<span className="text-xs text-muted">Last 30 days · your time</span>}>
      <div className="flex flex-col gap-4">
        {top.length > 0 && (
          <p className="text-sm text-[#C5CCDB]">
            Open your ticket around <b className="text-white">{top.map((x) => label(x.hour)).join(', ')}</b>, helpers usually claim within <b className="text-st-open">{mins(top[0].avg_seconds!)}</b> then.
          </p>
        )}
        <div className="flex h-28 items-end gap-[3px]" role="img" aria-label="Average wait for a helper by hour of the day">
          {local.map((x) => {
            const h = x.avg_seconds === null ? 6 : Math.max(10, 100 - (x.avg_seconds / worst) * 85);
            return (
              <div key={x.hour} className="group relative flex h-full flex-1 items-end">
                <div className={cn('w-full rounded-t-[4px] transition', x.avg_seconds === null ? 'bg-white/[0.06]' : best.has(x.hour) ? 'bg-st-open' : 'bg-white/20 group-hover:bg-white/35')} style={{ height: `${h}%` }} />
                <span className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-1.5 hidden -translate-x-1/2 whitespace-nowrap glass-pop rounded-lg px-2 py-1 text-[11px] group-hover:block">
                  {label(x.hour)} · {x.avg_seconds === null ? 'not enough tickets' : `~${mins(x.avg_seconds)} wait`}
                </span>
              </div>
            );
          })}
        </div>
        <div className="flex justify-between text-[10px] text-muted tnum">{[0, 6, 12, 18, 23].map((h) => <span key={h}>{label(h)}</span>)}</div>
        <p className="text-[11px] text-muted">Taller bar = faster help. Green = the quickest hours.</p>
      </div>
    </Panel>
  );
}
