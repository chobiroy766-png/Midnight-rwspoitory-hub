import { useEffect, useState } from 'react';
import { Flame, Save, Skull, Square, Swords } from 'lucide-react';
import { bossArtUrl, bossCardUrl, getBoss, getDiscordChannels, getDiscordRoles, getSettings, patchSettings, startBoss, stopBoss } from '../api/client';
import type { BossSettings } from '../api/types';
import { Avatar, EmptyState, ErrorState, Panel, RelTime, Skeleton, Spinner, Toggle } from './ui/basics';
import { ConfirmDialog } from './ui/overlays';
import { ChannelPicker, RolePicker } from './ui/Picker';
import { fmtNum } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';

type NumKey = Exclude<keyof BossSettings, 'channel_id' | 'ping_role_id'>;

const DAMAGE: [NumKey, string, string][] = [
  ['chest', 'Open a chest', 'per chest'],
  ['trade', 'Finish a trade', 'for both sides'],
  ['vouch', 'Leave a vouch', 'the customer'],
  ['vouch_helper', 'Vouch for a helper', 'the helper'],
  ['five_star', '5 star bonus', 'on top, both sides'],
  ['carry', 'Finish a carry', 'the helper, base'],
  ['carry_run', 'Per run', 'on top of the base'],
];

const ATTACK: [NumKey, string, string, number, number, number, string][] = [
  ['attack_min', 'Attack damage from', 'lowest roll', 0, 100000, 10, 'dmg'],
  ['attack_max', 'Attack damage to', 'highest roll', 0, 100000, 10, 'dmg'],
  ['attack_hours', 'Attack every', 'cooldown per member', 0, 168, 0.5, 'h'],
  ['crit_chance', 'Crit chance', 'per attack', 0, 100, 1, '%'],
  ['crit_mult', 'Crit damage', 'times the roll', 1, 20, 0.5, 'x'],
];

const REWARDS: [NumKey, string, string][] = [
  ['reward_top', 'Top 3', 'chests + the boss item'],
  ['reward_big', 'Big hitters', 'chests'],
  ['reward_all', 'Everyone else', 'chests'],
  ['reward_escape', 'If it escapes', 'chests for the top 3'],
  ['final_blow', 'Final blow', 'extra chests'],
];

function Num({ value, onChange, min = 0, max, step = 1, suffix }: { value: number; onChange: (n: number) => void; min?: number; max: number; step?: number; suffix?: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <input type="number" className="input tnum w-28" min={min} max={max} step={step} value={Number.isFinite(value) ? value : ''}
        onChange={(e) => onChange(e.target.value === '' ? NaN : Number(e.target.value))} />
      {suffix && <span className="text-[11px] text-muted">{suffix}</span>}
    </span>
  );
}

