import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle2, Flag, ShieldCheck } from 'lucide-react';
import { getReports, resolveReport } from '../api/client';
import type { Report } from '../api/types';
import { AsyncBlock, Avatar, EmptyState, PageHeader, RelTime, Skeleton, Tabs } from '../components/ui/basics';
import { ConfirmDialog } from '../components/ui/overlays';
import { useApi } from '../lib/hooks';
import { useLiveEvent } from '../lib/live';
import { useToast } from '../lib/toast';

export default function Reports() {
  const [sp, setSp] = useSearchParams();
  const status = (sp.get('status') as 'open' | 'resolved' | 'all') ?? 'open';
  const st = useApi(() => getReports(status === 'all' ? undefined : status), [status]);
  const toast = useToast();
  const [resolving, setResolving] = useState<Report | null>(null);
  useLiveEvent(['alert.created', 'alert.resolved'], (a) => { if (a.type === 'report') st.reload(); });

  const doResolve = async (r: Report, note: string) => {
    try {
      await resolveReport(r.id, note);
      toast.success('Report resolved', 'Recorded in the audit log.');
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not resolve');
      st.reload();
      throw e;
    }
  };

  return (
    <>
      <PageHeader title="Reports" subtitle="Members report helpers with /report. Review each one and leave a note when it's handled." />
      <Tabs value={status} onChange={(v) => setSp(v === 'open' ? {} : { status: v }, { replace: true })}
        tabs={[{ value: 'open', label: 'Open', count: status === 'open' ? st.data?.length : undefined }, { value: 'resolved', label: 'Resolved' }, { value: 'all', label: 'All' }]} />
      <AsyncBlock
        state={st}
        skeleton={<div className="grid gap-3">{Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-28 rounded-2xl" />)}</div>}
        empty={(d) => (d.length === 0 ? (
          <div className="glass"><EmptyState icon={<ShieldCheck className="h-5 w-5" />} title={status === 'open' ? 'No open reports' : 'No reports'} body="Reports from members show up here and as an alert." /></div>
        ) : null)}
      >
        {(d) => (
          <ul className="grid gap-3 lg:grid-cols-2">
            {d.map((r) => (
              <li key={r.id} className="glass flex flex-col gap-3 p-4 sm:p-5">
                <div className="flex items-center gap-3">
                  <span className="icon-tile h-9 w-9" style={{ background: r.status === 'open' ? 'rgba(244,127,255,0.14)' : 'rgba(94,211,155,0.12)', color: r.status === 'open' ? '#F47FFF' : '#5ED39B' }}>
                    {r.status === 'open' ? <Flag className="h-4 w-4" /> : <CheckCircle2 className="h-4 w-4" />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-semibold">Report <span className="tnum text-muted">#{r.id}</span></p>
                    <RelTime unix={r.created_at} className="text-[11px] text-muted" />
                  </div>
                  {r.status === 'open' && <button type="button" className="btn btn-sm btn-primary" onClick={() => setResolving(r)}><CheckCircle2 className="h-3.5 w-3.5" />Resolve</button>}
                </div>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="rounded-xl bg-black/15 px-3 py-2">
                    <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-muted">Reported helper</p>
                    {r.helper ? <Link to={`/helpers/${r.helper.id}`} className="flex items-center gap-2 font-medium hover:underline"><Avatar user={r.helper} size={22} helper />{r.helper.display_name}</Link> : '—'}
                  </div>
                  <div className="rounded-xl bg-black/15 px-3 py-2">
                    <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-muted">Reported by</p>
                    {r.reporter ? <Link to={`/users/${r.reporter.id}`} className="flex items-center gap-2 font-medium hover:underline"><Avatar user={r.reporter} size={22} />{r.reporter.display_name}</Link> : '—'}
                  </div>
                </div>
                <p className="whitespace-pre-wrap break-words rounded-xl border border-white/[0.06] bg-white/[0.03] px-3.5 py-2.5 text-sm leading-relaxed">{r.reason}</p>
                {r.status === 'resolved' && (
                  <p className="flex flex-wrap items-center gap-1.5 text-xs text-muted">
                    <CheckCircle2 className="h-3.5 w-3.5 text-st-open" />Resolved by <b className="text-white">{r.resolved_by?.display_name ?? 'an admin'}</b>
                    <RelTime unix={r.resolved_at} />{r.note && <span className="text-[#C5CCDB]">· “{r.note}”</span>}
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
      </AsyncBlock>
      <ConfirmDialog
        open={!!resolving}
        onClose={() => setResolving(null)}
        onConfirm={(note) => doResolve(resolving!, note)}
        title={`Resolve report #${resolving?.id ?? ''}?`}
        body="Write down what you did, for example that you talked to the helper."
        reason="optional"
        reasonLabel="Note"
        reasonPlaceholder="e.g. Talked to the helper, warned them"
        confirmLabel="Resolve report"
        danger={false}
      />
    </>
  );
}
