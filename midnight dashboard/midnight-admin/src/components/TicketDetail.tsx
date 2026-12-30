import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Download, Maximize2, MessageSquarePlus, Siren, UserMinus, UserPlus, XCircle, ZoomIn, ZoomOut } from 'lucide-react';
import { addTicketNote, ApiError, assignTicket, closeTicket, getAlerts, getTicket, resolveAlert, unclaimTicket } from '../api/client';
import type { Ticket, TicketEvent } from '../api/types';
import { cn, duration, exactTime } from '../lib/format';
import { useApi, useNow } from '../lib/hooks';
import { useLiveEvent } from '../lib/live';
import { useToast } from '../lib/toast';
import { rememberTickets } from '../lib/ticketGames';
import { Avatar, BoosterBadge, PriorityBadge, EmptyState, ErrorState, GameTag, RelTime, Skeleton, SkeletonRows, Spinner, Stars, StatusBadge, UserChip } from './ui/basics';
import { ConfirmDialog, Modal } from './ui/overlays';
import { HelperPicker } from './ui/pickers';
import { eventMeta, actorName, eventDetail } from './events';
import { CloseButton, OpenInDiscord } from './layout/AppShell';
import { CustomerNotes, RobloxChip } from './CustomerNotes';

export function TicketDetailView({ id, onClose, fullPage = false }: { id: number; onClose?: () => void; fullPage?: boolean }) {
  const st = useApi(() => getTicket(id), [id]);
  const toast = useToast();
  const [assignOpen, setAssignOpen] = useState(false);
  const [closeOpen, setCloseOpen] = useState(false);
  const [unclaimOpen, setUnclaimOpen] = useState(false);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState<string | null>(null);

  useLiveEvent('ticket.updated', (t) => {
    if (t.id === id) st.setData((d) => d && { ...d, ticket: t });
  });
  useLiveEvent('ticket.event', (e) => {
    if (e.ticket_id !== id) return;
    st.setData((d) => {
      if (!d) return d;
      if (e.type === 'note') return d.notes.some((n) => n.id === e.id) ? d : { ...d, notes: [...d.notes, e] };
      return d.events.some((x) => x.id === e.id) ? d : { ...d, events: [...d.events, e] };
    });
  });

  const applyTicket = (t: Ticket) => {
    rememberTickets([t]);
    st.setData((d) => d && { ...d, ticket: t });
  };
  const fail = (e: unknown, title: string) => {
    toast.apiError(e, title);
    if (e instanceof ApiError && e.status === 409) st.reload();
  };

  if (st.error && !st.data) {
    return (
      <div className="flex flex-1 flex-col">
        {onClose && <div className="flex justify-end p-3"><CloseButton onClick={onClose} /></div>}
        <ErrorState error={st.error} onRetry={st.reload} />
      </div>
    );
  }
  const d = st.data;
  const t = d?.ticket;

  const doAssign = async (helperId: string, name: string) => {
    setAssignOpen(false);
    setBusy('assign');
    try {
      const wasOpen = t?.status === 'OPEN';
      applyTicket(await assignTicket(id, helperId));
      toast.success(wasOpen ? `Assigned to ${name}` : `Transferred to ${name}`);
    } catch (e) {
      fail(e, 'Could not assign');
    } finally {
      setBusy(null);
    }
  };
  const doUnclaim = async () => {
    try {
      applyTicket(await unclaimTicket(id));
      toast.success('Ticket unclaimed', 'It is back in the queue.');
    } catch (e) {
      fail(e, 'Could not unclaim');
      throw e;
    }
  };
  const doClose = async (reason: string) => {
    try {
      applyTicket(await closeTicket(id, reason));
      toast.success(`Ticket #${id} closed`);
    } catch (e) {
      fail(e, 'Could not close ticket');
      throw e;
    }
  };
  const doNote = async () => {
    const text = note.trim();
    if (!text) return;
    setBusy('note');
    try {
      const ev = await addTicketNote(id, text);
      setNote('');
      st.setData((x) => x && { ...x, notes: x.notes.some((n) => n.id === ev.id) ? x.notes : [...x.notes, ev] });
      toast.success('Note added');
    } catch (e) {
      fail(e, 'Could not add note');
    } finally {
      setBusy(null);
    }
  };
  const doResolveCall = async () => {
    setBusy('resolve');
    try {
      const alerts = await getAlerts({ status: 'open', type: 'admin_call' });
      const a = alerts.find((x) => x.ticket_id === id);
      if (!a) throw new ApiError(409, 'conflict', 'The admin call was already resolved.');
      await resolveAlert(a.id);
      st.setData((x) => x && { ...x, ticket: { ...x.ticket, admin_call_open: false } });
      toast.success('Admin call resolved');
    } catch (e) {
      fail(e, 'Could not resolve admin call');
    } finally {
      setBusy(null);
    }
  };

  const callReason = d?.events.filter((e) => e.type === 'admin_called').slice(-1)[0]?.data.reason as string | undefined;
  const active = t && (t.status === 'OPEN' || t.status === 'IN_PROGRESS');

  return (
    <div className={cn('flex min-h-0 flex-1 flex-col', !fullPage && 'overflow-y-auto')}>
      <div className={cn('flex flex-col gap-3 border-b border-white/[0.07] px-5 pb-4 pt-5', !fullPage && 'sticky top-0 z-10 bg-[#0B1120]/80 backdrop-blur-2xl')}>
        <div className="flex items-start gap-3">
          <div className="flex min-w-0 flex-1 flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="tnum text-[22px] font-bold">#{id}</h2>
              {t ? <StatusBadge status={t.status} /> : <Skeleton className="h-5 w-20 rounded-full" />}
              <PriorityBadge until={t?.priority_until} />{t?.is_booster && <BoosterBadge />}
            </div>
            {t ? <div className="flex items-center gap-2 text-[13px]"><GameTag code={t.game} /> <span className="text-muted">· {t.runs} run{t.runs > 1 ? 's' : ''}</span></div> : <Skeleton className="h-4 w-40" />}
          </div>
          {!fullPage && <Link to={`/tickets/${id}`} className="btn btn-ghost btn-icon btn-sm" aria-label="Open as full page" title="Open as full page"><Maximize2 className="h-4 w-4" /></Link>}
          {onClose && <CloseButton onClick={onClose} label="Close ticket detail" />}
        </div>
        {t && (
          <div className="flex flex-wrap gap-2">
            <OpenInDiscord url={t.discord_url} />
            {active && <button type="button" className="btn btn-sm btn-primary" onClick={() => setAssignOpen(true)} disabled={busy === 'assign'}>{busy === 'assign' ? <Spinner /> : <UserPlus className="h-3.5 w-3.5" />}{t.status === 'OPEN' ? 'Assign' : 'Transfer'}</button>}
            {t.status === 'IN_PROGRESS' && <button type="button" className="btn btn-sm" onClick={() => setUnclaimOpen(true)}><UserMinus className="h-3.5 w-3.5" />Unclaim</button>}
            {t.status !== 'CLOSED' && <button type="button" className="btn btn-sm btn-danger" onClick={() => setCloseOpen(true)}><XCircle className="h-3.5 w-3.5" />Close…</button>}
          </div>
        )}
      </div>

      <div className={cn('flex flex-col gap-6 px-5 py-5', fullPage && 'lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-start')}>
        <div className="flex min-w-0 flex-col gap-6">
          {t?.admin_call_open && (
            <div role="alert" className="flex items-start gap-3 rounded-xl border border-brand/35 bg-brand/10 p-3">
              <Siren className="mt-0.5 h-4 w-4 shrink-0 text-danger-soft" />
              <div className="min-w-0 flex-1 text-xs leading-relaxed"><b className="font-semibold">Admin call open.</b> {callReason && <span className="text-muted">“{callReason}”</span>}</div>
              <button type="button" className="btn btn-xs text-st-open" onClick={doResolveCall} disabled={busy === 'resolve'}>{busy === 'resolve' && <Spinner />}Resolve</button>
            </div>
          )}

          {!t ? <SkeletonRows rows={4} /> : <InfoGrid t={t} />}

          <section aria-labelledby="tl-h">
            <h3 id="tl-h" className="mb-3 text-[13px] font-semibold">Timeline</h3>
            {!d ? <SkeletonRows rows={4} /> : <Timeline events={d.events} />}
          </section>
        </div>

        <div className="flex min-w-0 flex-col gap-6">
          <section aria-labelledby="notes-h" className="flex flex-col gap-2.5">
            <h3 id="notes-h" className="text-[13px] font-semibold">Internal notes <span className="font-normal text-muted">· only visible here</span></h3>
            {d?.notes.map((n) => (
              <div key={n.id} className="rounded-xl border border-white/[0.07] bg-white/[0.03] px-3 py-2.5 text-[13px]">
                <p className="whitespace-pre-wrap leading-relaxed">{String(n.data.text ?? '')}</p>
                <p className="mt-1.5 flex items-center gap-1.5 text-[11px] text-muted"><Avatar user={n.actor} size={16} />{actorName(n)} · <RelTime unix={n.created_at} /></p>
              </div>
            ))}
            <form onSubmit={(e) => { e.preventDefault(); doNote(); }} className="flex flex-col gap-2">
              <label htmlFor={`note-${id}`} className="sr-only">Add internal note</label>
              <textarea id={`note-${id}`} rows={2} className="input" placeholder="Add a note for other admins…" value={note} onChange={(e) => setNote(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); doNote(); } }} />
              <button type="submit" className="btn btn-sm self-end" disabled={!note.trim() || busy === 'note'}>{busy === 'note' ? <Spinner /> : <MessageSquarePlus className="h-3.5 w-3.5" />}Add note</button>
            </form>
          </section>

          {d && t && (
            <section aria-labelledby="cn-h" className="flex flex-col gap-2.5">
              <h3 id="cn-h" className="text-[13px] font-semibold">About {t.customer.display_name} <span className="font-normal text-muted">· notes for every ticket of this customer</span></h3>
              <CustomerNotes compact userId={t.customer.id} notes={d.customer_notes ?? []} onChange={(customer_notes) => st.setData((x) => x && { ...x, customer_notes })} />
            </section>
          )}

          {d?.vouch && (
            <section aria-labelledby="v-h" className="flex flex-col gap-2.5">
              <h3 id="v-h" className="text-[13px] font-semibold">Vouch</h3>
              <div className="flex items-center gap-3"><Stars rating={d.vouch.rating} size={16} /><RelTime unix={d.vouch.created_at} className="text-xs text-muted" /></div>
              {d.vouch.comment && <p className="text-[13px] text-[#C5CCDB]">“{d.vouch.comment}”</p>}
              <a href={d.vouch.card_url} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-xl border border-white/10"><img src={d.vouch.card_url} alt={`Vouch card: ${d.vouch.rating} stars for ${d.vouch.helper.display_name}`} className="w-full" /></a>
            </section>
          )}

          {t && (t.status === 'CLOSED' || t.status === 'COMPLETED') && (
            <section aria-labelledby="tr-h" className="flex flex-col gap-2.5">
              <h3 id="tr-h" className="text-[13px] font-semibold">Transcript</h3>
              {d?.transcript ? <TranscriptViewer pages={d.transcript.pages} txtUrl={d.transcript.txt_url} ticketId={id} /> : d && <EmptyState title="No transcript" body="The transcript failed or hasn’t been exported yet." className="rounded-xl border border-dashed border-white/10 py-6" />}
            </section>
          )}
        </div>
      </div>

      <Modal open={assignOpen} onClose={() => setAssignOpen(false)} title={t?.status === 'OPEN' ? `Assign #${id}` : `Transfer #${id}`}>
        {t && <HelperPicker game={t.game} excludeId={t.helper?.id} onPick={(h) => doAssign(h.user.id, h.user.display_name)} />}
      </Modal>
      <ConfirmDialog open={closeOpen} onClose={() => setCloseOpen(false)} onConfirm={doClose} title={`Close ticket #${id}?`} body="The channel will be deleted after the close delay and a transcript is saved. The customer is notified." reason="required" reasonPlaceholder="e.g. Duplicate ticket" confirmLabel="Close ticket" />
      <ConfirmDialog open={unclaimOpen} onClose={() => setUnclaimOpen(false)} onConfirm={doUnclaim} title={`Unclaim #${id}?`} body={<>{t?.helper?.display_name ?? 'The helper'} is removed and the ticket goes back to the queue.</>} confirmLabel="Unclaim" />
    </div>
  );
}

