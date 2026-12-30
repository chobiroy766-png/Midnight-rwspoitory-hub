import { useCallback, useEffect, useState } from 'react';
import { Check, Inbox, PencilRuler, Undo2, X } from 'lucide-react';
import { cardStudio, cardSubmissions, vouchTemplate, type CardSubmission } from '../api/client';
import { EmptyState, RelTime, Spinner, UserChip } from '../components/ui/basics';
import { Drawer, Modal } from '../components/ui/overlays';
import { cn } from '../lib/format';
import { useLiveEvent } from '../lib/live';
import { useToast } from '../lib/toast';
import { normalizeTemplate, type Template } from './types';

const STATUS = {
  PENDING: { label: 'Waiting for review', cls: 'bg-[#FF9F0A]/15 text-[#FFC45C]' },
  ACCEPTED: { label: 'Accepted', cls: 'bg-st-open/15 text-st-open' },
  REJECTED: { label: 'Not taken', cls: 'bg-white/[0.08] text-muted' },
} as const;

function StatusPill({ status }: { status: CardSubmission['status'] }) {
  const s = STATUS[status];
  return <span className={cn('rounded-full px-2 py-0.5 text-[11px] font-medium', s.cls)}>{s.label}</span>;
}


export function SubmitDialog({ open, onClose, template, onSent }: { open: boolean; onClose: () => void; template: Template; onSent: () => void }) {
  const toast = useToast();
  const [name, setName] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  const send = async () => {
    setBusy(true);
    try {
      await cardStudio.submit(name, note, template);
      toast.success('Sent to the team', 'You get a DM when they have looked at it.');
      setName(''); setNote('');
      onSent();
      onClose();
    } catch (e) { toast.apiError(e, 'Could not send it'); }
    setBusy(false);
  };

  return (
    <Modal open={open} onClose={onClose} title="Send your design to the team" size="sm"
      footer={<>
        <button type="button" className="btn btn-sm" onClick={onClose}>Cancel</button>
        <button type="button" className="btn btn-primary btn-sm" disabled={busy || name.trim().length < 2} onClick={() => void send()}>
          {busy ? <Spinner className="h-3.5 w-3.5" /> : <PencilRuler className="h-4 w-4" />} Send
        </button>
      </>}>
      <label className="block text-[13px] font-medium" htmlFor="sub-name">Name</label>
      <input id="sub-name" autoFocus className="input mt-1.5 w-full" maxLength={60} placeholder="For example Night Gold" value={name} onChange={(e) => setName(e.target.value)} />
      <label className="mt-4 block text-[13px] font-medium" htmlFor="sub-note">Note for the team <span className="font-normal text-muted">(optional)</span></label>
      <textarea id="sub-note" className="input mt-1.5 w-full" rows={3} maxLength={500} placeholder="What's the idea behind it?" value={note} onChange={(e) => setNote(e.target.value)} />
      <p className="mt-3 text-[12px] text-muted">The team sees exactly what is on your canvas now. If they like it, it goes into the design library and can become the server's card.</p>
    </Modal>
  );
}

