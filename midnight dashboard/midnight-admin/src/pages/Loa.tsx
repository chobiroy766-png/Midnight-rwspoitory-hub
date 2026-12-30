import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CalendarClock, CalendarPlus, Check, X } from 'lucide-react';
import { createLoa, endLoa, getLoa, reviewLoa } from '../api/client';
import type { LoaEntry, LoaState, UserRef } from '../api/types';
import { AsyncBlock, Avatar, EmptyState, PageHeader, RelTime, Skeleton, Spinner, Tabs } from '../components/ui/basics';
import { ConfirmDialog, Modal } from '../components/ui/overlays';
import { UserSearch } from '../components/ui/pickers';
import { cn, dateOnly } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useLiveEvent } from '../lib/live';
import { useToast } from '../lib/toast';

type Tab = 'pending' | 'active' | 'upcoming' | 'history';

export const LOA_STATE: Record<LoaState, { label: string; color: string; bg: string }> = {
  pending: { label: 'Waiting for approval', color: '#E9C86A', bg: 'rgba(233,200,106,0.13)' },
  upcoming: { label: 'Starts soon', color: '#9AA3FF', bg: 'rgba(126,140,244,0.18)' },
  active: { label: 'On LOA', color: '#8CCBFF', bg: 'rgba(90,184,255,0.14)' },
  ended: { label: 'Ended', color: '#B5B9C0', bg: 'rgba(79,84,92,0.35)' },
  denied: { label: 'Denied', color: '#FF8A80', bg: 'rgba(255,69,58,0.14)' },
  cancelled: { label: 'Cancelled', color: '#B5B9C0', bg: 'rgba(79,84,92,0.35)' },
};

export function LoaStateBadge({ state }: { state: LoaState }) {
  const m = LOA_STATE[state];
  return <span className="rounded-full px-2 py-0.5 text-[11px] font-semibold" style={{ background: m.bg, color: m.color }}>{m.label}</span>;
}

const days = (l: LoaEntry) => Math.max(1, Math.round((l.end_at - l.start_at) / 86400));

