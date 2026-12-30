import { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ScrollText } from 'lucide-react';
import { getAudit } from '../api/client';
import type { AuditItem, AuditFilters, UserRef } from '../api/types';
import { Avatar, EmptyState, ErrorState, PageHeader, RelTime, SkeletonRows, Spinner } from '../components/ui/basics';
import { UserSearch } from '../components/ui/pickers';
import { fromDateInput, toDateInput } from '../lib/format';

const ACTIONS = [
  ['', 'All actions'], ['ticket.', 'Tickets (all)'], ['ticket.claim', 'Claim'], ['ticket.transfer', 'Transfer'], ['ticket.close', 'Close'],
  ['ticket.auto_close', 'Auto-close'], ['ticket.note', 'Note'], ['vouch.', 'Vouches'], ['application.', 'Applications'], ['blacklist.', 'Blacklist'],
  ['helper.', 'Helpers'], ['alert.', 'Alerts'], ['settings.', 'Settings'], ['panel.', 'Panel'], ['user.', 'Users'],
];

const ACTION_COLOR: Record<string, string> = {
  ticket: '#5ED39B', vouch: '#FFC42E', application: '#64D2FF', blacklist: '#FF453A', helper: '#F47FFF', alert: '#E9C86A', settings: '#7E8CF4', panel: '#7E8CF4', user: '#9AA3B8',
};

function Details({ d }: { d: Record<string, unknown> }) {
  const entries = Object.entries(d);
  if (!entries.length) return <span className="text-muted">—</span>;
  return (
    <span className="flex flex-wrap gap-1">
      {entries.map(([k, v]) => (
        <span key={k} className="inline-flex max-w-[280px] items-center gap-1 truncate rounded-md bg-white/[0.05] px-1.5 py-0.5 text-[11px]">
          <span className="text-muted">{k}</span>
          <span className="truncate">{typeof v === 'object' && v !== null ? JSON.stringify(v) : String(v)}</span>
        </span>
      ))}
    </span>
  );
}

export default function Audit() {
  const [sp, setSp] = useSearchParams();
  const [actor, setActor] = useState<UserRef | null>(null);
  const filters: AuditFilters = {
    actor_id: sp.get('actor_id') ?? undefined,
    action: sp.get('action') ?? undefined,
    from: sp.get('from') ? Number(sp.get('from')) : undefined,
    to: sp.get('to') ? Number(sp.get('to')) : undefined,
  };
  const key = sp.toString();
  const [items, setItems] = useState<AuditItem[] | null>(null);
  const [next, setNext] = useState<number | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const sentinel = useRef<HTMLDivElement>(null);
  const reqId = useRef(0);

  const load = useCallback((before?: number) => {
    const id = ++reqId.current;
    if (before) setLoadingMore(true);
    else { setItems(null); setError(null); }
    getAudit({ ...filters, before_id: before }).then(
      (p) => {
        if (id !== reqId.current) return;
        setItems((cur) => (before ? [...(cur ?? []), ...p.items] : p.items));
        setNext(p.next_before_id);
        setLoadingMore(false);
      },
      (e) => {
        if (id !== reqId.current) return;
        setError(e);
        setLoadingMore(false);
      },
    );
  }, [key]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    const el = sentinel.current;
    if (!el) return;
    const io = new IntersectionObserver((es) => {
      if (es[0].isIntersecting && next && !loadingMore && !error) load(next);
    }, { rootMargin: '400px' });
    io.observe(el);
    return () => io.disconnect();
  }, [next, loadingMore, error, load]);

  const set = (k: string, v: string | null | undefined) => {
    const n = new URLSearchParams(sp);
    v ? n.set(k, v) : n.delete(k);
    setSp(n, { replace: true });
  };

  return (
    <>
      <PageHeader title="Audit log" subtitle="Every state change by the bot, admins, helpers and customers" />
      <div className="flex flex-wrap items-center gap-2">
        <div className="w-full sm:w-72">
          {filters.actor_id ? (
            <div className="flex h-10 items-center gap-2 rounded-lg border border-brand-orange/50 bg-brand-orange/10 px-3 text-sm">
              {actor && <Avatar user={actor} size={20} />}
              <span className="flex-1 truncate">{actor?.display_name ?? filters.actor_id}</span>
              <button type="button" className="text-xs text-muted hover:text-white" onClick={() => { setActor(null); set('actor_id', null); }}>Clear</button>
            </div>
          ) : <UserSearch placeholder="Filter by actor…" onPick={(u) => { setActor(u); set('actor_id', u.id); }} />}
        </div>
        <label className="sr-only" htmlFor="au-action">Action</label>
        <select id="au-action" className="input w-auto" value={filters.action ?? ''} onChange={(e) => set('action', e.target.value)}>
          {ACTIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <label className="flex items-center gap-1.5 text-xs text-muted">From<input type="date" className="input h-8 w-auto" value={toDateInput(filters.from)} onChange={(e) => set('from', String(fromDateInput(e.target.value) ?? ''))} /></label>
        <label className="flex items-center gap-1.5 text-xs text-muted">To<input type="date" className="input h-8 w-auto" value={toDateInput(filters.to)} onChange={(e) => set('to', String(fromDateInput(e.target.value, true) ?? ''))} /></label>
      </div>

      <div className="glass overflow-hidden">
        {error && !items ? <ErrorState error={error} onRetry={() => load()} /> : !items ? <div className="p-5"><SkeletonRows rows={10} /></div> : items.length === 0 ? (
          <EmptyState icon={<ScrollText className="h-5 w-5" />} title="No matching entries" />
        ) : (
          <div className="overflow-x-auto">
            <table className="table-base min-w-[860px]">
              <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Target</th><th>Details</th></tr></thead>
              <tbody>
                {items.map((a) => (
                  <tr key={a.id}>
                    <td className="text-muted"><RelTime unix={a.created_at} /></td>
                    <td>{a.actor ? <span className="inline-flex items-center gap-2"><Avatar user={a.actor} size={22} />{a.actor.display_name}</span> : <span className="inline-flex items-center gap-2 text-muted"><Avatar user={null} size={22} />Midnight Bot</span>}</td>
                    <td><code className="rounded-md px-1.5 py-0.5 text-[12px]" style={{ background: `${ACTION_COLOR[a.action.split('.')[0]] ?? '#9AA3B8'}1f`, color: ACTION_COLOR[a.action.split('.')[0]] ?? '#9AA3B8' }}>{a.action}</code></td>
                    <td className="tnum">{a.target}</td>
                    <td className="whitespace-normal"><Details d={a.details} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div ref={sentinel} className="flex justify-center py-4 text-xs text-muted">
          {loadingMore ? <Spinner /> : error && items ? <button type="button" className="btn btn-xs" onClick={() => next && load(next)}>Retry loading more</button> : items && !next && items.length > 0 ? 'End of log' : null}
        </div>
      </div>
    </>
  );
}
