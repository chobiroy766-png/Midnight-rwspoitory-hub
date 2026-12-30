import { createContext, useContext, useEffect, useRef, useState } from 'react';
import { ApiError, getMe } from '../api/client';
import type { AccessLevel, UserRef } from '../api/types';

type AuthState =
  | { status: 'loading' }
  | { status: 'unauthenticated' }
  | { status: 'forbidden'; user: UserRef | null }
  | { status: 'error'; message: string }
  | { status: 'ok'; user: UserRef; level: AccessLevel; games: string[]; canManageCodeHunt: boolean };

export interface Remembered {
  id: string;
  name: string;
  display_name: string;
  avatar_url: string | null;
  level: AccessLevel | null;
  at: number;
}

const MEMORY = 'midnight:last-user';

export function rememberedUser(): Remembered | null {
  try {
    const raw = localStorage.getItem(MEMORY);
    return raw ? (JSON.parse(raw) as Remembered) : null;
  } catch {
    return null;
  }
}

export function forgetUser(): void {
  try {
    localStorage.removeItem(MEMORY);
  } catch {
    return;
  }
}

function remember(user: UserRef, level: AccessLevel | null): void {
  try {
    localStorage.setItem(MEMORY, JSON.stringify({ ...user, level, at: Math.floor(Date.now() / 1000) }));
  } catch {
    return;
  }
}

const Ctx = createContext<{ state: AuthState; retry: () => void }>({ state: { status: 'loading' }, retry: () => {} });

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: 'loading' });
  const [nonce, setNonce] = useState(0);
  const lastCheck = useRef(0);

  useEffect(() => {
    let alive = true;
    lastCheck.current = Date.now();
    setState((s) => (s.status === 'ok' ? s : { status: 'loading' }));
    getMe().then(
      (me) => {
        if (!alive) return;
        const level = me.level === undefined ? (me.is_admin ? 'admin' : null) : me.level;
        if (me.user) remember(me.user, level);
        setState(level ? { status: 'ok', user: me.user, level, games: me.games ?? [], canManageCodeHunt: me.can_manage_code_hunt ?? me.is_admin } : { status: 'forbidden', user: me.user });
      },
      (e) => {
        if (!alive) return;
        if (e instanceof ApiError && e.status === 401) setState({ status: 'unauthenticated' });
        else if (e instanceof ApiError && e.status === 403) setState({ status: 'forbidden', user: null });
        else setState({ status: 'error', message: (e as Error).message });
      },
    );
    return () => {
      alive = false;
    };
  }, [nonce]);

  useEffect(() => {
    const h = (e: Event) => {
      if ((e as CustomEvent<number>).detail === 401) return setState({ status: 'unauthenticated' });
      if (Date.now() - lastCheck.current > 5000) setNonce((n) => n + 1);
    };
    window.addEventListener('midnight:auth', h);
    return () => window.removeEventListener('midnight:auth', h);
  }, []);

  return <Ctx.Provider value={{ state, retry: () => setNonce((n) => n + 1) }}>{children}</Ctx.Provider>;
}

export const useAuth = () => useContext(Ctx);

export function useMe(): UserRef {
  const { state } = useAuth();
  if (state.status !== 'ok') throw new Error('useMe outside an authenticated tree');
  return state.user;
}

export function useAccess(): { level: AccessLevel; games: string[] } {
  const { state } = useAuth();
  if (state.status !== 'ok') throw new Error('useAccess outside an authenticated tree');
  return { level: state.level, games: state.games };
}
