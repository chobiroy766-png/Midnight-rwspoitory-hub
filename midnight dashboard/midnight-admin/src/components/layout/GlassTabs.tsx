import { useLayoutEffect, useRef, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import type { LucideIcon } from 'lucide-react';
import { cn } from '../../lib/format';

export interface GlassTab {
  to: string;
  label: string;
  icon: LucideIcon;
  badge?: number | null;
}

const isActive = (pathname: string, to: string) => (to === '/' ? pathname === '/' : pathname === to || pathname.startsWith(`${to}/`));

export function GlassTabs({ tabs, className }: { tabs: GlassTab[]; className?: string }) {
  const { pathname } = useLocation();
  const wrap = useRef<HTMLDivElement>(null);
  const [pill, setPill] = useState<{ left: number; width: number } | null>(null);
  const active = tabs.findIndex((t) => isActive(pathname, t.to));

  useLayoutEffect(() => {
    const measure = () => {
      const el = wrap.current?.querySelector<HTMLElement>(`[data-tab="${active}"]`);
      setPill(el ? { left: el.offsetLeft, width: el.offsetWidth } : null);
    };
    measure();
    window.addEventListener('resize', measure);
    document.fonts?.ready.then(measure);
    return () => window.removeEventListener('resize', measure);
  }, [active, tabs.length]);

  return (
    <div ref={wrap} className={cn('glass-bar relative flex items-center gap-0.5 rounded-full p-1', className)}>
      {pill && (
        <span aria-hidden="true" className="seg-active absolute bottom-1 top-1 rounded-full transition-all duration-300 ease-[cubic-bezier(.3,.9,.3,1)]" style={{ left: pill.left, width: pill.width }} />
      )}
      {tabs.map((t, i) => (
        <NavLink
          key={t.to}
          to={t.to}
          end={t.to === '/'}
          data-tab={i}
          className={cn('relative z-[1] flex items-center gap-2 rounded-full px-3.5 py-1.5 text-[13px] font-medium transition-colors duration-200',
            i === active ? 'text-white' : 'text-[#A3ABBE] hover:text-white')}
        >
          <t.icon className={cn('h-4 w-4 transition-colors', i === active ? 'text-brand-soft' : 'text-[#76809A]')} />
          {t.label}
          {!!t.badge && <span className="tnum rounded-full bg-brand px-1.5 text-[10px] font-bold leading-4 text-white">{t.badge > 99 ? '99+' : t.badge}</span>}
        </NavLink>
      ))}
    </div>
  );
}

export function GlassTabBar({ tabs, extra }: { tabs: GlassTab[]; extra?: React.ReactNode }) {
  return (
    <nav aria-label="Main" className="glass-bar fixed inset-x-3 bottom-[max(env(safe-area-inset-bottom),10px)] z-40 flex rounded-[26px] px-1.5 py-1">
      {tabs.map((t) => (
        <NavLink key={t.to} to={t.to} end={t.to === '/'}
          className={({ isActive: on }) => cn('relative flex min-h-[50px] flex-1 flex-col items-center justify-center gap-0.5 rounded-[20px] text-[10px] font-medium transition-colors', on ? 'seg-active text-white' : 'text-muted')}>
          {({ isActive: on }) => (
            <>
              <t.icon className={cn('h-5 w-5', on && 'text-brand-soft')} />
              {t.label}
              {!!t.badge && <span className="tnum absolute left-1/2 top-1 ml-1.5 min-w-[16px] rounded-full bg-danger px-1 text-center text-[9px] font-bold leading-4 text-white">{t.badge > 99 ? '99+' : t.badge}</span>}
            </>
          )}
        </NavLink>
      ))}
      {extra}
    </nav>
  );
}
