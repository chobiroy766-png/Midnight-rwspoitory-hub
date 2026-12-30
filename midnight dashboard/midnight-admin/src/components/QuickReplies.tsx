import { useState } from 'react';
import { MessageSquareText, Pencil, Plus, Trash2 } from 'lucide-react';
import { deleteQuickReply, getQuickReplies, saveQuickReply } from '../api/client';
import type { QuickReply } from '../api/types';
import { EmptyState, ErrorState, SkeletonRows, Spinner } from './ui/basics';
import { ConfirmDialog, Modal } from './ui/overlays';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';

const PLACEHOLDERS = ['{customer}', '{helper}', '{game}', '{runs}', '{ticket}'];

function Editor({ reply, onClose, onSaved }: { reply: Partial<QuickReply> | null; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [name, setName] = useState(reply?.name ?? '');
  const [body, setBody] = useState(reply?.body ?? '');
  const [saving, setSaving] = useState(false);
  const slug = name.trim().toLowerCase().replace(/\s+/g, '-');
  const valid = /^[a-z0-9][a-z0-9_-]{0,31}$/.test(slug) && body.trim().length > 0;
  const save = async () => {
    setSaving(true);
    try {
      await saveQuickReply({ id: reply?.id, name: slug, body });
      toast.success(reply?.id ? 'Quick reply saved' : 'Quick reply added', `Helpers use it with /reply ${slug}`);
      onSaved();
      onClose();
    } catch (e) {
      toast.apiError(e, 'Could not save');
    } finally {
      setSaving(false);
    }
  };
  const insert = (p: string) => setBody((b) => `${b}${b && !b.endsWith(' ') ? ' ' : ''}${p}`);
  return (
    <Modal open={!!reply} onClose={onClose} title={reply?.id ? 'Edit quick reply' : 'New quick reply'}
      footer={<><button type="button" className="btn" onClick={onClose}>Cancel</button><button type="button" className="btn btn-primary" disabled={!valid || saving} onClick={save}>{saving && <Spinner />}Save</button></>}>
      <div className="flex flex-col gap-4">
        <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Name
          <div className="flex items-center gap-2">
            <span className="text-sm text-muted">/reply</span>
            <input className="input flex-1" maxLength={32} value={name} onChange={(e) => setName(e.target.value)} placeholder="join-ps" autoFocus />
          </div>
          <span className="text-[11px] font-normal text-muted">Letters, numbers, - and _. Spaces become -.</span>
        </label>
        <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Text
          <textarea className="input min-h-[140px] resize-y" maxLength={1800} value={body} onChange={(e) => setBody(e.target.value)}
            placeholder="Hey {customer}! I'm {helper}, I'll carry you in {game}. Add me on Roblox and join my private server." />
          <span className="tnum self-end text-[10px] text-muted">{body.length} / 1800</span>
        </label>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] text-muted">Insert:</span>
          {PLACEHOLDERS.map((p) => <button key={p} type="button" className="btn btn-xs" onClick={() => insert(p)}>{p}</button>)}
        </div>
      </div>
    </Modal>
  );
}

export function QuickReplies() {
  const st = useApi(getQuickReplies, []);
  const toast = useToast();
  const [editing, setEditing] = useState<Partial<QuickReply> | null>(null);
  const [removing, setRemoving] = useState<QuickReply | null>(null);
  const remove = async () => {
    try {
      await deleteQuickReply(removing!.id);
      toast.success('Quick reply deleted');
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not delete');
      throw e;
    }
  };
  if (st.error && !st.data) return <ErrorState compact error={st.error} onRetry={st.reload} />;
  return (
    <div className="flex flex-col gap-3">
      {!st.data ? <SkeletonRows rows={2} /> : st.data.length === 0 ? (
        <EmptyState icon={<MessageSquareText className="h-5 w-5" />} title="No quick replies yet" body="Save messages helpers send all the time, like how to join the private server." className="py-6" />
      ) : (
        <ul className="flex flex-col divide-y divide-white/[0.06] overflow-hidden rounded-xl border border-white/[0.07]">
          {st.data.map((r) => (
            <li key={r.id} className="flex items-start gap-3 px-3.5 py-3">
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2"><code className="text-[13px] font-semibold text-white">/reply {r.name}</code><span className="tnum text-[11px] text-muted">used {r.uses}×</span></p>
                <p className="mt-1 line-clamp-2 whitespace-pre-wrap text-xs text-[#C5CCDB]">{r.body}</p>
              </div>
              <button type="button" className="btn btn-xs" onClick={() => setEditing(r)} aria-label={`Edit ${r.name}`}><Pencil className="h-3 w-3" /></button>
              <button type="button" className="btn btn-xs" onClick={() => setRemoving(r)} aria-label={`Delete ${r.name}`}><Trash2 className="h-3 w-3" /></button>
            </li>
          ))}
        </ul>
      )}
      <button type="button" className="btn btn-sm self-start" onClick={() => setEditing({})}><Plus className="h-3.5 w-3.5" />Add quick reply</button>
      {editing && <Editor reply={editing} onClose={() => setEditing(null)} onSaved={st.reload} />}
      <ConfirmDialog open={!!removing} onClose={() => setRemoving(null)} onConfirm={remove} title={`Delete /reply ${removing?.name ?? ''}?`} body="Helpers can't use it anymore." confirmLabel="Delete" />
    </div>
  );
}
