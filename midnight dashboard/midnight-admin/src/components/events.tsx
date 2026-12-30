import type { TicketEvent, TicketEventType, UserRef } from '../api/types';

export const EVENT_META: Record<TicketEventType, { verb: string; color: string }> = {
  opened: { verb: 'opened', color: '#5ED39B' },
  claimed: { verb: 'claimed', color: '#E9C86A' },
  unclaimed: { verb: 'unclaimed', color: '#9AA3B8' },
  transferred: { verb: 'transferred', color: '#64D2FF' },
  finished: { verb: 'finished', color: '#7E8CF4' },
  closed: { verb: 'closed', color: '#8E939B' },
  auto_warned: { verb: 'warned about auto-close on', color: '#E9C86A' },
  auto_closed: { verb: 'auto-closed', color: '#8E939B' },
  admin_called: { verb: 'called an admin on', color: '#FF453A' },
  admin_call_resolved: { verb: 'resolved the admin call on', color: '#5ED39B' },
  note: { verb: 'added a note to', color: '#9AA3B8' },
  vouched: { verb: 'vouched for', color: '#FFC42E' },
  transcript_failed: { verb: 'could not save the transcript of', color: '#FF453A' },
  link_set: { verb: 'saved the private join link of', color: '#5ED39B' },
  link_viewed: { verb: 'opened the join link of', color: '#64D2FF' },
  link_denied: { verb: 'was blocked from the join link of', color: '#FF453A' },
  link_blocked: { verb: 'posted a server link that was removed from', color: '#FF9F0A' },
};

export const eventMeta = (type: string) => EVENT_META[type as TicketEventType] ?? { verb: type.replace(/_/g, ' ') + ' on', color: '#9AA3B8' };

const asUser = (v: unknown): UserRef | null => (v && typeof v === 'object' && 'id' in (v as object) ? (v as UserRef) : null);

export function eventDetail(e: TicketEvent): string | null {
  const d = e.data ?? {};
  switch (e.type) {
    case 'opened':
      return [d.runs ? `${d.runs} run${Number(d.runs) > 1 ? 's' : ''}` : null, d.booster ? 'booster' : null].filter(Boolean).join(' · ') || null;
    case 'claimed': {
      const by = asUser(d.by);
      return by ? `assigned by ${by.display_name}` : null;
    }
    case 'transferred': {
      const from = asUser(d.from), to = asUser(d.to);
      return `from ${from?.display_name ?? 'unknown'} to ${to?.display_name ?? 'unknown'}`;
    }
    case 'unclaimed': {
      const h = asUser(d.helper);
      return h ? `was ${h.display_name}` : null;
    }
    case 'closed':
    case 'auto_closed':
    case 'admin_called':
      return d.reason ? `“${String(d.reason)}”` : null;
    case 'auto_warned':
      return d.hours_left ? `closes in ${String(d.hours_left)}h` : null;
    case 'admin_call_resolved':
      return d.note ? `“${String(d.note)}”` : null;
    case 'link_set':
      return [d.replaced ? 'replaced the old link' : null, d.via === 'chat' ? 'hidden from the chat' : 'added with the button'].filter(Boolean).join(' · ');
    case 'note':
      return d.text ? `“${String(d.text)}”` : null;
    case 'vouched':
      return d.rating ? `${'★'.repeat(Number(d.rating))}${d.comment ? ` “${String(d.comment)}”` : ''}` : null;
    default:
      return null;
  }
}

export function actorName(e: TicketEvent) {
  return e.actor?.display_name ?? 'Midnight Bot';
}
