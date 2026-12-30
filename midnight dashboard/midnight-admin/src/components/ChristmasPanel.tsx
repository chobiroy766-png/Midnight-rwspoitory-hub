import { useEffect, useState } from 'react';
import { Brush, Flame, Gift, Play, RefreshCw, RotateCcw, Save, Snowflake, Square, Trash2, TreePine } from 'lucide-react';
import { endXmas, getDiscordChannels, getDiscordRoles, getSettings, getXmas, patchSettings, startXmas, xmasBoard, xmasCleanup, xmasDrop, xmasFrenzy, xmasGive, xmasReset } from '../api/client';
import type { XmasSettings, XmasTeam } from '../api/types';
import { Avatar, ErrorState, Panel, RelTime, Skeleton, Spinner } from './ui/basics';
import { ConfirmDialog } from './ui/overlays';
import { ChannelPicker, RolePicker } from './ui/Picker';
import { fmtNum } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';

type NumKey = Exclude<keyof XmasSettings, 'channel_id' | 'drop_channel_id' | 'elf_role_id' | 'deer_role_id' | 'top_role_id'>;

const GROUPS: { title: string; fields: [NumKey, string, string, number, number, string][] }[] = [
  { title: 'Presents from chatting', fields: [
    ['per_message', 'Per message', 'presents', 0, 10, ''],
    ['message_gap', 'Count one message every', 'anti spam', 3, 600, 'sec'],
  ] },
  { title: 'Present drops in the chat', fields: [
    ['drop_minutes', 'A drop about every', 'only while people chat', 5, 600, 'min'],
    ['drop_min', 'Drop size from', 'presents', 1, 1000, ''],
    ['drop_max', 'Drop size to', 'presents', 1, 1000, ''],
    ['gold_chance', 'Golden present chance', 'per drop', 0, 100, '%'],
    ['gold_amount', 'Golden present', 'presents', 1, 10000, ''],
  ] },
  { title: 'Advent calendar and frenzy', fields: [
    ['advent', 'Advent door', '2x on the 24th, 3x on the 25th', 0, 1000, 'presents'],
    ['frenzy_mult', 'Frenzy multiplier', 'messages count', 1, 10, 'x'],
    ['frenzy_minutes', 'Default frenzy', 'length', 1, 1440, 'min'],
  ] },
  { title: 'Prizes when it ends', fields: [
    ['prize_days', 'Winning team skips ticket messages for', 'days', 0, 365, 'days'],
    ['top_chests', 'Top 3 get', 'each', 0, 50, 'chests'],
    ['team_chests', 'Every winner gets', 'with enough presents', 0, 20, 'chests'],
    ['team_min', 'Winners need at least', 'to get the team chests', 0, 100000, 'presents'],
  ] },
];

function Num({ value, onChange, min = 0, max, suffix }: { value: number; onChange: (n: number) => void; min?: number; max: number; suffix?: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <input type="number" className="input tnum w-24" min={min} max={max} value={Number.isFinite(value) ? value : ''}
        onChange={(e) => onChange(e.target.value === '' ? NaN : Number(e.target.value))} />
      {suffix && <span className="text-[11px] text-muted">{suffix}</span>}
    </span>
  );
}

function TeamCard({ team, lead }: { team: XmasTeam; lead: boolean }) {
  return (
    <div className="relative overflow-hidden rounded-2xl border border-white/[0.08] bg-black/20 p-4">
      <span aria-hidden="true" className="pointer-events-none absolute -right-6 -top-10 h-32 w-32 rounded-full opacity-25 blur-2xl" style={{ background: team.hex }} />
      <div className="flex items-center gap-2">
        <span className="text-2xl">{team.icon}</span>
        <p className="text-[15px] font-bold" style={{ color: team.hex }}>{team.name}</p>
        {lead && <span className="rounded-full bg-white/[0.08] px-2 py-0.5 text-[10.5px] font-semibold text-white">Leading</span>}
      </div>
      <p className="tnum mt-2 text-3xl font-extrabold text-white">{fmtNum(team.total)}</p>
      <p className="tnum text-xs text-muted">{fmtNum(team.members)} members · {fmtNum(team.presents)} from members{team.bonus ? ` · ${team.bonus > 0 ? '+' : ''}${fmtNum(team.bonus)} team bonus` : ''}</p>
    </div>
  );
}

