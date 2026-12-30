import { useEffect, useState } from 'react';
import { getTicket } from '../api/client';
import type { Ticket } from '../api/types';

const cache = new Map<number, string>();
const inflight = new Map<number, Promise<void>>();
const subs = new Set<() => void>();
const notify = () => subs.forEach((s) => s());

export function rememberTickets(ts: Pick<Ticket, 'id' | 'game'>[]) {
  let changed = false;
  for (const t of ts) {
    if (cache.get(t.id) !== t.game) {
      cache.set(t.id, t.game);
      changed = true;
    }
  }
  if (changed) notify();
}

export function useTicketGames(ids: number[]): Record<number, string> {
  const [, force] = useState(0);
  useEffect(() => {
    const s = () => force((n) => n + 1);
    subs.add(s);
    return () => {
      subs.delete(s);
    };
  }, []);
  const key = ids.join(',');
  useEffect(() => {
    for (const id of new Set(ids)) {
      if (cache.has(id) || inflight.has(id)) continue;
      inflight.set(
        id,
        getTicket(id)
          .then((d) => rememberTickets([d.ticket]))
          .catch(() => {})
          .finally(() => inflight.delete(id)),
      );
    }
  }, [key]);
  const out: Record<number, string> = {};
  for (const id of ids) {
    const g = cache.get(id);
    if (g) out[id] = g;
  }
  return out;
}
