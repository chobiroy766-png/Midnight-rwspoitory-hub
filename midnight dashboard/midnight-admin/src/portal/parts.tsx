import { useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { ExternalLink, type LucideIcon } from 'lucide-react';
import type { PortalTicket, PublicHelper, Rating, Vouch } from '../api/types';
import { Avatar, BoosterBadge, PriorityBadge, CardImage, GameIcon, GameTag, RelTime, StatCard, Stars, StatusBadge } from '../components/ui/basics';
import { Modal } from '../components/ui/overlays';
import { fmtNum, fmtRating } from '../lib/format';

export function usePoll(fn: () => void, ms: number) {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    const tick = () => document.visibilityState === 'visible' && ref.current();
    const t = setInterval(tick, ms);
    document.addEventListener('visibilitychange', tick);
    return () => {
      clearInterval(t);
      document.removeEventListener('visibilitychange', tick);
    };
  }, [ms]);
}

export function StatTile({ label, value, sub, icon, color }: { label: string; value: React.ReactNode; sub?: React.ReactNode; icon: LucideIcon; color?: string }) {
  return <StatCard label={label} value={value} sub={sub} icon={icon} color={color} />;
}

export function VouchTile({ v, onOpen, showHelper = true }: { v: Vouch; onOpen: () => void; showHelper?: boolean }) {
  return (
    <button type="button" onClick={onOpen} className="glass group flex flex-col overflow-hidden text-left">
      <span className="relative block overflow-hidden">
        <CardImage src={v.card_url} className="aspect-[5/2] w-full transition duration-300 group-hover:scale-[1.03] group-hover:brightness-110" />
        <span aria-hidden="true" className="absolute inset-x-0 bottom-0 h-10 bg-gradient-to-t from-black/40 to-transparent" />
      </span>
      <div className="flex flex-col gap-1.5 p-3">
        <div className="flex items-center gap-2"><Stars rating={v.rating} size={12} /><RelTime unix={v.created_at} className="ml-auto text-[11px] text-muted" /></div>
        <p className="line-clamp-2 min-h-[2.4em] text-xs text-[#C5CCDB]">{v.comment ? `“${v.comment}”` : <span className="text-muted">No comment</span>}</p>
        <p className="truncate text-[11px] text-muted">{showHelper ? <>for <span className="text-white">{v.helper.display_name}</span> · </> : ''}by {v.customer.display_name}</p>
      </div>
    </button>
  );
}

export function VouchDialog({ v, onClose }: { v: Vouch | null; onClose: () => void }) {
  return (
    <Modal open={!!v} onClose={onClose} title={v ? `Vouch #${v.id}` : ''} size="lg">
      {v && (
        <div className="flex flex-col gap-4">
          <CardImage src={v.card_url} alt={`Vouch card, ${v.rating} stars`} lazy={false} className="aspect-[12/5] w-full rounded-xl border border-white/10" />
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
            <Stars rating={v.rating} size={16} />
            <GameTag code={v.game} />
            <span className="text-muted">Helper <Link className="text-white hover:underline" to={`/helpers/${v.helper.id}`} onClick={onClose}>{v.helper.display_name}</Link></span>
            <span className="text-muted">Customer <span className="text-white">{v.customer.display_name}</span></span>
            <RelTime unix={v.created_at} className="text-muted" />
          </div>
          {v.comment && <p className="text-[15px] leading-relaxed">“{v.comment}”</p>}
        </div>
      )}
    </Modal>
  );
}

export function RatingBars({ dist }: { dist: { rating: Rating; count: number }[] }) {
  const max = Math.max(1, ...dist.map((r) => r.count));
  return (
    <ul className="flex flex-col gap-3">
      {[...dist].reverse().map((r) => (
        <li key={r.rating} className="flex items-center gap-2.5 text-xs">
          <span className="tnum w-6 font-semibold text-gold">{r.rating}★</span>
          <span className="h-2 flex-1 overflow-hidden rounded bg-white/[0.06]"><span className="block h-full rounded bg-gradient-to-r from-gold to-brand-orange" style={{ width: `${(r.count / max) * 100}%` }} /></span>
          <span className="tnum w-8 text-right text-muted">{r.count}</span>
        </li>
      ))}
    </ul>
  );
}

export function HelperRow({ h, place, vouches, rating }: { h: PublicHelper; place: number; vouches: number; rating: number | null }) {
  return (
    <Link to={`/helpers/${h.user.id}`} className="flex items-center gap-3 px-4 py-2.5 hover:bg-white/[0.03]">
      <span className="tnum w-6 text-sm font-semibold text-muted">{place}</span>
      <Avatar user={h.user} size={30} helper />
      <span className="min-w-0 flex-1 truncate text-sm font-medium">{h.user.display_name}</span>
      <span className="hidden gap-1 sm:flex">{h.games.map((g) => <GameIcon key={g} code={g} size={14} />)}</span>
      <span className="tnum w-20 text-right text-sm font-semibold">{fmtNum(vouches)} <span className="text-[11px] font-normal text-muted">vouches</span></span>
      <span className="tnum w-12 text-right text-xs text-gold">{fmtRating(rating)}★</span>
    </Link>
  );
}

export function TicketLine({ t, who, actions }: { t: PortalTicket; who: 'helper' | 'customer'; actions?: React.ReactNode }) {
  const person = who === 'helper' ? t.helper : t.customer;
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3">
      <span className="tnum w-14 text-sm font-semibold text-muted">#{t.id}</span>
      <GameTag code={t.game} className="min-w-[150px] flex-1 text-sm" />
      <span className="tnum text-xs text-muted">{t.runs} run{t.runs === 1 ? '' : 's'}</span>
      <PriorityBadge until={t.priority_until} />{t.is_booster && <BoosterBadge />}
      <StatusBadge status={t.closed_at && t.status !== 'COMPLETED' ? 'CLOSED' : t.status} />
      <span className="flex min-w-[120px] items-center gap-2 text-xs text-muted">
        {person ? <><Avatar user={person} size={20} helper={who === 'helper'} /><span className="truncate text-white">{person.display_name}</span></> : <span>No helper yet</span>}
        {who === 'customer' && t.roblox && (
          <a href={t.roblox.profile_url} target="_blank" rel="noreferrer" className="truncate rounded bg-st-open/10 px-1.5 py-0.5 text-[11px] font-medium text-st-open hover:underline" title="Roblox profile">{t.roblox.username}</a>
        )}
      </span>
      <RelTime unix={t.created_at} className="w-20 text-right text-xs text-muted" />
      {actions}
      {t.discord_url && (
        <a href={t.discord_url} target="_blank" rel="noreferrer" className="btn btn-xs" aria-label={`Open ticket ${t.id} in Discord`}>
          Discord <ExternalLink className="h-3 w-3" />
        </a>
      )}
      {t.notes && <p className="w-full whitespace-pre-wrap break-words rounded-lg bg-white/[0.04] px-3 py-2 text-xs text-[#C5CCDB]">{t.notes}</p>}
    </li>
  );
}
