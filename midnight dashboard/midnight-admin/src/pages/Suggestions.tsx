import { useState } from 'react';
import { Check, CheckCheck, Lightbulb, RotateCcw, X } from 'lucide-react';
import { decideSuggestion, getSuggestions } from '../api/client';
import type { Suggestion, SuggestionStatus } from '../api/types';
import { Avatar, EmptyState, ErrorState, PageHeader, RelTime, Skeleton, Tabs } from '../components/ui/basics';
import { ConfirmDialog } from '../components/ui/overlays';
import { cn } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';

const LABEL: Record<SuggestionStatus, [string, string]> = {
  open: ['Voting', 'bg-brand/15 text-brand-soft ring-brand/25'],
  accepted: ['Accepted', 'bg-st-open/15 text-st-open ring-st-open/25'],
  declined: ['Declined', 'bg-danger/15 text-danger-soft ring-danger/25'],
  done: ['Done', 'bg-st-open/15 text-st-open ring-st-open/25'],
};

const ACTION: Record<SuggestionStatus, string> = { open: 'Reopen', accepted: 'Accept', declined: 'Decline', done: 'Mark done' };

type Tab = 'open' | 'accepted' | 'declined' | 'done' | 'all';

export default function Suggestions() {
  const [tab, setTab] = useState<Tab>('open');
  const st = useApi(() => getSuggestions(tab === 'all' ? undefined : tab), [tab]);
  const toast = useToast();
  const [pending, setPending] = useState<{ s: Suggestion; status: SuggestionStatus } | null>(null);
  const sorted = [...(st.data ?? [])].sort((a, b) => (tab === 'open' ? b.up - b.down - (a.up - a.down) : b.id - a.id));

  const decide = async (note: string) => {
    if (!pending) return;
    try {
      await decideSuggestion(pending.s.id, pending.status, note || undefined);
      toast.success(`Suggestion #${pending.s.id} ${LABEL[pending.status][0].toLowerCase()}`, pending.status !== 'open' ? 'The author got a DM.' : undefined);
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not update');
      throw e;
    }
  };

  return (
    <>
      <PageHeader title="Suggestions" subtitle="Ideas from members via /suggest or the dashboard. They vote with 👍 👎 in Discord, you decide here." />
      <Tabs value={tab} onChange={setTab} tabs={[{ value: 'open', label: 'Voting' }, { value: 'accepted', label: 'Accepted' }, { value: 'done', label: 'Done' }, { value: 'declined', label: 'Declined' }, { value: 'all', label: 'All' }]} />
      {st.error && !st.data ? <div className="glass"><ErrorState error={st.error} onRetry={st.reload} /></div> : !st.data ? (
        <div className="grid gap-3 lg:grid-cols-2">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-40 rounded-2xl" />)}</div>
      ) : sorted.length === 0 ? (
        <div className="glass"><EmptyState icon={<Lightbulb className="h-5 w-5" />} title="Nothing here" body={tab === 'open' ? 'No suggestions waiting for a decision. Set a suggestion channel in Settings → Member fun.' : undefined} /></div>
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          {sorted.map((s) => {
            const total = s.up + s.down;
            const pct = total ? Math.round((s.up / total) * 100) : null;
            const [label, cls] = LABEL[s.status];
            return (
              <article key={s.id} className="glass flex flex-col gap-3.5 p-4 sm:p-5">
                <div className="flex items-center gap-2.5">
                  <Avatar user={s.user} size={30} />
                  <div className="min-w-0 flex-1 leading-tight">
                    <p className="truncate text-[13px] font-semibold">{s.user?.display_name ?? 'Unknown'}</p>
                    <p className="text-[11px] text-muted">#{s.id} · <RelTime unix={s.created_at} /></p>
                  </div>
                  <span className={cn('rounded-full px-2.5 py-0.5 text-[11px] font-semibold ring-1 ring-inset', cls)}>{label}</span>
                </div>
                <p className="whitespace-pre-wrap text-[14px] leading-relaxed text-[#E6EAF2]">{s.text}</p>
                <div className="flex items-center gap-3">
                  <span className="tnum text-sm font-semibold text-st-open">👍 {s.up}</span>
                  <span className="h-2 flex-1 overflow-hidden rounded-full bg-danger/25">{pct !== null && <span className="block h-full rounded-full bg-st-open" style={{ width: `${pct}%` }} />}</span>
                  <span className="tnum text-sm font-semibold text-danger-soft">👎 {s.down}</span>
                </div>
                {s.note && <p className="rounded-xl bg-black/25 px-3 py-2 text-xs text-[#C5CCDB]"><b className="text-white">Note:</b> {s.note}</p>}
                <div className="flex flex-wrap gap-2">
                  {s.status === 'open' ? (
                    <>
                      <button type="button" className="btn btn-sm btn-primary" onClick={() => setPending({ s, status: 'accepted' })}><Check className="h-3.5 w-3.5" />Accept</button>
                      <button type="button" className="btn btn-sm btn-danger" onClick={() => setPending({ s, status: 'declined' })}><X className="h-3.5 w-3.5" />Decline</button>
                    </>
                  ) : (
                    <>
                      {s.status === 'accepted' && <button type="button" className="btn btn-sm btn-primary" onClick={() => setPending({ s, status: 'done' })}><CheckCheck className="h-3.5 w-3.5" />Mark done</button>}
                      <button type="button" className="btn btn-sm" onClick={() => setPending({ s, status: 'open' })}><RotateCcw className="h-3.5 w-3.5" />Reopen</button>
                    </>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}
      <ConfirmDialog
        open={!!pending}
        onClose={() => setPending(null)}
        onConfirm={decide}
        danger={pending?.status === 'declined'}
        title={pending ? `${ACTION[pending.status]} suggestion #${pending.s.id}?` : ''}
        body={pending?.s.text}
        reason="optional"
        reasonLabel="Note for the member"
        reasonPlaceholder="e.g. Coming next week!"
        confirmLabel={pending ? ACTION[pending.status] : 'Confirm'}
      />
    </>
  );
}
