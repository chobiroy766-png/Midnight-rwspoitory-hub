import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { getAlerts, getApplications, getLoa, getOverview, getReports, subscribeStream, type StreamStatus } from '../api/client';
import type { StreamEventMap, StreamEventName, StreamMessage } from '../api/types';

interface Counts {
  openTickets: number | null;
  pendingApplications: number | null;
  openAlerts: number | null;
  openReports: number | null;
  pendingLoa: number | null;
}

interface LiveCtx {
  status: StreamStatus;
  counts: Counts;
  subscribe: (fn: (m: StreamMessage) => void) => () => void;
}

const Ctx = createContext<LiveCtx | null>(null);

export function LiveProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<StreamStatus>('connecting');
  const [counts, setCounts] = useState<Counts>({ openTickets: null, pendingApplications: null, openAlerts: null, openReports: null, pendingLoa: null });
  const listeners = useRef(new Set<(m: StreamMessage) => void>());

  const refreshCounts = useCallback(() => {
    getAlerts({ status: 'open' }).then((a) => setCounts((c) => ({ ...c, openAlerts: a.length })), () => {});
    getApplications('PENDING').then((a) => setCounts((c) => ({ ...c, pendingApplications: a.length })), () => {});
    getReports('open').then((r) => setCounts((c) => ({ ...c, openReports: r.length })), () => {});
    getLoa('pending').then((r) => setCounts((c) => ({ ...c, pendingLoa: r.length })), () => {});
  }, []);

  useEffect(() => {
    getOverview().then((o) => setCounts((c) => ({ ...c, openTickets: o.kpis.open, openAlerts: o.alerts.length })), () => {});
    refreshCounts();
  }, [refreshCounts]);

  useEffect(() => {
    return subscribeStream((m) => {
      if (m.event === 'stats.updated') setCounts((c) => ({ ...c, openTickets: m.data.kpis.open }));
      if (m.event === 'alert.created') setCounts((c) => ({ ...c, openAlerts: (c.openAlerts ?? 0) + 1 }));
      if (m.event === 'alert.resolved') setCounts((c) => ({ ...c, openAlerts: Math.max(0, (c.openAlerts ?? 1) - 1) }));
      if ((m.event === 'alert.created' || m.event === 'alert.resolved') && (m.data.type === 'report' || m.data.type === 'loa')) refreshCounts();
      if (m.event === 'application.created' || m.event === 'application.updated') refreshCounts();
      listeners.current.forEach((l) => l(m));
    }, setStatus);
  }, [refreshCounts]);

  const subscribe = useCallback((fn: (m: StreamMessage) => void) => {
    listeners.current.add(fn);
    return () => {
      listeners.current.delete(fn);
    };
  }, []);

  return <Ctx.Provider value={{ status, counts, subscribe }}>{children}</Ctx.Provider>;
}

export function useLiveStatus() {
  const c = useContext(Ctx);
  if (!c) throw new Error('useLive outside LiveProvider');
  return c;
}

export function useLiveEvent<K extends StreamEventName>(event: K | K[], handler: (data: StreamEventMap[K], event: K) => void) {
  const subscribe = useContext(Ctx)?.subscribe;
  const ref = useRef(handler);
  ref.current = handler;
  const key = Array.isArray(event) ? event.join('|') : event;
  useEffect(() => {
    if (!subscribe) return undefined;
    const names = key.split('|');
    return subscribe((m) => {
      if (names.includes(m.event)) ref.current(m.data as StreamEventMap[K], m.event as K);
    });
  }, [key, subscribe]);
}
