import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip, type TooltipProps } from 'recharts';
import { cn } from '../../lib/format';

export const SURFACE = '#0E1424';

export const SERIES = ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#008300', '#9085e9', '#e66767'];

export const CHART = {
  grid: 'rgba(255,255,255,0.06)',
  axis: '#7D879D',
  tick: { fill: '#7D879D', fontSize: 11, fontFamily: 'Plus Jakarta Sans' },
  status: { OPEN: '#199e70', IN_PROGRESS: '#c98500', COMPLETED: '#3987e5', CLOSED: '#7a7a7a' } as Record<string, string>,
  red: '#e66767',
  orange: '#d95926',
  gold: '#c98500',
  pink: '#d55181',
  blurple: '#9085e9',
  blue: '#3987e5',
  aqua: '#199e70',
};

export const RATING_COLORS: Record<number, string> = { 1: '#d03b3b', 2: '#e66767', 3: '#5c6170', 4: '#3987e5', 5: '#6da7ec' };

const SEQ = ['#14305c', '#184f95', '#1c5cab', '#256abf', '#2a78d6', '#3987e5', '#5598e7', '#6da7ec', '#86b6ef'];

export function seq(t: number) {
  const i = Math.max(0, Math.min(SEQ.length - 1, Math.round(t * (SEQ.length - 1))));
  return SEQ[i];
}

export const SEQ_GRADIENT = `linear-gradient(90deg, ${SEQ[0]}, ${SEQ[4]}, ${SEQ[8]})`;

export const axisProps = { tick: CHART.tick, axisLine: false, tickLine: false } as const;

export const barGap = { stroke: SURFACE, strokeWidth: 2 } as const;

export const activeDot = { r: 5, stroke: SURFACE, strokeWidth: 2 } as const;

export const crosshair = { stroke: 'rgba(255,255,255,0.22)', strokeWidth: 1, strokeDasharray: '3 4' } as const;

export const barCursor = { fill: 'rgba(255,255,255,0.045)', radius: 6 } as const;

export function AreaGradient({ id, color }: { id: string; color: string }) {
  return (
    <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stopColor={color} stopOpacity={0.42} />
      <stop offset="65%" stopColor={color} stopOpacity={0.08} />
      <stop offset="100%" stopColor={color} stopOpacity={0} />
    </linearGradient>
  );
}

type Fmt = (v: number, name: string) => string;

export function ChartTooltip({ active, payload, label, labelFormatter, valueFormatter }: TooltipProps<number, string> & { valueFormatter?: Fmt; labelFormatter?: (l: string) => string }) {
  if (!active || !payload?.length) return null;
  const items = payload.filter((p) => p.value !== null && p.value !== undefined);
  return (
    <div className="glass-pop min-w-[170px] rounded-2xl px-3.5 py-3 text-xs">
      {label !== undefined && <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.06em] text-muted">{labelFormatter ? labelFormatter(String(label)) : label}</p>}
      <ul className="flex flex-col gap-1.5">
        {items.map((p) => (
          <li key={String(p.dataKey ?? p.name)} className="flex items-center gap-2.5">
            <span className="h-2.5 w-2.5 rounded-[3px] ring-1 ring-white/20" style={{ background: (p.color ?? (p.payload as { fill?: string })?.fill) as string }} />
            <span className="flex-1 text-[#C5CCDB]">{p.name}</span>
            <span className="tnum font-semibold text-white">{valueFormatter ? valueFormatter(Number(p.value), String(p.name)) : p.value}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Legend({ items }: { items: { label: string; color: string }[] }) {
  return (
    <ul className="flex flex-wrap gap-x-3.5 gap-y-1.5 text-[11px] text-[#C5CCDB]">
      {items.map((i) => (
        <li key={i.label} className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-[3px]" style={{ background: i.color }} />
          {i.label}
        </li>
      ))}
    </ul>
  );
}

export function Ring({ value, size = 96, stroke = 9, color = CHART.blue, label, sub, className }: {
  value: number | null; size?: number; stroke?: number; color?: string; label?: React.ReactNode; sub?: React.ReactNode; className?: string;
}) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const v = value === null ? 0 : Math.max(0, Math.min(1, value));
  return (
    <div className={cn('relative shrink-0', className)} style={{ width: size, height: size }} role="img" aria-label={value === null ? 'No data' : `${Math.round(v * 100)}%`}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth={stroke} />
        {value !== null && (
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={stroke} strokeLinecap="round"
            strokeDasharray={`${c * v} ${c}`} className="transition-[stroke-dasharray] duration-700 ease-out"
            style={{ filter: `drop-shadow(0 0 6px ${color}66)` }} />
        )}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center leading-none">
        <span className="tnum text-[19px] font-bold text-white">{label ?? (value === null ? '—' : `${Math.round(v * 100)}%`)}</span>
        {sub && <span className="mt-1 text-[10px] text-muted">{sub}</span>}
      </div>
    </div>
  );
}

export function Donut({ data, total, unit, height = 210 }: { data: { name: string; value: number; color: string }[]; total: number; unit: string; height?: number }) {
  return (
    <div className="relative" style={{ height }} role="img" aria-label={`Donut chart, ${total} ${unit} in total`}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie data={data} dataKey="value" nameKey="name" innerRadius="64%" outerRadius="92%" paddingAngle={1.5} stroke={SURFACE} strokeWidth={2} cornerRadius={4} startAngle={90} endAngle={-270}>
            {data.map((d) => <Cell key={d.name} fill={d.color} name={d.name} />)}
          </Pie>
          <Tooltip content={<ChartTooltip />} />
        </PieChart>
      </ResponsiveContainer>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
        <span className="tnum text-[26px] font-bold leading-none text-white">{total.toLocaleString()}</span>
        <span className="mt-1 text-[11px] text-muted">{unit}</span>
      </div>
    </div>
  );
}