function InfoGrid({ t }: { t: Ticket }) {
  const now = useNow();
  const waited = (t.claimed_at ?? (t.status === 'OPEN' ? now : t.closed_at ?? now)) - t.created_at;
  const rows: [string, React.ReactNode][] = [
    ['Customer', <Link key="c" to={`/users/${t.customer.id}`} className="hover:underline"><UserChip user={t.customer} size={22} /></Link>],
    ['Helper', t.helper ? <Link key="h" to={`/helpers/${t.helper.id}`} className="hover:underline"><UserChip user={t.helper} helper size={22} /></Link> : <span className="text-muted">Unclaimed</span>],
    ['Roblox', <RobloxChip key="rb" r={t.roblox} />],
    ['Runs', t.runs],
    ['Queue position', t.queue_position ? <span className="tnum font-semibold text-st-open">#{t.queue_position}</span> : '—'],
    ['Created', <RelTime key="cr" unix={t.created_at} />],
    ['Claimed', t.claimed_at ? <span key="cl"><RelTime unix={t.claimed_at} /> <span className="text-muted">· waited {duration(waited)}</span></span> : t.status === 'OPEN' ? <span className="tnum text-st-progress">waiting {duration(waited)}</span> : '—'],
    ['Completed', t.completed_at ? <span key="co"><RelTime unix={t.completed_at} /> {t.claimed_at && <span className="text-muted">· took {duration(t.completed_at - t.claimed_at, { seconds: false })}</span>}</span> : '—'],
    ['Closed', <RelTime key="cd" unix={t.closed_at} />],
    ['Closed by', t.closed_at ? (t.closed_by ? <UserChip key="cb" user={t.closed_by} size={22} /> : 'Auto-close / system') : '—'],
    ['Close reason', t.close_reason ?? '—'],
    ['Last activity', <RelTime key="la" unix={t.last_activity_at} />],
  ];
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3.5 text-[13px]">
      {rows.map(([k, v]) => (
        <div key={k} className="min-w-0">
          <dt className="text-[11px] text-muted">{k}</dt>
          <dd className="mt-0.5 min-w-0 truncate">{v}</dd>
        </div>
      ))}
      <div className="col-span-2">
        <dt className="text-[11px] text-muted">Notes from customer</dt>
        <dd className="mt-0.5 whitespace-pre-wrap">{t.notes ?? <span className="text-muted">—</span>}</dd>
      </div>
      <div className="col-span-2">
        <dt className="text-[11px] text-muted">Channel ID</dt>
        <dd className="tnum mt-0.5 text-xs text-muted">{t.channel_id}</dd>
      </div>
    </dl>
  );
}

