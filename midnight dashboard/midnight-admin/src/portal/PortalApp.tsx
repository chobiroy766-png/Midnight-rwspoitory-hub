import { Component, lazy, Suspense, useEffect } from 'react';
import { Link, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom';
import { Home, ListOrdered, LogOut, Palette, Search, Star, Trophy, UserRound, type LucideIcon } from 'lucide-react';
import { logout, portal } from '../api/client';
import type { AccessLevel } from '../api/types';
import { GamesProvider } from '../lib/games';
import { useAccess, useAuth, useMe } from '../lib/auth';
import { Avatar, EmptyState, ErrorState, Spinner } from '../components/ui/basics';
import { Popover } from '../components/ui/overlays';
import { BrandMark } from '../components/layout/AppShell';
import { GlassTabBar, GlassTabs } from '../components/layout/GlassTabs';

const HomePage = lazy(() => import('./Home'));
const Leaderboard = lazy(() => import('./Leaderboard'));
const Vouches = lazy(() => import('./Vouches'));
const Mine = lazy(() => import('./Mine'));
const Queue = lazy(() => import('./Queue'));
const Helper = lazy(() => import('./Helper'));
const CardStudio = lazy(() => import('../vouch-editor/VouchEditor'));
const CodeHunt = lazy(() => import('../pages/CodeHunt'));

interface Item { to: string; label: string; icon: LucideIcon; helper?: boolean; management?: boolean }

const NAV: Item[] = [
  { to: '/', label: 'Home', icon: Home },
  { to: '/leaderboard', label: 'Top helpers', icon: Trophy },
  { to: '/vouches', label: 'Vouches', icon: Star },
  { to: '/me', label: 'My carries', icon: UserRound },
  { to: '/queue', label: 'Queue', icon: ListOrdered, helper: true },
  { to: '/card-studio', label: 'Card studio', icon: Palette, helper: true },
  { to: '/code-hunt', label: 'Code Hunt', icon: Search, management: true },
];

export const LEVEL_LABEL: Record<AccessLevel, string> = { admin: 'Admin', helper: 'Helper', member: 'Member' };

function useNav() {
  const { level } = useAccess();
  const { state } = useAuth();
  return NAV.filter((i) => (!i.helper || level !== 'member') && (!i.management || (state.status === 'ok' && state.canManageCodeHunt)));
}

function Loading() {
  return <div className="flex min-h-[50vh] flex-1 items-center justify-center text-muted" aria-busy="true"><Spinner className="h-6 w-6" /></div>;
}

class Boundary extends Component<{ children: React.ReactNode; resetKey: string }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidUpdate(prev: { resetKey: string }) {
    if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null });
  }

  render() {
    if (!this.state.error) return this.props.children;
    return <div className="flex min-h-[50vh] flex-1 items-center justify-center p-6"><ErrorState error={this.state.error} onRetry={() => window.location.reload()} /></div>;
  }
}

function P({ children }: { children: React.ReactNode }) {
  const { pathname } = useLocation();
  return <Boundary resetKey={pathname}><Suspense fallback={<Loading />}>{children}</Suspense></Boundary>;
}

function UserMenu() {
  const me = useMe();
  const { level } = useAccess();
  return (
    <Popover
      align="right"
      trigger={({ open, toggle }) => (
        <button type="button" onClick={toggle} aria-expanded={open} className="flex items-center gap-2.5 rounded-full py-1 pl-1 pr-3 transition hover:bg-white/[0.07]">
          <Avatar user={me} size={34} helper={level === 'helper'} />
          <span className="hidden flex-col text-left leading-tight sm:flex">
            <span className="text-[13px] font-semibold">{me.display_name}</span>
            <span className="text-[11px] text-muted">{LEVEL_LABEL[level]}</span>
          </span>
        </button>
      )}
    >
      {() => (
        <div className="flex flex-col">
          <div className="px-2.5 py-2">
            <p className="text-sm font-semibold">{me.display_name}</p>
            <p className="tnum text-[11px] text-muted">@{me.name} · {LEVEL_LABEL[level]}</p>
          </div>
          <button type="button" onClick={() => logout()} className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-danger-soft hover:bg-danger/10">
            <LogOut className="h-4 w-4" /> Log out
          </button>
        </div>
      )}
    </Popover>
  );
}

function Shell() {
  const nav = useNav();
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  useEffect(() => {
    document.title = 'Midnight Carry';
  }, []);
  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-30 px-3 pt-3 sm:px-6">
        <div className="glass-bar mx-auto flex w-full max-w-[1200px] items-center gap-4 rounded-[22px] px-3 py-2 sm:px-4">
          <Link to="/" className="flex items-center gap-2.5 rounded-lg">
            <BrandMark size={34} radius={10} glow="0 6px 18px rgba(10,132,255,0.35)" />
            <span className="hidden flex-col leading-tight sm:flex">
              <span className="text-[15px] font-bold tracking-tight text-[#F5F7FB]">Midnight Carry</span>
              <span className="text-[11px] font-medium tracking-wide text-muted">Community hub</span>
            </span>
          </Link>
          <nav aria-label="Main" className="hidden flex-1 justify-center md:flex">
            <GlassTabs tabs={nav} />
          </nav>
          <div className="flex-1 md:hidden" />
          <UserMenu />
        </div>
      </header>
      <main id="main" className="mx-auto flex w-full max-w-[1200px] flex-1 flex-col px-4 pb-28 pt-6 sm:px-8 sm:pt-8 md:pb-14">
        <div key={pathname} className="page-enter flex flex-col gap-5">
          <Outlet />
        </div>
      </main>
      <div className="md:hidden"><GlassTabBar tabs={nav} /></div>
    </div>
  );
}

function HelperOnly({ children }: { children: React.ReactNode }) {
  const { level } = useAccess();
  return level === 'member' ? <Navigate to="/" replace /> : <>{children}</>;
}

function CodeHuntOnly({ children }: { children: React.ReactNode }) {
  const { state } = useAuth();
  return state.status === 'ok' && state.canManageCodeHunt ? <>{children}</> : <Navigate to="/" replace />;
}

function Missing() {
  return <div className="glass"><EmptyState title="Nothing here" body="This page doesn’t exist or isn’t available for your role." action={<Link to="/" className="btn btn-sm">Back home</Link>} /></div>;
}

export default function PortalApp() {
  return (
    <GamesProvider load={portal.games}>
      <Routes>
        <Route element={<Shell />}>
          <Route index element={<P><HomePage /></P>} />
          <Route path="leaderboard" element={<P><Leaderboard /></P>} />
          <Route path="vouches" element={<P><Vouches /></P>} />
          <Route path="me" element={<P><Mine /></P>} />
          <Route path="queue" element={<HelperOnly><P><Queue /></P></HelperOnly>} />
          <Route path="card-studio" element={<HelperOnly><P><CardStudio studio /></P></HelperOnly>} />
          <Route path="code-hunt" element={<CodeHuntOnly><P><CodeHunt /></P></CodeHuntOnly>} />
          <Route path="helpers/:id" element={<P><Helper /></P>} />
          <Route path="*" element={<Missing />} />
        </Route>
      </Routes>
    </GamesProvider>
  );
}
