import { useState } from 'react';
import { AlertTriangle, Inbox, Loader2, RotateCw, Star } from 'lucide-react';
import type { Rating, TicketStatus, UserRef } from '../../api/types';
import { colorFor, cn, exactTime, initials, relTime } from '../../lib/format';
import { useNow } from '../../lib/hooks';
import { useGames } from '../../lib/games';

export function Panel({ title, actions, children, className, bodyClass, id }: {
  title?: React.ReactNode; actions?: React.ReactNode; children: React.ReactNode; className?: string; bodyClass?: string; id?: string;
}) {
  return (
    <section className={cn('glass flex min-w-0 flex-col', className)} aria-labelledby={title && id ? id : undefined}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center gap-2 px-4 pt-4 sm:px-5 sm:pt-[18px]">
          {title && <h2 id={id} className="h-section text-[#E6EAF2]">{title}</h2>}
          <div className="flex-1" />
          {actions}
        </header>
      )}
      <div className={cn('min-w-0 flex-1 p-4 sm:px-5', bodyClass)}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: React.ReactNode; subtitle?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-[26px] font-bold leading-tight tracking-tight text-[#F5F7FB] sm:text-[28px]">{title}</h1>
        {subtitle && <p className="mt-1.5 max-w-2xl text-[13.5px] leading-relaxed text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Avatar({ user, size = 32, helper = false, className }: { user: UserRef | null | undefined; size?: number; helper?: boolean; className?: string }) {
  const [broken, setBroken] = useState(false);
  const ring = helper ? 'bg-brand/70' : 'bg-white/[0.12]';
  const pad = size >= 56 ? 3 : 2;
  const inner = size - pad * 2;
  return (
    <span className={cn('inline-flex shrink-0 rounded-full', ring, className)} style={{ width: size, height: size, padding: pad }} title={user ? `${user.display_name} (@${user.name})` : 'System'}>
      {user?.avatar_url && !broken ? (
        <img src={user.avatar_url} alt="" width={inner} height={inner} onError={() => setBroken(true)} className="h-full w-full rounded-full object-cover ring-2 ring-ink-900" loading="lazy" />
      ) : (
        <span
          className="flex h-full w-full items-center justify-center rounded-full font-semibold text-white ring-2 ring-ink-900"
          style={{ background: user ? colorFor(user.id) : '#EE5D61', fontSize: Math.max(9, inner * 0.36) }}
          aria-hidden="true"
        >
          {user ? initials(user) : 'L'}
        </span>
      )}
    </span>
  );
}

export function UserChip({ user, helper, size = 24, sub }: { user: UserRef | null | undefined; helper?: boolean; size?: number; sub?: React.ReactNode }) {
  if (!user) return <span className="text-muted">—</span>;
  return (
    <span className="inline-flex min-w-0 items-center gap-2">
      <Avatar user={user} size={size} helper={helper} />
      <span className="flex min-w-0 flex-col leading-tight">
        <span className="truncate font-medium">{user.display_name}</span>
        {sub && <span className="truncate text-[11px] text-muted">{sub}</span>}
      </span>
    </span>
  );
}

export function GameIcon({ code, size = 18 }: { code: string; size?: number }) {
  const g = useGames().get(code);
  if (g.icon_url) return <img src={g.icon_url} alt="" width={size} height={size} className="shrink-0 rounded-[5px]" style={{ width: size, height: size }} />;
  return <span className="shrink-0 rounded-[5px]" style={{ width: size, height: size, background: g.color }} aria-hidden="true" />;
}

export function GameTag({ code, short = false, size = 18, className }: { code: string; short?: boolean; size?: number; className?: string }) {
  const g = useGames().get(code);
  return (
    <span className={cn('inline-flex min-w-0 items-center gap-2', className)} title={g.name}>
      <GameIcon code={code} size={size} />
      <span className="truncate">{short ? g.code : g.name}</span>
    </span>
  );
}

export const STATUS_META: Record<TicketStatus, { label: string; color: string; text: string; bg: string }> = {
  OPEN: { label: 'Open', color: '#199e70', text: '#5FD3A6', bg: 'rgba(25,158,112,0.15)' },
  IN_PROGRESS: { label: 'In progress', color: '#c98500', text: '#F0C060', bg: 'rgba(201,133,0,0.15)' },
  COMPLETED: { label: 'Completed', color: '#3987e5', text: '#8EC0FF', bg: 'rgba(57,135,229,0.17)' },
  CLOSED: { label: 'Closed', color: '#7a7a7a', text: '#B4B8C2', bg: 'rgba(122,122,122,0.17)' },
};

export function StatusBadge({ status, className }: { status: TicketStatus; className?: string }) {
  const m = STATUS_META[status];
  return (
    <span className={cn('inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset ring-white/[0.06]', className)} style={{ background: m.bg, color: m.text }}>
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: m.color === '#4F545C' ? '#8E939B' : m.color }} />
      {m.label}
    </span>
  );
}

