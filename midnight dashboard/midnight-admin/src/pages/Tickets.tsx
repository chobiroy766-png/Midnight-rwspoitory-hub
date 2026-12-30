import { useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ArrowDown, ArrowUp, CalendarRange, Search, SlidersHorizontal, Ticket as TicketIcon, X, XCircle } from 'lucide-react';
import { bulkCloseTickets, getHelpers, getTickets } from '../api/client';
import type { HelperSummary, Ticket, TicketFilters, TicketStatus } from '../api/types';
import { AsyncBlock, Avatar, BoosterBadge, PriorityBadge, EmptyState, GameTag, PageHeader, RelTime, Skeleton, Stars, StatusBadge, STATUS_META, Tabs } from '../components/ui/basics';
import { ConfirmDialog, Drawer, MultiSelect, Pagination, Popover } from '../components/ui/overlays';
import { TicketDetailView } from '../components/TicketDetail';
import { cn, duration, fromDateInput, startOfDay, toDateInput } from '../lib/format';
import { useApi, useDebounced, useFlash, useNow } from '../lib/hooks';
import { useLiveEvent } from '../lib/live';
import { useGames } from '../lib/games';
import { useToast } from '../lib/toast';
import { rememberTickets } from '../lib/ticketGames';

const PAGE_SIZE = 25;
const LONG_WAIT = 15 * 60;
const STATUSES: TicketStatus[] = ['OPEN', 'IN_PROGRESS', 'COMPLETED', 'CLOSED'];

type ViewKey = 'attention' | 'open' | 'progress' | 'today' | 'all';
const VIEWS: { key: ViewKey; label: string; params: () => Record<string, string> }[] = [
  { key: 'attention', label: 'Needs attention', params: () => ({ attention: 'true', status: 'OPEN,IN_PROGRESS', sort: '-wait' }) },
  { key: 'open', label: 'Open queue', params: () => ({ status: 'OPEN', sort: 'created_at' }) },
  { key: 'progress', label: 'In progress', params: () => ({ status: 'IN_PROGRESS', sort: '-last_activity_at' }) },
  { key: 'today', label: 'Completed today', params: () => ({ status: 'COMPLETED', from: String(startOfDay(new Date())), sort: '-created_at' }) },
  { key: 'all', label: 'All', params: () => ({}) },
];
const FILTER_KEYS = ['status', 'game', 'helper_id', 'booster', 'q', 'from', 'to', 'attention', 'sort'];

function readFilters(sp: URLSearchParams): TicketFilters {
  const list = (k: string) => sp.get(k)?.split(',').filter(Boolean);
  const n = (k: string) => (sp.get(k) ? Number(sp.get(k)) : undefined);
  return {
    status: list('status') as TicketStatus[] | undefined,
    game: list('game'),
    helper_id: sp.get('helper_id') ?? undefined,
    booster: sp.get('booster') === 'true' || undefined,
    q: sp.get('q') ?? undefined,
    from: n('from'),
    to: n('to'),
    attention: sp.get('attention') === 'true' || undefined,
    sort: sp.get('sort') ?? '-created_at',
    page: n('page') ?? 1,
    page_size: PAGE_SIZE,
  };
}

function activeView(sp: URLSearchParams): ViewKey | null {
  for (const v of VIEWS) {
    const p = v.params();
    const same = FILTER_KEYS.every((k) => (k === 'sort' ? true : (sp.get(k) ?? '') === (p[k] ?? '')));
    if (same && (v.key !== 'today' || sp.get('from'))) return v.key;
  }
  return null;
}

export function WaitCell({ t }: { t: Ticket }) {
  const now = useNow();
  if (t.status === 'OPEN') {
    const w = now - t.created_at;
    return <span className={cn('tnum font-medium', w > LONG_WAIT ? 'text-brand-soft' : 'text-[#F2F0F7]')} title="Waiting for a claim">⏱ {duration(w)}</span>;
  }
  if (t.status === 'IN_PROGRESS') return <span className="tnum text-st-progress" title="Carry running for">{duration(now - (t.claimed_at ?? t.created_at), { seconds: false })}</span>;
  if (t.status === 'COMPLETED' && t.claimed_at && t.completed_at) return <span className="tnum text-[#C5CCDB]" title="Carry duration">{duration(t.completed_at - t.claimed_at, { seconds: false })}</span>;
  return <span className="tnum text-muted" title="Open until closed">{t.closed_at ? duration(t.closed_at - t.created_at, { seconds: false }) : '—'}</span>;
}

