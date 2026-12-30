import { Component, lazy, Suspense } from 'react';
import { Route, Routes, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './lib/auth';
import { ToastProvider } from './lib/toast';
import { GamesProvider } from './lib/games';
import { LiveProvider } from './lib/live';
import { AppShell } from './components/layout/AppShell';
import { ErrorState, Spinner } from './components/ui/basics';
import { LoginPage, NoAccessPage } from './pages/Auth';

const Overview = lazy(() => import('./pages/Overview'));
const Tickets = lazy(() => import('./pages/Tickets'));
const TicketPage = lazy(() => import('./pages/TicketPage'));
const Queue = lazy(() => import('./pages/Queue'));
const Helpers = lazy(() => import('./pages/Helpers'));
const HelperProfile = lazy(() => import('./pages/HelperProfile'));
const Applications = lazy(() => import('./pages/Applications'));
const Vouches = lazy(() => import('./pages/Vouches'));
const Users = lazy(() => import('./pages/Users'));
const UserProfile = lazy(() => import('./pages/UserProfile'));
const Blacklist = lazy(() => import('./pages/Blacklist'));
const Analytics = lazy(() => import('./pages/Analytics'));
const Alerts = lazy(() => import('./pages/Alerts'));
const Audit = lazy(() => import('./pages/Audit'));
const Settings = lazy(() => import('./pages/Settings'));
const NotFound = lazy(() => import('./pages/NotFound'));
const Reports = lazy(() => import('./pages/Reports'));
const Loa = lazy(() => import('./pages/Loa'));
const Rewards = lazy(() => import('./pages/Rewards'));
const CodeHunt = lazy(() => import('./pages/CodeHunt'));
const Christmas = lazy(() => import('./pages/Christmas'));
const Suggestions = lazy(() => import('./pages/Suggestions'));
const Announcements = lazy(() => import('./pages/Announcements'));
const VouchEditor = lazy(() => import('./vouch-editor/VouchEditor'));
const Portal = lazy(() => import('./portal/PortalApp'));

function FullscreenSpinner() {
  return (
    <div className="flex min-h-[50vh] flex-1 items-center justify-center text-muted" aria-busy="true">
      <Spinner className="h-6 w-6" />
    </div>
  );
}

function Gate() {
  const { state, retry } = useAuth();
  if (state.status === 'loading') return <div className="flex min-h-screen"><FullscreenSpinner /></div>;
  if (state.status === 'unauthenticated') return <LoginPage />;
  if (state.status === 'forbidden') return <NoAccessPage user={state.user} />;
  if (state.status === 'error') return <div className="flex min-h-screen items-center justify-center"><ErrorState error={new Error(state.message)} onRetry={retry} /></div>;
  if (state.level !== 'admin') return <S><Portal /></S>;

  return (
    <GamesProvider>
      <LiveProvider>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<S><Overview /></S>} />
            <Route path="tickets" element={<S><Tickets /></S>} />
            <Route path="tickets/:id" element={<S><TicketPage /></S>} />
            <Route path="queue" element={<S><Queue /></S>} />
            <Route path="helpers" element={<S><Helpers /></S>} />
            <Route path="helpers/:id" element={<S><HelperProfile /></S>} />
            <Route path="applications" element={<S><Applications /></S>} />
            <Route path="vouches" element={<S><Vouches /></S>} />
            <Route path="vouch-editor" element={<S><VouchEditor /></S>} />
            <Route path="users" element={<S><Users /></S>} />
            <Route path="users/:id" element={<S><UserProfile /></S>} />
            <Route path="blacklist" element={<S><Blacklist /></S>} />
            <Route path="reports" element={<S><Reports /></S>} />
            <Route path="loa" element={<S><Loa /></S>} />
            <Route path="rewards" element={<S><Rewards /></S>} />
            <Route path="code-hunt" element={<S><CodeHunt /></S>} />
            <Route path="christmas" element={<S><Christmas /></S>} />
            <Route path="suggestions" element={<S><Suggestions /></S>} />
            <Route path="announcements" element={<S><Announcements /></S>} />
            <Route path="analytics" element={<S><Analytics /></S>} />
            <Route path="alerts" element={<S><Alerts /></S>} />
            <Route path="audit" element={<S><Audit /></S>} />
            <Route path="settings" element={<S><Settings /></S>} />
            <Route path="*" element={<S><NotFound /></S>} />
          </Route>
        </Routes>
      </LiveProvider>
    </GamesProvider>
  );
}

class PageBoundary extends Component<{ children: React.ReactNode; resetKey: string }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidUpdate(prev: { resetKey: string }) {
    if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null });
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="flex min-h-[50vh] flex-1 items-center justify-center p-6">
        <ErrorState error={this.state.error} onRetry={() => window.location.reload()} />
      </div>
    );
  }
}

function S({ children }: { children: React.ReactNode }) {
  const { pathname } = useLocation();
  return (
    <PageBoundary resetKey={pathname}>
      <Suspense fallback={<FullscreenSpinner />}>{children}</Suspense>
    </PageBoundary>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <Gate />
      </AuthProvider>
    </ToastProvider>
  );
}
