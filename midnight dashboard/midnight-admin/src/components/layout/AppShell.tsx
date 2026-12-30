import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { Bell, BellOff, BellRing, CheckCheck, ExternalLink, LogOut, MoreHorizontal, Search, Sparkles, X } from 'lucide-react';
import { getAlerts, getBot, logout, resolveAlert } from '../../api/client';
import type { Alert, BotStatus } from '../../api/types';
import { cn, duration } from '../../lib/format';
import { isTyping, useApi } from '../../lib/hooks';
import { useLiveEvent, useLiveStatus } from '../../lib/live';
import { useMe } from '../../lib/auth';
import { useToast } from '../../lib/toast';
import { chime, desktopAlert, desktopState, setDesktop, type DesktopState } from '../../lib/notify';
import { Avatar, CountBadge, EmptyState, Kbd, RelTime, Spinner } from '../ui/basics';
import { Modal, Popover } from '../ui/overlays';
import { NAV, NAV_SECTIONS, type NavItem } from './nav';
import { CommandPalette } from './CommandPalette';
import { GlassTabBar } from './GlassTabs';
import { ALERT_META } from '../alerts';

export function BrandMark({ size, radius, glow }: { size: number; radius: number; glow: string }) {
  const [broken, setBroken] = useState(false);
  return (
    <span
      className="flex shrink-0 items-center justify-center overflow-hidden bg-gradient-to-br from-brand to-brand-orange"
      style={{ width: size, height: size, borderRadius: radius, boxShadow: glow }}
    >
      {broken ? (
        <Sparkles className="text-white" style={{ width: size * 0.52, height: size * 0.52 }} strokeWidth={2.2} />
      ) : (
        <img src="/logo.png" alt="Midnight" width={size} height={size} className="h-full w-full object-cover" onError={() => setBroken(true)} />
      )}
    </span>
  );
}

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <Link to="/" className="flex items-center gap-2.5 rounded-lg">
      <BrandMark size={34} radius={10} glow="0 6px 18px rgba(10,132,255,0.35)" />
      {!compact && (
        <span className="flex flex-col leading-tight">
          <span className="text-[15px] font-bold tracking-tight text-[#F5F7FB]">Midnight Admin</span>
          <span className="text-[11px] font-medium tracking-wide text-muted">Carry Bot console</span>
        </span>
      )}
    </Link>
  );
}

function NavRow({ item, onClick }: { item: NavItem; onClick?: () => void }) {
  const { counts } = useLiveStatus();
  const n = item.count ? counts[item.count] : null;
  return (
    <NavLink
      to={item.to}
      end={item.to === '/'}
      onClick={onClick}
      className={({ isActive }) =>
        cn('group relative flex items-center gap-3 rounded-[12px] px-3 py-2 text-sm font-medium transition-all duration-200',
          isActive ? 'seg-active' : 'text-[#A3ABBE] hover:bg-white/[0.05] hover:text-[#E6EAF2]')
      }
    >
      {({ isActive }) => (
        <>
          <item.icon className={cn('h-[18px] w-[18px] transition', isActive ? 'text-brand-soft' : 'text-[#76809A] group-hover:text-[#C5CCDB]')} />
          <span className="flex-1">{item.label}</span>
          <CountBadge n={n} tone={item.tone} />
        </>
      )}
    </NavLink>
  );
}