function SortHeader({ label, k, sort, onSort, className }: { label: string; k: string; sort: string; onSort: (s: string) => void; className?: string }) {
  const on = sort.replace(/^-/, '') === k;
  const desc = sort.startsWith('-');
  return (
    <th className={className} aria-sort={on ? (desc ? 'descending' : 'ascending') : 'none'}>
      <button type="button" onClick={() => onSort(on && desc ? k : `-${k}`)} className={cn('inline-flex items-center gap-1 uppercase hover:text-white', on && 'text-white')}>
        {label}
        {on && (desc ? <ArrowDown className="h-3 w-3" /> : <ArrowUp className="h-3 w-3" />)}
      </button>
    </th>
  );
}

function Row({ t, selected, onSelect, onOpen }: { t: Ticket; selected: boolean; onSelect: (v: boolean) => void; onOpen: () => void }) {
  const flash = useFlash(`${t.status}-${t.helper?.id}-${t.last_activity_at}`);
  return (
    <tr className={cn('cursor-pointer', selected && 'bg-brand/[0.09]', flash && 'animate-flash', t.admin_call_open && 'shadow-[inset_2px_0_0_#FF453A]')} onClick={onOpen}>
      <td onClick={(e) => e.stopPropagation()} className="w-8">
        <input type="checkbox" checked={selected} onChange={(e) => onSelect(e.target.checked)} aria-label={`Select ticket ${t.id}`} className="accent-[#0A84FF]" />
      </td>
      <td className="tnum font-semibold">
        <button type="button" className="hover:underline" onClick={(e) => { e.stopPropagation(); onOpen(); }}>#{t.id}</button>
      </td>
      <td><GameTag code={t.game} className="max-w-[170px]" /></td>
      <td>
        <span className="inline-flex items-center gap-2">
          <Avatar user={t.customer} size={24} />
          <span className="max-w-[130px] truncate">{t.customer.display_name}</span>
        </span>
      </td>
      <td>{t.helper ? <span className="inline-flex items-center gap-2"><Avatar user={t.helper} size={22} helper /><span className="max-w-[110px] truncate">{t.helper.display_name}</span></span> : <span className="text-muted">Unclaimed</span>}</td>
      <td><StatusBadge status={t.status} /></td>
      <td className="tnum text-center">{t.runs}</td>
      <td><PriorityBadge until={t.priority_until} />{t.is_booster ? <BoosterBadge /> : !t.priority_until && <span className="text-muted">—</span>}</td>
      <td><WaitCell t={t} /></td>
      <td className="text-muted"><RelTime unix={t.last_activity_at} /></td>
      <td>{t.vouch ? <Stars rating={t.vouch.rating} size={12} /> : <span className="text-muted">—</span>}</td>
    </tr>
  );
}

function MobileCard({ t, onOpen }: { t: Ticket; onOpen: () => void }) {
  const flash = useFlash(`${t.status}-${t.helper?.id}-${t.last_activity_at}`);
  return (
    <button type="button" onClick={onOpen} className={cn('glass flex w-full flex-col gap-2.5 p-3.5 text-left', flash && 'animate-flash', t.admin_call_open && 'border-danger/50')}>
      <div className="flex items-center gap-2">
        <span className="tnum text-sm font-bold">#{t.id}</span>
        <StatusBadge status={t.status} />
        <PriorityBadge until={t.priority_until} />{t.is_booster && <BoosterBadge />}
        <span className="flex-1" />
        <WaitCell t={t} />
      </div>
      <div className="flex items-center gap-2 text-[13px]"><GameTag code={t.game} /> <span className="text-muted">· {t.runs} run{t.runs > 1 ? 's' : ''}</span></div>
      <div className="flex items-center justify-between text-xs">
        <span className="inline-flex items-center gap-2"><Avatar user={t.customer} size={20} />{t.customer.display_name}</span>
        <span className="text-muted">{t.helper ? `→ ${t.helper.display_name}` : 'Unclaimed'}</span>
      </div>
    </button>
  );
}

