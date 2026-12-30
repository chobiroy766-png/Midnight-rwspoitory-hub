import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Check, FileCheck2, History, X } from 'lucide-react';
import { approveApplication, denyApplication, getApplications } from '../api/client';
import type { Application, ApplicationStatus } from '../api/types';
import { AsyncBlock, Avatar, EmptyState, Kbd, PageHeader, RelTime, Skeleton, Spinner, Tabs } from '../components/ui/basics';
import { ConfirmDialog } from '../components/ui/overlays';
import { cn, dateOnly, nowUnix } from '../lib/format';
import { isTyping, useApi } from '../lib/hooks';
import { useLiveEvent, useLiveStatus } from '../lib/live';
import { useToast } from '../lib/toast';

function accountAge(created: number) {
  const days = Math.floor((nowUnix() - created) / 86400);
  if (days < 30) return { text: `${days} days`, warn: true };
  if (days < 365) return { text: `${Math.floor(days / 30)} months`, warn: days < 90 };
  return { text: `${(days / 365).toFixed(1)} years`, warn: false };
}

function AppCard({ a, active, onFocus, onApprove, onDeny, busy }: { a: Application; active: boolean; onFocus: () => void; onApprove?: () => void; onDeny?: () => void; busy: boolean }) {
  const age = accountAge(a.account_created_at);
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    if (active) ref.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [active]);
  return (
    <article
      ref={ref}
      tabIndex={-1}
      onClick={onFocus}
      aria-current={active || undefined}
      className={cn('glass flex animate-fade-up flex-col gap-4 p-5 outline-none transition', active && 'border-brand-orange/50 shadow-[0_0_0_1px_rgba(100,210,255,0.35),0_10px_30px_rgba(0,0,0,0.3)]')}
    >
      <header className="flex flex-wrap items-center gap-3">
        <Avatar user={a.user} size={44} />
        <div className="min-w-0 flex-1">
          <p className="truncate font-semibold">{a.user.display_name}</p>
          <p className="tnum truncate text-[11px] text-muted">@{a.user.name} · {a.user.id}</p>
        </div>
        <span className="text-right text-[11px] text-muted">Applied <RelTime unix={a.applied_at} /></span>
      </header>
      <dl className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
        <div><dt className="text-muted">Account age</dt><dd className={cn('mt-0.5 font-medium', age.warn && 'text-danger-soft')} title={dateOnly(a.account_created_at)}>{age.text}{age.warn && ' · new'}</dd></div>
        <div><dt className="text-muted">Joined server</dt><dd className="mt-0.5 font-medium">{a.joined_at ? <RelTime unix={a.joined_at} /> : 'Not in server'}</dd></div>
        <div><dt className="text-muted">Previous applications</dt><dd className={cn('mt-0.5 inline-flex items-center gap-1 font-medium', a.previous_applications > 0 && 'text-st-progress')}>{a.previous_applications > 0 && <History className="h-3 w-3" />}{a.previous_applications}</dd></div>
      </dl>
      <dl className="flex flex-col gap-3 text-[13px] leading-relaxed">
        <div><dt className="text-[11px] text-muted">Favorite games</dt><dd>{a.favorite_games}</dd></div>
        <div><dt className="text-[11px] text-muted">Experience</dt><dd>{a.experience}</dd></div>
        <div><dt className="text-[11px] text-muted">Availability</dt><dd>{a.availability}</dd></div>
      </dl>
      {a.status === 'PENDING' ? (
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn btn-primary" onClick={(e) => { e.stopPropagation(); onApprove?.(); }} disabled={busy}>{busy ? <Spinner /> : <Check className="h-4 w-4" />}Approve {active && <Kbd>a</Kbd>}</button>
          <button type="button" className="btn btn-danger" onClick={(e) => { e.stopPropagation(); onDeny?.(); }} disabled={busy}><X className="h-4 w-4" />Deny… {active && <Kbd>d</Kbd>}</button>
        </div>
      ) : (
        <p className="text-xs text-muted">
          {a.status === 'APPROVED' ? 'Approved' : 'Denied'} by {a.reviewed_by?.display_name ?? 'system'} <RelTime unix={a.reviewed_at} />
          {a.deny_reason && <> · “{a.deny_reason}”</>}
        </p>
      )}
    </article>
  );
}

