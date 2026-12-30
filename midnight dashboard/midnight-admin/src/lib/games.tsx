import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { getSettings } from '../api/client';
import type { Game } from '../api/types';

interface GamesCtx {
  games: Game[];
  byCode: Record<string, Game>;
  get: (code: string) => Game;
  refresh: () => void;
}

const Ctx = createContext<GamesCtx | null>(null);

const fallback = (code: string): Game => ({ code, name: code, icon_url: null, color: '#9AA3B8', helper_role_id: null, enabled: true });

const loadAdmin = () => getSettings().then((s) => s.games);

export function GamesProvider({ children, load = loadAdmin }: { children: React.ReactNode; load?: () => Promise<Game[]> }) {
  const [games, setGames] = useState<Game[]>([]);
  const refresh = useCallback(() => {
    load().then(setGames, () => {});
  }, [load]);
  useEffect(refresh, [refresh]);

  const value = useMemo<GamesCtx>(() => {
    const byCode = Object.fromEntries(games.map((g) => [g.code, g]));
    return { games, byCode, get: (c) => byCode[c] ?? fallback(c), refresh };
  }, [games, refresh]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useGames() {
  const c = useContext(Ctx);
  if (!c) throw new Error('useGames outside GamesProvider');
  return c;
}
