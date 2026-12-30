import { useState } from 'react';
import { BookOpen, Crown } from 'lucide-react';
import type { FunBoard } from '../api/types';
import { Avatar, EmptyState, Panel, RelTime, Segmented, Skeleton } from '../components/ui/basics';
import { cn } from '../lib/format';

type Row = FunBoard['words'][number];

const PODIUM = [
  { place: 2, ring: '#D4D9E2', bg: 'from-[#EEF1F6] to-[#9AA3B2]', text: '#1B2030', h: 'h-[78px]' },
  { place: 1, ring: '#FFD60A', bg: 'from-[#FFE27A] to-[#D99A16]', text: '#2A1E00', h: 'h-[104px]' },
  { place: 3, ring: '#E39B62', bg: 'from-[#F0B07E] to-[#A9663A]', text: '#2A1400', h: 'h-[62px]' },
];

function Podium({ rows }: { rows: Row[] }) {
  return (
    <div className="grid grid-cols-3 items-end gap-2">
      {PODIUM.map((p) => {
        const r = rows[p.place - 1];
        if (!r) return <div key={p.place} />;
        return (
          <div key={p.place} className="flex min-w-0 flex-col items-center gap-1.5 text-center">
            {p.place === 1 && <Crown className="h-5 w-5 text-[#FFD60A] drop-shadow-[0_0_8px_rgba(255,214,10,0.6)]" />}
            <span className="rounded-full p-[3px]" style={{ background: `conic-gradient(${p.ring}, #ffffff55, ${p.ring})` }}>
              <span className="block rounded-full bg-[#0B1120] p-[2px]"><Avatar user={r.user} size={p.place === 1 ? 52 : 42} /></span>
            </span>
            <p className="w-full truncate text-[12.5px] font-semibold">{r.user?.display_name ?? 'Unknown'}</p>
            <p className="tnum text-[11px] text-muted">{r.points} pts · {r.wins} wins</p>
            <div className={cn('flex w-full items-start justify-center rounded-t-2xl bg-gradient-to-b pt-2 shadow-[inset_0_1px_0_rgba(255,255,255,0.5)]', p.bg, p.h)}>
              <span className="tnum text-2xl font-black" style={{ color: p.text }}>{p.place}</span>
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function WordBoard({ d }: { d: FunBoard | undefined }) {
  const [period, setPeriod] = useState<'week' | 'all'>('week');
  const rows = d ? (period === 'week' ? d.words_week ?? [] : d.words) : [];
  return (
    <Panel title="Word game" id="wg" className="flex-[1.2_1_340px]"
      actions={<Segmented label="Period" value={period} onChange={setPeriod} options={[{ value: 'week', label: 'This week' }, { value: 'all', label: 'All time' }]} />}>
      {!d ? <Skeleton className="h-56" /> : rows.length === 0 ? (
        <EmptyState icon={<BookOpen className="h-5 w-5" />} title={period === 'week' ? 'Nobody played this week yet' : 'No rounds yet'} body="Jump into the next round in Discord." className="py-8" />
      ) : (
        <div className="flex flex-col gap-4">
          <Podium rows={rows} />
          {rows.length > 3 && (
            <ol className="flex flex-col divide-y divide-white/[0.05] overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.02]">
              {rows.slice(3, 10).map((r, i) => (
                <li key={r.user?.id ?? i} className="flex items-center gap-3 px-3 py-2">
                  <span className="tnum w-6 text-xs font-semibold text-muted">#{i + 4}</span>
                  <Avatar user={r.user} size={24} />
                  <span className="min-w-0 flex-1 truncate text-[13px]">{r.user?.display_name ?? 'Unknown'}</span>
                  {r.best_word && <span className="hidden max-w-[120px] truncate text-[11px] text-muted sm:inline">{r.best_word}</span>}
                  <span className="tnum text-[13px] font-bold text-white">{r.points}</span>
                </li>
              ))}
            </ol>
          )}
          {period === 'week' && d.week_reset && <p className="text-[11px] text-muted">Resets <RelTime unix={d.week_reset} /></p>}
          {d.longest && d.longest.length > 0 && (
            <div className="flex flex-col gap-2 border-t border-white/[0.06] pt-3">
              <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-muted">Longest words ever</p>
              <ul className="flex flex-wrap gap-1.5">
                {d.longest.map((w) => (
                  <li key={w.word} className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.04] py-0.5 pl-0.5 pr-2.5 text-xs" title={`${w.word.length} letters`}>
                    <Avatar user={w.user} size={18} /><b className="text-white">{w.word}</b><span className="tnum text-muted">{w.word.length}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </Panel>
  );
}