export function PriorityBadge({ until }: { until?: number | null }) {
  if (!until || until <= Date.now() / 1000) return null;
  return <span title={'Priority Carry until ' + new Date(until * 1000).toLocaleString()}
    className="inline-flex shrink-0 items-center rounded-full bg-gold/10 px-2 py-0.5 text-[10px] font-bold tracking-wide text-gold">PRIORITY</span>;
}

export function BoosterBadge({ className }: { className?: string }) {
  return <span className={cn('inline-flex items-center rounded-full bg-st-booster/15 px-1.5 py-px text-[10px] font-bold tracking-wide text-st-booster', className)}>BOOST</span>;
}

export function Stars({ rating, size = 14, className }: { rating: Rating | number | null | undefined; size?: number; className?: string }) {
  if (!rating) return <span className="text-muted">—</span>;
  return (
    <span className={cn('inline-flex items-center gap-px', className)} role="img" aria-label={`${rating} of 5 stars`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <Star key={i} style={{ width: size, height: size }} className={i <= rating ? 'fill-gold text-gold' : 'fill-white/10 text-white/10'} strokeWidth={0} />
      ))}
    </span>
  );
}

export function CountBadge({ n, tone = 'neutral' }: { n: number | null | undefined; tone?: 'neutral' | 'red' | 'green' | 'orange' }) {
  if (!n) return null;
  const cls = { neutral: 'bg-white/10 text-white', red: 'bg-danger text-white', green: 'bg-st-open/15 text-st-open', orange: 'bg-brand-orange/15 text-[#9EDBFF]' }[tone];
  return <span className={cn('tnum inline-flex min-w-[20px] items-center justify-center rounded-full px-1.5 py-px text-[11px] font-semibold', cls)}>{n > 99 ? '99+' : n}</span>;
}

export function RelTime({ unix, className, prefix }: { unix: number | null | undefined; className?: string; prefix?: string }) {
  const now = useNow();
  if (!unix) return <span className={cn('text-muted', className)}>—</span>;
  return (
    <time dateTime={new Date(unix * 1000).toISOString()} title={exactTime(unix)} className={cn('tnum', className)}>
      {prefix}{relTime(unix, now)}
    </time>
  );
}

export function Skeleton({ className, style }: { className?: string; style?: React.CSSProperties }) {
  return <div className={cn('skeleton', className)} style={style} aria-hidden="true" />;
}

