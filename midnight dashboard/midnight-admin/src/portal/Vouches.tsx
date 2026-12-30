import { useState } from 'react';
import { Star } from 'lucide-react';
import { portal } from '../api/client';
import type { Vouch } from '../api/types';
import { AsyncBlock, EmptyState, PageHeader, Skeleton, Spinner } from '../components/ui/basics';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';
import { VouchDialog, VouchTile } from './parts';

export default function Vouches() {
  const st = useApi(() => portal.vouches({ limit: 24 }), []);
  const toast = useToast();
  const [open, setOpen] = useState<Vouch | null>(null);
  const [more, setMore] = useState(false);

  const loadMore = async () => {
    const items = st.data?.items ?? [];
    const last = items[items.length - 1];
    if (!last) return;
    setMore(true);
    try {
      const next = await portal.vouches({ limit: 24, before_id: last.id });
      st.setData((p) => p && { items: [...p.items, ...next.items.filter((v) => !p.items.some((x) => x.id === v.id))], has_more: next.has_more });
    } catch (e) {
      toast.apiError(e, 'Could not load more vouches');
    } finally {
      setMore(false);
    }
  };

  return (
    <>
      <PageHeader title="Vouches" subtitle="Every card our customers left, newest first" />
      <AsyncBlock
        state={st}
        skeleton={<div className="grid gap-3 sm:grid-cols-[repeat(auto-fill,minmax(240px,1fr))]">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-[230px] rounded-xl" />)}</div>}
        empty={(d) => (d.items.length === 0 ? <div className="glass"><EmptyState icon={<Star className="h-5 w-5" />} title="No vouches yet" /></div> : null)}
      >
        {(d) => (
          <>
            <div className="grid gap-3 sm:grid-cols-[repeat(auto-fill,minmax(240px,1fr))]">
              {d.items.map((v) => <VouchTile key={v.id} v={v} onOpen={() => setOpen(v)} />)}
            </div>
            {d.has_more && (
              <button type="button" className="btn self-center" onClick={loadMore} disabled={more}>
                {more && <Spinner />}Load more
              </button>
            )}
          </>
        )}
      </AsyncBlock>
      <VouchDialog v={open} onClose={() => setOpen(null)} />
    </>
  );
}
