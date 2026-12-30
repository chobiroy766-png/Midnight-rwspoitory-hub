import { useState } from 'react';
import { History, Plus, Trash2, X } from 'lucide-react';
import { addImport, deleteImport, getImports } from '../api/client';
import type { ImportedVouch, Rating, UserRef } from '../api/types';
import { Avatar, EmptyState, GameTag, RelTime, SkeletonRows, Spinner, Stars } from './ui/basics';
import { ConfirmDialog } from './ui/overlays';
import { UserSearch } from './ui/pickers';
import { cn } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useGames } from '../lib/games';
import { useToast } from '../lib/toast';

function ImportList({ helperId, nonce, onChanged }: { helperId: string; nonce: number; onChanged?: () => void }) {
  const st = useApi(() => getImports(helperId), [helperId, nonce]);
  const toast = useToast();
  const [del, setDel] = useState<ImportedVouch | null>(null);
  const remove = async (row: ImportedVouch) => {
    try {
      await deleteImport(row.id);
      st.setData((l) => (l ?? []).filter((x) => x.id !== row.id));
      toast.success('Import removed', `${row.amount} vouches were taken off.`);
      onChanged?.();
    } catch (e) {
      toast.apiError(e, 'Could not remove import');
      throw e;
    }
  };
  if (!st.data) return <SkeletonRows rows={2} />;
  if (st.data.length === 0) return <EmptyState icon={<History className="h-5 w-5" />} title="No imported vouches" body="Vouches from the old bot show up here once added." className="py-6" />;
  const total = st.data.reduce((n, r) => n + r.amount, 0);
  return (
    <>
      <p className="mb-2 text-xs text-muted"><b className="tnum text-white">{total}</b> imported vouches in {st.data.length} import{st.data.length === 1 ? '' : 's'}</p>
      <ul className="flex flex-col divide-y divide-white/[0.06] overflow-hidden rounded-xl border border-white/[0.07]">
        {st.data.map((r) => (
          <li key={r.id} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 bg-black/10 px-3.5 py-2.5 text-sm">
            <span className="tnum w-10 text-xs text-muted">#{r.id}</span>
            <span className="tnum font-semibold">{r.amount}×</span>
            <Stars rating={r.rating} size={12} />
            {r.game && <GameTag code={r.game} short size={16} className="text-xs" />}
            <span className="min-w-0 flex-1 truncate text-xs text-[#C5CCDB]">{r.note ?? ''}</span>
            <span className="flex items-center gap-1.5 text-[11px] text-muted">{r.added_by && <Avatar user={r.added_by} size={18} />}<RelTime unix={r.created_at} /></span>
            <button type="button" className="btn btn-xs btn-danger" onClick={() => setDel(r)} aria-label={`Remove import ${r.id}`}><Trash2 className="h-3 w-3" /></button>
          </li>
        ))}
      </ul>
      <ConfirmDialog
        open={!!del}
        onClose={() => setDel(null)}
        onConfirm={() => remove(del!)}
        title={`Remove import #${del?.id ?? ''}?`}
        body={del && <>{del.amount} vouches are taken off this helper’s total, average and rank. This is recorded in the audit log.</>}
        confirmLabel="Remove import"
      />
    </>
  );
}

export function VouchImports({ helper: fixed, onChanged }: { helper?: UserRef; onChanged?: () => void }) {
  const { games } = useGames();
  const toast = useToast();
  const [picked, setPicked] = useState<UserRef | null>(null);
  const [amount, setAmount] = useState(10);
  const [rating, setRating] = useState<Rating>(5);
  const [game, setGame] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [nonce, setNonce] = useState(0);
  const helper = fixed ?? picked;
  const valid = !!helper && Number.isInteger(amount) && amount >= 1 && amount <= 100;

  const submit = async () => {
    if (!valid || busy) return;
    setBusy(true);
    try {
      const res = await addImport(helper!.id, { amount, rating, game: game || null, note: note.trim() || null });
      toast.success(`${amount} vouches added`, `${helper!.display_name} now has ${res.summary.vouches.total} vouches.`);
      setNote('');
      setNonce((n) => n + 1);
      onChanged?.();
    } catch (e) {
      toast.apiError(e, 'Could not add vouches');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      {!fixed && (
        picked ? (
          <div className="flex items-center gap-3 rounded-xl border border-white/[0.08] bg-black/15 px-3 py-2">
            <Avatar user={picked} size={30} helper />
            <span className="flex-1 text-sm font-medium">{picked.display_name} <span className="text-xs text-muted">@{picked.name}</span></span>
            <button type="button" className="btn btn-ghost btn-icon btn-sm" onClick={() => setPicked(null)} aria-label="Pick another helper"><X className="h-4 w-4" /></button>
          </div>
        ) : <UserSearch onPick={setPicked} placeholder="Search the helper by name or ID…" />
      )}
      <div className={cn('grid gap-3 sm:grid-cols-[110px_150px_1fr]', !helper && 'pointer-events-none opacity-50')}>
        <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Amount
          <input type="number" min={1} max={100} className="input tnum" value={Number.isNaN(amount) ? '' : amount} onChange={(e) => setAmount(e.target.value === '' ? NaN : Number(e.target.value))} />
        </label>
        <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Rating
          <select className="input" value={rating} onChange={(e) => setRating(Number(e.target.value) as Rating)}>
            {[5, 4, 3, 2, 1].map((r) => <option key={r} value={r}>{'★'.repeat(r)} {r}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Game (optional)
          <select className="input" value={game} onChange={(e) => setGame(e.target.value)}>
            <option value="">Any game</option>
            {games.map((g) => <option key={g.code} value={g.code}>{g.name}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB] sm:col-span-3">Note (optional)
          <input className="input" maxLength={200} placeholder="e.g. Vouches from the old bot" value={note} onChange={(e) => setNote(e.target.value)} />
        </label>
      </div>
      <div className="flex items-center gap-3">
        <button type="button" className="btn btn-primary" onClick={submit} disabled={!valid || busy}>{busy ? <Spinner /> : <Plus className="h-4 w-4" />}Add {Number.isNaN(amount) ? '' : amount} vouches</button>
        <span className="text-[11px] text-muted">Up to 100 per import. They count toward total, average and all-time rank, not toward today or this week.</span>
      </div>
      {helper && <ImportList helperId={helper.id} nonce={nonce} onChanged={onChanged} />}
    </div>
  );
}
