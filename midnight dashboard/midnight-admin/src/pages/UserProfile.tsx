import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Ban, RotateCcw, ShieldCheck } from 'lucide-react';
import { addBlacklist, getUser, removeBlacklist, resetCooldown } from '../api/client';
import type { Vouch } from '../api/types';
import { Avatar, EmptyState, ErrorState, Panel, RelTime, Skeleton, SkeletonRows, Spinner } from '../components/ui/basics';
import { ConfirmDialog } from '../components/ui/overlays';
import { UserSearch } from '../components/ui/pickers';
import { TicketList, VouchModal, VouchThumb } from './HelperProfile';
import { BlacklistDialog } from './Blacklist';
import { CustomerNotes, RobloxChip } from '../components/CustomerNotes';
import { cn, dateOnly } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useMe } from '../lib/auth';
import { useToast } from '../lib/toast';

export default function UserProfile() {
  const { id = '' } = useParams();
  const st = useApi(() => getUser(id), [id]);
  const toast = useToast();
  const me = useMe();
  const navigate = useNavigate();
  const [vouch, setVouch] = useState<Vouch | null>(null);
  const [blOpen, setBlOpen] = useState(false);
  const [unblOpen, setUnblOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const p = st.data;

  const doReset = async () => {
    if (!p) return;
    setBusy(true);
    const prev = p.cooldown;
    st.setData((x) => x && { ...x, cooldown: { ...x.cooldown, messages: x.cooldown.required, ready: true } });
    try {
      await resetCooldown(id);
      toast.success('Cooldown reset', `${p.user.display_name} can open a ticket now.`);
    } catch (e) {
      st.setData((x) => x && { ...x, cooldown: prev });
      toast.apiError(e, 'Could not reset cooldown');
    } finally {
      setBusy(false);
    }
  };
  const doBlacklist = async (reason: string, expires: number | null) => {
    try {
      const entry = await addBlacklist(id, reason, expires);
      st.setData((x) => x && { ...x, blacklist: entry });
      toast.success(`${p?.user.display_name} blacklisted`);
    } catch (e) {
      toast.apiError(e, 'Could not blacklist');
      throw e;
    }
  };
  const doUnblacklist = async () => {
    try {
      await removeBlacklist(id);
      st.setData((x) => x && { ...x, blacklist: null });
      toast.success(`${p?.user.display_name} removed from blacklist`);
    } catch (e) {
      toast.apiError(e, 'Could not remove from blacklist');
      throw e;
    }
  };

  const pctCd = p ? Math.min(100, (p.cooldown.messages / Math.max(1, p.cooldown.required)) * 100) : 0;

  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <Link to="/users" className="inline-flex items-center gap-1.5 text-[13px] text-muted hover:text-white"><ArrowLeft className="h-4 w-4" />Users</Link>
        <div className="ml-auto w-full max-w-sm"><UserSearch onPick={(u) => navigate(`/users/${u.id}`)} placeholder="Look up another user…" /></div>
      </div>
      {st.error && !p ? <div className="glass"><ErrorState error={st.error} onRetry={st.reload} /></div> : (
        <>
          <section className="glass flex flex-wrap items-center gap-5 p-5 sm:p-6">
            {p ? <Avatar user={p.user} size={76} /> : <Skeleton className="h-[76px] w-[76px] rounded-full" />}
            <div className="flex min-w-[220px] flex-1 flex-col gap-1.5">
              {p ? (
                <>
                  <div className="flex flex-wrap items-center gap-2.5">
                    <h1 className="text-2xl font-bold tracking-tight">{p.user.display_name}</h1>
                    {p.blacklist ? <span className="inline-flex items-center gap-1 rounded-full bg-danger/20 px-2.5 py-0.5 text-xs font-bold text-danger-soft"><Ban className="h-3 w-3" />Blacklisted</span> : <span className="inline-flex items-center gap-1 rounded-full bg-st-open/10 px-2.5 py-0.5 text-xs font-semibold text-st-open"><ShieldCheck className="h-3 w-3" />In good standing</span>}
                  </div>
                  <p className="tnum text-xs text-muted">@{p.user.name} · {p.user.id}</p>
                  <p className="flex items-center gap-1.5 text-[13px]"><span className="text-xs text-muted">Roblox</span><RobloxChip r={p.roblox} /></p>
                </>
              ) : <SkeletonRows rows={2} />}
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn" onClick={doReset} disabled={!p || busy || p.cooldown.ready}>{busy ? <Spinner /> : <RotateCcw className="h-4 w-4" />}Reset cooldown</button>
              {p?.blacklist ? (
                <button type="button" className="btn" onClick={() => setUnblOpen(true)}>Unblacklist…</button>
              ) : (
                <button type="button" className="btn btn-danger" onClick={() => setBlOpen(true)} disabled={!p || p.user.id === me.id}><Ban className="h-4 w-4" />Blacklist…</button>
              )}
            </div>
          </section>

          {p?.blacklist && (
            <div role="status" className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-xl border border-brand/35 bg-brand/10 px-4 py-3 text-sm">
              <b className="font-semibold text-danger-soft">Blacklisted</b>
              <span>“{p.blacklist.reason}”</span>
              <span className="text-muted">by {p.blacklist.added_by.display_name} · <RelTime unix={p.blacklist.added_at} /></span>
              <span className="text-muted">{p.blacklist.expires_at ? <>expires <RelTime unix={p.blacklist.expires_at} /></> : 'permanent'}</span>
            </div>
          )}

          <section aria-label="User facts" className="grid grid-cols-2 gap-2.5 md:grid-cols-3 xl:grid-cols-6">
            {p ? ([
              ['Account created', dateOnly(p.account_created_at)],
              ['Joined server', p.joined_at ? dateOnly(p.joined_at) : 'Not in server'],
              ['Tickets', p.tickets_total],
              ['Last ticket', <RelTime key="l" unix={p.last_ticket_at} />],
              ['Vouches given', p.vouches_given.length],
            ] as [string, React.ReactNode][]).map(([k, v]) => (
              <div key={k} className="glass flex flex-col gap-1 rounded-[14px] px-4 py-3">
                <span className="text-[11px] font-medium text-muted">{k}</span>
                <span className="tnum text-base font-semibold">{v}</span>
              </div>
            )) : Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-[66px] rounded-[14px]" />)}
            <div className="glass col-span-2 flex flex-col gap-2 rounded-[14px] px-4 py-3 md:col-span-1">
              <span className="text-[11px] font-medium text-muted">Message cooldown</span>
              {p ? (
                <>
                  <span className={cn('tnum text-base font-semibold', p.cooldown.ready ? 'text-st-open' : 'text-st-progress')}>{p.cooldown.messages}/{p.cooldown.required} {p.cooldown.ready ? '· ready' : ''}</span>
                  <span className="h-1.5 overflow-hidden rounded bg-white/[0.07]" role="progressbar" aria-valuemin={0} aria-valuemax={p.cooldown.required} aria-valuenow={p.cooldown.messages} aria-label="Messages towards cooldown">
                    <span className={cn('block h-full rounded', p.cooldown.ready ? 'bg-st-open' : 'bg-brand')} style={{ width: `${pctCd}%` }} />
                  </span>
                </>
              ) : <Skeleton className="h-6" />}
            </div>
          </section>

          <Panel title="Notes about this customer" id="un-h" actions={<span className="text-xs text-muted">Only staff see these · /usernote in Discord</span>}>
            {!p ? <SkeletonRows rows={1} /> : <CustomerNotes userId={p.user.id} notes={p.notes ?? []} onChange={(notes) => st.setData((x) => x && { ...x, notes })} />}
          </Panel>

          <div className="flex flex-wrap items-start gap-4">
            <Panel title="Ticket history" id="uh-h" className="flex-[1.4_1_420px]">
              {!p ? <SkeletonRows /> : <TicketList tickets={p.tickets} empty="This user never opened a ticket." />}
            </Panel>
            <Panel title="Vouches given" id="uv-h" className="flex-[1_1_320px]">
              {!p ? <SkeletonRows /> : p.vouches_given.length === 0 ? <EmptyState title="No vouches given" /> : (
                <div className="grid gap-3">{p.vouches_given.map((v) => <VouchThumb key={v.id} v={v} showHelper onOpen={() => setVouch(v)} />)}</div>
              )}
            </Panel>
          </div>
        </>
      )}
      <VouchModal v={vouch} onClose={() => setVouch(null)} />
      {p && <BlacklistDialog open={blOpen} onClose={() => setBlOpen(false)} user={p.user} onConfirm={doBlacklist} />}
      <ConfirmDialog open={unblOpen} onClose={() => setUnblOpen(false)} onConfirm={doUnblacklist} title={`Unblacklist ${p?.user.display_name ?? ''}?`} body="They can open tickets again right away." confirmLabel="Remove from blacklist" danger={false} />
    </>
  );
}
