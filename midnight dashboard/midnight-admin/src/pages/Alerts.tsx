import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { BellOff } from 'lucide-react';
import { getAlerts, resolveAlert } from '../api/client';
import type { Alert, AlertType } from '../api/types';
import { AsyncBlock, Avatar, EmptyState, PageHeader, RelTime, Skeleton, Tabs } from '../components/ui/basics';
import { ConfirmDialog, MultiSelect } from '../components/ui/overlays';
import { ALERT_META } from '../components/alerts';
import { cn, duration } from '../lib/format';
import { useApi, useNow } from '../lib/hooks';
import { useLiveEvent } from '../lib/live';
import { useToast } from '../lib/toast';

export default function Alerts() {
  const [sp, setSp] = useSearchParams();
  const status = (sp.get('status') as 'open' | 'resolved' | 'all') ?? 'open';
  const types = (sp.get('type')?.split(',').filter(Boolean) ?? []) as AlertType[];
  const st = useApi(() => getAlerts({ status: status === 'all' ? undefined : status, type: types.join(',') || undefined }), [status, types.join(',')]);
  const toast = useToast();
  const now = useNow();
  const [resolving, setResolving] = useState<Alert | null>(null);

  useLiveEvent(['alert.created', 'alert.resolved'], (a) => {
    if (types.length && !types.includes(a.type)) return;
    st.setData((l) => {
      const rest = (l ?? []).filter((x) => x.id !== a.id);
      return status === 'all' || a.status === status ? [a, ...rest].sort((x, y) => y.created_at - x.created_at) : rest;
    });
  });

  const set = (k: string, v: string | null) => {
    const n = new URLSearchParams(sp);
    v ? n.set(k, v) : n.delete(k);
    setSp(n, { replace: true });
  };

  const doResolve = async (a: Alert, note: string) => {
    try {
      const r = await resolveAlert(a.id, note || undefined);
      st.setData((l) => (status === 'open' ? l?.filter((x) => x.id !== a.id) : l?.map((x) => (x.id === a.id ? r : x))));
      toast.success('Alert resolved');
    } catch (e) {
      toast.apiError(e, 'Could not resolve');
      st.reload();
      throw e;
    }
  };

  return (
    <>
      <PageHeader title="Alerts" subtitle="Admin calls, long waits, auto-close warnings and failed transcripts" />
      {st.data && status === 'open' && st.data.length > 0 && (
        <section aria-label="Open alerts by type" className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 xl:grid-cols-6">
          {(Object.keys(ALERT_META) as AlertType[]).map((t) => {
            const m = ALERT_META[t];
            const n = st.data!.filter((a) => a.type === t).length;
            const on = types.includes(t);
            return (
              <button key={t} type="button" onClick={() => set('type', on ? null : t)} aria-pressed={on}
                className={cn('glass flex items-center gap-3 rounded-[18px] px-3.5 py-3 text-left', !n && !on && 'opacity-55', on && '!border-brand/50')}>
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[11px] ring-1 ring-inset ring-white/10" style={{ background: m.bg, color: m.fg }}><m.icon className="h-4 w-4" /></span>
                <span className="min-w-0 leading-tight"><span className="tnum block text-lg font-bold text-white">{n}</span><span className="block truncate text-[11px] text-muted">{m.label}</span></span>
              </button>
            );
          })}
        </section>
      )}
      <div className="flex flex-wrap items-end gap-3">
        <Tabs value={status} onChange={(v) => set('status', v === 'open' ? null : v)} tabs={[{ value: 'open', label: 'Open' }, { value: 'resolved', label: 'Resolved' }, { value: 'all', label: 'All' }]} />
        <div className="flex-1" />
        <MultiSelect label="Type" value={types} onChange={(v) => set('type', v.join(',') || null)} options={(Object.keys(ALERT_META) as AlertType[]).map((t) => ({ value: t, label: ALERT_META[t].label, color: ALERT_META[t].fg }))} />
      </div>
      <div className="glass overflow-hidden">
        <AsyncBlock
          state={st}
          skeleton={<div className="p-4">{Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="mb-3 h-12" />)}</div>}
          empty={(d) => (d.length === 0 ? <EmptyState icon={<BellOff className="h-5 w-5" />} title={status === 'open' ? 'No open alerts' : 'No alerts'} body={status === 'open' ? 'Everything is handled. New alerts appear here live.' : undefined} /> : null)}
        >
          {(d) => (
            <div className="overflow-x-auto">
              <table className="table-base min-w-[900px]">
                <thead><tr><th>Type</th><th>Ticket</th><th>Raised by</th><th>Reason</th><th>Age</th><th>Status</th><th /></tr></thead>
                <tbody>
                  {d.map((a) => {
                    const m = ALERT_META[a.type];
                    return (
                      <tr key={a.id} className="animate-fade-up" style={{ boxShadow: a.status === 'open' ? `inset 3px 0 0 ${m.fg}` : undefined }}>
                        <td><span className="inline-flex items-center gap-2.5"><span className="flex h-8 w-8 items-center justify-center rounded-[10px] ring-1 ring-inset ring-white/10" style={{ background: m.bg, color: m.fg }}><m.icon className="h-4 w-4" /></span><span className="font-medium">{m.label}</span></span></td>
                        <td className="tnum">{a.ticket_id ? <Link to={`/tickets/${a.ticket_id}`} className="font-semibold hover:underline">#{a.ticket_id}</Link> : '—'}</td>
                        <td>{a.raised_by ? <span className="inline-flex items-center gap-2"><Avatar user={a.raised_by} size={20} />{a.raised_by.display_name}</span> : <span className="text-muted">Midnight Bot</span>}</td>
                        <td className="text-[#C5CCDB]"><p className="line-clamp-2 min-w-[260px] max-w-[440px] whitespace-normal leading-relaxed" title={a.message}>{a.message}</p></td>
                        <td className={cn('tnum', a.status === 'open' && now - a.created_at > 3600 ? 'text-danger-soft' : 'text-muted')}><RelTime unix={a.created_at} /></td>
                        <td>
                          {a.status === 'open' ? <span className="rounded-full bg-danger/15 px-2 py-0.5 text-[11px] font-semibold text-danger-soft ring-1 ring-inset ring-danger/20">Open</span> : (
                            <span className="text-xs text-muted" title={a.resolved_by ? `by ${a.resolved_by.display_name}` : undefined}>Resolved {a.resolved_at && `after ${duration(a.resolved_at - a.created_at, { seconds: false })}`}</span>
                          )}
                        </td>
                        <td className="text-right">{a.status === 'open' && <button type="button" className="btn btn-xs text-st-open" onClick={() => setResolving(a)}>Resolve…</button>}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </AsyncBlock>
      </div>
      <ConfirmDialog
        open={!!resolving}
        onClose={() => setResolving(null)}
        onConfirm={(n) => doResolve(resolving!, n)}
        title="Resolve alert"
        body={resolving && <>{ALERT_META[resolving.type].label}{resolving.ticket_id && ` on #${resolving.ticket_id}`}: {resolving.message}</>}
        reason="optional"
        reasonLabel="Note"
        reasonPlaceholder="What did you do?"
        confirmLabel="Resolve"
        danger={false}
      />
    </>
  );
}
