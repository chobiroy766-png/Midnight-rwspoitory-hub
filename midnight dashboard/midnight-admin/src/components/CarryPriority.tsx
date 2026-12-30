import { useEffect, useState } from 'react';
import { Clock, History, Trophy, UserPlus, X } from 'lucide-react';
import { getPriority, grantPriority, type PriorityAward } from '../api/client';
import type { UserRef } from '../api/types';
import { Avatar, ErrorState, Spinner } from './ui/basics';
import { Modal } from './ui/overlays';
import { UserSearch } from './ui/pickers';
import { useApi, useNow } from '../lib/hooks';
import { cn, duration } from '../lib/format';
import { useToast } from '../lib/toast';

const date = (unix: number) => new Date(unix * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });

function AwardRow({ award, now }: { award: PriorityAward; now: number }) {
  const remaining = award.expires_at - now;
  const active = remaining > 0;
  const dm = active ? award.grant_dm : award.expiry_dm;
  return (
    <li className="flex items-start gap-3 py-4">
      <Avatar user={award.user} size={36} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <strong className="truncate text-sm">{award.user.display_name}</strong>
          <span className={cn('tnum text-xs font-semibold', active ? 'text-gold' : 'text-muted')}>
            {active ? duration(remaining) + ' left' : 'Expired'}
          </span>
        </div>
        {award.reason && <p className="mt-1 break-words text-sm text-[#CDD3E1]">{award.reason}</p>}
        <p className="mt-1 text-xs leading-relaxed text-muted">Granted by {award.admin.display_name} · {date(award.granted_at)}</p>
        <p className="text-xs leading-relaxed text-muted">{active ? 'Ends' : 'Ended'} {date(award.expires_at)}
          <span className={dm === 'blocked' ? 'text-gold' : ''}> · {dm === 'sent' ? 'DM sent' : dm === 'blocked' ? 'DM blocked' : 'DM pending'}</span>
        </p>
        {active && <div className="mt-2 h-1 overflow-hidden rounded-full bg-white/10">
          <div className="h-full rounded-full bg-gradient-to-r from-amber-500 to-gold" style={{ width: Math.min(100, 100 * remaining / (award.expires_at - award.granted_at)) + '%' }} />
        </div>}
      </div>
    </li>
  );
}

export function CarryPriority({ onChange }: { onChange: () => void }) {
  const [open, setOpen] = useState(false);
  return <>
    <button className="btn" onClick={() => setOpen(true)}><Trophy className="h-4 w-4 text-gold" />Priority Carry</button>
    {open && <PriorityPanel onClose={() => setOpen(false)} onChange={onChange} />}
  </>;
}