export function SkeletonRows({ rows = 6, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn('flex flex-col gap-3', className)} aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="flex items-center gap-3">
          <Skeleton className="h-8 w-8 rounded-full" />
          <div className="flex flex-1 flex-col gap-1.5">
            <Skeleton className="h-3" style={{ width: `${55 + ((i * 17) % 35)}%` }} />
            <Skeleton className="h-2.5 w-1/4" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function EmptyState({ title, body, icon, action, className }: { title: string; body?: React.ReactNode; icon?: React.ReactNode; action?: React.ReactNode; className?: string }) {
  return (
    <div className={cn('flex flex-col items-center justify-center gap-2 px-4 py-10 text-center', className)}>
      <div className="mb-1 flex h-11 w-11 items-center justify-center rounded-xl border border-white/[0.08] bg-white/[0.03] text-muted">{icon ?? <Inbox className="h-5 w-5" />}</div>
      <p className="text-sm font-semibold">{title}</p>
      {body && <p className="max-w-xs text-xs text-muted">{body}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry, className, compact }: { error: unknown; onRetry?: () => void; className?: string; compact?: boolean }) {
  const msg = (error as Error)?.message ?? 'Unknown error';
  return (
    <div role="alert" className={cn('flex flex-col items-center justify-center gap-2 px-4 text-center', compact ? 'py-6' : 'py-10', className)}>
      <div className="mb-1 flex h-11 w-11 items-center justify-center rounded-xl border border-danger/30 bg-danger/10 text-danger-soft"><AlertTriangle className="h-5 w-5" /></div>
      <p className="text-sm font-semibold">Couldn’t load this</p>
      <p className="max-w-xs text-xs text-muted">{msg}</p>
      {onRetry && (
        <button type="button" className="btn btn-sm mt-2" onClick={onRetry}>
          <RotateCw className="h-3.5 w-3.5" /> Retry
        </button>
      )}
    </div>
  );
}

export function AsyncBlock<T>({ state, skeleton, empty, children }: {
  state: { data: T | undefined; error: unknown; loading: boolean; reload: () => void };
  skeleton?: React.ReactNode;
  empty?: (d: T) => React.ReactNode | null;
  children: (d: T) => React.ReactNode;
}) {
  if (state.error && !state.data) return <ErrorState error={state.error} onRetry={state.reload} compact />;
  if (state.data === undefined) return <>{skeleton ?? <SkeletonRows />}</>;
  const e = empty?.(state.data);
  if (e) return <>{e}</>;
  return <>{children(state.data)}</>;
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cn('h-4 w-4 animate-spin', className)} aria-hidden="true" />;
}

export function Kbd({ children }: { children: React.ReactNode }) {
  return <kbd className="inline-flex h-5 min-w-[20px] items-center justify-center rounded border border-white/15 bg-white/[0.04] px-1 font-sans text-[10px] font-medium text-muted">{children}</kbd>;
}

export function Toggle({ checked, onChange, label, id }: { checked: boolean; onChange: (v: boolean) => void; label: string; id?: string }) {
  return (
    <button
      id={id}
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={() => onChange(!checked)}
      className={cn('relative inline-flex h-[26px] w-[46px] shrink-0 items-center rounded-full border transition-all duration-200',
        checked ? 'border-white/10 bg-gradient-to-b from-[#2E97FF] to-[#0A84FF] shadow-[inset_0_1px_0_rgba(255,255,255,0.25),0_4px_14px_-4px_rgba(10,132,255,0.7)]' : 'border-white/12 bg-white/[0.08] shadow-[inset_0_1px_2px_rgba(0,0,0,0.35)]')}
    >
      <span className={cn('inline-block h-[20px] w-[20px] rounded-full bg-white shadow-[0_2px_6px_rgba(0,0,0,0.45)] transition-transform duration-200', checked ? 'translate-x-[22px]' : 'translate-x-[2px]')} />
    </button>
  );
}

export function Tabs<T extends string>({ value, onChange, tabs, className }: {
  value: T; onChange: (v: T) => void; tabs: { value: T; label: React.ReactNode; count?: number | null }[]; className?: string;
}) {
  return (
    <div role="tablist" className={cn('glass-bar flex w-fit max-w-full gap-1 overflow-x-auto rounded-full p-1', className)}>
      {tabs.map((t) => {
        const on = t.value === value;
        return (
          <button
            key={t.value}
            role="tab"
            type="button"
            aria-selected={on}
            onClick={() => onChange(t.value)}
            className={cn('inline-flex shrink-0 items-center gap-2 rounded-full px-3.5 py-1.5 text-[13px] transition-all duration-200', on ? 'seg-active font-semibold' : 'font-medium text-muted hover:bg-white/[0.05] hover:text-[#D3DAE8]')}
          >
            {t.label}
            {t.count !== undefined && t.count !== null && <span className={cn('tnum min-w-[20px] rounded-full px-1.5 text-center text-[11px] font-bold leading-5', on ? 'bg-brand text-white' : 'bg-white/[0.08]')}>{t.count}</span>}
          </button>
        );
      })}
    </div>
  );
}

export function Segmented<T extends string>({ value, onChange, options, label }: { value: T; onChange: (v: T) => void; options: { value: T; label: React.ReactNode }[]; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="glass-bar inline-flex rounded-full p-[3px]">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={o.value === value}
          onClick={() => onChange(o.value)}
          className={cn('inline-flex h-7 items-center gap-1.5 rounded-full px-3 text-xs font-semibold transition-all duration-200', o.value === value ? 'seg-active' : 'text-muted hover:text-[#D3DAE8]')}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Trend({ value, invert = false }: { value: number | null | undefined; invert?: boolean }) {
  if (value === null || value === undefined) return <span className="text-[11px] text-muted">—</span>;
  if (value === 0) return <span className="tnum text-[11px] font-semibold text-muted">— 0%</span>;
  const up = value > 0;
  const good = invert ? !up : up;
  return (
    <span className={cn('tnum rounded-full px-1.5 py-px text-[11px] font-semibold', good ? 'bg-st-open/10 text-st-open' : 'bg-danger/10 text-danger-soft')} title="vs previous period">
      {up ? '▲' : '▼'} {Math.abs(value).toFixed(Math.abs(value) < 10 ? 1 : 0)}%
    </span>
  );
}

export function StatCard({ label, value, sub, icon: Icon, color = '#64D2FF', trend, loading }: {
  label: string; value: React.ReactNode; sub?: React.ReactNode; icon: React.ComponentType<{ className?: string; style?: React.CSSProperties }>; color?: string; trend?: React.ReactNode; loading?: boolean;
}) {
  return (
    <div className="glass relative flex flex-col gap-3 overflow-hidden px-4 py-4 sm:px-5">
      <span aria-hidden="true" className="pointer-events-none absolute -right-10 -top-12 h-32 w-32 rounded-full opacity-60 blur-2xl" style={{ background: `radial-gradient(closest-side, ${color}40, transparent)` }} />
      <div className="relative flex items-center gap-2.5">
        <span className="icon-tile h-8 w-8 ring-1 ring-inset ring-white/10" style={{ background: `linear-gradient(180deg, ${color}33, ${color}14)`, color }}><Icon className="h-4 w-4" /></span>
        <span className="truncate text-[12.5px] font-medium text-muted">{label}</span>
      </div>
      {loading ? <Skeleton className="h-8 w-20" /> : (
        <div className="relative flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
          <span className="tnum text-[28px] font-bold leading-none tracking-tight text-[#F5F7FB]">{value}</span>
          {trend}
        </div>
      )}
      {sub && <span className="relative -mt-1 text-[11px] text-muted">{sub}</span>}
    </div>
  );
}

export function CardImage({ src, alt = '', className, lazy = true, whole = false }: { src: string; alt?: string; className?: string; lazy?: boolean; whole?: boolean }) {
  const [state, setState] = useState<'loading' | 'ok' | 'error'>('loading');
  const [attempt, setAttempt] = useState(0);
  if (state === 'error') {
    return (
      <span className={cn('flex flex-col items-center justify-center gap-1.5 bg-gradient-to-br from-white/[0.05] to-white/[0.01] text-muted', className)} role="img" aria-label="Vouch card unavailable">
        <Star className="h-5 w-5 text-gold/70" />
        <span className="text-[11px]">Card is being prepared</span>
        <button type="button" className="text-[11px] font-medium text-brand-orange hover:underline" onClick={(e) => { e.stopPropagation(); setState('loading'); setAttempt((n) => n + 1); }}>Retry</button>
      </span>
    );
  }
  return (
    <span className={cn('relative block overflow-hidden', whole && state === 'loading' && 'min-h-[180px]', className)}>
      {state === 'loading' && <span className="skeleton absolute inset-0 rounded-none" aria-hidden="true" />}
      <img
        key={attempt}
        src={attempt ? `${src}${src.includes('?') ? '&' : '?'}r=${attempt}` : src}
        alt={alt}
        loading={lazy ? 'lazy' : 'eager'}
        decoding="async"
        onLoad={() => setState('ok')}
        onError={() => setState('error')}
        className={cn(whole ? 'block h-auto w-full' : 'h-full w-full object-cover', 'transition duration-300', state === 'ok' ? 'opacity-100' : 'opacity-0')}
      />
    </span>
  );
}
