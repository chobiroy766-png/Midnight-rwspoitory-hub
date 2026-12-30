import { useState } from 'react';
import { Pencil, Plus, RotateCcw, Save, Terminal, Trash2, X } from 'lucide-react';
import { deleteClaim, getClaims, getDiscordRoles, resetClaim, saveClaim } from '../api/client';
import type { ClaimCommand } from '../api/types';
import { EmptyState, ErrorState, Panel, Skeleton, Spinner, Toggle } from './ui/basics';
import { ConfirmDialog } from './ui/overlays';
import { RolePicker } from './ui/Picker';
import { fmtNum } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';

type Draft = Omit<ClaimCommand, 'uses' | 'people'>;

const BLANK: Draft = { name: '', chests: 1, presents: 0, role_id: null, repeat_hours: 0, max_uses: 0, ends_at: null, message: null, enabled: true, needs_tag: false, auto_tag: false };

const toLocal = (unix: number | null) => {
  if (!unix) return '';
  const d = new Date(unix * 1000);
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
};
const fromLocal = (v: string) => (v ? Math.floor(new Date(v).getTime() / 1000) : null);

function repeatLabel(h: number) {
  if (!h) return 'once per member';
  if (h % 24 === 0) return h === 24 ? 'every day' : `every ${h / 24} days`;
  return h === 1 ? 'every hour' : `every ${h} hours`;
}

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">
      <span>{label}{hint && <span className="ml-1 font-normal text-muted">· {hint}</span>}</span>
      {children}
    </label>
  );
}

function Num({ value, onChange, max }: { value: number; onChange: (n: number) => void; max: number }) {
  return <input type="number" className="input tnum" min={0} max={max} value={Number.isFinite(value) ? value : ''}
    onChange={(e) => onChange(e.target.value === '' ? 0 : Math.max(0, Math.min(max, Number(e.target.value))))} />;
}