export default function Tickets() {
  const [sp, setSp] = useSearchParams();
  const filters = useMemo(() => readFilters(sp), [sp]);
  const filterKey = sp.toString();
  const st = useApi(() => getTickets(filters), [filterKey]);
  const { games } = useGames();
  const toast = useToast();
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [bulkOpen, setBulkOpen] = useState(false);
  const [helpers, setHelpers] = useState<HelperSummary[]>([]);
  const [qInput, setQInput] = useState(filters.q ?? '');
  const dq = useDebounced(qInput, 300);
  const drawerId = sp.get('ticket') ? Number(sp.get('ticket')) : null;
  const view = activeView(sp);
  const reloadTimer = useRef<number>();
  const [loadedKey, setLoadedKey] = useState(filterKey);
  useEffect(() => {
    if (st.data && !st.loading) setLoadedKey(filterKey);
  }, [st.data, st.loading]);

  useEffect(() => {
    getHelpers().then(setHelpers, () => {});
  }, []);
  useEffect(() => {
    if (st.data) rememberTickets(st.data.items);
  }, [st.data]);
  useEffect(() => {
    setSelected(new Set());
  }, [filterKey]);

  const update = (patch: Record<string, string | null>, keepPage = false) => {
    const next = new URLSearchParams(sp);
    for (const [k, v] of Object.entries(patch)) (v === null || v === '' ? next.delete(k) : next.set(k, v));
    if (!keepPage && !('page' in patch)) next.delete('page');
    setSp(next, { replace: !('ticket' in patch) });
  };

  useEffect(() => {
    if ((filters.q ?? '') !== dq) update({ q: dq || null });
  }, [dq]);

  useLiveEvent('ticket.updated', (t) => {
    const items = st.data?.items ?? [];
    if (items.some((x) => x.id === t.id)) {
      st.setData((p) => p && { ...p, items: p.items.map((x) => (x.id === t.id ? t : x)) });
    }
    window.clearTimeout(reloadTimer.current);
    reloadTimer.current = window.setTimeout(() => st.reload(), 1200);
  });

  const setView = (k: ViewKey) => {
    const v = VIEWS.find((x) => x.key === k)!;
    const next = new URLSearchParams();
    for (const [a, b] of Object.entries(v.params())) next.set(a, b);
    if (sp.get('q')) next.set('q', sp.get('q')!);
    setSp(next);
  };

  const items = st.data?.items ?? [];
  const allSelected = items.length > 0 && items.every((t) => selected.has(t.id));
  const toggleAll = (v: boolean) => setSelected(v ? new Set(items.map((t) => t.id)) : new Set());
  const openTicket = (id: number) => update({ ticket: String(id) }, true);

  const doBulk = async (reason: string) => {
    const ids = [...selected];
    try {
      const res = await bulkCloseTickets(ids, reason);
      if (res.closed.length) toast.success(`Closed ${res.closed.length} ticket${res.closed.length > 1 ? 's' : ''}`);
      if (res.failed.length) toast.error(`${res.failed.length} could not be closed`, res.failed.map((f) => `#${f.id}: ${f.error}`).join(' · '));
      setSelected(new Set());
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Bulk close failed');
      throw e;
    }
  };

  const hasFilters = FILTER_KEYS.some((k) => k !== 'sort' && sp.get(k));
  const helperName = helpers.find((h) => h.user.id === filters.helper_id)?.user.display_name;

  return (
    <>
      <PageHeader title="Tickets" subtitle={st.data ? <span className="tnum">{st.data.total} matching</span> : 'Loading…'} />

      <Tabs value={view ?? ('' as ViewKey)} onChange={setView} tabs={VIEWS.map((v) => ({ value: v.key, label: v.label }))} />

      <div className="flex flex-col gap-3">
        <div className="glass-bar flex flex-wrap items-center gap-2 rounded-[22px] p-2">
          <label className="flex h-9 min-w-[220px] flex-1 items-center gap-2 rounded-full border border-white/10 bg-black/25 px-3.5 shadow-[inset_0_1px_2px_rgba(0,0,0,0.35)] transition focus-within:border-brand/60 focus-within:shadow-[0_0_0_4px_rgba(10,132,255,0.15)] sm:max-w-xs">
            <Search className="h-4 w-4 text-muted" />
            <span className="sr-only">Search tickets</span>
            <input value={qInput} onChange={(e) => setQInput(e.target.value)} placeholder="#, customer, helper, notes" className="h-full flex-1 bg-transparent text-sm outline-none placeholder:text-muted/80" />
            {qInput && <button type="button" onClick={() => setQInput('')} aria-label="Clear search" className="text-muted hover:text-white"><X className="h-3.5 w-3.5" /></button>}
          </label>
          <MultiSelect
            label="Status"
            options={STATUSES.map((s) => ({ value: s, label: STATUS_META[s].label, color: STATUS_META[s].color }))}
            value={filters.status ?? []}
            onChange={(v) => update({ status: v.join(',') || null })}
          />
          <MultiSelect
            label="Game"
            options={games.map((g) => ({ value: g.code, label: g.name }))}
            value={filters.game ?? []}
            onChange={(v) => update({ game: v.join(',') || null })}
            renderOption={(o) => <GameTag code={o.value} />}
          />
          <Popover
            trigger={({ toggle, open }) => (
              <button type="button" className={cn('chip', filters.helper_id && 'chip-on')} onClick={toggle} aria-expanded={open}>
                <span className="text-muted">Helper:</span> {helperName ?? 'Any'}
              </button>
            )}
          >
            {(close) => (
              <div className="flex max-h-72 flex-col overflow-y-auto">
                <button type="button" className="rounded-lg px-2.5 py-2 text-left text-[13px] hover:bg-white/[0.06]" onClick={() => { update({ helper_id: null }); close(); }}>Any helper</button>
                {helpers.map((h) => (
                  <button key={h.user.id} type="button" className={cn('flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[13px] hover:bg-white/[0.06]', h.user.id === filters.helper_id && 'bg-white/[0.06]')} onClick={() => { update({ helper_id: h.user.id }); close(); }}>
                    <Avatar user={h.user} size={20} helper />{h.user.display_name}
                  </button>
                ))}
              </div>
            )}
          </Popover>
          <button type="button" className={cn('chip', filters.booster && 'chip-on border-st-booster/50 text-st-booster')} aria-pressed={!!filters.booster} onClick={() => update({ booster: filters.booster ? null : 'true' })}>Booster only</button>
          <Popover
            trigger={({ toggle, open }) => (
              <button type="button" className={cn('chip', !!(filters.from || filters.to) && 'chip-on')} onClick={toggle} aria-expanded={open}>
                <CalendarRange className="h-3.5 w-3.5" />
                {filters.from || filters.to ? `${toDateInput(filters.from) || '…'} → ${toDateInput(filters.to) || '…'}` : 'Date range'}
              </button>
            )}
          >
            {() => (
              <div className="flex flex-col gap-3 p-2">
                <div className="flex flex-wrap gap-1.5">
                  {[['Today', 0], ['7 days', 7], ['30 days', 30], ['90 days', 90]].map(([l, d]) => (
                    <button key={l} type="button" className="btn btn-xs" onClick={() => update({ from: String(startOfDay(new Date(Date.now() - Number(d) * 86400000))), to: null })}>{l}</button>
                  ))}
                </div>
                <label className="text-xs text-muted">From<input type="date" className="input mt-1" value={toDateInput(filters.from)} onChange={(e) => update({ from: String(fromDateInput(e.target.value) ?? '') })} /></label>
                <label className="text-xs text-muted">To<input type="date" className="input mt-1" value={toDateInput(filters.to)} onChange={(e) => update({ to: String(fromDateInput(e.target.value, true) ?? '') })} /></label>
                <button type="button" className="btn btn-sm" onClick={() => update({ from: null, to: null })}>Clear dates</button>
              </div>
            )}
          </Popover>
          <button
            type="button"
            className={cn('chip', filters.attention && 'chip-on border-brand/50 text-brand-soft')}
            aria-pressed={!!filters.attention}
            title="Waiting longer than 15 min, admin called, or inactive for 6h+"
            onClick={() => update({ attention: filters.attention ? null : 'true' })}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />Needs attention
          </button>
          {hasFilters && <button type="button" className="chip border-transparent text-muted" onClick={() => setSp(new URLSearchParams())}>Reset</button>}
        </div>

        {selected.size > 0 && (
          <div className="glass-pop flex animate-fade-up flex-wrap items-center gap-3 rounded-full !border-brand/40 px-4 py-2">
            <span className="tnum text-sm font-semibold">{selected.size} selected</span>
            <button type="button" className="text-xs text-muted hover:text-white" onClick={() => setSelected(new Set())}>Clear</button>
            <div className="flex-1" />
            <button type="button" className="btn btn-sm btn-danger" onClick={() => setBulkOpen(true)}><XCircle className="h-3.5 w-3.5" />Close selected…</button>
          </div>
        )}
      </div>

      <div className="glass hidden overflow-hidden md:block">
        <AsyncBlock
          state={st}
          skeleton={<div className="flex flex-col gap-0 p-4">{Array.from({ length: 10 }, (_, i) => <Skeleton key={i} className="mb-3 h-8" />)}</div>}
          empty={(d) => (d.items.length === 0 ? <EmptyState icon={<TicketIcon className="h-5 w-5" />} title="No tickets match" body="Try a different view or clear some filters." action={hasFilters ? <button type="button" className="btn btn-sm" onClick={() => setSp(new URLSearchParams())}>Clear filters</button> : undefined} /> : null)}
        >
          {(d) => (
            <>
              <div className={cn('overflow-x-auto transition-opacity', st.loading && loadedKey !== filterKey && 'opacity-60')}>
                <table className="table-base min-w-[1040px]">
                  <thead>
                    <tr>
                      <th className="w-8"><input type="checkbox" checked={allSelected} onChange={(e) => toggleAll(e.target.checked)} aria-label="Select all on this page" className="accent-[#0A84FF]" /></th>
                      <SortHeader label="#" k="id" sort={filters.sort!} onSort={(s) => update({ sort: s })} />
                      <SortHeader label="Game" k="game" sort={filters.sort!} onSort={(s) => update({ sort: s })} />
                      <SortHeader label="Customer" k="customer" sort={filters.sort!} onSort={(s) => update({ sort: s })} />
                      <SortHeader label="Helper" k="helper" sort={filters.sort!} onSort={(s) => update({ sort: s })} />
                      <SortHeader label="Status" k="status" sort={filters.sort!} onSort={(s) => update({ sort: s })} />
                      <SortHeader label="Runs" k="runs" sort={filters.sort!} onSort={(s) => update({ sort: s })} />
                      <th>Priority</th>
                      <SortHeader label="Wait / duration" k="wait" sort={filters.sort!} onSort={(s) => update({ sort: s })} />
                      <SortHeader label="Last activity" k="last_activity_at" sort={filters.sort!} onSort={(s) => update({ sort: s })} />
                      <SortHeader label="Vouch" k="vouch" sort={filters.sort!} onSort={(s) => update({ sort: s })} />
                    </tr>
                  </thead>
                  <tbody>
                    {d.items.map((t) => (
                      <Row key={t.id} t={t} selected={selected.has(t.id)} onOpen={() => openTicket(t.id)} onSelect={(v) => setSelected((s) => { const n = new Set(s); v ? n.add(t.id) : n.delete(t.id); return n; })} />
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination page={d.page} pageSize={d.page_size} total={d.total} onPage={(p) => update({ page: String(p) })} />
            </>
          )}
        </AsyncBlock>
      </div>

      <div className="flex flex-col gap-2.5 md:hidden">
        <AsyncBlock
          state={st}
          skeleton={<>{Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-28 rounded-2xl" />)}</>}
          empty={(d) => (d.items.length === 0 ? <div className="glass"><EmptyState title="No tickets match" body="Try a different view." /></div> : null)}
        >
          {(d) => (
            <>
              {d.items.map((t) => <MobileCard key={t.id} t={t} onOpen={() => openTicket(t.id)} />)}
              <div className="glass"><Pagination page={d.page} pageSize={d.page_size} total={d.total} onPage={(p) => update({ page: String(p) })} /></div>
            </>
          )}
        </AsyncBlock>
      </div>

      <Drawer open={drawerId !== null} onClose={() => update({ ticket: null }, true)} label={`Ticket ${drawerId}`}>
        {drawerId !== null && <TicketDetailView key={drawerId} id={drawerId} onClose={() => update({ ticket: null }, true)} />}
      </Drawer>

      <ConfirmDialog
        open={bulkOpen}
        onClose={() => setBulkOpen(false)}
        onConfirm={doBulk}
        title={`Close ${selected.size} ticket${selected.size > 1 ? 's' : ''}?`}
        body={<>Tickets <span className="tnum">{[...selected].slice(0, 8).map((i) => `#${i}`).join(', ')}{selected.size > 8 ? '…' : ''}</span> will be closed and customers notified.</>}
        reason="required"
        reasonPlaceholder="e.g. Cleaning up stale tickets"
        confirmLabel="Close tickets"
      />
    </>
  );
}