export default function Applications() {
  const [sp, setSp] = useSearchParams();
  const status = (sp.get('status') as ApplicationStatus) ?? 'PENDING';
  const st = useApi(() => getApplications(status), [status]);
  const { counts } = useLiveStatus();
  const toast = useToast();
  const [idx, setIdx] = useState(0);
  const [denying, setDenying] = useState<Application | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const list = st.data ?? [];

  useLiveEvent(['application.created', 'application.updated'], (a, ev) => {
    st.setData((l) => {
      if (!l) return l;
      const rest = l.filter((x) => x.user.id !== a.user.id);
      if (a.status === status) return ev === 'application.created' ? [...rest, a] : l.map((x) => (x.user.id === a.user.id ? a : x));
      return rest;
    });
  });
  useEffect(() => {
    setIdx((i) => Math.min(i, Math.max(0, list.length - 1)));
  }, [list.length]);

  const removeLocal = (a: Application) => st.setData((l) => l?.filter((x) => x.user.id !== a.user.id));

  const approve = async (a: Application) => {
    setBusy(a.user.id);
    removeLocal(a);
    try {
      await approveApplication(a.user.id);
      toast.success(`${a.user.display_name} approved`, 'Helper role granted and DM sent.');
    } catch (e) {
      toast.apiError(e, 'Could not approve');
      st.reload();
    } finally {
      setBusy(null);
    }
  };
  const deny = async (a: Application, reason: string) => {
    removeLocal(a);
    try {
      await denyApplication(a.user.id, reason || undefined);
      toast.success(`${a.user.display_name} denied`, reason ? 'The reason was sent by DM.' : undefined);
    } catch (e) {
      toast.apiError(e, 'Could not deny');
      st.reload();
      throw e;
    }
  };

  useEffect(() => {
    if (status !== 'PENDING') return;
    const h = (e: KeyboardEvent) => {
      if (isTyping(e) || e.metaKey || e.ctrlKey || e.altKey || document.querySelector('[role="dialog"]')) return;
      const a = list[idx];
      if (e.key === 'j') { e.preventDefault(); setIdx((i) => Math.min(i + 1, list.length - 1)); }
      if (e.key === 'k') { e.preventDefault(); setIdx((i) => Math.max(i - 1, 0)); }
      if (e.key === 'a' && a && !busy) { e.preventDefault(); approve(a); }
      if (e.key === 'd' && a) { e.preventDefault(); setDenying(a); }
    };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  });

  return (
    <>
      <PageHeader
        title="Applications"
        subtitle={status === 'PENDING' ? <span className="flex flex-wrap items-center gap-1.5">Review helper applications · <Kbd>j</Kbd><Kbd>k</Kbd> move · <Kbd>a</Kbd> approve · <Kbd>d</Kbd> deny</span> : 'Review history'}
      />
      <Tabs
        value={status}
        onChange={(v) => { setSp(v === 'PENDING' ? {} : { status: v }); setIdx(0); }}
        tabs={[{ value: 'PENDING', label: 'Pending', count: counts.pendingApplications }, { value: 'APPROVED', label: 'Approved' }, { value: 'DENIED', label: 'Denied' }]}
      />
      <AsyncBlock
        state={st}
        skeleton={<div className="grid gap-4 lg:grid-cols-2">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-[300px] rounded-2xl" />)}</div>}
        empty={(d) => (d.length === 0 ? <div className="glass"><EmptyState icon={<FileCheck2 className="h-5 w-5" />} title={status === 'PENDING' ? 'Inbox zero' : 'Nothing here yet'} body={status === 'PENDING' ? 'New applications appear here live.' : undefined} /></div> : null)}
      >
        {(d) => (
          <div className="grid gap-4 lg:grid-cols-2">
            {d.map((a, i) => (
              <AppCard key={a.user.id} a={a} active={status === 'PENDING' && i === idx} onFocus={() => setIdx(i)} busy={busy === a.user.id} onApprove={() => approve(a)} onDeny={() => setDenying(a)} />
            ))}
          </div>
        )}
      </AsyncBlock>
      <ConfirmDialog
        open={!!denying}
        onClose={() => setDenying(null)}
        onConfirm={(r) => deny(denying!, r)}
        title={`Deny ${denying?.user.display_name ?? ''}?`}
        body="The applicant is told by DM. A reason helps them improve before reapplying."
        reason="optional"
        reasonLabel="Reason sent by DM"
        reasonPlaceholder="e.g. Not enough experience yet, try again in a month"
        confirmLabel="Deny application"
      />
    </>
  );
}
