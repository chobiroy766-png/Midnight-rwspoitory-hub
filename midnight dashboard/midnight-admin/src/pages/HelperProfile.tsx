import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { ArrowLeft, Gamepad2, UserX } from 'lucide-react';
import { getHelper, removeHelper, setHelperDuty, setHelperGames } from '../api/client';
import { DutyBadge, HotmBadge, Milestones } from '../components/HelperBadges';
import type { Ticket, Vouch } from '../api/types';
import { Avatar, CardImage, EmptyState, ErrorState, GameIcon, GameTag, Panel, RelTime, Skeleton, SkeletonRows, Spinner, Stars, StatusBadge } from '../components/ui/basics';
import { activeDot, AreaGradient, CHART, ChartTooltip, crosshair } from '../components/ui/chart';
import { ConfirmDialog, Modal } from '../components/ui/overlays';
import { ActivityStatus } from './Helpers';
import { VouchImports } from '../components/VouchImports';
import { cn, dateOnly, duration, fmtNum, fmtPct, fmtRating, shortDay } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useGames } from '../lib/games';
import { useToast } from '../lib/toast';

export function TicketList({ tickets, empty }: { tickets: Ticket[]; empty: string }) {
  if (!tickets.length) return <p className="py-4 text-center text-sm text-muted">{empty}</p>;
  return (
    <ul className="flex flex-col gap-1">
      {tickets.map((t) => (
        <li key={t.id}>
          <Link to={`/tickets/${t.id}`} className="flex items-center gap-3 rounded-lg px-2.5 py-2 text-[13px] hover:bg-white/[0.04]">
            <b className="tnum w-14 font-semibold">#{t.id}</b>
            <GameIcon code={t.game} size={16} />
            <span className="min-w-0 flex-1 truncate">{t.customer.display_name} <span className="text-muted">· {t.runs} run{t.runs > 1 ? 's' : ''}</span></span>
            {t.vouch && <Stars rating={t.vouch.rating} size={10} className="hidden sm:inline-flex" />}
            <StatusBadge status={t.status} />
            <RelTime unix={t.created_at} className="hidden w-20 text-right text-[11px] text-muted sm:block" />
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function VouchThumb({ v, onOpen, showHelper }: { v: Vouch; onOpen: () => void; showHelper?: boolean }) {
  return (
    <button type="button" onClick={onOpen} className="group flex flex-col overflow-hidden rounded-xl border border-white/[0.09] bg-white/[0.04] text-left transition hover:border-white/20">
      <CardImage src={v.card_url} className="aspect-[5/2] w-full group-hover:brightness-110" />
      <div className="flex flex-col gap-1.5 p-3">
        <div className="flex items-center gap-2"><Stars rating={v.rating} size={12} /><RelTime unix={v.created_at} className="ml-auto text-[11px] text-muted" /></div>
        <p className="line-clamp-2 min-h-[2.4em] text-xs text-[#C5CCDB]">{v.comment ? `“${v.comment}”` : <span className="text-muted">No comment</span>}</p>
        <p className="tnum truncate text-[11px] text-muted">{showHelper ? `${v.helper.display_name} ← ` : ''}{v.customer.display_name} · #{v.ticket_id}</p>
      </div>
    </button>
  );
}

export function VouchModal({ v, onClose, actions }: { v: Vouch | null; onClose: () => void; actions?: React.ReactNode }) {
  return (
    <Modal open={!!v} onClose={onClose} title={v ? `Vouch #${v.id} · Ticket #${v.ticket_id}` : ''} size="lg" footer={actions}>
      {v && (
        <div className="flex flex-col gap-4">
          <CardImage src={v.card_url} alt={`Vouch card, ${v.rating} stars`} lazy={false} whole className="w-full rounded-xl border border-white/10" />
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
            <Stars rating={v.rating} size={16} />
            <GameTag code={v.game} />
            <span className="text-muted">Helper <Link className="text-white hover:underline" to={`/helpers/${v.helper.id}`}>{v.helper.display_name}</Link></span>
            <span className="text-muted">Customer <Link className="text-white hover:underline" to={`/users/${v.customer.id}`}>{v.customer.display_name}</Link></span>
            <RelTime unix={v.created_at} className="text-muted" />
          </div>
          {v.comment && <p className="text-[15px] leading-relaxed">“{v.comment}”</p>}
        </div>
      )}
    </Modal>
  );
}

export default function HelperProfile() {
  const { id = '' } = useParams();
  const st = useApi(() => getHelper(id), [id]);
  const { games } = useGames();
  const toast = useToast();
  const navigate = useNavigate();
  const [vouch, setVouch] = useState<Vouch | null>(null);
  const [gamesOpen, setGamesOpen] = useState(false);
  const [removeOpen, setRemoveOpen] = useState(false);
  const [draftGames, setDraftGames] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [histTab, setHistTab] = useState<'active' | 'history'>('active');

  if (st.error && !st.data) return <><BackLink /><div className="glass"><ErrorState error={st.error} onRetry={st.reload} /></div></>;
  const d = st.data;
  const s = d?.summary;

  const saveGames = async () => {
    setSaving(true);
    const prev = d!.summary.games;
    st.setData((x) => x && { ...x, summary: { ...x.summary, games: draftGames } });
    try {
      const sum = await setHelperGames(id, draftGames);
      st.setData((x) => x && { ...x, summary: sum });
      toast.success('Game roles updated');
      setGamesOpen(false);
    } catch (e) {
      st.setData((x) => x && { ...x, summary: { ...x.summary, games: prev } });
      toast.apiError(e, 'Could not update game roles');
    } finally {
      setSaving(false);
    }
  };
  const toggleDuty = async () => {
    if (!s) return;
    try {
      const sum = await setHelperDuty(id, !s.on_duty);
      st.setData((x) => x && { ...x, summary: sum });
      toast.success(sum.on_duty ? 'Helper is on duty' : 'Helper is off duty');
    } catch (e) {
      toast.apiError(e, 'Could not change duty');
    }
  };
  const doRemove = async (reason: string) => {
    try {
      await removeHelper(id, reason);
      toast.success(`${s?.user.display_name} is no longer a helper`);
      navigate('/helpers');
    } catch (e) {
      toast.apiError(e, 'Could not remove helper');
      throw e;
    }
  };

  const kpis: [string, React.ReactNode, string?][] = d && s ? [
    ['Vouches · 24h', fmtNum(s.vouches.day)], ['Vouches · 7d', fmtNum(s.vouches.week)], ['Vouches · all', fmtNum(s.vouches.total)],
    ['Avg rating', fmtRating(s.average_rating), 'text-gold'], ['Carries done', fmtNum(s.carries_completed)],
    ['Completion rate', fmtPct(d.completion_rate), d.completion_rate !== null && d.completion_rate < 0.8 ? 'text-brand-soft' : 'text-st-open'],
    ['Avg claim time', duration(d.avg_claim_seconds)], ['Avg carry', duration(d.avg_carry_seconds, { seconds: false })],
  ] : [];
  const maxDist = Math.max(1, ...(d?.rating_distribution.map((r) => r.count) ?? [1]));

  return (
    <>
      <BackLink />
      <section className="glass flex flex-wrap items-center gap-5 p-5 sm:gap-6 sm:p-6">
        {s ? <Avatar user={s.user} size={84} helper /> : <Skeleton className="h-[84px] w-[84px] rounded-full" />}
        <div className="flex min-w-[220px] flex-1 flex-col gap-2">
          {s ? (
            <>
              <div className="flex flex-wrap items-center gap-2.5">
                <h1 className="text-2xl font-bold tracking-tight">{s.user.display_name}</h1>
                {s.rank && <span className="rounded-full bg-gold/15 px-2.5 py-0.5 text-xs font-bold text-gold">#{s.rank} this week</span>}
                <ActivityStatus h={s} />
                <DutyBadge onDuty={s.on_duty} loaUntil={s.loa_until} />
                <HotmBadge months={s.helper_of_month} />
              </div>
              <Milestones reached={s.milestones} />
              <p className="tnum text-xs text-muted">@{s.user.name} · {s.user.id}{d?.application?.reviewed_at && ` · helper since ${dateOnly(d.application.reviewed_at)}`}</p>
              <div className="flex flex-wrap gap-1.5">
                {s.games.length === 0 && <span className="text-xs text-muted">No game roles</span>}
                {s.games.map((g) => <span key={g} className="rounded-full bg-white/[0.06] py-0.5 pl-1 pr-2.5 text-xs"><GameTag code={g} size={16} /></span>)}
              </div>
            </>
          ) : <SkeletonRows rows={2} />}
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn" disabled={!s} onClick={toggleDuty}>{s?.on_duty ? 'Set off duty' : 'Set on duty'}</button>
          <button type="button" className="btn" disabled={!s} onClick={() => { setDraftGames(s!.games); setGamesOpen(true); }}><Gamepad2 className="h-4 w-4" />Edit game roles</button>
          <button type="button" className="btn btn-danger" disabled={!s} onClick={() => setRemoveOpen(true)}><UserX className="h-4 w-4" />Remove helper…</button>
        </div>
      </section>

      <section aria-label="Helper metrics" className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 xl:grid-cols-8">
        {d ? kpis.map(([k, v, c]) => (
          <div key={k} className="glass flex flex-col gap-1 rounded-[14px] px-4 py-3">
            <span className="text-[11px] font-medium text-muted">{k}</span>
            <span className={cn('tnum text-xl font-bold', c)}>{v}</span>
          </div>
        )) : Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-[70px] rounded-[14px]" />)}
      </section>

      <div className="flex flex-wrap gap-4">
        <Panel title="Vouches · last 30 days" id="vo-h" className="flex-[2_1_460px]">
          {!d ? <Skeleton className="h-[190px]" /> : d.vouches_over_time.every((x) => !x.count) ? <EmptyState title="No vouches in 30 days" /> : (
            <div className="h-[190px]" role="img" aria-label="Area chart of daily vouches over the last 30 days">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={d.vouches_over_time} margin={{ left: -20, right: 6, top: 8 }}>
                  <defs>
                    <AreaGradient id="vg" color={CHART.blue} />
                  </defs>
                  <CartesianGrid stroke={CHART.grid} vertical={false} />
                  <XAxis dataKey="date" tickFormatter={shortDay} tick={CHART.tick} axisLine={false} tickLine={false} minTickGap={24} />
                  <YAxis tick={CHART.tick} axisLine={false} tickLine={false} allowDecimals={false} />
                  <Tooltip cursor={crosshair} content={<ChartTooltip labelFormatter={shortDay} />} />
                  <Area type="monotone" dataKey="count" name="Vouches" stroke={CHART.blue} strokeWidth={2} fill="url(#vg)" activeDot={activeDot} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>
        <Panel title="Rating distribution" id="rd-h" className="flex-[1_1_280px]" actions={s && <span className="tnum font-bold text-gold">{fmtRating(s.average_rating)} ★</span>}>
          {!d ? <SkeletonRows rows={5} /> : (
            <ul className="flex flex-col gap-3">
              {d.rating_distribution.map((r) => (
                <li key={r.rating} className="flex items-center gap-2.5 text-xs">
                  <span className="tnum w-6 font-semibold text-gold">{r.rating}★</span>
                  <span className="h-2 flex-1 overflow-hidden rounded bg-white/[0.06]"><span className="block h-full rounded bg-gradient-to-r from-gold to-brand-orange" style={{ width: `${(r.count / maxDist) * 100}%` }} /></span>
                  <span className="tnum w-8 text-right text-muted">{r.count}</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      <Panel title="Imported vouches" id="iv-h">
        {s ? <VouchImports helper={s.user} onChanged={st.reload} /> : <SkeletonRows rows={2} />}
      </Panel>

      <Panel title="Recent vouches" id="rv-h">
        {!d ? <Skeleton className="h-[200px]" /> : d.recent_vouches.length === 0 ? <EmptyState title="No vouches yet" /> : (
          <div className="grid gap-3 sm:grid-cols-[repeat(auto-fill,minmax(240px,1fr))]">
            {d.recent_vouches.map((v) => <VouchThumb key={v.id} v={v} onOpen={() => setVouch(v)} />)}
          </div>
        )}
      </Panel>

      <div className="flex flex-wrap items-start gap-4">
        <Panel
          title={histTab === 'active' ? 'Active tickets' : 'Ticket history'}
          id="tk-h"
          className="flex-[1.4_1_420px]"
          actions={
            <div className="flex gap-1">
              <button type="button" className={cn('btn btn-xs', histTab === 'active' && 'border-brand/50 bg-brand/15')} onClick={() => setHistTab('active')}>Active {d && `(${d.active_tickets.length})`}</button>
              <button type="button" className={cn('btn btn-xs', histTab === 'history' && 'border-brand/50 bg-brand/15')} onClick={() => setHistTab('history')}>History</button>
            </div>
          }
        >
          {!d ? <SkeletonRows /> : histTab === 'active' ? <TicketList tickets={d.active_tickets} empty="No active tickets right now." /> : (
            <>
              <TicketList tickets={d.history} empty="No past tickets." />
              {d.history.length > 0 && <Link to={`/tickets?helper_id=${id}`} className="mt-3 block text-center text-xs font-medium text-brand-orange">All tickets by this helper →</Link>}
            </>
          )}
        </Panel>
        <Panel title="Application answers" id="ap-h" className="flex-[1_1_320px]">
          {!d ? <SkeletonRows rows={3} /> : !d.application ? <EmptyState title="No application on file" /> : (
            <dl className="flex flex-col gap-3.5 text-[13px] leading-relaxed">
              {[['Favorite games', d.application.favorite_games], ['Experience', d.application.experience], ['Availability', d.application.availability]].map(([k, v]) => (
                <div key={k}><dt className="text-[11px] text-muted">{k}</dt><dd className="mt-0.5">{v}</dd></div>
              ))}
              <div className="flex gap-6 text-xs text-muted">
                <span>Applied <RelTime unix={d.application.applied_at} /></span>
                {d.application.reviewed_by && <span>Approved by {d.application.reviewed_by.display_name}</span>}
              </div>
            </dl>
          )}
        </Panel>
      </div>

      <VouchModal v={vouch} onClose={() => setVouch(null)} />

      <Modal
        open={gamesOpen}
        onClose={() => setGamesOpen(false)}
        title="Game roles"
        footer={<><button type="button" className="btn" onClick={() => setGamesOpen(false)}>Cancel</button><button type="button" className="btn btn-primary" onClick={saveGames} disabled={saving}>{saving && <Spinner />}Save roles</button></>}
      >
        <p className="mb-3 text-sm text-muted">The helper gets the Discord role for each selected game and can claim its tickets.</p>
        <div className="grid gap-1.5 sm:grid-cols-2">
          {games.map((g) => {
            const on = draftGames.includes(g.code);
            return (
              <label key={g.code} className={cn('flex cursor-pointer items-center gap-3 rounded-xl border px-3 py-2.5 text-sm transition', on ? 'border-brand-orange/50 bg-brand-orange/10' : 'border-white/10 hover:bg-white/[0.04]')}>
                <input type="checkbox" checked={on} onChange={() => setDraftGames((x) => (on ? x.filter((c) => c !== g.code) : [...x, g.code]))} className="accent-[#0A84FF]" />
                <GameTag code={g.code} />
              </label>
            );
          })}
        </div>
      </Modal>
      <ConfirmDialog
        open={removeOpen}
        onClose={() => setRemoveOpen(false)}
        onConfirm={doRemove}
        title={`Remove ${s?.user.display_name ?? 'helper'}?`}
        body="Removes the helper role and every game role. Their active tickets stay assigned until you transfer them."
        reason="required"
        reasonPlaceholder="e.g. Inactive for 30 days"
        confirmLabel="Remove helper"
      />
    </>
  );
}

function BackLink() {
  return <Link to="/helpers" className="inline-flex items-center gap-1.5 self-start text-[13px] text-muted hover:text-white"><ArrowLeft className="h-4 w-4" />Helpers</Link>;
}