export function MySubmissions({ open, onClose, onOpen }: { open: boolean; onClose: () => void; onOpen?: () => void }) {
  const toast = useToast();
  const [data, setData] = useState<{ submissions: CardSubmission[]; max_pending: number } | null>(null);
  const load = useCallback(() => { cardStudio.mine().then(setData, (e) => toast.apiError(e, 'Could not load your designs')); }, [toast]);
  useEffect(() => { if (open) { load(); onOpen?.(); } }, [open]);

  const withdraw = async (id: number) => {
    try { await cardStudio.withdraw(id); load(); } catch (e) { toast.apiError(e, 'Could not take it back'); }
  };

  return (
    <Modal open={open} onClose={onClose} title="Designs you sent" size="md">
      {!data ? <div className="grid h-24 place-items-center"><Spinner /></div> : data.submissions.length === 0 ? (
        <EmptyState icon={<Inbox className="h-5 w-5" />} title="Nothing sent yet" body="Build a card, then press “Send to team”." />
      ) : (
        <ul className="flex flex-col gap-2">
          {data.submissions.map((s) => (
            <li key={s.id} className="rounded-xl border border-white/[0.07] bg-white/[0.03] px-3 py-2.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="flex-1 text-[13px] font-medium">{s.name}</span>
                <StatusPill status={s.status} />
                {s.status === 'PENDING' && <button type="button" className="btn btn-ghost btn-sm" onClick={() => void withdraw(s.id)}><Undo2 className="h-3.5 w-3.5" /> Take back</button>}
              </div>
              <div className="mt-0.5 text-[11px] text-muted">Sent <RelTime unix={s.created_at} />{s.reviewed_at && <> · reviewed <RelTime unix={s.reviewed_at} /></>}</div>
              {s.review_note && <p className="mt-1.5 text-[12px] text-white/80">“{s.review_note}”</p>}
            </li>
          ))}
        </ul>
      )}
      {data && <p className="mt-3 text-[12px] text-muted">You can have {data.max_pending} designs waiting at once.</p>}
    </Modal>
  );
}


export function useSubmissionCount() {
  const [pending, setPending] = useState(0);
  const refresh = useCallback(() => { cardSubmissions.list('PENDING').then((r) => setPending(r.pending), () => {}); }, []);
  useEffect(() => { refresh(); }, [refresh]);
  useLiveEvent('card_submission.updated', refresh);
  return { pending, refresh };
}