export function Timeline({ events }: { events: TicketEvent[] }) {
  if (!events.length) return <p className="text-sm text-muted">No events yet.</p>;
  return (
    <ol className="flex flex-col">
      {events.map((e, i) => {
        const m = eventMeta(e.type);
        const detail = eventDetail(e);
        return (
          <li key={e.id} className="flex animate-fade-up gap-3">
            <div className="flex w-3 flex-col items-center">
              <span className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full shadow-[0_0_0_3px_rgba(255,255,255,0.05)]" style={{ background: m.color }} />
              {i < events.length - 1 && <span className="min-h-[18px] w-px flex-1 bg-white/10" />}
            </div>
            <div className="min-w-0 flex-1 pb-3.5 text-xs leading-relaxed">
              <p><b className="font-semibold">{actorName(e)}</b> <span className="text-muted">{m.verb.replace(/ (on|to|for)$/, '')}</span>{detail && <span className="text-[#C5CCDB]"> · {detail}</span>}</p>
              <p className="tnum text-[11px] text-muted" title={exactTime(e.created_at)}><RelTime unix={e.created_at} /></p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function TranscriptViewer({ pages, txtUrl, ticketId }: { pages: string[]; txtUrl: string; ticketId: number }) {
  const [zoom, setZoom] = useState(1);
  return (
    <div className="overflow-hidden rounded-xl border border-white/10">
      <div className="flex items-center gap-1.5 border-b border-white/[0.07] bg-white/[0.03] px-2.5 py-1.5">
        <span className="text-[11px] text-muted">{pages.length} page{pages.length > 1 ? 's' : ''}</span>
        <div className="flex-1" />
        <button type="button" className="btn btn-xs btn-ghost" onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))} aria-label="Zoom out"><ZoomOut className="h-3.5 w-3.5" /></button>
        <span className="tnum w-10 text-center text-[11px] text-muted">{Math.round(zoom * 100)}%</span>
        <button type="button" className="btn btn-xs btn-ghost" onClick={() => setZoom((z) => Math.min(3, z + 0.25))} aria-label="Zoom in"><ZoomIn className="h-3.5 w-3.5" /></button>
        <a href={txtUrl} download={`ticket-${ticketId}.txt`} className="btn btn-xs"><Download className="h-3.5 w-3.5" />.txt</a>
      </div>
      <div className="max-h-[520px] overflow-auto bg-[#1e1f22] p-2">
        <div className="flex flex-col gap-2" style={{ width: `${zoom * 100}%` }}>
          {pages.map((p, i) => <img key={i} src={p} alt={`Transcript page ${i + 1}`} className="w-full rounded" loading="lazy" />)}
        </div>
      </div>
    </div>
  );
}