function GiveLoa({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [helper, setHelper] = useState<UserRef | null>(null);
  const [length, setLength] = useState(7);
  const [startsIn, setStartsIn] = useState(0);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const valid = helper && length >= 1 && reason.trim().length >= 3;
  const submit = async () => {
    if (!valid) return;
    setBusy(true);
    try {
      await createLoa({ user_id: helper!.id, days: length, starts_in: startsIn, reason: reason.trim() });
      toast.success(`${helper!.display_name} is on LOA`, 'They got a DM with the dates.');
      setHelper(null);
      setReason('');
      onDone();
      onClose();
    } catch (e) {
      toast.apiError(e, 'Could not set the LOA');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={open} onClose={onClose} title="Put a helper on LOA" footer={<>
      <button type="button" className="btn" onClick={onClose}>Cancel</button>
      <button type="button" className="btn btn-primary" onClick={submit} disabled={!valid || busy}>{busy ? <Spinner /> : <CalendarPlus className="h-4 w-4" />}Set LOA</button>
    </>}>
      <div className="flex flex-col gap-4">
        {helper ? (
          <div className="flex items-center gap-3 rounded-xl border border-white/[0.08] bg-black/15 px-3 py-2">
            <Avatar user={helper} size={30} helper />
            <span className="flex-1 text-sm font-medium">{helper.display_name}</span>
            <button type="button" className="btn btn-ghost btn-icon btn-sm" onClick={() => setHelper(null)} aria-label="Pick another helper"><X className="h-4 w-4" /></button>
          </div>
        ) : <UserSearch onPick={setHelper} placeholder="Search the helper…" autoFocus />}
        <div className="grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Days
            <input type="number" min={1} max={365} className="input tnum" value={length} onChange={(e) => setLength(Number(e.target.value))} />
          </label>
          <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Starts in (days)
            <input type="number" min={0} max={60} className="input tnum" value={startsIn} onChange={(e) => setStartsIn(Number(e.target.value))} />
          </label>
        </div>
        <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Reason
          <input className="input" maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Exams, holiday" />
        </label>
      </div>
    </Modal>
  );
}

export default function Loa() {
  const [sp, setSp] = useSearchParams();
  const tab = (sp.get('tab') as Tab) ?? 'pending';
  const st = useApi(() => getLoa(tab), [tab]);
  const toast = useToast();
  const [giving, setGiving] = useState(false);
  const [deny, setDeny] = useState<LoaEntry | null>(null);
  const [ending, setEnding] = useState<LoaEntry | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  useLiveEvent(['alert.created', 'alert.resolved'], (a) => { if (a.type === 'loa') st.reload(); });

  const approve = async (l: LoaEntry) => {
    setBusy(l.id);
    try {
      await reviewLoa(l.id, 'approve');
      toast.success(`LOA for ${l.user?.display_name ?? 'helper'} approved`, 'They got a DM.');
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not approve');
    } finally {
      setBusy(null);
    }
  };
  const act = async (fn: () => Promise<unknown>, msg: string) => {
    try {
      await fn();
      toast.success(msg);
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Something went wrong');
      throw e;
    }
  };

  return (
    <>
      <PageHeader
        title="LOA"
        subtitle="Helpers ask for a break with /loa request. While on LOA they don't count as available and can't claim tickets."
        actions={<button type="button" className="btn btn-primary" onClick={() => setGiving(true)}><CalendarPlus className="h-4 w-4" />Give LOA</button>}
      />
      <Tabs value={tab} onChange={(v) => setSp(v === 'pending' ? {} : { tab: v }, { replace: true })}
        tabs={[{ value: 'pending', label: 'Requests', count: tab === 'pending' ? st.data?.length : undefined }, { value: 'active', label: 'On LOA now' },
          { value: 'upcoming', label: 'Upcoming' }, { value: 'history', label: 'History' }]} />
      <AsyncBlock
        state={st}
        skeleton={<div className="grid gap-3 md:grid-cols-2">{Array.from({ length: 2 }, (_, i) => <Skeleton key={i} className="h-36 rounded-2xl" />)}</div>}
        empty={(d) => (d.length === 0 ? (
          <div className="glass"><EmptyState icon={<CalendarClock className="h-5 w-5" />} title={{ pending: 'No open requests', active: 'Nobody is on LOA', upcoming: 'Nothing planned', history: 'No past LOAs' }[tab]} /></div>
        ) : null)}
      >
        {(d) => (
          <ul className="grid gap-3 md:grid-cols-2">
            {d.map((l) => (
              <li key={l.id} className="glass flex flex-col gap-3 p-4 sm:p-5">
                <div className="flex items-center gap-3">
                  <Avatar user={l.user} size={40} helper />
                  <div className="min-w-0 flex-1">
                    {l.user ? <Link to={`/helpers/${l.user.id}`} className="block truncate font-semibold hover:underline">{l.user.display_name}</Link> : <span className="font-semibold">Unknown</span>}
                    <span className="text-[11px] text-muted">Requested <RelTime unix={l.created_at} />{l.created_by && l.user && l.created_by.id !== l.user.id ? ` · set by ${l.created_by.display_name}` : ''}</span>
                  </div>
                  <LoaStateBadge state={l.state} />
                </div>
                <div className="grid grid-cols-3 gap-2 text-center">
                  {([['From', dateOnly(l.start_at)], ['Until', dateOnly(l.end_at)], ['Length', `${days(l)} day${days(l) === 1 ? '' : 's'}`]] as const).map(([k, v]) => (
                    <div key={k} className="rounded-xl bg-black/15 px-2 py-2"><p className="text-[10px] font-semibold uppercase tracking-wider text-muted">{k}</p><p className="tnum text-sm font-semibold">{v}</p></div>
                  ))}
                </div>
                <p className="rounded-xl border border-white/[0.06] bg-white/[0.03] px-3.5 py-2.5 text-sm">{l.reason}</p>
                {l.review_note && <p className="text-xs text-muted">Note from {l.reviewed_by?.display_name ?? 'admin'}: “{l.review_note}”</p>}
                {(l.state === 'pending' || l.state === 'active' || l.state === 'upcoming') && (
                  <div className={cn('flex flex-wrap gap-2', l.state === 'pending' ? 'justify-end' : '')}>
                    {l.state === 'pending' ? (
                      <>
                        <button type="button" className="btn btn-sm btn-danger" onClick={() => setDeny(l)}><X className="h-3.5 w-3.5" />Deny</button>
                        <button type="button" className="btn btn-sm btn-primary" onClick={() => approve(l)} disabled={busy === l.id}>{busy === l.id ? <Spinner /> : <Check className="h-3.5 w-3.5" />}Approve</button>
                      </>
                    ) : <button type="button" className="btn btn-sm" onClick={() => setEnding(l)}>{l.state === 'active' ? 'End LOA now' : 'Cancel LOA'}</button>}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </AsyncBlock>
      <GiveLoa open={giving} onClose={() => setGiving(false)} onDone={() => setSp({ tab: 'active' }, { replace: true })} />
      <ConfirmDialog open={!!deny} onClose={() => setDeny(null)} onConfirm={(note) => act(() => reviewLoa(deny!.id, 'deny', note), 'LOA request denied')}
        title={`Deny the LOA for ${deny?.user?.display_name ?? 'this helper'}?`} body="The helper gets a DM with your note." reason="optional" reasonLabel="Note for the helper" confirmLabel="Deny request" />
      <ConfirmDialog open={!!ending} onClose={() => setEnding(null)} onConfirm={() => act(() => endLoa(ending!.id), 'LOA ended')}
        title={ending?.state === 'active' ? 'End this LOA now?' : 'Cancel this LOA?'} body="The helper counts as available again right away." confirmLabel={ending?.state === 'active' ? 'End LOA' : 'Cancel LOA'} danger={false} />
    </>
  );
}
