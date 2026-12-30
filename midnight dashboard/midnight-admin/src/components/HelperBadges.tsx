import { Award, CalendarClock, Moon, Zap } from 'lucide-react';
import { cn, dateOnly } from '../lib/format';

const shortDate = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });

const TIERS: Record<number, { color: string; bg: string }> = {
  10: { color: '#E39B62', bg: 'rgba(227,155,98,0.14)' },
  25: { color: '#C9CDD6', bg: 'rgba(201,205,214,0.12)' },
  50: { color: '#FFC42E', bg: 'rgba(255,196,46,0.14)' },
  100: { color: '#5ED39B', bg: 'rgba(94,211,155,0.12)' },
  250: { color: '#5AB8FF', bg: 'rgba(90,184,255,0.14)' },
  500: { color: '#F47FFF', bg: 'rgba(244,127,255,0.14)' },
  1000: { color: '#FF6B6E', bg: 'rgba(255,107,110,0.16)' },
};

export function DutyBadge({ onDuty, loaUntil, className }: { onDuty: boolean; loaUntil?: number | null; className?: string }) {
  if (loaUntil) {
    return (
      <span title={`On leave until ${dateOnly(loaUntil)}`} className={cn('inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-[#5AB8FF]/12 px-2 py-0.5 text-[10px] font-semibold text-[#8CCBFF] ring-1 ring-inset ring-[#5AB8FF]/25', className)}>
        <CalendarClock className="h-3 w-3" />LOA until {shortDate.format(new Date(loaUntil * 1000))}
      </span>
    );
  }
  return onDuty ? (
    <span className={cn('inline-flex items-center gap-1 rounded-full bg-st-open/12 px-2 py-0.5 text-[10px] font-semibold text-st-open ring-1 ring-inset ring-st-open/20', className)}>
      <Zap className="h-3 w-3" />On duty
    </span>
  ) : (
    <span className={cn('inline-flex items-center gap-1 rounded-full bg-white/[0.06] px-2 py-0.5 text-[10px] font-semibold text-muted ring-1 ring-inset ring-white/10', className)}>
      <Moon className="h-3 w-3" />Off duty
    </span>
  );
}

export function HotmBadge({ months, className }: { months?: string[]; className?: string }) {
  if (!months?.length) return null;
  return (
    <span title={`Helper of the month: ${months.join(', ')}`} className={cn('inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-gold/15 px-2 py-0.5 text-[10px] font-semibold text-gold ring-1 ring-inset ring-gold/25', className)}>
      <Award className="h-3 w-3" />Helper of the month{months.length > 1 ? ` ×${months.length}` : ''}
    </span>
  );
}

export function Milestones({ reached, size = 'md' }: { reached: number[]; size?: 'sm' | 'md' }) {
  if (!reached.length) return null;
  const list = size === 'sm' ? reached.slice(-3) : reached;
  return (
    <span className="inline-flex flex-wrap gap-1">
      {list.map((m) => {
        const t = TIERS[m] ?? TIERS[10];
        return (
          <span key={m} title={`${m} vouches milestone`} className={cn('tnum inline-flex items-center gap-1 rounded-full font-semibold', size === 'sm' ? 'px-1.5 py-px text-[10px]' : 'px-2 py-0.5 text-[11px]')} style={{ background: t.bg, color: t.color }}>
            <Award className={size === 'sm' ? 'h-2.5 w-2.5' : 'h-3 w-3'} />{m}
          </span>
        );
      })}
    </span>
  );
}