export function SubmissionsDrawer({ open, onClose, onLoad, onChanged }: {
  open: boolean; onClose: () => void; onLoad: (t: Template, name: string) => void; onChanged: () => void;
}) {
  const toast = useToast();
  const [tab, setTab] = useState<'PENDING' | 'ALL'>('PENDING');
  const [items, setItems] = useState<CardSubmission[] | null>(null);
  const [active, setActive] = useState<{ sub: CardSubmission; url?: string; error?: string } | null>(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState('');

  const load = useCallback(() => {
    cardSubmissions.list(tab).then((r) => setItems(r.submissions), (e) => toast.apiError(e, 'Could not load the designs'));
  }, [tab, toast]);
  useEffect(() => { if (open) load(); }, [open, load]);
  useLiveEvent('card_submission.updated', () => { if (open) load(); });
  useEffect(() => () => { if (active?.url) URL.revokeObjectURL(active.url); }, [active?.url]);

  const openOne = async (s: CardSubmission) => {
    setNote('');
    setActive({ sub: s });
    try {
      const full = await cardSubmissions.get(s.id);
      setActive({ sub: full });
      const url = await vouchTemplate.preview(normalizeTemplate(full.template!));
      setActive((a) => (a && a.sub.id === s.id ? { ...a, url } : a));
    } catch (e) { setActive((a) => (a ? { ...a, error: (e as Error).message } : a)); }
  };

  const review = async (accept: boolean) => {
    if (!active) return;
    setBusy(accept ? 'accept' : 'reject');
    try {
      await cardSubmissions.review(active.sub.id, accept, note);
      toast.success(accept ? 'Accepted' : 'Passed on it', accept ? 'It is in Templates → Saved designs now. The helper got a DM.' : 'The helper got a DM.');
      setActive(null);
      load();
      onChanged();
    } catch (e) { toast.apiError(e, 'Could not save the review'); }
    setBusy('');
  };

  return (
    <Drawer open={open} onClose={onClose} label="Card designs from helpers" width="max-w-2xl">
      <div className="flex h-full flex-col">
        <header className="flex items-center gap-3 border-b border-white/[0.07] px-5 py-4">
          <h2 className="flex-1 text-base font-semibold">Card designs from helpers</h2>
          <div className="flex gap-1">
            {(['PENDING', 'ALL'] as const).map((t) => (
              <button key={t} type="button" onClick={() => { setTab(t); setActive(null); }}
                className={cn('rounded-lg px-3 py-1.5 text-[13px]', tab === t ? 'bg-white/[0.1] text-white' : 'text-muted hover:text-white')}>{t === 'PENDING' ? 'Waiting' : 'All'}</button>
            ))}
          </div>
          <button type="button" className="btn btn-ghost btn-icon btn-sm" onClick={onClose} aria-label="Close"><X className="h-4 w-4" /></button>
        </header>
        <div className="flex-1 overflow-y-auto px-5 py-4">
          {active ? (
            <div>
              <button type="button" className="btn btn-ghost btn-sm -ml-2" onClick={() => setActive(null)}>← All designs</button>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <h3 className="flex-1 text-[15px] font-semibold">{active.sub.name}</h3>
                <StatusPill status={active.sub.status} />
              </div>
              <div className="mt-1.5 flex items-center gap-2 text-[12px] text-muted"><UserChip user={active.sub.user} helper size={20} /> · <RelTime unix={active.sub.created_at} /></div>
              {active.sub.note && <p className="mt-3 rounded-xl bg-white/[0.04] px-3 py-2 text-[13px]">{active.sub.note}</p>}
              <div className="mt-3 grid min-h-[160px] place-items-center overflow-hidden rounded-xl bg-black/30 ring-1 ring-white/10">
                {active.url ? <img src={active.url} alt={`Preview of ${active.sub.name}`} className="w-full" /> : active.error ? <p className="p-4 text-sm text-danger-soft">{active.error}</p> : <Spinner />}
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                <button type="button" className="btn btn-sm" disabled={!active.sub.template}
                  onClick={() => { if (active.sub.template) { onLoad(normalizeTemplate(active.sub.template), active.sub.name); onClose(); } }}>
                  <PencilRuler className="h-4 w-4" /> Open in editor
                </button>
              </div>
              {active.sub.status === 'PENDING' ? (
                <div className="mt-5 border-t border-white/[0.07] pt-4">
                  <label className="block text-[13px] font-medium" htmlFor="rev-note">Message to the helper <span className="font-normal text-muted">(optional, sent by DM)</span></label>
                  <textarea id="rev-note" className="input mt-1.5 w-full" rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)}
                    placeholder="Love the colors! / Text is too small to read in Discord" />
                  <div className="mt-3 flex flex-wrap justify-end gap-2">
                    <button type="button" className="btn btn-sm btn-danger" disabled={!!busy} onClick={() => void review(false)}>{busy === 'reject' ? <Spinner className="h-3.5 w-3.5" /> : <X className="h-4 w-4" />} Pass</button>
                    <button type="button" className="btn btn-primary btn-sm" disabled={!!busy} onClick={() => void review(true)}>{busy === 'accept' ? <Spinner className="h-3.5 w-3.5" /> : <Check className="h-4 w-4" />} Accept into library</button>
                  </div>
                </div>
              ) : active.sub.review_note && <p className="mt-4 text-[12px] text-muted">Review note: “{active.sub.review_note}”</p>}
            </div>
          ) : !items ? <div className="grid h-32 place-items-center"><Spinner /></div> : items.length === 0 ? (
            <EmptyState icon={<Inbox className="h-5 w-5" />} title={tab === 'PENDING' ? 'Nothing waiting' : 'No designs yet'}
              body="Helpers send designs from the Card studio tab in the community hub." />
          ) : (
            <ul className="flex flex-col gap-2">
              {items.map((s) => (
                <li key={s.id}>
                  <button type="button" onClick={() => void openOne(s)} className="flex w-full items-center gap-3 rounded-xl border border-white/[0.07] bg-white/[0.03] px-3 py-2.5 text-left hover:bg-white/[0.06]">
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-[13px] font-medium">{s.name}</div>
                      <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-muted"><UserChip user={s.user} helper size={16} /> · <RelTime unix={s.created_at} /> · {s.layers} layers</div>
                    </div>
                    <StatusPill status={s.status} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </Drawer>
  );
}