function PriorityPanel({ onClose, onChange }: { onClose: () => void; onChange: () => void }) {
  const [tab, setTab] = useState<'Active' | 'History' | 'Grant'>('Active');
  const [pages, setPages] = useState<number[]>([]);
  const before = pages[pages.length - 1];
  const st = useApi(() => getPriority(before), [before]);
  const [user, setUser] = useState<UserRef | null>(null);
  const [preset, setPreset] = useState(7);
  const [amount, setAmount] = useState('14');
  const [unit, setUnit] = useState(24);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const now = useNow();
  useEffect(() => {
    const timer = setInterval(st.reload, 15000);
    return () => clearInterval(timer);
  }, [st.reload]);
  const hours = preset ? preset * 24 : Number(amount) * unit;
  const valid = Number.isInteger(hours) && hours >= 1 && hours <= 8760;
  const entries = st.data?.entries ?? [];
  const active = entries.filter((a) => a.expires_at > now);
  const rows = tab === 'Active' ? active : entries.filter((a) => a.expires_at <= now);
  const existing = active.find((a) => a.user.id === user?.id);
  function durationLabel() {
    if (existing) return 'Already active until ' + date(existing.expires_at);
    if (!valid) return 'Choose 1 hour to 365 days';
    return 'Ends ' + date(now + hours * 3600);
  }

  const submit = async () => {
    if (!user || !valid || existing || busy) return;
    setBusy(true);
    try {
      const result = await grantPriority(user.id, hours, reason.trim());
      toast.success('Priority Carry granted', user.display_name + ' · Ends ' + date(result.expires_at));
      setUser(null);
      setReason('');
      setPages([]);
      setTab('Active');
      st.reload();
      onChange();
    } catch (e) {
      toast.apiError(e, 'Could not grant Priority Carry');
      st.reload();
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open onClose={() => { if (!busy) onClose(); }} size="lg"
      title={<span className="flex items-center gap-2"><Trophy className="h-5 w-5 text-gold" />Priority Carry</span>}
      footer={tab === 'Grant' && <button className="btn btn-primary" onClick={submit} disabled={!user || !valid || !!existing || busy}>
        {busy ? <Spinner /> : <UserPlus className="h-4 w-4" />}Grant priority
      </button>}>
      <div className="mb-4 flex flex-wrap gap-2">
        {(['Active', 'History', 'Grant'] as const).map((name) =>
          <button key={name} disabled={busy} aria-pressed={tab === name} className={cn('chip', tab === name && 'chip-on')} onClick={() => setTab(name)}>
            {name === 'Grant' ? <UserPlus size={14} /> : name === 'Active' ? <Clock size={14} /> : <History size={14} />}
            {name}{name === 'Active' && st.data && ' · ' + active.length}
          </button>)}
      </div>
      {st.error && <ErrorState error={st.error} onRetry={st.reload} compact />}
      {tab === 'Grant' ? <fieldset disabled={busy} className="flex min-w-0 flex-col gap-4">
        {user ? <div className="flex items-center gap-3 rounded-xl bg-white/5 p-3">
          <Avatar user={user} size={34} /><div className="min-w-0 flex-1"><strong className="block truncate">{user.display_name}</strong>
          <p className="text-xs text-muted">{user.id}</p></div>
          <button className="btn btn-icon btn-ghost" aria-label="Change member" onClick={() => setUser(null)}><X size={16} /></button>
        </div> : <UserSearch onPick={setUser} placeholder="Search a member by name or Discord ID…" />}
        <div className="grid grid-cols-3 gap-2">
          {[7, 30, 0].map((days) => <button key={days} className={cn('btn', preset === days && 'btn-primary')} aria-pressed={preset === days}
            onClick={() => setPreset(days)}>{days ? days + ' days' : 'Custom'}</button>)}
        </div>
        {!preset && <div className="grid grid-cols-2 gap-2">
          <input type="number" aria-label="Duration" className="input" min={1} max={8760 / unit} value={amount} onChange={(e) => setAmount(e.target.value)} />
          <select className="input" aria-label="Duration unit" value={unit} onChange={(e) => setUnit(Number(e.target.value))}>
            <option value={24}>Days</option><option value={1}>Hours</option>
          </select>
        </div>}
        <label className="flex flex-col gap-2 text-xs text-muted">Award note · admins only
          <input className="input" maxLength={200} placeholder="e.g. Summer tournament · 3rd place" value={reason} onChange={(e) => setReason(e.target.value)} />
        </label>
        <div className="rounded-xl border border-gold/20 bg-gold/5 p-4 text-sm">
          <strong className="text-gold">{durationLabel()}</strong>
          <p className="mt-1 text-xs leading-relaxed text-muted">Applies to waiting and new requests across all games. The bot sends a DM when priority starts and ends.</p>
        </div>
      </fieldset> : <>
        {!st.data ? <Spinner /> : rows.length ? <ul className="divide-y divide-white/10">{rows.map((award) => <AwardRow key={award.id} award={award} now={now} />)}</ul> :
          <div className="py-8 text-center text-sm text-muted">{tab === 'Active' ? 'No members currently have Priority Carry.' : 'No expired awards on this page.'}</div>}
        {tab === 'History' && <div className="flex justify-between gap-2">
          {!!pages.length && <button className="btn btn-sm" disabled={st.loading} onClick={() => setPages(pages.slice(0, -1))}>Newer</button>}
          {st.data?.next && <button className="btn btn-sm ml-auto" disabled={st.loading} onClick={() => setPages([...pages, st.data!.next!])}>Older</button>}
        </div>}
      </>}
    </Modal>
  );
}