function BotStatusCard() {
  const bot = useApi<BotStatus>(getBot, []);
  useEffect(() => {
    const t = setInterval(bot.reload, 30000);
    return () => clearInterval(t);
  }, [bot.reload]);
  const { status } = useLiveStatus();
  const b = bot.data;
  const online = b?.online && !bot.error;
  return (
    <div className="flex items-center gap-2.5 rounded-2xl border border-white/[0.08] bg-white/[0.04] px-3.5 py-3" title={b ? `${b.guild.name} · v${b.version}` : undefined}>
      <span className="relative flex h-2.5 w-2.5">
        {online && <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-st-open opacity-50" />}
        <span className={cn('relative inline-flex h-2.5 w-2.5 rounded-full', online ? 'bg-st-open' : b ? 'bg-danger' : 'bg-white/30')} />
      </span>
      <div className="flex min-w-0 flex-col leading-tight">
        <span className="text-xs font-semibold">{bot.error ? 'Bot unreachable' : !b ? 'Checking bot…' : online ? 'Bot online' : 'Bot offline'}</span>
        <span className="tnum truncate text-[11px] text-muted">
          {b ? `${b.latency_ms} ms · up ${duration(b.uptime_seconds)}` : '—'}
          {status === 'error' && ' · stream lost'}
        </span>
      </div>
    </div>
  );
}

function Sidebar() {
  return (
    <nav aria-label="Main" className="glass-bar sticky top-3 m-3 mr-0 hidden h-[calc(100vh-24px)] w-[248px] shrink-0 flex-col overflow-y-auto rounded-[24px] px-3 py-5 lg:flex">
      <div className="px-2.5 pb-4"><Logo /></div>
      <div className="divider-fade mx-2 mb-3" />
      {NAV_SECTIONS.map((section) => (
        <div key={section} className="mb-3 flex flex-col gap-0.5">
          <p className="px-3 pb-1.5 pt-1 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-[#5A6480]">{section}</p>
          {NAV.filter((i) => i.section === section).map((i) => <NavRow key={i.to} item={i} />)}
        </div>
      ))}
      <div className="min-h-6 flex-1" />
      <BotStatusCard />
    </nav>
  );
}

function MobileNav() {
  const [more, setMore] = useState(false);
  const { counts } = useLiveStatus();
  const loc = useLocation();
  useEffect(() => {
    setMore(false);
  }, [loc.pathname]);
  const tabs = NAV.filter((n) => n.mobile);
  return (
    <>
      <div className="lg:hidden">
        <GlassTabBar
          tabs={tabs.map((t) => ({ to: t.to, label: t.label, icon: t.icon, badge: t.count ? counts[t.count] : null }))}
          extra={
            <button type="button" onClick={() => setMore(true)} className="flex min-h-[50px] flex-1 flex-col items-center justify-center gap-0.5 rounded-[20px] text-[10px] font-medium text-muted" aria-haspopup="dialog">
              <MoreHorizontal className="h-5 w-5" /> More
            </button>
          }
        />
      </div>
      <Modal open={more} onClose={() => setMore(false)} title="More">
        <div className="grid grid-cols-2 gap-1.5">
          {NAV.filter((n) => !n.mobile).map((i) => <NavRow key={i.to} item={i} onClick={() => setMore(false)} />)}
        </div>
        <div className="mt-4"><BotStatusCard /></div>
      </Modal>
    </>
  );
}

function AlertBell() {
  const alerts = useApi<Alert[]>(() => getAlerts({ status: 'open' }), []);
  const toast = useToast();
  const navigate = useNavigate();
  const [desktop, setDesktopState] = useState<DesktopState>(desktopState);
  useLiveEvent(['alert.created', 'alert.resolved'], (a, ev) => {
    alerts.setData((list) => {
      const rest = (list ?? []).filter((x) => x.id !== a.id);
      return ev === 'alert.created' ? [a, ...rest] : rest;
    });
    if (ev !== 'alert.created') return;
    const label = ALERT_META[a.type].label;
    toast.info(label, a.message);
    chime();
    desktopAlert(a.ticket_id ? `${label} · Ticket #${a.ticket_id}` : label, a.message, `alert-${a.id}`,
      () => navigate(a.ticket_id ? `/tickets/${a.ticket_id}` : '/alerts'));
  });
  const list = alerts.data ?? [];
  useEffect(() => {
    document.title = list.length ? `(${list.length}) Midnight Admin` : 'Midnight Admin';
  }, [list.length]);
  const toggleDesktop = async () => {
    const next = await setDesktop(desktop !== 'on');
    setDesktopState(next);
    if (next === 'on') toast.success('Desktop alerts on', 'You will get a notification for every new alert.');
    if (next === 'blocked') toast.error('Notifications are blocked', 'Allow them for this site in your browser settings.');
  };
  const resolve = async (a: Alert) => {
    alerts.setData((l) => (l ?? []).filter((x) => x.id !== a.id));
    try {
      await resolveAlert(a.id);
      toast.success('Alert resolved');
    } catch (e) {
      toast.apiError(e, 'Could not resolve alert');
      alerts.reload();
    }
  };
  return (
    <Popover
      align="right"
      className="w-[min(380px,calc(100vw-24px))]"
      trigger={({ open, toggle }) => (
        <button type="button" className="btn btn-icon relative" onClick={toggle} aria-expanded={open} aria-label={`Alerts, ${list.length} open`}>
          <Bell className="h-[18px] w-[18px]" />
          {list.length > 0 && <span className="tnum absolute -right-1.5 -top-1.5 flex h-[18px] min-w-[18px] items-center justify-center rounded-full border-2 border-ink-950 bg-danger px-1 text-[10px] font-bold">{list.length}</span>}
        </button>
      )}
    >
      {(close) => (
        <div className="flex flex-col">
          <div className="flex items-center justify-between px-2 pb-2 pt-1">
            <p className="text-sm font-semibold">Open alerts</p>
            <Link to="/alerts" onClick={close} className="text-xs font-medium text-brand-orange hover:text-[#9EDBFF]">View all</Link>
          </div>
          {desktop !== 'unsupported' && (
            <button
              type="button"
              onClick={toggleDesktop}
              className="mx-1 mb-2 flex items-center gap-2.5 rounded-lg border border-white/[0.08] bg-white/[0.03] px-2.5 py-2 text-left hover:bg-white/[0.06]"
            >
              {desktop === 'on' ? <BellRing className="h-4 w-4 shrink-0 text-st-open" /> : <BellOff className="h-4 w-4 shrink-0 text-muted" />}
              <span className="min-w-0 flex-1">
                <span className="block text-[13px] font-semibold">Desktop alerts {desktop === 'on' ? 'on' : 'off'}</span>
                <span className="block text-[11px] text-muted">
                  {desktop === 'blocked' ? 'Blocked by the browser — allow notifications for this site' : desktop === 'on' ? 'Pop-up and sound for every new alert' : 'Get a pop-up even when this tab is in the background'}
                </span>
              </span>
              <span className={cn('relative h-5 w-9 shrink-0 rounded-full transition', desktop === 'on' ? 'bg-st-open/80' : 'bg-white/10')}>
                <span className={cn('absolute top-0.5 h-4 w-4 rounded-full bg-white transition-all', desktop === 'on' ? 'left-[18px]' : 'left-0.5')} />
              </span>
            </button>
          )}
          {alerts.loading && !alerts.data && <div className="flex justify-center py-6"><Spinner /></div>}
          {alerts.data && list.length === 0 && <EmptyState title="All clear" body="No open alerts right now." icon={<CheckCheck className="h-5 w-5" />} className="py-6" />}
          <ul className="flex max-h-[60vh] flex-col gap-1 overflow-y-auto">
            {list.map((a) => {
              const m = ALERT_META[a.type];
              return (
                <li key={a.id} className="flex gap-2.5 rounded-lg p-2 hover:bg-white/[0.04]">
                  <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg" style={{ background: m.bg, color: m.fg }}><m.icon className="h-3.5 w-3.5" /></span>
                  <div className="min-w-0 flex-1">
                    <p className="text-[13px] font-semibold">{m.label}{a.ticket_id && <span className="tnum font-normal text-muted"> · #{a.ticket_id}</span>}</p>
                    <p className="line-clamp-2 text-xs text-muted">{a.message}</p>
                    <div className="mt-1.5 flex items-center gap-1.5">
                      {a.ticket_id && <button type="button" className="btn btn-xs" onClick={() => { close(); navigate(`/tickets/${a.ticket_id}`); }}>Go to ticket</button>}
                      <button type="button" className="btn btn-xs text-st-open" onClick={() => resolve(a)}>Resolve</button>
                      <RelTime unix={a.created_at} className="ml-auto text-[11px] text-muted" />
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </Popover>
  );
}

function UserMenu() {
  const me = useMe();
  return (
    <Popover
      align="right"
      trigger={({ open, toggle }) => (
        <button type="button" onClick={toggle} aria-expanded={open} className="flex items-center gap-2.5 rounded-full py-1 pl-1 pr-3 transition hover:bg-white/[0.07]">
          <Avatar user={me} size={34} />
          <span className="hidden flex-col text-left leading-tight sm:flex">
            <span className="text-[13px] font-semibold">{me.display_name}</span>
            <span className="text-[11px] text-muted">Admin</span>
          </span>
        </button>
      )}
    >
      {() => (
        <div className="flex flex-col">
          <div className="px-2.5 py-2">
            <p className="text-sm font-semibold">{me.display_name}</p>
            <p className="tnum text-[11px] text-muted">@{me.name} · {me.id}</p>
          </div>
          <button type="button" onClick={() => logout()} className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-danger-soft hover:bg-danger/10">
            <LogOut className="h-4 w-4" /> Log out
          </button>
        </div>
      )}
    </Popover>
  );
}

const SHORTCUTS: [string, string][] = [
  ['Ctrl / ⌘ K', 'Command palette'], ['/', 'Focus search'], ['g o', 'Go to overview'], ['g t', 'Go to tickets'], ['g q', 'Go to queue'],
  ['g h', 'Go to helpers'], ['?', 'Show this help'], ['Esc', 'Close dialogs and drawers'],
  ['a / d', 'Approve / deny (applications)'], ['j / k', 'Next / previous (applications)'],
];

export function AppShell() {
  const navigate = useNavigate();
  const [palette, setPalette] = useState<{ open: boolean; query: string }>({ open: false, query: '' });
  const [help, setHelp] = useState(false);
  const gPending = useRef<number | null>(null);
  const searchRef = useRef<HTMLButtonElement>(null);
  const loc = useLocation();

  const openPalette = useCallback((query = '') => setPalette({ open: true, query }), []);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [loc.pathname]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPalette((p) => ({ open: !p.open, query: '' }));
        return;
      }
      if (isTyping(e) || e.ctrlKey || e.metaKey || e.altKey) return;
      if (document.querySelector('[role="dialog"]')) return;
      if (e.key === '/') {
        e.preventDefault();
        searchRef.current?.focus();
        openPalette();
        return;
      }
      if (e.key === '?') {
        e.preventDefault();
        setHelp(true);
        return;
      }
      if (gPending.current) {
        const map: Record<string, string> = { o: '/', t: '/tickets', q: '/queue', h: '/helpers' };
        window.clearTimeout(gPending.current);
        gPending.current = null;
        if (map[e.key]) {
          e.preventDefault();
          navigate(map[e.key]);
        }
        return;
      }
      if (e.key === 'g') gPending.current = window.setTimeout(() => (gPending.current = null), 900);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [navigate, openPalette]);

  return (
    <div className="flex min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[200] focus:rounded-lg focus:bg-ink-900 focus:px-3 focus:py-2">Skip to content</a>
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="glass-bar sticky top-3 z-30 mx-3 flex items-center gap-3 rounded-[22px] px-3 py-2 sm:mx-6 sm:px-4">
          <div className="lg:hidden"><Logo compact /></div>
          <button
            ref={searchRef}
            type="button"
            onClick={() => openPalette()}
            className="flex h-10 min-w-0 max-w-[520px] flex-1 items-center gap-2.5 rounded-full border border-white/[0.09] bg-black/25 px-4 text-left text-sm text-muted shadow-[inset_0_1px_2px_rgba(0,0,0,0.35)] transition hover:border-white/[0.18] hover:text-[#D5DCEA]"
          >
            <Search className="h-4 w-4 shrink-0" />
            <span className="flex-1 truncate">Search tickets, users, helpers…</span>
            <span className="hidden gap-1 sm:flex"><Kbd>Ctrl</Kbd><Kbd>K</Kbd></span>
          </button>
          <div className="flex-1" />
          <AlertBell />
          <UserMenu />
        </header>
        <main id="main" className="mx-auto flex w-full max-w-[1400px] flex-1 flex-col px-4 pb-28 pt-6 sm:px-8 sm:pt-8 lg:pb-14">
          <div key={loc.pathname} className="page-enter flex flex-col gap-5">
            <Outlet context={{ openPalette }} />
          </div>
        </main>
      </div>
      <MobileNav />
      <CommandPalette open={palette.open} initialQuery={palette.query} onClose={() => setPalette({ open: false, query: '' })} />
      <Modal open={help} onClose={() => setHelp(false)} title="Keyboard shortcuts" size="sm">
        <ul className="flex flex-col divide-y divide-white/[0.06]">
          {SHORTCUTS.map(([k, d]) => (
            <li key={k} className="flex items-center justify-between py-2.5 text-sm">
              <span className="text-[#C5CCDB]">{d}</span>
              <span className="flex gap-1">{k.split(' / ').map((p, i) => <span key={p} className="flex items-center gap-1">{i > 0 && <span className="text-muted">/</span>}{p.split(' ').map((x) => <Kbd key={x}>{x}</Kbd>)}</span>)}</span>
            </li>
          ))}
        </ul>
      </Modal>
    </div>
  );
}

export function OpenInDiscord({ url }: { url: string | null }) {
  if (!url) return <span className="btn btn-sm cursor-not-allowed opacity-50" title="Channel was deleted">Channel deleted</span>;
  return (
    <a href={url} target="_blank" rel="noreferrer" className="btn btn-sm border-st-completed/40 bg-st-completed/[0.12] text-[#C9CDFB] hover:bg-st-completed/20">
      Open in Discord <ExternalLink className="h-3.5 w-3.5" />
    </a>
  );
}

export function CloseButton({ onClick, label = 'Close' }: { onClick: () => void; label?: string }) {
  return <button type="button" className="btn btn-ghost btn-icon btn-sm" onClick={onClick} aria-label={label}><X className="h-4 w-4" /></button>;
}
