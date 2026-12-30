import { useState } from 'react';
import { CalendarClock, Send } from 'lucide-react';
import { portal } from '../api/client';
import type { LoaEntry } from '../api/types';
import { Panel, Spinner } from '../components/ui/basics';
import { ConfirmDialog } from '../components/ui/overlays';
import { LoaStateBadge } from '../pages/Loa';
import { dateOnly } from '../lib/format';
import { useToast } from '../lib/toast';

export function LoaCard({ loa, history, onChange }: { loa: LoaEntry | null; history: LoaEntry[]; onChange: () => void }) {
  const toast = useToast();
  const [days, setDays] = useState(3);
  const [startsIn, setStartsIn] = useState(0);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [ending, setEnding] = useState(false);
  const valid = days >= 1 && reason.trim().length >= 3;

  const send = async () => {
    if (!valid || busy) return;
    setBusy(true);
    try {
      const row = await portal.requestLoa({ days, starts_in: startsIn, reason: reason.trim() });
      toast.success(row.state === 'pending' ? 'Request sent' : 'LOA set', row.state === 'pending' ? 'You’ll get a DM when an admin answers.' : 'Enjoy your break!');
      setReason('');
      onChange();
    } catch (e) {
      toast.apiError(e, 'Could not send the request');
    } finally {
      setBusy(false);
    }
  };
  const end = async () => {
    try {
      const row = await portal.endLoa(loa!.id);
      toast.success(row.status === 'cancelled' ? 'Request taken back' : 'Welcome back!');
      onChange();
    } catch (e) {
      toast.apiError(e, 'Could not end it');
      throw e;
    }
  };

  return (
    <Panel title="LOA" id="loa" actions={<span className="text-xs text-muted">Same as /loa in Discord</span>}>
      {loa ? (
        <div className="flex flex-wrap items-center gap-4">
          <span className="icon-tile h-11 w-11" style={{ background: 'rgba(90,184,255,0.14)', color: '#8CCBFF' }}><CalendarClock className="h-5 w-5" /></span>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2"><p className="font-semibold">{dateOnly(loa.start_at)} – {dateOnly(loa.end_at)}</p><LoaStateBadge state={loa.state} /></div>
            <p className="text-xs text-muted">{loa.reason}</p>
          </div>
          <button type="button" className="btn btn-sm" onClick={() => setEnding(true)}>
            {loa.state === 'active' ? 'I’m back, end LOA' : 'Take back'}
          </button>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <p className="text-sm text-[#C5CCDB]">Need a break? Ask for a LOA here. While you’re away you don’t count as available and can’t claim tickets.</p>
          <div className="grid gap-3 sm:grid-cols-[110px_140px_1fr_auto] sm:items-end">
            <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Days
              <input type="number" min={1} max={365} className="input tnum" value={days} onChange={(e) => setDays(Number(e.target.value))} />
            </label>
            <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Starts in (days)
              <input type="number" min={0} max={60} className="input tnum" value={startsIn} onChange={(e) => setStartsIn(Number(e.target.value))} />
            </label>
            <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Reason
              <input className="input" maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Exams, holiday" />
            </label>
            <button type="button" className="btn btn-primary" onClick={send} disabled={!valid || busy}>{busy ? <Spinner /> : <Send className="h-4 w-4" />}Request</button>
          </div>
        </div>
      )}
      {history.filter((h) => h.id !== loa?.id).length > 0 && (
        <ul className="mt-4 flex flex-col gap-1.5 border-t border-white/[0.06] pt-3">
          {history.filter((h) => h.id !== loa?.id).slice(0, 4).map((h) => (
            <li key={h.id} className="flex flex-wrap items-center gap-2 text-xs text-muted">
              <span className="tnum">{dateOnly(h.start_at)} – {dateOnly(h.end_at)}</span><LoaStateBadge state={h.state} /><span className="truncate">{h.reason}</span>
            </li>
          ))}
        </ul>
      )}
      <ConfirmDialog open={ending} onClose={() => setEnding(false)} onConfirm={end}
        title={loa?.state === 'active' ? 'End your LOA now?' : 'Take back your LOA?'} body="You count as available again right away." confirmLabel="Yes" danger={false} />
    </Panel>
  );
}
