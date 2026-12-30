import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Hand, ListOrdered, RotateCw } from 'lucide-react';
import { portal } from '../api/client';
import type { PortalTicket } from '../api/types';
import { Avatar, BoosterBadge, PriorityBadge, EmptyState, ErrorState, GameTag, PageHeader, RelTime, Skeleton, Spinner } from '../components/ui/basics';
import { cn } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';
import { usePoll } from './parts';

export default function Queue() {
  const st = useApi(portal.queue, []);
  const toast = useToast();
  const navigate = useNavigate();
  const [busy, setBusy] = useState<number | null>(null);
  usePoll(st.reload, 10000);
  const d = st.data;
  const capped = !!d && d.limit > 0 && d.limit < 100;
  const full = capped && d!.active >= d!.limit;

  const claim = async (t: PortalTicket) => {
    setBusy(t.id);
    try {
      await portal.claim(t.id);
      toast.success(`You claimed ticket #${t.id}`, 'The customer was pinged in the ticket channel.');
      navigate('/me');
    } catch (e) {
      toast.apiError(e, 'Could not claim this ticket');
      st.reload();
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <PageHeader
        title="My queue"
        subtitle="Open tickets for your games, in the order they should be taken"
        actions={
          <>
            {d && <span className={cn('tnum inline-flex h-9 items-center rounded-[10px] border px-3 text-xs font-semibold', full ? 'border-brand/40 text-brand-soft' : 'border-white/10 text-muted')}>{d.active}{capped ? ` / ${d.limit}` : ''} active</span>}
            <button type="button" className="btn btn-sm" onClick={st.reload} disabled={st.loading}>{st.loading ? <Spinner /> : <RotateCw className="h-3.5 w-3.5" />}Refresh</button>
          </>
        }
      />
      {full && <div className="glass border-brand/30 px-4 py-3 text-sm">You’re at your limit of {d!.limit} active tickets. Finish or <Link to="/me" className="text-brand-orange hover:underline">unclaim</Link> one to claim another.</div>}
      {st.error && !d ? <div className="glass"><ErrorState error={st.error} onRetry={st.reload} /></div> : !d ? (
        <div className="grid gap-3 md:grid-cols-2">{Array.from({ length: 2 }, (_, i) => <Skeleton key={i} className="h-[260px] rounded-2xl" />)}</div>
      ) : d.columns.length === 0 ? (
        <div className="glass"><EmptyState icon={<ListOrdered className="h-5 w-5" />} title="No games assigned" body="You don’t have a game helper role yet. Ask an admin to add one." /></div>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {d.columns.map((c) => (
            <section key={c.game} className="glass flex flex-col" aria-label={`Queue for ${c.game}`}>
              <header className="flex items-center gap-2 border-b border-white/[0.06] px-4 py-3">
                <GameTag code={c.game} className="min-w-0 flex-1 text-sm font-semibold" size={20} />
                <span className="tnum rounded-full bg-white/[0.07] px-2 py-0.5 text-[11px] font-semibold">{c.tickets.length}</span>
                <span className="tnum inline-flex items-center gap-1.5 text-[11px] text-muted"><span className={cn('h-1.5 w-1.5 rounded-full', c.online_helpers ? 'bg-st-open' : 'bg-white/25')} />{c.online_helpers} online</span>
              </header>
              {c.tickets.length === 0 ? <EmptyState title="Queue is empty" body="Nobody is waiting for this game." className="py-8" /> : (
                <ol className="flex flex-col divide-y divide-white/[0.05]">
                  {c.tickets.map((t, i) => (
                    <li key={t.id} className="flex flex-col gap-2 px-4 py-3">
                      <div className="flex items-center gap-2.5">
                        <span className={cn('tnum flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold', i === 0 ? 'bg-brand text-white' : 'bg-white/[0.07] text-muted')}>{t.queue_position ?? i + 1}</span>
                        <Avatar user={t.customer} size={26} />
                        <span className="flex min-w-0 flex-1 items-center gap-2">
                          <span className="truncate text-sm font-medium">{t.customer.display_name}</span>
                          {t.roblox && <a href={t.roblox.profile_url} target="_blank" rel="noreferrer" title="Roblox profile" className="truncate rounded bg-st-open/10 px-1.5 py-0.5 text-[11px] font-medium text-st-open hover:underline">{t.roblox.username}</a>}
                        </span>
                        <PriorityBadge until={t.priority_until} />{t.is_booster && <BoosterBadge />}
                        <span className="tnum text-xs text-muted">{t.runs} run{t.runs === 1 ? '' : 's'}</span>
                      </div>
                      {t.notes && <p className="line-clamp-3 whitespace-pre-wrap break-words rounded-lg bg-white/[0.04] px-3 py-2 text-xs text-[#C5CCDB]">{t.notes}</p>}
                      <div className="flex items-center gap-2">
                        <RelTime unix={t.created_at} prefix="waiting since " className="flex-1 text-[11px] text-muted" />
                        {t.discord_url && <a href={t.discord_url} target="_blank" rel="noreferrer" className="btn btn-xs">Discord</a>}
                        <button type="button" className="btn btn-xs btn-primary" disabled={full || busy !== null} onClick={() => claim(t)}>
                          {busy === t.id ? <Spinner className="h-3 w-3" /> : <Hand className="h-3 w-3" />}Claim
                        </button>
                      </div>
                    </li>
                  ))}
                </ol>
              )}
            </section>
          ))}
        </div>
      )}
    </>
  );
}