export function ClaimsPanel() {
  const st = useApi(getClaims, []);
  const roles = useApi(getDiscordRoles, []);
  const toast = useToast();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [original, setOriginal] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);
  const [resetting, setResetting] = useState<string | null>(null);
  const prefix = st.data?.prefix ?? '?';
  const roleName = (id: string | null) => (id ? roles.data?.find((r) => r.id === id)?.name ?? 'a role' : null);

  const edit = (c: ClaimCommand | null) => {
    setOriginal(c?.name ?? null);
    setDraft(c ? { name: c.name, chests: c.chests, presents: c.presents, role_id: c.role_id, repeat_hours: c.repeat_hours, max_uses: c.max_uses, ends_at: c.ends_at, message: c.message, enabled: c.enabled, needs_tag: c.needs_tag, auto_tag: c.auto_tag } : { ...BLANK });
  };
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setDraft((d) => (d ? { ...d, [k]: v } : d));

  const save = async () => {
    if (!draft) return;
    setSaving(true);
    try {
      const r = await saveClaim({ ...draft, name: draft.name.trim().replace(/^\?+/, '').toLowerCase(), original });
      toast.success(`${prefix}${r.name} saved`, 'Members can use it right away.');
      setDraft(null);
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not save');
    } finally {
      setSaving(false);
    }
  };
  const toggle = async (c: ClaimCommand, enabled: boolean) => {
    try {
      await saveClaim({ ...c, enabled, original: c.name });
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not switch it');
    }
  };

  const gives = (c: Draft) => [
    c.chests ? `${c.chests} chest${c.chests === 1 ? '' : 's'}` : null,
    c.presents ? `${c.presents} Christmas presents` : null,
    c.role_id ? `the ${roleName(c.role_id)} role` : null,
  ].filter(Boolean).join(' + ') || 'nothing yet';

  return (
    <Panel title="Chat commands" id="claims" className="flex-[1_1_100%]"
      actions={<button type="button" className="btn btn-sm btn-primary" onClick={() => edit(null)} disabled={!!draft}><Plus className="h-3.5 w-3.5" />New command</button>}>
      <p className="mb-4 text-xs text-muted">Members type a command like <code className="rounded bg-white/[0.06] px-1">{prefix}christmasMonth</code> in any channel and the bot gives them chests, a role or Christmas presents. Upper or lower case doesn&apos;t matter. Commands can also be just for members wearing our server tag, and be given automatically when someone puts it on. Delete the same command in Dyno so they don&apos;t both answer.</p>
      {draft && (
        <div className="mb-4 flex flex-col gap-4 rounded-2xl border border-white/[0.08] bg-black/20 p-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Command" hint="no spaces">
              <span className="flex items-center gap-1"><span className="text-sm text-muted">{prefix}</span>
                <input className="input flex-1" maxLength={33} value={draft.name} onChange={(e) => set('name', e.target.value.replace(/\s/g, ''))} placeholder="christmasMonth" autoFocus /></span>
            </Field>
            <Field label="Chests"><Num value={draft.chests} max={50} onChange={(n) => set('chests', n)} /></Field>
            <Field label="Christmas presents" hint="only while the event runs"><Num value={draft.presents} max={10000} onChange={(n) => set('presents', n)} /></Field>
            <Field label="Role" hint="optional">
              {roles.data ? (
                <span className="flex items-center gap-1">
                  <span className="flex-1"><RolePicker id="cl-role" roles={roles.data} value={draft.role_id} onChange={(v) => set('role_id', v)} /></span>
                  {draft.role_id && <button type="button" className="btn btn-sm" onClick={() => set('role_id', null)} aria-label="No role"><X className="h-3.5 w-3.5" /></button>}
                </span>
              ) : <Skeleton className="h-9" />}
            </Field>
            <Field label="Can be used again after" hint="0 = only once">
              <span className="flex items-center gap-1.5"><Num value={draft.repeat_hours} max={8760} onChange={(n) => set('repeat_hours', n)} /><span className="text-[11px] text-muted">hours</span></span>
            </Field>
            <Field label="Limit for everyone" hint="0 = no limit"><Num value={draft.max_uses} max={1000000} onChange={(n) => set('max_uses', n)} /></Field>
            <Field label="Stops working on" hint="optional">
              <input type="datetime-local" className="input" value={toLocal(draft.ends_at)} onChange={(e) => set('ends_at', fromLocal(e.target.value))} />
            </Field>
            <Field label="On">
              <span className="flex h-9 items-center"><Toggle checked={draft.enabled} onChange={(v) => set('enabled', v)} label="Command on" /></span>
            </Field>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="flex items-start gap-3 rounded-xl border border-white/[0.06] bg-black/15 p-3">
              <Toggle checked={draft.needs_tag} onChange={(v) => setDraft((d) => (d ? { ...d, needs_tag: v, auto_tag: v ? d.auto_tag : false } : d))} label="Only with server tag" />
              <div><p className="text-sm font-medium text-white">Only for members wearing our server tag</p>
                <p className="text-xs text-muted">Without the tag the command doesn&apos;t work. The role is taken away again when someone takes the tag off.</p></div>
            </div>
            <div className="flex items-start gap-3 rounded-xl border border-white/[0.06] bg-black/15 p-3">
              <Toggle checked={draft.auto_tag} onChange={(v) => setDraft((d) => (d ? { ...d, auto_tag: v, needs_tag: v || d.needs_tag } : d))} label="Give automatically" />
              <div><p className="text-sm font-medium text-white">Give it automatically when someone puts the tag on</p>
                <p className="text-xs text-muted">No need to type the command. The bot sends them a DM with what they got.</p></div>
            </div>
          </div>
          <Field label="Extra text in the answer" hint="optional">
            <input className="input" maxLength={300} value={draft.message ?? ''} onChange={(e) => set('message', e.target.value || null)} placeholder="Merry Christmas from Midnight!" />
          </Field>
          <div className="flex flex-wrap items-center gap-2">
            <p className="flex-1 text-xs text-muted">Gives {gives(draft)}, {repeatLabel(draft.repeat_hours)}{draft.needs_tag ? ', only with the server tag' : ''}{draft.auto_tag ? ', also automatically' : ''}.</p>
            <button type="button" className="btn" onClick={() => setDraft(null)}>Cancel</button>
            <button type="button" className="btn btn-primary" onClick={save} disabled={saving || draft.name.trim().length < 2}>{saving ? <Spinner /> : <Save className="h-4 w-4" />}Save</button>
          </div>
        </div>
      )}
      {st.error && !st.data ? <ErrorState error={st.error} onRetry={st.reload} compact /> : !st.data ? <Skeleton className="h-32" /> : st.data.commands.length === 0 ? (
        <EmptyState icon={<Terminal className="h-5 w-5" />} title="No commands yet" body="Add one, e.g. ?christmasMonth that gives a chest and a role." className="py-6" />
      ) : (
        <ul className="flex flex-col divide-y divide-white/[0.05] overflow-hidden rounded-xl border border-white/[0.06]">
          {st.data.commands.map((c) => {
            const ended = !!c.ends_at && c.ends_at * 1000 < Date.now();
            return (
              <li key={c.name} className="flex flex-wrap items-center gap-3 px-3.5 py-3 text-sm">
                <Toggle checked={c.enabled} onChange={(v) => toggle(c, v)} label={`${prefix}${c.name} on`} />
                <div className="min-w-[200px] flex-1">
                  <p className="font-semibold text-white">{prefix}{c.name}{ended && <span className="ml-2 rounded-full bg-white/[0.08] px-2 py-0.5 text-[10.5px] font-medium text-muted">ended</span>}</p>
                  <p className="text-xs text-muted">Gives {gives(c)} · {repeatLabel(c.repeat_hours)}{c.max_uses ? ` · ${fmtNum(c.max_uses)} in total` : ''}{c.ends_at && !ended ? ` · until ${new Date(c.ends_at * 1000).toLocaleString()}` : ''}{c.needs_tag ? ' · server tag only' : ''}{c.auto_tag ? ' · automatic' : ''}</p>
                </div>
                <span className="tnum text-xs text-muted">{fmtNum(c.people)} members · {fmtNum(c.uses)} claims</span>
                <div className="flex gap-1.5">
                  <button type="button" className="btn btn-sm" onClick={() => edit(c)} disabled={!!draft}><Pencil className="h-3.5 w-3.5" />Edit</button>
                  <button type="button" className="btn btn-sm" onClick={() => setResetting(c.name)} disabled={!c.uses} title="Everyone can claim it again"><RotateCcw className="h-3.5 w-3.5" /></button>
                  <button type="button" className="btn btn-sm" onClick={() => setRemoving(c.name)} aria-label="Delete"><Trash2 className="h-3.5 w-3.5" /></button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
      <ConfirmDialog open={!!removing} onClose={() => setRemoving(null)} confirmLabel="Delete"
        title={`Delete ${prefix}${removing}?`} body="The command stops working right away. Chests that were already given stay."
        onConfirm={async () => { try { await deleteClaim(removing!); toast.success('Deleted'); st.reload(); } catch (e) { toast.apiError(e, 'Could not delete'); throw e; } }} />
      <ConfirmDialog open={!!resetting} onClose={() => setResetting(null)} confirmLabel="Reset" danger={false}
        title={`Let everyone claim ${prefix}${resetting} again?`} body="This forgets who already claimed it, so every member can use it one more time."
        onConfirm={async () => { try { await resetClaim(resetting!); toast.success('Reset'); st.reload(); } catch (e) { toast.apiError(e, 'Could not reset'); throw e; } }} />
    </Panel>
  );
}