export function ChristmasPanel() {
  const st = useApi(getXmas, []);
  const settings = useApi(getSettings, []);
  const channels = useApi(getDiscordChannels, []);
  const roles = useApi(getDiscordRoles, []);
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const [days, setDays] = useState(21);
  const [minutes, setMinutes] = useState(30);
  const [dropAmount, setDropAmount] = useState<number>(NaN);
  const [target, setTarget] = useState<'member' | 'elves' | 'reindeer'>('member');
  const [userId, setUserId] = useState('');
  const [amount, setAmount] = useState<number>(50);
  const [reason, setReason] = useState('Mini event');
  const [confirm, setConfirm] = useState<'end' | 'reset' | null>(null);
  const [draft, setDraft] = useState<XmasSettings | null>(null);

  useEffect(() => { if (settings.data?.xmas) setDraft(settings.data.xmas); }, [settings.data]);
  const s = st.data;
  const live = s?.status === 'live';
  const reload = st.reload;
  useEffect(() => {
    if (!live) return;
    const t = window.setInterval(reload, 30000);
    return () => window.clearInterval(t);
  }, [live, reload]);

  const run = async (key: string, fn: () => Promise<unknown>, okText: string) => {
    setBusy(key);
    try {
      await fn();
      toast.success(okText);
      st.reload();
    } catch (e) {
      toast.apiError(e, 'That did not work');
    } finally {
      setBusy(null);
      setConfirm(null);
    }
  };

  const saved = settings.data?.xmas;
  const dirty = !!draft && !!saved && JSON.stringify(draft) !== JSON.stringify(saved);
  const invalid = !!draft && GROUPS.some((g) => g.fields.some(([k, , , min, max]) => !(draft[k] >= min && draft[k] <= max))) || (!!draft && draft.drop_min > draft.drop_max);
  const set = <K extends keyof XmasSettings>(key: K, value: XmasSettings[K]) => setDraft((d) => (d ? { ...d, [key]: value } : d));
  const save = () => run('save', async () => { await patchSettings({ xmas: draft! }); settings.reload(); }, 'Christmas settings saved');

  const elves = s?.teams.find((t) => t.key === 'elves');
  const deer = s?.teams.find((t) => t.key === 'reindeer');
  const total = (elves?.total ?? 0) + (deer?.total ?? 0);
  const share = total > 0 ? ((elves?.total ?? 0) / total) * 100 : 50;
  const give = () => run('give', () => xmasGive(target === 'member' ? { user_id: userId, amount, reason } : { team: target, amount, reason }),
    target === 'member' ? 'Presents given' : `Team bonus for the ${target === 'elves' ? 'Elves' : 'Reindeer'}`);

  return (
    <Panel title={<span className="flex items-center gap-2"><TreePine className="h-4 w-4 text-[#2ECC71]" />Christmas event</span>} id="xmas" className="w-full"
      actions={<span className="text-xs text-muted">Elves vs Reindeer · /xmas</span>}>
      <div className="flex flex-col gap-5">
        {st.error && !s ? <ErrorState compact error={st.error} onRetry={st.reload} /> : !s || !elves || !deer ? <Skeleton className="h-48" /> : (
          <>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className={live ? 'rounded-full bg-st-open/15 px-2.5 py-1 font-semibold text-st-open' : s.status === 'ended' ? 'rounded-full bg-white/[0.08] px-2.5 py-1 font-semibold text-white' : 'rounded-full bg-white/[0.06] px-2.5 py-1 text-muted'}>
                {live ? 'Live' : s.status === 'ended' ? 'Ended' : 'Not started'}
              </span>
              {live && s.ends_at && <span className="text-muted">ends <RelTime unix={s.ends_at} /></span>}
              {s.status === 'ended' && <span className="text-muted">{s.winner ? `${s.winner === 'elves' ? 'Elves' : 'Reindeer'} won` : 'Tie'}{s.perk_until ? ` · ticket perk until ${new Date(s.perk_until * 1000).toLocaleDateString()}` : ''}</span>}
              {s.multiplier > 1 && s.frenzy_until && <span className="flex items-center gap-1 rounded-full bg-[#E67E22]/15 px-2.5 py-1 font-semibold text-[#F5A35C]"><Flame className="h-3 w-3" />Frenzy {s.multiplier}x until {new Date(s.frenzy_until * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>}
              {s.advent_day && <span className="rounded-full bg-white/[0.06] px-2.5 py-1 text-muted">Advent door {s.advent_day}</span>}
              {s.channel_name ? <span className="text-muted">· #{s.channel_name}</span> : <span className="text-danger-soft">· pick an event channel below</span>}
            </div>

            {s.status !== 'off' && (
              <>
                <div className="grid gap-3 md:grid-cols-2">
                  <TeamCard team={elves} lead={elves.total > deer.total} />
                  <TeamCard team={deer} lead={deer.total > elves.total} />
                </div>
                <div className="flex h-3 overflow-hidden rounded-full bg-white/[0.06]" role="img" aria-label={`Elves ${Math.round(share)} percent, Reindeer ${Math.round(100 - share)} percent`}>
                  <span className="h-full transition-all" style={{ width: `${share}%`, background: elves.hex }} />
                  <span className="h-full flex-1" style={{ background: deer.hex }} />
                </div>
                <div className="grid gap-4 lg:grid-cols-2">
                  <div>
                    <p className="mb-2 text-[11px] uppercase tracking-wide text-muted">Top players</p>
                    <ol className="flex flex-col gap-1.5">
                      {s.top.length === 0 && <li className="text-xs text-muted">Nobody has presents yet.</li>}
                      {s.top.map((r, i) => (
                        <li key={r.user?.id ?? i} className="flex items-center gap-2 text-[13px]">
                          <span className="w-5 text-right text-xs text-muted tnum">{i + 1}.</span>
                          <span>{r.team === 'elves' ? elves.icon : deer.icon}</span>
                          <Avatar user={r.user} size={20} />
                          <span className="min-w-0 flex-1 truncate text-white">{r.user?.display_name ?? 'Unknown'}</span>
                          <span className="text-xs text-muted tnum">{fmtNum(r.presents)} 🎁</span>
                        </li>
                      ))}
                    </ol>
                  </div>
                  <div>
                    <p className="mb-2 text-[11px] uppercase tracking-wide text-muted">Recent bonuses</p>
                    <ul className="flex max-h-56 flex-col gap-1.5 overflow-y-auto pr-1">
                      {s.log.length === 0 && <li className="text-xs text-muted">Drops, advent doors and admin gifts show up here.</li>}
                      {s.log.map((l, i) => (
                        <li key={i} className="flex items-center gap-2 text-[12.5px]">
                          <span className={l.amount >= 0 ? 'tnum w-14 text-right font-semibold text-st-open' : 'tnum w-14 text-right font-semibold text-danger-soft'}>{l.amount > 0 ? '+' : ''}{fmtNum(l.amount)}</span>
                          <span className="min-w-0 flex-1 truncate text-[#C5CCDB]">{l.user?.display_name ?? (l.team === 'elves' ? 'Elves' : 'Reindeer')} · {l.reason}</span>
                          <span className="text-[11px] text-muted"><RelTime unix={l.created_at} /></span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </>
            )}

            <div className="grid gap-3 lg:grid-cols-2">
              <div className="flex flex-col gap-3 rounded-2xl border border-white/[0.07] bg-black/15 p-4">
                <p className="text-xs font-medium text-[#C5CCDB]">{live ? 'Run the event' : 'Start the event'}</p>
                {!live ? (
                  <div className="flex flex-wrap items-end gap-3">
                    <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Runs for <Num value={days} onChange={setDays} min={0.1} max={60} suffix="days" /></label>
                    <button type="button" className="btn btn-primary" disabled={busy === 'start' || !(days >= 0.1 && days <= 60) || !saved?.channel_id}
                      onClick={() => run('start', () => startXmas(days), 'The Christmas event is live')}>
                      {busy === 'start' ? <Spinner /> : <Play className="h-4 w-4" />}Start Christmas
                    </button>
                    {!saved?.channel_id && <p className="w-full text-[11px] text-danger-soft">Pick the event channel in the settings below and save first.</p>}
                  </div>
                ) : (
                  <div className="flex flex-col gap-3">
                    <div className="flex flex-wrap items-end gap-2">
                      <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Frenzy for <Num value={minutes} onChange={setMinutes} min={1} max={1440} suffix="min" /></label>
                      <button type="button" className="btn" disabled={busy === 'frenzy' || !(minutes >= 1 && minutes <= 1440)} onClick={() => run('frenzy', () => xmasFrenzy(minutes), 'Frenzy started')}>
                        {busy === 'frenzy' ? <Spinner /> : <Flame className="h-4 w-4" />}Start frenzy
                      </button>
                    </div>
                    <div className="flex flex-wrap items-end gap-2">
                      <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Drop size <span className="-mt-1 text-[10.5px] font-normal text-muted">empty = random</span>
                        <Num value={dropAmount} onChange={setDropAmount} min={1} max={10000} suffix="presents" /></label>
                      <button type="button" className="btn" disabled={busy === 'drop'} onClick={() => run('drop', () => xmasDrop(Number.isFinite(dropAmount) ? dropAmount : null), 'Present dropped into the chat')}>
                        {busy === 'drop' ? <Spinner /> : <Gift className="h-4 w-4" />}Drop a present
                      </button>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button type="button" className="btn btn-sm" disabled={busy === 'board'} onClick={() => run('board', xmasBoard, 'Event card posted again')}>
                        {busy === 'board' ? <Spinner className="h-3 w-3" /> : <RefreshCw className="h-3.5 w-3.5" />}Post the event card again
                      </button>
                      <button type="button" className="btn btn-sm" onClick={() => setConfirm('end')} disabled={busy === 'end'}><Square className="h-3.5 w-3.5" />End now and pay out</button>
                    </div>
                  </div>
                )}
              </div>

              <div className="flex flex-col gap-3 rounded-2xl border border-white/[0.07] bg-black/15 p-4">
                <p className="text-xs font-medium text-[#C5CCDB]">Give presents <span className="text-muted">(tournaments, mini events, fixes)</span></p>
                <div className="flex flex-wrap gap-1.5">
                  {(['member', 'elves', 'reindeer'] as const).map((k) => (
                    <button key={k} type="button" onClick={() => setTarget(k)}
                      className={target === k ? 'rounded-full bg-brand/25 px-3 py-1 text-xs font-semibold text-white ring-1 ring-brand/50' : 'rounded-full bg-white/[0.06] px-3 py-1 text-xs text-[#C5CCDB] hover:bg-white/[0.1]'}>
                      {k === 'member' ? 'A member' : k === 'elves' ? '🧝 Elves team' : '🦌 Reindeer team'}
                    </button>
                  ))}
                </div>
                <div className="flex flex-wrap items-end gap-2">
                  {target === 'member' && (
                    <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Member ID or mention
                      <input className="input w-48" placeholder="Discord ID" value={userId} onChange={(e) => setUserId(e.target.value)} /></label>
                  )}
                  <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Presents <Num value={amount} onChange={setAmount} min={-1000000} max={1000000} /></label>
                  <label className="flex min-w-[10rem] flex-1 flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Reason
                    <input className="input" maxLength={100} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
                  <button type="button" className="btn btn-primary" onClick={give}
                    disabled={busy === 'give' || s.status === 'off' || !amount || !Number.isFinite(amount) || (target === 'member' && !/\d{15,20}/.test(userId))}>
                    {busy === 'give' ? <Spinner /> : <Gift className="h-4 w-4" />}Give
                  </button>
                </div>
                <p className="text-[11px] text-muted">Negative numbers take presents away. Team presents count for the team score only.</p>
              </div>
            </div>
          </>
        )}

        {s && (
          <div className="grid gap-3 lg:grid-cols-2">
            <div className="flex flex-col gap-3 rounded-2xl border border-white/[0.07] bg-black/15 p-4">
              <p className="flex items-center gap-1.5 text-xs font-medium text-[#C5CCDB]"><Brush className="h-3.5 w-3.5" />Christmas look of the bot</p>
              <div className="flex flex-wrap gap-1.5">
                {([['auto', 'Auto (December to January 6)'], ['christmas', 'Always on'], ['off', 'Off']] as const).map(([k, label]) => (
                  <button key={k} type="button" disabled={busy === 'theme' || !settings.data}
                    onClick={() => run('theme', async () => { await patchSettings({ branding: { theme: k } }); settings.reload(); }, k === 'off' ? 'Normal look is back' : 'Look saved')}
                    className={settings.data?.branding.theme === k ? 'rounded-full bg-brand/25 px-3 py-1 text-xs font-semibold text-white ring-1 ring-brand/50' : 'rounded-full bg-white/[0.06] px-3 py-1 text-xs text-[#C5CCDB] hover:bg-white/[0.1]'}>
                    {label}
                  </button>
                ))}
              </div>
              <p className="text-[11px] text-muted">Red, pine green and gold cards, snowflake headings, a festive footer and a Christmas status. On Auto it switches back to the normal look by itself after January 6. New bot messages change right away, old posts keep their look.</p>
            </div>
            <div className="flex flex-col gap-3 rounded-2xl border border-white/[0.07] bg-black/15 p-4">
              <p className="flex items-center gap-1.5 text-xs font-medium text-[#C5CCDB]"><Trash2 className="h-3.5 w-3.5" />After Christmas: clean up</p>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="btn btn-sm" disabled={live || busy === 'roles' || !s.roles}
                  onClick={() => run('roles', () => xmasCleanup({ roles: true, card: false }), 'Team roles deleted')}>
                  {busy === 'roles' ? <Spinner className="h-3 w-3" /> : <Trash2 className="h-3.5 w-3.5" />}Delete the team roles{s.roles ? ` (${s.roles})` : ''}
                </button>
                <button type="button" className="btn btn-sm" disabled={live || busy === 'card' || !s.has_card}
                  onClick={() => run('card', () => xmasCleanup({ roles: false, card: true }), 'Event card removed')}>
                  {busy === 'card' ? <Spinner className="h-3 w-3" /> : <Trash2 className="h-3.5 w-3.5" />}Remove the event card
                </button>
                <button type="button" className="btn btn-sm" disabled={live || busy === 'reset' || s.status === 'off'} onClick={() => setConfirm('reset')}>
                  <RotateCcw className="h-3.5 w-3.5" />Reset teams and presents
                </button>
              </div>
              <p className="text-[11px] text-muted">
                {live ? 'End the event first, then you can clean up.' : s.perk_members ? `${s.perk_members} winners still skip the ticket messages until ${s.perk_until ? new Date(s.perk_until * 1000).toLocaleDateString() : ''}. Cleaning up keeps that.` : 'Nothing is waiting for the winners anymore.'}
                {' '}When the winners' perk runs out, the bot deletes the team roles and the event card by itself. The /xmas commands then just say that no event is running.
              </p>
            </div>
          </div>
        )}

        <div className="flex flex-col gap-4 rounded-2xl border border-white/[0.07] bg-black/15 p-4">
          <div className="flex items-center justify-between gap-3">
            <p className="flex items-center gap-1.5 text-xs font-medium text-[#C5CCDB]"><Snowflake className="h-3.5 w-3.5" />Christmas settings</p>
            <button type="button" className="btn btn-primary btn-xs" onClick={save} disabled={!dirty || invalid || busy === 'save'}>
              {busy === 'save' ? <Spinner className="h-3 w-3" /> : <Save className="h-3 w-3" />}Save
            </button>
          </div>
          {!draft ? <Skeleton className="h-40" /> : (
            <>
              <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
                {([['channel_id', 'Event channel', 'The live event card and results'], ['drop_channel_id', 'Drop channel', 'Empty = the chest chat channel']] as const).map(([k, label, hint]) => (
                  <div key={k} className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]"><span>{label} <span className="text-muted">({hint})</span></span>
                    {channels.data ? <ChannelPicker id={`xm-${k}`} channels={channels.data} value={draft[k]} original={saved?.[k] ?? null} onChange={(v) => set(k, v)} /> : <Skeleton className="h-9" />}
                  </div>
                ))}
                {([['elf_role_id', 'Elves role', 'Empty = the bot creates it'], ['deer_role_id', 'Reindeer role', 'Empty = the bot creates it'], ['top_role_id', 'Top 3 role', 'Given to the top 3 at the end']] as const).map(([k, label, hint]) => (
                  <div key={k} className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]"><span>{label} <span className="text-muted">({hint})</span></span>
                    {roles.data ? <RolePicker id={`xm-${k}`} roles={roles.data} value={draft[k]} original={saved?.[k] ?? null} onChange={(v) => set(k, v)} /> : <Skeleton className="h-9" />}
                  </div>
                ))}
              </div>
              {GROUPS.map((g) => (
                <div key={g.title}>
                  <p className="mb-2 text-[11px] uppercase tracking-wide text-muted">{g.title}</p>
                  <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
                    {g.fields.map(([k, label, hint, min, max, suffix]) => (
                      <label key={k} className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">{label} <span className="-mt-1 text-[10.5px] font-normal text-muted">{hint}</span>
                        <Num value={draft[k]} onChange={(v) => set(k, v)} min={min} max={max} suffix={suffix} />
                      </label>
                    ))}
                  </div>
                </div>
              ))}
              {draft.drop_min > draft.drop_max && <p className="text-[11px] text-danger-soft">The smallest drop can't be bigger than the largest.</p>}
              <p className="text-[11px] text-muted">Changes apply right away, also while the event runs. Advent doors on the 6th, 12th and 18th give a chest, the 24th two and the 25th three.</p>
            </>
          )}
        </div>
      </div>
      <ConfirmDialog open={confirm === 'end'} title="End Christmas now?" confirmLabel="End and pay out"
        body="The team with more presents wins. Prizes, roles and chests are handed out and the results are posted."
        onConfirm={() => run('end', endXmas, 'Christmas ended, prizes paid out')} onClose={() => setConfirm(null)} />
      <ConfirmDialog open={confirm === 'reset'} title="Reset the event?" confirmLabel="Reset"
        body="All teams, presents and the log are deleted so the next event starts fresh. Winners who still have the ticket perk keep it until it runs out."
        onConfirm={() => run('reset', xmasReset, 'Event reset')} onClose={() => setConfirm(null)} />
    </Panel>
  );
}
