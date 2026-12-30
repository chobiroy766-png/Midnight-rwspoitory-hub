import { useEffect, useState } from 'react';
import { CheckCircle2, ExternalLink, Image, LockKeyhole, Play, RefreshCw, Save, Search, ShieldCheck, Square, Trash2, Trophy, UnlockKeyhole } from 'lucide-react';
import { codeHunt } from '../api/client';
import type { CodeHuntRound, CodeHuntSettings, HuntDifficulty } from '../api/types';
import { Avatar, EmptyState, ErrorState, PageHeader, Panel, RelTime, Skeleton, Spinner, Toggle } from '../components/ui/basics';
import { ConfirmDialog } from '../components/ui/overlays';
import { RolePicker } from '../components/ui/Picker';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';


function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <div className="flex min-w-0 flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]"><span>{label}</span>{children}</div>;
}

function WinnerPreview({ settings, name = 'The winner', avatar, delivered = true }: { settings: CodeHuntSettings; name?: string; avatar?: React.ReactNode; delivered?: boolean }) {
  return (
    <div className="overflow-hidden rounded-2xl border border-gold/20 bg-gradient-to-br from-gold/10 via-black/20 to-black/20">
      <div className="flex flex-col gap-4 p-4 sm:p-5">
        <div className="flex items-center gap-3">
          {avatar ?? <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gold/15 text-gold"><Trophy className="h-6 w-6" /></span>}
          <div className="min-w-0"><p className="text-[10px] font-bold uppercase tracking-[0.18em] text-gold">Code Hunt · Solved</p><p className="mt-1 break-words text-lg font-bold text-white">{name} cracked the code!</p></div>
        </div>
        <p className="whitespace-pre-wrap break-words text-sm text-[#C5CCDB]">{settings.winner_message || 'Congratulations on finding the hidden code!'}</p>
        <div className="flex items-center gap-2 rounded-xl border border-st-open/15 bg-st-open/5 px-3 py-2.5 text-xs text-st-open"><CheckCircle2 className="h-4 w-4" /><span>{delivered ? 'Reward roles delivered · One winner, hunt closed' : 'Winner confirmed · Reward delivery / cleanup updating'}</span></div>
      </div>
      {settings.winner_media_url && <img src={settings.winner_media_url} alt="Winner celebration banner" loading="lazy" referrerPolicy="no-referrer" className="max-h-80 w-full object-contain bg-black/20" onError={(e) => { e.currentTarget.hidden = true; }} onLoad={(e) => { e.currentTarget.hidden = false; }} />}
    </div>
  );
}

function Round({ hunt, names }: { hunt: CodeHuntRound; names: Map<string, string> }) {
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-white/[0.06] bg-black/15 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <Search className="h-4 w-4 text-brand" /><span className="font-semibold">Hunt #{hunt.id}{hunt.settings.test_mode && ' · Test'}</span>
        <span className="rounded-lg bg-white/[0.06] px-2 py-1 text-xs capitalize">{hunt.status} · {hunt.settings.difficulty}</span>
        {hunt.announcement_url && <a className="ml-auto flex items-center gap-1 text-xs text-brand-soft hover:underline" href={hunt.announcement_url} target="_blank" rel="noreferrer">Announcement<ExternalLink className="h-3 w-3" /></a>}
      </div>
      <p className="whitespace-pre-wrap break-words text-sm">{hunt.settings.riddle}</p>
      <p className="text-xs text-muted">Code: <code className="text-white">?{hunt.settings.code}</code> · {hunt.status === 'active' ? 'Ends' : 'Started'} <RelTime unix={hunt.status === 'active' ? hunt.ends_at : hunt.created_at} /></p>
      {hunt.status === 'won' && <p className="text-xs text-muted">Winning entry: {hunt.winning_entry ? <code className="text-white">{hunt.winning_entry}</code> : 'Not recorded for this round'}</p>}
      {hunt.winner && <WinnerPreview settings={hunt.settings} name={hunt.winner.display_name} delivered={hunt.finalized} avatar={<Avatar user={hunt.winner} size={48} />} />}
      {hunt.winner_url && <a href={hunt.winner_url} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-xs text-gold hover:underline">View winner post<ExternalLink className="h-3 w-3" /></a>}
      <p className="text-xs font-semibold">Hiding places ({hunt.hiding_places.length})</p>
      <div className="flex flex-wrap gap-2">{hunt.hiding_places.map((p, i) => <a key={i} href={p.url} target="_blank" rel="noreferrer" className="rounded-lg bg-white/[0.04] px-2 py-1 text-xs text-muted hover:text-white">#{names.get(p.channel_id) ?? p.channel_id}{p.removed ? ' · removed' : ''}</a>)}</div>
      {hunt.error && <p role="status" className="text-xs text-gold">{hunt.error}</p>}
    </div>
  );
}

export default function CodeHunt() {
  const st = useApi(codeHunt.get, []);
  const roles = useApi(codeHunt.roles, []);
  const channels = useApi(codeHunt.channels, []);
  const toast = useToast();
  const [draft, setDraft] = useState<CodeHuntSettings | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<'start' | 'stop' | null>(null);
  const [channelAction, setChannelAction] = useState<'clear' | 'lock' | 'unlock' | null>(null);
  const [search, setSearch] = useState('');
  const d = st.data;
  const TEST_CHANNEL = d?.test_channel_id ?? '';
  useEffect(() => { if (d && !draft) setDraft(d.settings); }, [d, draft]);
  const clearing = d?.channel?.clear?.status === 'running';
  useEffect(() => { const timer = setInterval(st.reload, clearing ? 3000 : 15_000); return () => clearInterval(timer); }, [st.reload, clearing]);
  const set = <K extends keyof CodeHuntSettings>(key: K, value: CodeHuntSettings[K]) => setDraft((s) => s && ({ ...s, [key]: value }));
  const dirty = !!d && !!draft && JSON.stringify(d.settings) !== JSON.stringify(draft);
  const names = new Map((channels.data ?? []).map((c) => [c.id, c.name]));
  const destination = draft?.test_mode ? TEST_CHANNEL : d?.channel_id;
  const startHint = !draft || d?.active ? null
    : !draft.riddle.trim() || !draft.code.trim() ? 'Enter a riddle and its answer before starting.'
    : !draft.role_id && !draft.temporary_role_id ? 'Choose a permanent or temporary winner role before starting.'
    : dirty ? 'Save your settings before starting.'
    : clearing ? 'Wait for channel clearing to finish before starting.'
    : !draft.test_mode && d?.channel?.locked ? 'Unlock the live channel under Live channel controls so members can submit answers.'
    : d?.warning;
  const save = async () => {
    if (!draft) return;
    setBusy(true);
    try {
      const saved = await codeHunt.save(draft);
      setDraft(saved);
      st.setData((current) => current && ({ ...current, settings: saved }));
      toast.success('Code Hunt settings saved', 'Changes apply to the next hunt.');
      st.reload();
    } catch (e) { toast.apiError(e, 'Could not save'); } finally { setBusy(false); }
  };
  const act = async () => {
    setBusy(true);
    try {
      if (confirm === 'start') await codeHunt.start(); else await codeHunt.stop();
      toast.success(confirm === 'start' ? 'The hunt is on!' : 'Hunt stopped');
      st.reload();
    } catch (e) { toast.apiError(e, 'Could not update hunt'); throw e; } finally { setBusy(false); }
  };
  const manageChannel = async (confirmation: string) => {
    if (!channelAction) return;
    if (channelAction === 'clear' && confirmation !== 'CLEAR') {
      toast.error('Type CLEAR exactly to confirm');
      throw new Error('Confirmation required');
    }
    setBusy(true);
    try {
      await codeHunt.channel(channelAction, confirmation);
      toast.success(channelAction === 'clear' ? 'Channel clearing started' : channelAction === 'lock' ? 'Channel locked' : 'Channel unlocked',
        channelAction === 'clear' ? 'Progress appears here. Messages posted after the clear started are kept.' : 'Channel permissions updated.');
      st.reload();
    } catch (e) { toast.apiError(e, 'Could not update channel'); throw e; } finally { setBusy(false); }
  };
  if (st.error && !d) return <ErrorState error={st.error} onRetry={st.reload} />;
  return (
    <>
      <PageHeader title="Code Hunt" subtitle="Admin & Management Team only · Hide an answer across the server. The first member to redeem it wins the reward roles." />
      {!d || !draft ? <Skeleton className="h-96 rounded-2xl" /> : <>
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-white/[0.06] bg-black/15 p-4 text-xs text-muted">
          <span>Next round channel: <b className="text-white">#{names.get(destination!) ?? destination}</b></span>
          <span>{draft.test_mode ? 'Riddle-only test' : !dirty && `${d.eligible_channels.length} eligible public channels`}{(draft.test_mode || !dirty) && ' · '}{d.temporary_rewards} temporary rewards tracked</span>
          <button type="button" className="btn btn-xs ml-auto" onClick={st.reload}><RefreshCw className="h-3 w-3" />Refresh</button>
        </div>
        <Panel title={<span className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-brand-soft" />Live channel controls</span>} id="hunt-channel" className="mb-4"
          actions={<span className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs ${d.channel?.locked ? 'bg-gold/10 text-gold' : 'bg-st-open/10 text-st-open'}`}>{d.channel?.locked ? <LockKeyhole className="h-3 w-3" /> : <UnlockKeyhole className="h-3 w-3" />}{d.channel?.locked ? 'Locked' : 'Open'}</span>}>
          <div className="flex flex-wrap items-center gap-3">
            <p className="min-w-[220px] flex-1 text-xs leading-relaxed text-muted">Only affects <b className="text-white">#{names.get(d.channel_id) ?? d.channel_id}</b>. Lock pauses member messages; admins and Management can still post. Unlock restores saved writing permissions.</p>
            <button type="button" className="btn btn-sm" disabled={busy || !d.channel?.can_lock || d.channel.locked} onClick={() => setChannelAction('lock')}><LockKeyhole className="h-3.5 w-3.5" />Lock</button>
            <button type="button" className="btn btn-sm" disabled={busy || !d.channel?.can_lock || !d.channel.locked} onClick={() => setChannelAction('unlock')}><UnlockKeyhole className="h-3.5 w-3.5" />Unlock</button>
            <button type="button" className="btn btn-sm btn-danger" disabled={busy || clearing || !!d.active || !d.channel?.can_clear} onClick={() => setChannelAction('clear')}>{clearing ? <Spinner /> : <Trash2 className="h-3.5 w-3.5" />}{clearing ? 'Clearing…' : 'Clear all messages'}</button>
          </div>
          {d.active && <p className="mt-3 text-xs text-gold">Stop the running hunt before clearing the channel.</p>}
          {d.channel && (!d.channel.can_clear || !d.channel.can_lock) && <p className="mt-3 text-xs text-gold">Bot permissions needed: Manage Messages + Read Message History for clearing; Manage Roles for lock/unlock.</p>}
          {d.channel?.clear && <div role="status" className="mt-3 flex flex-wrap items-center gap-2 rounded-xl bg-black/15 px-3 py-2.5 text-xs text-muted">{clearing ? <Spinner /> : <CheckCircle2 className="h-3.5 w-3.5" />}<span className="capitalize">{d.channel.clear.status}</span><b className="tnum text-white">{d.channel.clear.deleted} messages removed</b>{d.channel.clear.error && <span className="text-gold">{d.channel.clear.error}</span>}</div>}
        </Panel>
        <div className="grid items-start gap-4 xl:grid-cols-2">
          <Panel title="Next hunt" id="hunt-settings" actions={<button type="button" className="btn btn-sm btn-primary" onClick={save} disabled={busy || !dirty}>{busy ? <Spinner /> : <Save className="h-3.5 w-3.5" />}Save settings</button>}>
            <fieldset disabled={busy} className="flex min-w-0 flex-col gap-4">
              <p className="text-xs text-muted">Saving keeps a draft. Start the hunt separately when you are ready. A running hunt keeps its original settings.</p>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Round channel"><select className="input" aria-label="Round channel" value={draft.test_mode ? 'test' : 'live'} onChange={(e) => set('test_mode', e.target.value === 'test')}><option value="live">Live · #{names.get(d.channel_id) ?? d.channel_id}</option><option value="test">Test · #{names.get(TEST_CHANNEL) ?? TEST_CHANNEL}</option></select></Field>
                <Field label="Difficulty"><select aria-label="Difficulty" className="input capitalize" value={draft.difficulty} onChange={(e) => { const v = e.target.value as HuntDifficulty; setDraft({ ...draft, difficulty: v, copies: d.difficulties[v] }); }}>{Object.keys(d.difficulties).map((v) => <option key={v} value={v}>{v}</option>)}</select></Field>
                <Field label="Theme"><input aria-label="Theme" className="input" maxLength={100} placeholder="e.g. Romance, anime, server lore" value={draft.theme} onChange={(e) => set('theme', e.target.value)} /></Field>
              </div>
              <Field label="Riddle"><textarea aria-label="Riddle" className="input min-h-[150px] resize-y" maxLength={2000} placeholder="Write the riddle members must solve…" value={draft.riddle} onChange={(e) => set('riddle', e.target.value)} /></Field>
              <Field label="Answer / redeemable code"><input aria-label="Answer code" className="input font-mono" maxLength={100} placeholder="thehonoredone" autoComplete="off" value={draft.code} onChange={(e) => set('code', e.target.value)} /><span className="font-normal text-muted">Members type exactly ?codename, without spaces. Capitalization is ignored. Each round has one winner.</span></Field>
              {draft.test_mode && <p className="text-xs text-gold">Test rounds post the riddle only. Solve it and submit the answer in this channel. The winner receives the configured roles.</p>}
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label={draft.test_mode ? "Hidden copies in test channel" : "Hidden copies · different channels"}><input aria-label="Hidden copies" disabled={draft.test_mode} type="number" className="input tnum" min={draft.test_mode ? 0 : 1} max={20} value={draft.test_mode ? 0 : draft.copies} onChange={(e) => set('copies', Number(e.target.value))} /></Field>
                <Field label="Duration · hours"><input aria-label="Duration in hours" type="number" className="input tnum" min={1} max={720} value={draft.hours} onChange={(e) => set('hours', Number(e.target.value))} /></Field>
              </div>
              {!draft.test_mode && <p className="text-xs text-muted">Difficulty sets a suggested number of hiding places: easy 5, medium 3, hard 2, expert/impossible 1. You control the riddle's difficulty and can override the number of copies.</p>}
              <Field label="Permanent winner role"><RolePicker id="hunt-role" value={draft.role_id} onChange={(v) => set('role_id', v)} roles={roles.data ?? []} /></Field>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Additional temporary role"><RolePicker id="hunt-temp-role" value={draft.temporary_role_id} onChange={(v) => set('temporary_role_id', v)} roles={roles.data ?? []} /></Field>
                <Field label="Temporary role · days"><input aria-label="Temporary role days" type="number" className="input tnum" min={1} max={365} value={draft.role_days} onChange={(e) => set('role_days', Number(e.target.value))} /></Field>
              </div>
              {roles.error && <ErrorState error={roles.error} onRetry={roles.reload} compact />}
              <p className="text-xs text-muted">The bot grants existing roles selected here. The temporary role expires automatically; roles the winner already owned are kept.</p>
              <div className="divider-fade" />
              <Field label="Winner GIF / image banner"><div className="relative"><Image className="absolute left-3 top-3 h-4 w-4 text-muted" /><input aria-label="Winner GIF or image URL" type="url" className="input pl-9" maxLength={2000} placeholder="https://media.tenor.com/…/tenor.gif" value={draft.winner_media_url} onChange={(e) => set('winner_media_url', e.target.value)} /></div><span className="font-normal leading-relaxed text-muted">Paste a direct HTTPS .gif, .png, .jpg or .webp link. For Tenor/Giphy, copy the GIF image address rather than the webpage URL. Leave empty for no banner.</span></Field>
              <Field label="Winner congratulations message"><textarea aria-label="Winner congratulations message" className="input min-h-[80px] resize-y" maxLength={300} value={draft.winner_message} onChange={(e) => set('winner_message', e.target.value)} /></Field>
              {!draft.test_mode && <>
              <div className="flex items-center justify-between gap-3 text-sm"><span>Ping @everyone when starting</span><Toggle label="Ping everyone" checked={draft.ping_everyone} onChange={(v) => set('ping_everyone', v)} /></div>
              <Field label="Exclude channels from hiding"><input aria-label="Search excluded channels" className="input" placeholder="Search channels…" value={search} onChange={(e) => setSearch(e.target.value)} /></Field>
              {channels.error && <ErrorState error={channels.error} onRetry={channels.reload} compact />}
              <div className="grid max-h-48 grid-cols-2 gap-2 overflow-y-auto rounded-xl border border-white/[0.06] p-3">
                {(channels.data ?? []).filter((c) => c.type === 'text' && c.id !== d.channel_id && c.id !== TEST_CHANNEL && c.name.toLowerCase().includes(search.toLowerCase())).map((c) => <label key={c.id} className="flex min-w-0 items-center gap-2 text-xs text-muted"><input type="checkbox" className="accent-[#0A84FF]" checked={draft.excluded_channel_ids.includes(c.id)} onChange={(e) => set('excluded_channel_ids', e.target.checked ? [...draft.excluded_channel_ids, c.id] : draft.excluded_channel_ids.filter((id) => id !== c.id))} /><span className="truncate">#{c.name}</span></label>)}
              </div>
              <p className="text-xs text-muted">Codes are hidden behind Discord spoilers in random public text channels. Private, age-restricted, announcement and excluded channels are skipped. Existing messages stay intact.</p>
              </>}
            </fieldset>
          </Panel>
          <div className="flex min-w-0 flex-col gap-4">
            <Panel title="Current hunt" id="hunt-current" actions={d.active ? <button type="button" className="btn btn-sm btn-danger" disabled={busy} onClick={() => setConfirm('stop')}><Square className="h-3.5 w-3.5" />Stop hunt</button> : <button type="button" className="btn btn-sm btn-primary" disabled={busy || !!startHint} onClick={() => setConfirm('start')}><Play className="h-3.5 w-3.5" />Start hunt</button>}>
              {startHint && <p role="status" className="mb-3 text-xs text-gold">{startHint}</p>}
              {d.active ? <Round hunt={d.active} names={names} /> : <EmptyState icon={<Search className="h-5 w-5" />} title="No hunt running" body="Prepare a riddle and reward roles, save, then start. One code, one winner." />}
            </Panel>
            <Panel title="Winner celebration preview" id="hunt-winner-preview"><WinnerPreview settings={draft} /><p className="mt-3 text-xs text-muted">This banner appears in the winner's Discord embed and stays visible after role delivery. Changes apply to the next hunt.</p></Panel>
            <Panel title="Announcement preview" id="hunt-preview">
              <div className="flex flex-col gap-3 rounded-lg border-l-4 border-brand bg-black/20 p-4 text-sm">
                {!draft.test_mode && draft.ping_everyone && <p className="text-brand-soft">@everyone</p>}
                <h3 className="font-bold">📢 Code Hunt: Solve the Riddle! 🔎</h3>
                <p className="text-xs text-muted">Difficulty: {draft.difficulty}{draft.theme && ` · Theme: ${draft.theme}`}</p>
                <p className="whitespace-pre-wrap break-words">{draft.riddle || 'Your riddle appears here.'}</p>
                <p className="text-xs text-muted">💡 {draft.test_mode ? 'Solve the riddle' : 'Find the hidden code in the server'} and redeem it in #{destination && (names.get(destination) ?? destination)} with <code>?codename</code>. First to redeem wins!</p>
                <p className="text-xs">Rewards: {[draft.role_id && 'Mystery winner role', draft.temporary_role_id && `Mystery limited role for ${draft.role_days} days`].filter(Boolean).join(' + ') || 'Choose a reward role'}</p>
                <p className="text-xs text-muted">Only one winner. Hidden codes disappear when the hunt ends. React ✅ for more!</p>
              </div>
            </Panel>
            <Panel title="Past hunts" id="hunt-history"><div className="flex flex-col gap-3">{d.history.length ? d.history.map((h) => <Round key={h.id} hunt={h} names={names} />) : <p className="text-sm text-muted">No hunts yet.</p>}</div></Panel>
          </div>
        </div>
        <ConfirmDialog open={confirm !== null} onClose={() => setConfirm(null)} onConfirm={act} danger={confirm === 'stop'}
          title={confirm === 'start' ? 'Start Code Hunt?' : 'Stop this hunt?'}
          body={confirm === 'start' ? d.settings.test_mode ? 'Post the test riddle in the test channel. Players must solve it to get the code. The winner receives the configured roles.' : `The bot will hide ${d.settings.copies} code copies across public channels and post the riddle${d.settings.ping_everyone ? ' with @everyone' : ''} in the Code Hunt channel.` : 'The code stops working immediately. The bot removes its hidden messages and updates the announcement.'}
          confirmLabel={confirm === 'start' ? 'Start hunt' : 'Stop hunt'} />
        <ConfirmDialog open={channelAction !== null} onClose={() => setChannelAction(null)} onConfirm={manageChannel} danger={channelAction === 'clear'}
          title={channelAction === 'clear' ? 'Permanently clear this channel?' : channelAction === 'lock' ? 'Lock the Code Hunt channel?' : 'Unlock the Code Hunt channel?'}
          body={channelAction === 'clear' ? `Delete ALL existing messages in #${names.get(d.channel_id) ?? d.channel_id}, including pinned posts and old messages. The channel and its ID stay intact. This cannot be undone. New messages posted after clearing starts are kept. Type CLEAR below to confirm.` : channelAction === 'lock' ? 'Regular members will not be able to send messages or create threads. Admins, Management and the bot can still post. Existing writing permissions are saved for Unlock.' : 'Restore the writing permissions saved before the dashboard lock. If the channel was locked manually, allow the regular member role to send messages.'}
          reason={channelAction === 'clear' ? 'required' : undefined} reasonLabel="Type CLEAR" reasonPlaceholder="CLEAR"
          confirmLabel={channelAction === 'clear' ? 'Delete all existing messages' : channelAction === 'lock' ? 'Lock channel' : 'Unlock channel'} />
      </>}
    </>
  );
}
