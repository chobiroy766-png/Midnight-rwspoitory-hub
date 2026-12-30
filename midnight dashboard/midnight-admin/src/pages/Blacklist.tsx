import { useEffect, useId, useState } from 'react';
import { Link } from 'react-router-dom';
import { Ban, Plus, X } from 'lucide-react';
import { addBlacklist, getBlacklist, removeBlacklist } from '../api/client';
import type { BlacklistEntry, UserRef } from '../api/types';
import { AsyncBlock, Avatar, EmptyState, PageHeader, RelTime, Skeleton, Spinner } from '../components/ui/basics';
import { ConfirmDialog, Modal } from '../components/ui/overlays';
import { UserSearch } from '../components/ui/pickers';
import { cn, fromDateInput, nowUnix, toDateInput } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';

const DURATIONS = [
  { value: '1', label: '1 day' }, { value: '7', label: '7 days' }, { value: '30', label: '30 days' },
  { value: 'perm', label: 'Permanent' }, { value: 'custom', label: 'Custom' },
];

export function BlacklistDialog({ open, onClose, user: preset, onConfirm }: {
  open: boolean; onClose: () => void; user?: UserRef; onConfirm: (reason: string, expiresAt: number | null, user: UserRef) => Promise<void>;
}) {
  const [user, setUser] = useState<UserRef | null>(preset ?? null);
  const [reason, setReason] = useState('');
  const [dur, setDur] = useState('7');
  const [custom, setCustom] = useState(toDateInput(nowUnix() + 14 * 86400));
  const [busy, setBusy] = useState(false);
  const rid = useId();
  useEffect(() => {
    if (open) {
      setUser(preset ?? null);
      setReason('');
      setDur('7');
      setBusy(false);
    }
  }, [open, preset]);

  const expires = dur === 'perm' ? null : dur === 'custom' ? fromDateInput(custom, true) ?? null : nowUnix() + Number(dur) * 86400;
  const valid = !!user && reason.trim().length > 0 && (dur !== 'custom' || (expires !== null && expires > nowUnix()));

  const submit = async () => {
    if (!valid || busy) return;
    setBusy(true);
    try {
      await onConfirm(reason.trim(), expires, user!);
      onClose();
    } catch {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={busy ? () => {} : onClose}
      title="Add to blacklist"
      footer={<><button type="button" className="btn" onClick={onClose} disabled={busy}>Cancel</button><button type="button" className="btn btn-danger" onClick={submit} disabled={!valid || busy}>{busy ? <Spinner /> : <Ban className="h-4 w-4" />}Blacklist</button></>}
    >
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <div>
          <span className="label">User</span>
          {user ? (
            <div className="flex items-center gap-3 rounded-xl border border-white/10 bg-white/[0.04] px-3 py-2">
              <Avatar user={user} size={30} />
              <div className="min-w-0 flex-1 leading-tight"><p className="truncate text-sm font-semibold">{user.display_name}</p><p className="tnum truncate text-[11px] text-muted">@{user.name} · {user.id}</p></div>
              {!preset && <button type="button" className="btn btn-ghost btn-icon btn-sm" onClick={() => setUser(null)} aria-label="Change user"><X className="h-4 w-4" /></button>}
            </div>
          ) : <UserSearch autoFocus onPick={setUser} />}
        </div>
        <div>
          <label htmlFor={rid} className="label">Reason (required)</label>
          <textarea id={rid} rows={3} className="input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Chargeback on booster perk" maxLength={500} data-autofocus={preset ? '' : undefined} />
        </div>
        <fieldset>
          <legend className="label">Duration</legend>
          <div className="flex flex-wrap gap-1.5">
            {DURATIONS.map((d) => (
              <label key={d.value} className={cn('chip cursor-pointer', dur === d.value && 'chip-on')}>
                <input type="radio" name="dur" value={d.value} checked={dur === d.value} onChange={() => setDur(d.value)} className="sr-only" />
                {d.label}
              </label>
            ))}
          </div>
          {dur === 'custom' && <label className="mt-3 block text-xs text-muted">Until<input type="date" className="input mt-1" min={toDateInput(nowUnix() + 86400)} value={custom} onChange={(e) => setCustom(e.target.value)} /></label>}
        </fieldset>
      </form>
    </Modal>
  );
}

export default function Blacklist() {
  const st = useApi(getBlacklist, []);
  const toast = useToast();
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<BlacklistEntry | null>(null);

  const add = async (reason: string, expires: number | null, user: UserRef) => {
    try {
      const e = await addBlacklist(user.id, reason, expires);
      st.setData((l) => [e, ...(l ?? []).filter((x) => x.user.id !== user.id)]);
      toast.success(`${user.display_name} blacklisted`);
    } catch (e) {
      toast.apiError(e, 'Could not blacklist');
      throw e;
    }
  };
  const remove = async (b: BlacklistEntry) => {
    const prev = st.data;
    st.setData((l) => l?.filter((x) => x.user.id !== b.user.id));
    try {
      await removeBlacklist(b.user.id);
      toast.success(`${b.user.display_name} removed from blacklist`);
    } catch (e) {
      st.setData(prev);
      toast.apiError(e, 'Could not remove');
      throw e;
    }
  };

  return (
    <>
      <PageHeader title="Blacklist" subtitle={st.data ? `${st.data.length} active entries` : 'Loading…'} actions={<button type="button" className="btn btn-primary" onClick={() => setAdding(true)}><Plus className="h-4 w-4" />Add user</button>} />
      <div className="glass overflow-hidden">
        <AsyncBlock
          state={st}
          skeleton={<div className="p-4">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="mb-3 h-10" />)}</div>}
          empty={(d) => (d.length === 0 ? <EmptyState icon={<Ban className="h-5 w-5" />} title="Nobody is blacklisted" action={<button type="button" className="btn btn-sm" onClick={() => setAdding(true)}>Add user</button>} /> : null)}
        >
          {(d) => (
            <div className="overflow-x-auto">
              <table className="table-base min-w-[820px]">
                <thead><tr><th>User</th><th>Reason</th><th>Added by</th><th>Added</th><th>Expires</th><th /></tr></thead>
                <tbody>
                  {d.map((b) => (
                    <tr key={b.user.id}>
                      <td><Link to={`/users/${b.user.id}`} className="inline-flex items-center gap-2.5 hover:underline"><Avatar user={b.user} size={28} /><span className="flex flex-col leading-tight"><span className="font-medium">{b.user.display_name}</span><span className="tnum text-[11px] text-muted">{b.user.id}</span></span></Link></td>
                      <td className="max-w-[300px] whitespace-normal">{b.reason}</td>
                      <td><span className="inline-flex items-center gap-2"><Avatar user={b.added_by} size={20} />{b.added_by.display_name}</span></td>
                      <td className="text-muted"><RelTime unix={b.added_at} /></td>
                      <td>{b.expires_at ? <RelTime unix={b.expires_at} className="text-st-progress" /> : <span className="rounded-full bg-danger/15 px-2 py-0.5 text-[11px] font-semibold text-danger-soft">Permanent</span>}</td>
                      <td className="text-right"><button type="button" className="btn btn-xs" onClick={() => setRemoving(b)}>Remove…</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </AsyncBlock>
      </div>
      <BlacklistDialog open={adding} onClose={() => setAdding(false)} onConfirm={add} />
      <ConfirmDialog open={!!removing} onClose={() => setRemoving(null)} onConfirm={() => remove(removing!)} title={`Remove ${removing?.user.display_name ?? ''} from the blacklist?`} body="They can open tickets again right away." confirmLabel="Remove" />
    </>
  );
}
