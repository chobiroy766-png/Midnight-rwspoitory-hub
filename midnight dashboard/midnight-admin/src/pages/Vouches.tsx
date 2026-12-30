import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { LayoutGrid, Rows3, Star, Trash2 } from 'lucide-react';
import { deleteVouch, getHelpers, getVouches } from '../api/client';
import type { HelperSummary, Vouch, VouchFilters } from '../api/types';
import { AsyncBlock, Avatar, CardImage, EmptyState, GameTag, PageHeader, RelTime, Segmented, Skeleton, Stars } from '../components/ui/basics';
import { ConfirmDialog, Pagination } from '../components/ui/overlays';
import { VouchModal, VouchThumb } from './HelperProfile';
import { cn, fromDateInput, toDateInput } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useGames } from '../lib/games';
import { useLiveEvent } from '../lib/live';
import { useToast } from '../lib/toast';

export default function Vouches() {
  const [sp, setSp] = useSearchParams();
  const f: VouchFilters = useMemo(() => ({
    helper_id: sp.get('helper_id') ?? undefined,
    game: sp.get('game') ?? undefined,
    rating: sp.get('rating') ? Number(sp.get('rating')) : undefined,
    max_rating: sp.get('low') === 'true' ? 2 : undefined,
    from: sp.get('from') ? Number(sp.get('from')) : undefined,
    to: sp.get('to') ? Number(sp.get('to')) : undefined,
    page: sp.get('page') ? Number(sp.get('page')) : 1,
  }), [sp]);
  const layout = sp.get('layout') === 'table' ? 'table' : 'feed';
  const st = useApi(() => getVouches(f), [sp.toString()]);
  const { games } = useGames();
  const toast = useToast();
  const [helpers, setHelpers] = useState<HelperSummary[]>([]);
  const [open, setOpen] = useState<Vouch | null>(null);
  const [del, setDel] = useState<Vouch | null>(null);
  const [fresh, setFresh] = useState(0);

  useEffect(() => { getHelpers().then(setHelpers, () => {}); }, []);
  useLiveEvent('vouch.created', () => setFresh((n) => n + 1));

  const set = (patch: Record<string, string | null>) => {
    const n = new URLSearchParams(sp);
    for (const [k, v] of Object.entries(patch)) (v ? n.set(k, v) : n.delete(k));
    if (!('page' in patch)) n.delete('page');
    setSp(n, { replace: true });
  };

  const doDelete = async (v: Vouch, reason: string) => {
    try {
      await deleteVouch(v.id, reason);
      st.setData((p) => p && { ...p, items: p.items.filter((x) => x.id !== v.id), total: p.total - 1 });
      setOpen(null);
      toast.success('Vouch deleted', 'Removed from stats and logged in the audit log.');
    } catch (e) {
      toast.apiError(e, 'Could not delete vouch');
      throw e;
    }
  };

  return (
    <>
      <PageHeader title="Vouches" subtitle={st.data ? <span className="tnum">{st.data.total} vouches</span> : 'Loading…'} />
      <div className="flex flex-wrap items-center gap-2">
        <label className="sr-only" htmlFor="v-helper">Helper</label>
        <select id="v-helper" className="input w-auto min-w-[160px]" value={f.helper_id ?? ''} onChange={(e) => set({ helper_id: e.target.value || null })}>
          <option value="">All helpers</option>
          {helpers.map((h) => <option key={h.user.id} value={h.user.id}>{h.user.display_name}</option>)}
        </select>
        <label className="sr-only" htmlFor="v-game">Game</label>
        <select id="v-game" className="input w-auto min-w-[160px]" value={f.game ?? ''} onChange={(e) => set({ game: e.target.value || null })}>
          <option value="">All games</option>
          {games.map((g) => <option key={g.code} value={g.code}>{g.name}</option>)}
        </select>
        <label className="sr-only" htmlFor="v-rating">Rating</label>
        <select id="v-rating" className="input w-auto" value={f.rating ?? ''} onChange={(e) => set({ rating: e.target.value || null, low: null })}>
          <option value="">Any rating</option>
          {[5, 4, 3, 2, 1].map((r) => <option key={r} value={r}>{r} stars</option>)}
        </select>
        <button type="button" className={cn('chip', sp.get('low') === 'true' && 'chip-on border-brand/50 text-brand-soft')} aria-pressed={sp.get('low') === 'true'} onClick={() => set({ low: sp.get('low') === 'true' ? null : 'true', rating: null })}>
          <Star className="h-3.5 w-3.5" />Low ratings (≤ 2)
        </button>
        <label className="flex items-center gap-1.5 text-xs text-muted">From<input type="date" className="input h-8 w-auto" value={toDateInput(f.from)} onChange={(e) => set({ from: String(fromDateInput(e.target.value) ?? '') })} /></label>
        <label className="flex items-center gap-1.5 text-xs text-muted">To<input type="date" className="input h-8 w-auto" value={toDateInput(f.to)} onChange={(e) => set({ to: String(fromDateInput(e.target.value, true) ?? '') })} /></label>
        <div className="flex-1" />
        <Segmented label="Layout" value={layout} onChange={(v) => set({ layout: v === 'feed' ? null : v })} options={[{ value: 'feed', label: <><LayoutGrid className="h-3.5 w-3.5" />Feed</> }, { value: 'table', label: <><Rows3 className="h-3.5 w-3.5" />Table</> }]} />
      </div>

      {fresh > 0 && (
        <button type="button" onClick={() => { setFresh(0); set({ page: null }); st.reload(); }} className="self-center rounded-full border border-brand-orange/40 bg-brand-orange/15 px-4 py-1.5 text-xs font-semibold text-[#9EDBFF] shadow-glass animate-fade-up">
          {fresh} new vouch{fresh > 1 ? 'es' : ''} · show
        </button>
      )}

      <AsyncBlock
        state={st}
        skeleton={<div className="grid gap-3 sm:grid-cols-[repeat(auto-fill,minmax(240px,1fr))]">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-[230px] rounded-xl" />)}</div>}
        empty={(d) => (d.items.length === 0 ? <div className="glass"><EmptyState icon={<Star className="h-5 w-5" />} title="No vouches match" body="Try other filters." /></div> : null)}
      >
        {(d) => (
          <>
            {layout === 'feed' ? (
              <div className="grid gap-3 sm:grid-cols-[repeat(auto-fill,minmax(240px,1fr))]">
                {d.items.map((v) => <VouchThumb key={v.id} v={v} showHelper onOpen={() => setOpen(v)} />)}
              </div>
            ) : (
              <div className="glass overflow-x-auto">
                <table className="table-base min-w-[960px]">
                  <thead><tr><th>Card</th><th>Rating</th><th>Comment</th><th>Helper</th><th>Customer</th><th>Game</th><th>Ticket</th><th>Date</th><th /></tr></thead>
                  <tbody>
                    {d.items.map((v) => (
                      <tr key={v.id}>
                        <td><button type="button" onClick={() => setOpen(v)} aria-label={`Open vouch ${v.id}`}><CardImage src={v.card_url} className="h-9 w-[90px] rounded-md" /></button></td>
                        <td><Stars rating={v.rating} size={12} /></td>
                        <td className="max-w-[280px] truncate whitespace-normal text-[#C5CCDB]"><span className="line-clamp-2">{v.comment ?? <span className="text-muted">—</span>}</span></td>
                        <td><Link to={`/helpers/${v.helper.id}`} className="inline-flex items-center gap-2 hover:underline"><Avatar user={v.helper} size={22} helper />{v.helper.display_name}</Link></td>
                        <td><Link to={`/users/${v.customer.id}`} className="inline-flex items-center gap-2 hover:underline"><Avatar user={v.customer} size={22} />{v.customer.display_name}</Link></td>
                        <td><GameTag code={v.game} short /></td>
                        <td className="tnum"><Link to={`/tickets/${v.ticket_id}`} className="hover:underline">#{v.ticket_id}</Link></td>
                        <td className="text-muted"><RelTime unix={v.created_at} /></td>
                        <td><button type="button" className="btn btn-xs btn-danger" onClick={() => setDel(v)} aria-label={`Delete vouch ${v.id}`}><Trash2 className="h-3.5 w-3.5" /></button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="glass"><Pagination page={d.page} pageSize={d.page_size} total={d.total} onPage={(p) => set({ page: String(p) })} /></div>
          </>
        )}
      </AsyncBlock>

      <VouchModal v={open} onClose={() => setOpen(null)} actions={open && <button type="button" className="btn btn-danger" onClick={() => setDel(open)}><Trash2 className="h-4 w-4" />Delete vouch…</button>} />
      <ConfirmDialog
        open={!!del}
        onClose={() => setDel(null)}
        onConfirm={(r) => doDelete(del!, r)}
        title="Delete this vouch?"
        body={del && <>The {del.rating}★ vouch for <b>{del.helper.display_name}</b> on ticket #{del.ticket_id} is removed from all stats. This is recorded in the audit log.</>}
        reason="required"
        reasonPlaceholder="e.g. Alt account vouching for a friend"
        confirmLabel="Delete vouch"
      />
    </>
  );
}
