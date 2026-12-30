import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Ban, CheckCircle2, Crown, FileText, MessageSquare, Star, Ticket, Trophy, Undo2, Zap } from 'lucide-react';
import { portal } from '../api/client';
import type { MyPortal, PortalTicket, Vouch } from '../api/types';
import { EmptyState, ErrorState, Panel, RelTime, Skeleton, Spinner, Toggle } from '../components/ui/basics';
import { Milestones } from '../components/HelperBadges';
import { ConfirmDialog } from '../components/ui/overlays';
import { cn, fmtNum, fmtRating } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';
import { RatingBars, StatTile, TicketLine, usePoll, VouchDialog, VouchTile } from './parts';
import { LoaCard } from './LoaCard';
import { Perks } from './Perks';
import { FunSection } from './Fun';
import { PrivateServers } from './PrivateServers';

function Progress({ p, blocked }: { p: MyPortal['progress']; blocked: MyPortal['blocked'] }) {
  if (blocked) {
    return (
      <div className="flex items-start gap-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-danger/15 text-danger-soft"><Ban className="h-5 w-5" /></span>
        <div>
          <p className="font-semibold">You can’t open tickets right now</p>
          <p className="text-sm text-muted">{blocked.reason}{blocked.expires_at && <> · until <RelTime unix={blocked.expires_at} /></>}</p>
        </div>
      </div>
    );
  }
  if (p.booster) {
    return (
      <div className="flex items-center gap-3">
        <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-st-booster/15 text-st-booster"><Zap className="h-5 w-5" /></span>
        <div><p className="font-semibold">{p.tag ? 'Server tag perk' : 'Booster priority'}</p><p className="text-sm text-muted">{p.tag ? 'You wear the Midnight tag, so you skip the message requirement. Thanks for repping us!' : 'You skip the message requirement and your tickets go first.'}</p></div>
      </div>
    );
  }
  const pct = Math.min(100, Math.round((p.sent / p.required) * 100));
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-3">
        <span className={cn('flex h-10 w-10 items-center justify-center rounded-xl', p.ready ? 'bg-st-open/15 text-st-open' : 'bg-brand-orange/15 text-brand-orange')}>
          {p.ready ? <CheckCircle2 className="h-5 w-5" /> : <MessageSquare className="h-5 w-5" />}
        </span>
        <div className="flex-1">
          <p className="font-semibold">{p.ready ? 'You can open a new ticket' : `${p.required - p.sent} more messages until your next ticket`}</p>
          <p className="text-sm text-muted">Chat on the server to unlock your next carry. Messages in ticket channels don’t count.</p>
        </div>
        <span className="tnum text-sm font-semibold">{p.sent} / {p.required}</span>
      </div>
      <div className="h-2.5 overflow-hidden rounded-full bg-white/[0.07]" role="progressbar" aria-valuenow={p.sent} aria-valuemin={0} aria-valuemax={p.required}>
        <div className={cn('h-full rounded-full transition-all', p.ready ? 'bg-st-open' : 'bg-brand')} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export default function Mine() {
  const st = useApi(portal.me, []);
  const toast = useToast();
  const [open, setOpen] = useState<Vouch | null>(null);
  const [drop, setDrop] = useState<PortalTicket | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  usePoll(st.reload, 30000);
  const d = st.data;
  const h = d?.helper;

  const [dutyBusy, setDutyBusy] = useState(false);
  const toggleDuty = async (value: boolean) => {
    setDutyBusy(true);
    try {
      await portal.duty(value);
      st.setData((x) => x && x.helper ? { ...x, helper: { ...x.helper, on_duty: value } } : x);
      toast.success(value ? 'You’re on duty' : 'You’re off duty', value ? 'You count as available for new tickets.' : 'You won’t count as available until you switch back.');
    } catch (e) {
      toast.apiError(e, 'Could not change duty');
    } finally {
      setDutyBusy(false);
    }
  };

  const unclaim = async (t: PortalTicket) => {
    setBusy(t.id);
    try {
      await portal.unclaim(t.id);
      toast.success(`Ticket #${t.id} is back in the queue`);
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not unclaim');
      st.reload();
      throw e;
    } finally {
      setBusy(null);
    }
  };

  if (st.error && !d) return <div className="glass"><ErrorState error={st.error} onRetry={st.reload} /></div>;

  return (
    <>
      <h1 className="text-[26px] font-bold leading-tight tracking-tight text-[#F5F7FB] sm:text-[28px]">My carries</h1>
      <Panel title="Next ticket" id="nt">{d ? <Progress p={d.progress} blocked={d.blocked} /> : <Skeleton className="h-16" />}</Panel>
      {d ? <Perks d={d} onChange={(patch) => st.setData((x) => x && { ...x, ...patch })} /> : <Skeleton className="h-36" />}
      {d?.fun && <FunSection fun={d.fun} onChange={(fun) => st.setData((x) => x && { ...x, fun })} />}

      {h && (
        <>
          <section className="glass flex flex-wrap items-center gap-4 px-4 py-3.5 sm:px-5">
            <span className={cn('icon-tile h-10 w-10', h.on_duty ? 'text-st-open' : 'text-muted')} style={{ background: h.on_duty ? 'rgba(94,211,155,0.14)' : 'rgba(255,255,255,0.06)' }}><Zap className="h-5 w-5" /></span>
            <div className="min-w-0 flex-1">
              <p className="font-semibold">{h.on_duty ? 'You’re on duty' : 'You’re off duty'}</p>
              <p className="text-xs text-muted">{h.on_duty ? 'Customers see you as an available helper for your games.' : 'Switch on when you can take carries. Same as /duty in Discord.'}</p>
            </div>
            <Milestones reached={h.summary.milestones} />
            {dutyBusy && <Spinner />}
            {h.loa?.state === 'active' ? <span className="text-xs text-[#8CCBFF]">On LOA</span> : <Toggle checked={h.on_duty} label="On duty" onChange={toggleDuty} />}
          </section>
          <LoaCard loa={h.loa} history={h.loa_history} onChange={st.reload} />
          {d!.features?.private_servers !== false && (
            <PrivateServers games={h.games} links={h.private_servers ?? {}} onChange={(private_servers) => st.setData((x) => x && x.helper ? { ...x, helper: { ...x.helper, private_servers } } : x)} />
          )}
          <section aria-label="My helper stats" className="grid grid-cols-2 gap-2.5 md:grid-cols-4">
            <StatTile icon={Star} color="#FFC42E" label="Vouches" value={fmtNum(h.summary.vouches.total)} sub={`${h.summary.vouches.week} this week · ${h.summary.vouches.day} today`} />
            <StatTile icon={Trophy} color="#64D2FF" label="Rating" value={<span className="text-gold">{fmtRating(h.summary.average_rating)}★</span>} />
            <StatTile icon={CheckCircle2} color="#7C86FF" label="Carries completed" value={fmtNum(h.summary.carries_completed)} />
            <StatTile icon={Crown} color="#F47FFF" label="Rank" value={h.summary.rank ? `#${h.summary.rank}` : '—'} sub={<Link to={`/helpers/${d!.user.id}`} className="text-brand-orange hover:text-[#9EDBFF]">Public profile</Link>} />
          </section>
          <div className="flex flex-wrap gap-4">
            <Panel title="My active tickets" id="at" className="flex-[3_1_480px]" actions={<span className="tnum text-xs text-muted">{h.active_tickets.length}{h.limit && h.limit < 100 ? ` / ${h.limit}` : ''} active</span>} bodyClass="p-0 sm:px-0">
              {h.active_tickets.length === 0 ? <EmptyState title="Nothing claimed" body="Pick up a ticket from your queue." action={<Link to="/queue" className="btn btn-sm">Open queue</Link>} /> : (
                <ul className="divide-y divide-white/[0.05]">
                  {h.active_tickets.map((t) => (
                    <TicketLine key={t.id} t={t} who="customer" actions={
                      <button type="button" className="btn btn-xs" disabled={busy === t.id} onClick={() => setDrop(t)}>
                        {busy === t.id ? <Spinner className="h-3 w-3" /> : <Undo2 className="h-3 w-3" />}Unclaim
                      </button>
                    } />
                  ))}
                </ul>
              )}
            </Panel>
            <Panel title="My ratings" id="mr" className="flex-[1_1_260px]"><RatingBars dist={h.rating_distribution} /></Panel>
          </div>
          <Panel title="Vouches I received" id="vr">
            {h.recent_vouches.length === 0 ? <EmptyState title="No vouches yet" body="Finish a carry and ask your customer to vouch." /> : (
              <div className="grid gap-3 sm:grid-cols-[repeat(auto-fill,minmax(240px,1fr))]">
                {h.recent_vouches.map((v) => <VouchTile key={v.id} v={v} showHelper={false} onOpen={() => setOpen(v)} />)}
              </div>
            )}
          </Panel>
        </>
      )}

      <Panel title="My tickets" id="mt" bodyClass="p-0 sm:px-0">
        {!d ? <div className="p-4"><Skeleton className="h-24" /></div> : d.tickets.length === 0 ? <EmptyState icon={<Ticket className="h-5 w-5" />} title="No tickets yet" body="Open a carry request from the ticket panel on Discord." /> : (
          <ul className="divide-y divide-white/[0.05]">{d.tickets.map((t) => <TicketLine key={t.id} t={t} who="helper" actions={t.has_transcript ? (
            <a href={portal.transcriptUrl(t.id)} download={`ticket-${t.id}.txt`} className="btn btn-xs"><FileText className="h-3 w-3" />Chat log</a>
          ) : undefined} />)}</ul>
        )}
      </Panel>

      {d && d.vouches_given.length > 0 && (
        <Panel title="Vouches I gave" id="vg">
          <div className="grid gap-3 sm:grid-cols-[repeat(auto-fill,minmax(240px,1fr))]">
            {d.vouches_given.map((v) => <VouchTile key={v.id} v={v} onOpen={() => setOpen(v)} />)}
          </div>
        </Panel>
      )}

      <VouchDialog v={open} onClose={() => setOpen(null)} />
      <ConfirmDialog
        open={!!drop}
        onClose={() => setDrop(null)}
        onConfirm={() => unclaim(drop!)}
        title={`Unclaim ticket #${drop?.id ?? ''}?`}
        body="The ticket goes back to the queue and other helpers get pinged."
        confirmLabel="Unclaim"
      />
    </>
  );
}
