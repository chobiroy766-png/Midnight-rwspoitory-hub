import { useState } from 'react';
import { ExternalLink, StickyNote, Trash2 } from 'lucide-react';
import { addUserNote, deleteUserNote } from '../api/client';
import type { RobloxLink, Snowflake, UserNote } from '../api/types';
import { Avatar, RelTime, Spinner } from './ui/basics';
import { useToast } from '../lib/toast';

export function RobloxChip({ r }: { r: RobloxLink | null | undefined }) {
  if (!r) return <span className="text-muted">Not linked</span>;
  return (
    <a href={r.profile_url} target="_blank" rel="noreferrer" className="inline-flex min-w-0 items-center gap-1.5 hover:underline" title={`Roblox ID ${r.id}`}>
      {r.avatar_url ? <img src={r.avatar_url} alt="" className="h-5 w-5 rounded-md bg-white/10" /> : null}
      <span className="truncate">{r.username}</span>
      {r.display_name !== r.username && <span className="truncate text-muted">({r.display_name})</span>}
      <ExternalLink className="h-3 w-3 shrink-0 text-muted" />
    </a>
  );
}

export function CustomerNotes({ userId, notes, onChange, compact = false }: { userId: Snowflake; notes: UserNote[]; onChange: (n: UserNote[]) => void; compact?: boolean }) {
  const toast = useToast();
  const [text, setText] = useState('');
  const [busy, setBusy] = useState<number | 'add' | null>(null);
  const add = async () => {
    if (!text.trim()) return;
    setBusy('add');
    try {
      onChange(await addUserNote(userId, text.trim()));
      setText('');
    } catch (e) {
      toast.apiError(e, 'Could not save the note');
    } finally {
      setBusy(null);
    }
  };
  const remove = async (n: UserNote) => {
    setBusy(n.id);
    try {
      onChange(await deleteUserNote(userId, n.id));
    } catch (e) {
      toast.apiError(e, 'Could not delete the note');
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className="flex flex-col gap-2.5">
      {notes.length === 0 && !compact && (
        <p className="flex items-center gap-2 text-xs text-muted"><StickyNote className="h-3.5 w-3.5" />No notes yet. Helpers see notes when they claim this customer’s ticket.</p>
      )}
      {notes.map((n) => (
        <div key={n.id} className="group flex items-start gap-2 rounded-xl border border-st-progress/20 bg-st-progress/[0.06] px-3 py-2.5 text-[13px]">
          <div className="min-w-0 flex-1">
            <p className="whitespace-pre-wrap leading-relaxed">{n.body}</p>
            <p className="mt-1.5 flex items-center gap-1.5 text-[11px] text-muted"><Avatar user={n.author} size={16} />{n.author?.display_name ?? 'Unknown'} · <RelTime unix={n.created_at} /></p>
          </div>
          <button type="button" className="btn btn-xs opacity-60 group-hover:opacity-100" onClick={() => remove(n)} disabled={busy === n.id} aria-label="Delete note">
            {busy === n.id ? <Spinner className="h-3 w-3" /> : <Trash2 className="h-3 w-3" />}
          </button>
        </div>
      ))}
      <form onSubmit={(e) => { e.preventDefault(); add(); }} className="flex flex-col gap-2">
        <label htmlFor={`cn-${userId}`} className="sr-only">Add a note about this customer</label>
        <textarea id={`cn-${userId}`} rows={2} maxLength={500} className="input" placeholder="e.g. Prefers evening carries, speaks German" value={text} onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); add(); } }} />
        <button type="submit" className="btn btn-sm self-end" disabled={!text.trim() || busy === 'add'}>{busy === 'add' ? <Spinner /> : <StickyNote className="h-3.5 w-3.5" />}Add note</button>
      </form>
    </div>
  );
}