export function BossPanel() {
  const st = useApi(getBoss, []);
  const settings = useApi(getSettings, []);
  const channels = useApi(getDiscordChannels, []);
  const roles = useApi(getDiscordRoles, []);
  const toast = useToast();
  const [pick, setPick] = useState<string | null>(null);
  const [hp, setHp] = useState(100000);
  const [days, setDays] = useState(7);
  const [channel, setChannel] = useState<string | null>(null);
  const [ping, setPing] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [confirmStop, setConfirmStop] = useState(false);
  const [draft, setDraft] = useState<BossSettings | null>(null);
  const [bust, setBust] = useState(() => Date.now());

  useEffect(() => {
    const b = settings.data?.boss;
    if (!b) return;
    setDraft(b);
    setHp(b.hp);
    setDays(b.days);
  }, [settings.data]);

  const fight = st.data?.fight ?? null;
  const live = fight?.status === 'active';

  const reload = st.reload;
  useEffect(() => {
    if (!live) return;
    const t = window.setInterval(() => { reload(); setBust(Date.now()); }, 60000);
    return () => window.clearInterval(t);
  }, [live, reload]);

  const start = async () => {
    if (!pick) return;
    setBusy('start');
    try {
      const r = await startBoss({ boss: pick, hp, days, channel_id: channel, ping });
      toast.success(`Boss is up${r.channel_name ? ` in #${r.channel_name}` : ''}`);
      setPick(null);
      setBust(Date.now());
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not start the boss');
    } finally {
      setBusy(null);
    }
  };

  const stop = async () => {
    setBusy('stop');
    try {
      await stopBoss();
      toast.success('The boss escaped, rewards were paid out');
      setBust(Date.now());
      st.reload();
    } catch (e) {
      toast.apiError(e, 'Could not end the boss');
    } finally {
      setBusy(null);
      setConfirmStop(false);
    }
  };

  const saved = settings.data?.boss;
  const dirty = !!draft && !!saved && JSON.stringify(draft) !== JSON.stringify(saved);
  const invalid = !!draft && (Object.entries(draft) as [keyof BossSettings, unknown][])
    .some(([k, v]) => k !== 'channel_id' && k !== 'ping_role_id' && (typeof v !== 'number' || Number.isNaN(v) || v < 0));
  const save = async () => {
    if (!draft) return;
    setBusy('save');
    try {
      await patchSettings({ boss: draft });
      toast.success('Boss settings saved');
      settings.reload();
    } catch (e) {
      toast.apiError(e, 'Could not save');
    } finally {
      setBusy(null);
    }
  };
  const set = <K extends keyof BossSettings>(key: K, value: BossSettings[K]) => setDraft((d) => (d ? { ...d, [key]: value } : d));

  return (
    <Panel title="Boss fight" id="boss" className="w-full" actions={<span className="text-xs text-muted">The whole server hits one boss · /boss view</span>}>
      <div className="flex flex-col gap-5">
        {st.error && !st.data ? <ErrorState compact error={st.error} onRetry={st.reload} /> : !st.data ? <Skeleton className="h-48" /> : (
          <>
            {fight ? (
              <div className="grid gap-4 lg:grid-cols-[1.6fr_1fr]">
                <div className="overflow-hidden rounded-2xl border border-white/[0.07] bg-black/20">
                  <img src={bossCardUrl(bust)} alt={`${fight.name} boss card`} className="block w-full" />
                </div>
                <div className="flex flex-col gap-3">
                  <div className="flex items-center gap-2">
                    {fight.status === 'active' ? (fight.enraged ? <Flame className="h-4 w-4 text-[#FF5A36]" /> : <Swords className="h-4 w-4 text-st-open" />) : <Skull className="h-4 w-4 text-muted" />}
                    <p className="text-[15px] font-semibold text-white">{fight.name}</p>
                    <span className={fight.status === 'active' ? 'rounded-full bg-st-open/15 px-2 py-0.5 text-[10.5px] font-semibold text-st-open' : 'rounded-full bg-white/[0.07] px-2 py-0.5 text-[10.5px] text-muted'}>
                      {fight.status === 'active' ? (fight.enraged ? 'Enraged' : 'Live') : fight.status === 'defeated' ? 'Defeated' : 'Escaped'}
                    </span>
                  </div>
                  <div>
                    <div className="h-2.5 overflow-hidden rounded-full bg-white/[0.07]">
                      <div className="h-full rounded-full bg-gradient-to-r from-[#FF5A36] to-[#FFB347]" style={{ width: `${Math.max(0, Math.min(100, fight.hp_left_pct))}%` }} />
                    </div>
                    <p className="mt-1.5 text-xs text-muted tnum">
                      {fmtNum(Math.max(0, fight.hp - fight.damage))} / {fmtNum(fight.hp)} HP · {fight.fighters} fighter{fight.fighters === 1 ? '' : 's'}
                      {fight.channel_name ? ` · #${fight.channel_name}` : ''}
                    </p>
                    <p className="text-xs text-muted">{fight.status === 'active' ? <>ends <RelTime unix={fight.ends_at} /></> : <>ended <RelTime unix={fight.ended_at} /></>}</p>
                  </div>
                  <ol className="flex flex-col gap-1.5">
                    {fight.top.length === 0 && <li className="text-xs text-muted">No hits yet.</li>}
                    {fight.top.map((r, i) => (
                      <li key={r.user?.id ?? i} className="flex items-center gap-2 text-[13px]">
                        <span className="w-5 text-right text-xs text-muted tnum">{i + 1}.</span>
                        <Avatar user={r.user} size={20} />
                        <span className="min-w-0 flex-1 truncate text-white">{r.user?.display_name ?? 'Unknown'}</span>
                        <span className="text-xs text-muted tnum">{fmtNum(r.damage)} dmg</span>
                      </li>
                    ))}
                  </ol>
                  {live && (
                    <button type="button" className="btn btn-xs self-start" onClick={() => setConfirmStop(true)} disabled={busy === 'stop'}>
                      {busy === 'stop' ? <Spinner className="h-3 w-3" /> : <Square className="h-3 w-3" />}End boss now
                    </button>
                  )}
                </div>
              </div>
            ) : (
              <EmptyState icon={<Swords className="h-5 w-5" />} title="No boss yet" body="Pick a boss below and start the first fight." className="py-4" />
            )}

            {!live && (
              <div className="flex flex-col gap-3 rounded-2xl border border-white/[0.07] bg-black/15 p-4">
                <p className="text-xs font-medium text-[#C5CCDB]">Start a new boss</p>
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                  {st.data.roster.map((b) => (
                    <button key={b.key} type="button" onClick={() => setPick(b.key)}
                      className={`group relative overflow-hidden rounded-xl border text-left transition ${pick === b.key ? 'border-transparent ring-2' : 'border-white/[0.07] hover:border-white/20'}`}
                      style={pick === b.key ? { boxShadow: `0 0 0 2px ${b.color}` } : undefined}>
                      <img src={bossArtUrl(b.key)} alt="" className="aspect-[4/3] w-full object-cover object-top opacity-90 transition group-hover:opacity-100" loading="lazy" />
                      <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/90 to-transparent px-2.5 pb-2 pt-6">
                        <span className="block truncate text-[13px] font-semibold text-white">{b.name}</span>
                        <span className="block truncate text-[10.5px] text-[#C5CCDB]">{b.game_name}{b.item ? ` · drops ${b.item}` : ''}</span>
                      </span>
                    </button>
                  ))}
                </div>
                <div className="grid gap-3 lg:grid-cols-[auto_auto_1fr_auto_auto] lg:items-end">
                  <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">HP
                    <Num value={hp} onChange={setHp} min={1000} max={10000000} step={1000} />
                  </label>
                  <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Days
                    <Num value={days} onChange={setDays} min={0.1} max={30} step={0.5} />
                  </label>
                  <div className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]"><span>Channel <span className="text-muted">(empty = boss channel below)</span></span>
                    {channels.data ? <ChannelPicker id="bs-ch" channels={channels.data} value={channel} onChange={setChannel} /> : <Skeleton className="h-9" />}
                  </div>
                  <Toggle checked={ping} onChange={setPing} label="Ping role" id="bs-ping" />
                  <button type="button" className="btn btn-primary" onClick={start}
                    disabled={!pick || busy === 'start' || !(hp >= 1000 && hp <= 10000000) || !(days >= 0.1 && days <= 30)}>
                    {busy === 'start' ? <Spinner /> : <Swords className="h-4 w-4" />}Start boss
                  </button>
                </div>
              </div>
            )}
          </>
        )}

        <div className="flex flex-col gap-4 rounded-2xl border border-white/[0.07] bg-black/15 p-4">
          <div className="flex items-center justify-between gap-3">
            <p className="text-xs font-medium text-[#C5CCDB]">Boss settings</p>
            <button type="button" className="btn btn-primary btn-xs" onClick={save} disabled={!dirty || invalid || busy === 'save'}>
              {busy === 'save' ? <Spinner className="h-3 w-3" /> : <Save className="h-3 w-3" />}Save
            </button>
          </div>
          {!draft ? <Skeleton className="h-40" /> : (
            <>
              <div className="grid gap-3 md:grid-cols-2">
                <div className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]"><span>Boss channel <span className="text-muted">(empty = chest channel)</span></span>
                  {channels.data ? <ChannelPicker id="bs-def-ch" channels={channels.data} value={draft.channel_id} original={saved?.channel_id ?? null} onChange={(v) => set('channel_id', v)} /> : <Skeleton className="h-9" />}
                </div>
                <div className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]"><span>Ping role</span>
                  {roles.data ? <RolePicker id="bs-role" roles={roles.data} value={draft.ping_role_id} original={saved?.ping_role_id ?? null} onChange={(v) => set('ping_role_id', v)} /> : <Skeleton className="h-9" />}
                </div>
                <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Default HP
                  <Num value={draft.hp} onChange={(v) => set('hp', v)} min={1000} max={10000000} step={1000} />
                </label>
                <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Default length
                  <Num value={draft.days} onChange={(v) => set('days', v)} min={0.1} max={30} step={0.5} suffix="days" />
                </label>
              </div>
              <div>
                <p className="mb-2 text-[11px] uppercase tracking-wide text-muted">Damage</p>
                <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                  {DAMAGE.map(([k, label, hint]) => (
                    <label key={k} className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">{label} <span className="-mt-1 text-[10.5px] font-normal text-muted">{hint}</span>
                      <Num value={draft[k]} onChange={(v) => set(k, v)} max={100000} suffix="dmg" />
                    </label>
                  ))}
                </div>
              </div>
              <div>
                <p className="mb-2 text-[11px] uppercase tracking-wide text-muted">Attack button</p>
                <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
                  {ATTACK.map(([k, label, hint, min, max, step, suffix]) => (
                    <label key={k} className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">{label} <span className="-mt-1 text-[10.5px] font-normal text-muted">{hint}</span>
                      <Num value={draft[k]} onChange={(v) => set(k, v)} min={min} max={max} step={step} suffix={suffix} />
                    </label>
                  ))}
                </div>
              </div>
              <div>
                <p className="mb-2 text-[11px] uppercase tracking-wide text-muted">Rewards when it falls in time</p>
                <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-6">
                  {REWARDS.map(([k, label, hint]) => (
                    <label key={k} className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">{label} <span className="-mt-1 text-[10.5px] font-normal text-muted">{hint}</span>
                      <Num value={draft[k]} onChange={(v) => set(k, v)} max={50} />
                    </label>
                  ))}
                  <label className="flex flex-col gap-1.5 text-xs font-medium text-[#C5CCDB]">Big hitter from <span className="-mt-1 text-[10.5px] font-normal text-muted">of the boss HP</span>
                    <Num value={draft.big_share} onChange={(v) => set('big_share', v)} min={0.1} max={100} step={0.5} suffix="%" />
                  </label>
                </div>
              </div>
              <p className="text-[11px] text-muted">Changes apply right away, also to a boss that's already running.</p>
            </>
          )}
        </div>
      </div>
      <ConfirmDialog open={confirmStop} title="End the boss now?" confirmLabel="End boss"
        body={`It escapes and only the top 3 get ${saved?.reward_escape ?? 1} chest${saved?.reward_escape === 1 ? '' : 's'} each.`}
        onConfirm={stop} onClose={() => setConfirmStop(false)} />
    </Panel>
  );
}
