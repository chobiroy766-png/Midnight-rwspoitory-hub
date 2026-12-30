import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { BarChart3, BellRing, Bot, CalendarClock, Check, DoorOpen, Download, Gamepad2, Hash, Heart, Medal, Megaphone, MessageCircle, MessageSquareText, Palette, RotateCcw, Save, Search, Shield, SlidersHorizontal, Smile, Sparkles, SquareSlash, Ticket, TimerOff, PartyPopper, UserCircle2, Users as UsersIcon, Wrench, Zap, type LucideIcon, TrendingUp } from 'lucide-react';
import { getBot, getDiscordChannels, getDiscordRoles, getEmojis, getPublicSummary, getSettings, patchSettings, postPanel, postPingPanel, previewStats } from '../api/client';
import { BrandMark } from '../components/layout/AppShell';
import type { AlertType, DiscordChannel, DiscordRole, Game, Settings as SettingsData, SettingsPatch, Snowflake } from '../api/types';
import { ALERT_META } from '../components/alerts';
import { VouchImports } from '../components/VouchImports';
import { ChannelPicker, RolePicker } from '../components/ui/Picker';
import { QuickReplies } from '../components/QuickReplies';
import { LevelsEditor } from '../components/LevelsEditor';
import { AiPlayground, AiStatusBar } from '../components/AiPlayground';
import { EmptyState, ErrorState, GameIcon, PageHeader, Skeleton, SkeletonRows, Spinner, Toggle } from '../components/ui/basics';
import { cn, duration, fmtNum } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useGames } from '../lib/games';
import { useToast } from '../lib/toast';

const SECTIONS: [string, string, LucideIcon, string][] = [
  ['general', 'General', SlidersHorizontal, '#3987e5'], ['intake', 'Ticket intake', DoorOpen, '#199e70'], ['limits', 'Tickets & helpers', Ticket, '#3987e5'],
  ['autoclose', 'Auto-close', TimerOff, '#c98500'], ['notifications', 'Customer DMs', MessageCircle, '#64D2FF'], ['profile', 'Bot profile', UserCircle2, '#9085e9'],
  ['ai', 'AI assistant', Sparkles, '#9085e9'], ['features', 'Member features', Heart, '#d55181'], ['fun', 'Member fun', PartyPopper, '#FF9F0A'], ['growth', 'Growth', TrendingUp, '#57F287'], ['tools', 'Helper tools', Wrench, '#64D2FF'],
  ['levels', 'Levels & milestones', Medal, '#F1C45A'], ['community', 'Community', UsersIcon, '#199e70'], ['stats', 'Stats channels', BarChart3, '#3987e5'],
  ['replies', 'Quick replies', MessageSquareText, '#64D2FF'], ['loa', 'LOA', CalendarClock, '#5E9BFF'], ['alerts', 'Admin alerts', BellRing, '#e66767'],
  ['games', 'Games', Gamepad2, '#d95926'], ['channels', 'Channels & roles', Hash, '#9AA3B8'], ['imports', 'Import vouches', Download, '#9AA3B8'],
  ['commands', 'Slash commands', SquareSlash, '#9AA3B8'], ['branding', 'Branding', Palette, '#d55181'], ['emojis', 'Emojis', Smile, '#F1C45A'],
  ['panel', 'Panel', Megaphone, '#3987e5'], ['bot', 'Bot status', Bot, '#199e70'],
];
const SECTION_META = Object.fromEntries(SECTIONS.map(([id, , icon, color]) => [id, { icon, color }]));

const ALERT_TYPES: AlertType[] = ['admin_call', 'long_wait', 'report', 'loa', 'auto_close_soon', 'transcript_failed'];

const COMMANDS: { name: string; who: 'Everyone' | 'Helpers' | 'Admins'; desc: string }[] = [
  { name: '/progress', who: 'Everyone', desc: 'Messages left until the next ticket' },
  { name: '/stats [helper]', who: 'Everyone', desc: 'Vouch stats of a helper' },
  { name: '/leaderboard', who: 'Everyone', desc: 'Top helpers by vouches' },
  { name: '/vouchcard [id]', who: 'Everyone', desc: 'Show a vouch card as an image' },
  { name: '/verify code', who: 'Everyone', desc: 'Check whether a vouch card is genuine' },
  { name: '/queue', who: 'Everyone', desc: 'Carries waiting per game and helpers online' },
  { name: '/dashboard', who: 'Everyone', desc: 'Link to this dashboard' },
  { name: '/report helper reason', who: 'Everyone', desc: 'Report a helper to the admins' },
  { name: '/duty [on|off]', who: 'Helpers', desc: 'Go on or off duty' },
  { name: '/note text', who: 'Helpers', desc: 'Internal note in a ticket, shown in the dashboard' },
  { name: '/loa request|status|end', who: 'Helpers', desc: 'Ask for a break, check it, or come back early' },
  { name: '/loa list|approve|deny|give', who: 'Admins', desc: 'Handle LOA requests or put a helper on LOA' },
  { name: '/tickets pause|resume', who: 'Admins', desc: 'Stop or allow new tickets' },
  { name: '/announce channel', who: 'Admins', desc: 'Post a styled announcement' },
  { name: '/weekly_report', who: 'Admins', desc: 'Post last week’s report now' },
  { name: '/update_post [version]', who: 'Admins', desc: 'Post the update for members again' },
  { name: '/profile [user]', who: 'Everyone', desc: 'Level, carries, favorite helper, raffle entries' },
  { name: '/favorite set|clear', who: 'Everyone', desc: 'Your favorite helper gets pinged on your tickets' },
  { name: '/notify game', who: 'Everyone', desc: 'DM when a helper for that game goes on duty' },
  { name: '/raffle info', who: 'Everyone', desc: 'Your entries in the monthly vouch raffle' },
  { name: '/raffle draw|prize', who: 'Admins', desc: 'Draw the winner or set the prize' },
  { name: '/helper_of_month', who: 'Admins', desc: 'Post last month’s helper of the month now' },
  { name: '/roblox set|remove|show', who: 'Everyone', desc: 'Link your Roblox account, helpers see it on your ticket' },
  { name: '/ps set|remove|list', who: 'Helpers', desc: 'Save private server links per game' },
  { name: '/ps send', who: 'Helpers', desc: 'Share your private server in the ticket' },
  { name: '/reply name', who: 'Helpers', desc: 'Send a saved quick reply in the ticket' },
  { name: '/usernote add|list|remove', who: 'Helpers', desc: 'Internal notes about a customer, only staff see them' },
  { name: '/levelroles', who: 'Admins', desc: 'Give everyone the role of their level now' },
  { name: '/assistant on|off', who: 'Helpers', desc: 'Turn the AI assistant on or off in a ticket' },
  { name: '/daily', who: 'Everyone', desc: 'Claim your daily streak' },
  { name: '/wordgame top|stats', who: 'Everyone', desc: 'Word game leaderboard and your stats' },
  { name: '/wordgame start', who: 'Admins', desc: 'Start a word game round for everyone' },
  { name: '/birthday set|remove|upcoming', who: 'Everyone', desc: 'Save your birthday, see whose is next' },
  { name: '/suggest idea', who: 'Everyone', desc: 'Suggest an idea, others vote on it' },
  { name: '/suggestion id status', who: 'Admins', desc: 'Accept, decline or finish a suggestion' },
  { name: '/giveaway start|end|reroll', who: 'Admins', desc: 'Run a giveaway members join with one button' },
  { name: '/pingroles', who: 'Admins', desc: 'Post the game ping role panel' },
  { name: '/vouch_add helper amount', who: 'Admins', desc: 'Import up to 100 old vouches for a helper' },
  { name: '/vouch_imports helper', who: 'Admins', desc: 'List imported vouches of a helper' },
  { name: '/vouch_import_remove id', who: 'Admins', desc: 'Remove an import again' },
  { name: '/vouch_repost id', who: 'Admins', desc: 'Post a vouch card to the vouch channel again' },
  { name: '/cooldown_reset user', who: 'Admins', desc: 'Let a user open a ticket right away' },
  { name: '/blacklist add, remove, check, list', who: 'Admins', desc: 'Block users from tickets and applying' },
  { name: '/panel', who: 'Admins', desc: 'Post the carry panel' },
  { name: '/status', who: 'Admins', desc: 'Bot status card' },
  { name: '/emojis', who: 'Admins', desc: 'Show which custom emojis are found' },
];

function Section({ id, title, desc, children }: { id: string; title: string; desc?: string; children: React.ReactNode }) {
  const meta = SECTION_META[id];
  const Icon = meta?.icon;
  return (
    <section id={id} aria-labelledby={`${id}-h`} className="glass scroll-mt-28 p-5 sm:p-6">
      <div className="flex items-start gap-3.5">
        {Icon && <span className="icon-tile h-10 w-10 ring-1 ring-inset ring-white/10" style={{ background: `linear-gradient(180deg, ${meta.color}38, ${meta.color}12)`, color: meta.color }}><Icon className="h-[18px] w-[18px]" /></span>}
        <div className="min-w-0 pt-0.5">
          <h2 id={`${id}-h`} className="text-[16px] font-semibold text-[#F5F7FB]">{title}</h2>
          {desc && <p className="mt-0.5 text-xs leading-relaxed text-muted">{desc}</p>}
        </div>
      </div>
      <div className="mt-5">{children}</div>
    </section>
  );
}

function SettingsNav() {
  const [active, setActive] = useState('general');
  const [q, setQ] = useState('');
  useEffect(() => {
    let frame = 0;
    const update = () => {
      frame = 0;
      let current = SECTIONS[0][0];
      for (const [id] of SECTIONS) {
        const el = document.getElementById(id);
        if (el && el.getBoundingClientRect().top <= Math.max(160, window.innerHeight * 0.35)) current = id;
      }
      if (window.innerHeight + window.scrollY >= document.body.scrollHeight - 4) current = SECTIONS[SECTIONS.length - 1][0];
      setActive(current);
    };
    const onScroll = () => { if (!frame) frame = requestAnimationFrame(update); };
    window.addEventListener('scroll', onScroll, { passive: true });
    const t = setTimeout(update, 400);
    return () => { window.removeEventListener('scroll', onScroll); clearTimeout(t); if (frame) cancelAnimationFrame(frame); };
  }, []);
  const shown = SECTIONS.filter(([, label]) => label.toLowerCase().includes(q.trim().toLowerCase()));
  return (
    <nav aria-label="Settings sections" className="glass-bar flex gap-1 overflow-x-auto rounded-[22px] p-2 lg:sticky lg:top-24 lg:max-h-[calc(100vh-120px)] lg:w-56 lg:shrink-0 lg:flex-col lg:overflow-y-auto">
      <label className="mb-1 hidden h-9 shrink-0 items-center gap-2 rounded-full border border-white/10 bg-black/25 px-3 lg:flex">
        <Search className="h-3.5 w-3.5 text-muted" />
        <span className="sr-only">Find a setting</span>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find a section…" className="h-full min-w-0 flex-1 bg-transparent text-[13px] outline-none placeholder:text-muted/80" />
      </label>
      {shown.map(([id, label, Icon, color]) => (
        <a key={id} href={`#${id}`} onClick={(e) => { e.preventDefault(); setActive(id); document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' }); }}
          aria-current={active === id ? 'true' : undefined}
          className={cn('flex shrink-0 items-center gap-2.5 whitespace-nowrap rounded-[12px] px-2.5 py-1.5 text-[13px] font-medium transition-all duration-200', active === id ? 'seg-active' : 'text-[#B4BCCD] hover:bg-white/[0.05] hover:text-white')}>
          <Icon className="h-4 w-4 shrink-0" style={{ color: active === id ? color : undefined }} />{label}
        </a>
      ))}
      {shown.length === 0 && <p className="px-2.5 py-2 text-xs text-muted">Nothing found</p>}
    </nav>
  );
}

const PLACEHOLDER_INFO: [string, string][] = [['{link}', 'dashboard link'], ['{waiting}', 'tickets waiting'], ['{online}', 'helpers on duty'], ['{carries_today}', 'carries today'], ['{carries}', 'carries in total']];

function BioText({ text }: { text: string }) {
  return (
    <p className="whitespace-pre-wrap break-words text-[13px] leading-relaxed text-[#DBDEE1]">
      {text.split(/(https?:\/\/\S+)/g).map((part, i) => (/^https?:\/\//.test(part) ? <span key={i} className="text-[#00A8FC] hover:underline">{part}</span> : part))}
    </p>
  );
}

function ProfilePreview({ status, bio, values }: { status: string; bio: string; values: Record<string, string> }) {
  const text = Object.entries(values).reduce((t, [k, v]) => t.split(`{${k}}`).join(v), status);
  return (
    <div className="w-full max-w-[340px] overflow-hidden rounded-[18px] bg-[#232428] shadow-[0_20px_50px_-20px_rgba(0,0,0,0.8)] ring-1 ring-white/10" aria-label="Discord profile preview">
      <div className="h-[72px] bg-gradient-to-br from-[#0A84FF] via-[#5E5CE6] to-[#64D2FF]" />
      <div className="relative px-4 pb-4">
        <div className="-mt-10 flex items-end gap-3">
          <span className="relative rounded-full bg-[#232428] p-[5px]">
            <BrandMark size={72} radius={36} glow="none" />
            <span className="absolute bottom-1.5 right-1.5 h-4 w-4 rounded-full border-[3px] border-[#232428] bg-[#23A55A]" />
          </span>
          {text && (
            <span className="relative mb-6 max-w-[190px] rounded-2xl bg-[#111214] px-3 py-1.5 text-[12px] text-[#DBDEE1] ring-1 ring-white/5">
              <span className="absolute -bottom-1 left-2 h-2.5 w-2.5 rounded-full bg-[#111214]" />
              <span className="absolute -bottom-3 left-0 h-1.5 w-1.5 rounded-full bg-[#111214]" />
              <span className="line-clamp-2 break-words">{text}</span>
            </span>
          )}
        </div>
        <p className="mt-2 flex items-center gap-1.5 text-[17px] font-bold text-white">Midnight Carry Bot <span className="rounded bg-[#5865F2] px-1 text-[10px] font-semibold leading-4 text-white">APP</span></p>
        <div className="mt-3 rounded-lg bg-[#111214] p-3">
          <p className="mb-1.5 text-[11px] font-bold uppercase tracking-[0.04em] text-[#B5BAC1]">About me</p>
          {bio ? <BioText text={bio} /> : <p className="text-[13px] italic text-[#80848E]">No bio</p>}
        </div>
      </div>
    </div>
  );
}

function Field({ label, hint, htmlFor, children }: { label: string; hint?: string; htmlFor?: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={htmlFor} className="text-xs font-medium text-[#C5CCDB]">{label}</label>
      {children}
      {hint && <p className="text-[11px] text-muted">{hint}</p>}
    </div>
  );
}

function NumberInput({ id, value, onChange, min = 0, max, suffix }: { id: string; value: number; onChange: (n: number) => void; min?: number; max?: number; suffix?: string }) {
  return (
    <div className="flex items-center gap-2">
      <input id={id} type="number" inputMode="numeric" className="input tnum w-28" value={Number.isNaN(value) ? '' : value} min={min} max={max} onChange={(e) => onChange(e.target.value === '' ? NaN : Number(e.target.value))} />
      {suffix && <span className="text-xs text-muted">{suffix}</span>}
    </div>
  );
}


const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const CARRIER_ORDER = ['Rookie', 'Skilled', 'Veteran', 'Elite', 'Master'] as const;
const LEVELS = [['Bronze', '#E39B62'], ['Silver', '#C9CDD6'], ['Gold', '#F1C45A'], ['Diamond', '#5AB8FF'], ['Legend', '#F47FFF']] as const;

function FeatureRow({ title, hint, checked, onChange, children }: { title: string; hint: string; checked: boolean; onChange: (v: boolean) => void; children?: React.ReactNode }) {
  return (
    <div className={cn('flex flex-col gap-3 rounded-xl border px-3.5 py-3 transition', checked ? 'border-white/12 bg-white/[0.04]' : 'border-white/[0.06] bg-black/10')}>
      <div className="flex items-start gap-3">
        <span className="min-w-0 flex-1"><span className="block text-sm font-medium">{title}</span><span className="block text-[11px] text-muted">{hint}</span></span>
        <Toggle checked={checked} label={title} onChange={onChange} />
      </div>
      {children && <div className={cn(!checked && 'pointer-events-none opacity-50')}>{children}</div>}
    </div>
  );
}

function PingRoles({ draft, saved, roles, channels, onChange }: {
  draft: SettingsData; saved: SettingsData | undefined; roles: DiscordRole[] | undefined; channels: DiscordChannel[] | undefined; onChange: (code: string, v: Snowflake | null) => void;
}) {
  const toast = useToast();
  const [channel, setChannel] = useState<Snowflake | null>(null);
  const [busy, setBusy] = useState(false);
  const post = async () => {
    if (!channel) return;
    setBusy(true);
    try {
      await postPingPanel(channel);
      toast.success('Ping role panel posted');
    } catch (e) {
      toast.apiError(e, 'Could not post the panel');
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="flex flex-col gap-3">
      {roles ? draft.games.map((g) => (
        <div key={g.code} className="flex items-center gap-2.5">
          <GameIcon code={g.code} size={18} />
          <span className="w-28 shrink-0 truncate text-xs">{g.name}</span>
          <div className="min-w-0 flex-1"><RolePicker id={`pr-${g.code}`} roles={roles} value={draft.engage.ping_role_ids[g.code] ?? null} original={saved?.engage.ping_role_ids[g.code] ?? null} onChange={(v) => onChange(g.code, v)} /></div>
        </div>
      )) : <Skeleton className="h-9" />}
      <div className="flex flex-wrap items-end gap-2 border-t border-white/[0.06] pt-3">
        <div className="min-w-[180px] flex-1">{channels ? <ChannelPicker id="pr-post" channels={channels} value={channel} onChange={setChannel} /> : <Skeleton className="h-9" />}</div>
        <button type="button" className="btn btn-sm" onClick={post} disabled={!channel || busy}>{busy ? <Spinner /> : <Megaphone className="h-3.5 w-3.5" />}Post panel</button>
      </div>
      <p className="text-[11px] text-muted">Save first, then post. The bot's role must be above the ping roles.</p>
    </div>
  );
}

function HourSelect({ id, value, onChange }: { id: string; value: number; onChange: (n: number) => void }) {
  return (
    <select id={id} className="input w-28" value={value} onChange={(e) => onChange(Number(e.target.value))}>
      {Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{String(h).padStart(2, '0')}:00</option>)}
    </select>
  );
}

function diff(a: SettingsData, b: SettingsData): SettingsPatch {
  const p: Record<string, unknown> = {};
  for (const k of Object.keys(b) as (keyof SettingsData)[]) {
    if (JSON.stringify(a[k]) === JSON.stringify(b[k])) continue;
    const bv = b[k];
    if (bv && typeof bv === 'object' && !Array.isArray(bv)) {
      const sub: Record<string, unknown> = {};
      for (const [sk, sv] of Object.entries(bv)) if (JSON.stringify((a[k] as Record<string, unknown>)[sk]) !== JSON.stringify(sv)) sub[sk] = sv;
      p[k] = sub;
    } else p[k] = bv;
  }
  return p as SettingsPatch;
}

export default function Settings() {
  const st = useApi(getSettings, []);
  const channels = useApi(getDiscordChannels, []);
  const roles = useApi(getDiscordRoles, []);
  const emojis = useApi(getEmojis, []);
  const bot = useApi(getBot, []);
  const { refresh: refreshGames } = useGames();
  const toast = useToast();
  const [sp] = useSearchParams();
  const [draft, setDraft] = useState<SettingsData | null>(null);
  const [saving, setSaving] = useState(false);
  const [panelChannel, setPanelChannel] = useState<Snowflake | ''>('');
  const [posting, setPosting] = useState(false);
  const stats = useApi(previewStats, []);
  const live = useApi(getPublicSummary, []).data;
  const preview = stats.data;

  useEffect(() => {
    if (st.data) setDraft(structuredClone(st.data));
  }, [st.data]);

  useEffect(() => {
    const sec = sp.get('section');
    if (sec && draft) setTimeout(() => document.getElementById(sec)?.scrollIntoView({ behavior: 'smooth' }), 50);
  }, [sp, draft !== null]);

  useEffect(() => {
    if (!panelChannel && channels.data) setPanelChannel(channels.data.find((c) => c.name.includes('panel'))?.id ?? '');
  }, [channels.data, panelChannel]);

  const patch = useMemo(() => (st.data && draft ? diff(st.data, draft) : {}), [st.data, draft]);
  const dirty = Object.keys(patch).length > 0;
  const invalid = draft
    ? [draft.message_cooldown, draft.loyalist.messages, draft.max_runs, draft.close_delay, draft.auto_close.hours, draft.auto_close.warning_hours,
      draft.limits.max_active_tickets, draft.limits.long_wait_minutes, draft.limits.vouch_reminder_minutes, draft.limits.transcript_keep_days,
      draft.alerts.remind_minutes, draft.loa.max_days, ...Object.values(draft.loyalty_steps), draft.tools.auto_off_duty_hours,
      draft.tools.claim_response_minutes, ...draft.games.map((g) => g.queue_cap ?? 0), draft.ai.reply_delay, draft.ai.greet_minutes,
      draft.ai.max_replies, draft.ai.daily_limit, draft.fun.word_interval, draft.fun.word_seconds, draft.admin_call.min_age, draft.admin_call.cooldown].some((n) => Number.isNaN(n) || n < 0) || draft.admin_call.cooldown < 1 || draft.fun.word_seconds < 10 || !(draft.fun.word_rounds >= 1 && draft.fun.word_rounds <= 5) || !(draft.fun.chest_every >= 1 && draft.fun.chest_every <= 1000) || draft.bot_profile.bio.length > 400 || draft.bot_profile.status.some((x) => x.length > 128) || draft.ai.reply_delay < 5 || draft.ai.max_replies < 1 ||
      !/^[a-z0-9][a-z0-9.-]{2,60}$/.test(draft.ai.model) ||
      (['queue', 'online', 'carries'] as const).some((k) => !draft.stats_channels[`${k}_template`].includes('{count}')) ||
      LEVELS.some(([k], i) => i > 0 && draft.loyalty_steps[k] <= draft.loyalty_steps[LEVELS[i - 1][0]]) || draft.loyalty_steps.Bronze < 1 ||
      !(draft.rush.rounds >= 3 && draft.rush.rounds <= 30) || !(draft.rush.round_seconds >= 8 && draft.rush.round_seconds <= 40) || draft.rush.min_players < 1 ||
      CARRIER_ORDER.some((k, i) => Number.isNaN(draft.carrier_levels.steps[k]) || draft.carrier_levels.steps[k] < 1 || (i > 0 && draft.carrier_levels.steps[k] <= draft.carrier_levels.steps[CARRIER_ORDER[i - 1]])) ||
      draft.milestone_steps.length === 0 ||
      draft.auto_close.warning_hours >= draft.auto_close.hours || !/^#[0-9a-f]{6}$/i.test(draft.branding.color) || !draft.branding.name.trim()
    : false;

  useEffect(() => {
    if (!dirty) return;
    const h = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ''; };
    window.addEventListener('beforeunload', h);
    return () => window.removeEventListener('beforeunload', h);
  }, [dirty]);

  const up = (fn: (d: SettingsData) => void) => setDraft((d) => {
    if (!d) return d;
    const n = structuredClone(d);
    fn(n);
    return n;
  });
  const upGame = (code: string, fn: (g: Game) => void) => up((d) => { const g = d.games.find((x) => x.code === code); if (g) fn(g); });

  const save = async () => {
    if (!dirty || invalid) return;
    setSaving(true);
    try {
      const s = await patchSettings(patch);
      st.setData(s);
      if (patch.games) refreshGames();
      toast.success('Settings saved');
    } catch (e) {
      toast.apiError(e, 'Could not save settings');
    } finally {
      setSaving(false);
    }
  };
  const postPanelNow = async () => {
    if (!panelChannel) return;
    setPosting(true);
    try {
      await postPanel(panelChannel);
      toast.success('Carry panel posted', `#${channels.data?.find((c) => c.id === panelChannel)?.name}`);
    } catch (e) {
      toast.apiError(e, 'Could not post panel');
    } finally {
      setPosting(false);
    }
  };

  if (st.error && !st.data) return <><PageHeader title="Settings" /><div className="glass"><ErrorState error={st.error} onRetry={st.reload} /></div></>;

  return (
    <>
      <PageHeader title="Settings" subtitle="Bot configuration. Changes apply right after saving." />
      <div className="flex flex-col gap-5 lg:flex-row lg:items-start">
        <SettingsNav />

        <div className="flex min-w-0 flex-1 flex-col gap-4">
          {!draft ? Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-48 rounded-2xl" />) : (
            <>
              <Section id="general" title="General" desc="Limits that apply to every ticket.">
                <div className="grid gap-5 sm:grid-cols-3">
                  <Field label="Message cooldown" htmlFor="s-cd" hint="Messages a user must send before opening a ticket."><NumberInput id="s-cd" value={draft.message_cooldown} onChange={(v) => up((d) => { d.message_cooldown = v; })} suffix="messages" /></Field>
                  <Field label="Max runs" htmlFor="s-mr" hint="Per ticket."><NumberInput id="s-mr" value={draft.max_runs} min={1} onChange={(v) => up((d) => { d.max_runs = v; })} suffix="runs" /></Field>
                  <Field label="Close delay" htmlFor="s-cl" hint="Seconds between pressing Close and the channel being deleted."><NumberInput id="s-cl" value={draft.close_delay} onChange={(v) => up((d) => { d.close_delay = v; })} suffix="sec" /></Field>
                </div>
                <div className="mt-5 grid gap-5 sm:grid-cols-2">
                  <Field label="Call an admin after" htmlFor="s-acm" hint="Customers can only call an admin this long after opening a ticket, so helpers get a chance first."><NumberInput id="s-acm" value={draft.admin_call.min_age} max={1440} onChange={(v) => up((d) => { d.admin_call.min_age = v; })} suffix="minutes" /></Field>
                  <Field label="Time between admin calls" htmlFor="s-acc" hint="How long until the same ticket can call an admin again."><NumberInput id="s-acc" value={draft.admin_call.cooldown} min={1} max={1440} onChange={(v) => up((d) => { d.admin_call.cooldown = v; })} suffix="minutes" /></Field>
                </div>
                <div className="mt-5">
                  <FeatureRow title="First ticket without messages" hint={draft.first_ticket_free ? 'New members can open their first ticket right away. The message requirement only counts from the second ticket.' : 'Everyone, also new members, has to send the messages before their first ticket.'}
                    checked={draft.first_ticket_free} onChange={(v) => up((d) => { d.first_ticket_free = v; })} />
                </div>
                <div className="mt-2.5">
                  <div className="mb-2.5 flex flex-wrap gap-3">
                    <Field label="Midnight Loyalists need" htmlFor="s-lm" hint="Boosters need no messages at all. Loyalists need this many instead of the normal number."><NumberInput id="s-lm" value={draft.loyalist.messages} max={1000} onChange={(v) => up((d) => { d.loyalist.messages = v; })} suffix="messages" /></Field>
                    <Field label="Loyalist role" htmlFor="s-lr">{roles.data ? <RolePicker id="s-lr" roles={roles.data} value={draft.loyalist.role_id} original={st.data?.loyalist.role_id ?? null} onChange={(v) => up((d) => { d.loyalist.role_id = v; })} /> : <Skeleton className="h-9" />}</Field>
                  </div>
                  <FeatureRow title="Server tag counts as Loyalist" hint="Members who wear the Midnight server tag on their profile get the Loyalist message number too, even without the role."
                    checked={draft.tag_bypass} onChange={(v) => up((d) => { d.tag_bypass = v; })} />
                </div>
              </Section>

              <Section id="intake" title="Ticket intake" desc="Pause new tickets for maintenance or events. Open tickets keep working.">
                <div className="flex flex-col gap-4">
                  <label className="flex items-center gap-3 text-sm"><Toggle checked={draft.tickets.paused} onChange={(v) => up((d) => { d.tickets.paused = v; })} label="Pause new tickets" />{draft.tickets.paused ? <b className="text-st-progress">Tickets are paused</b> : 'Tickets are open'}</label>
                  <Field label="Reason shown to members" htmlFor="t-reason" hint="Optional. Same as /tickets pause in Discord.">
                    <input id="t-reason" className="input" maxLength={200} placeholder="e.g. Maintenance, back soon" value={draft.tickets.pause_reason} onChange={(e) => up((d) => { d.tickets.pause_reason = e.target.value; })} />
                  </Field>
                </div>
              </Section>

              <Section id="limits" title="Tickets & helpers" desc="Set a value to 0 to turn that rule off.">
                <div className="grid gap-5 sm:grid-cols-2">
                  <Field label="Max active tickets per helper" htmlFor="l-max" hint="0 = no limit."><NumberInput id="l-max" value={draft.limits.max_active_tickets} max={100} onChange={(v) => up((d) => { d.limits.max_active_tickets = v; })} suffix="tickets" /></Field>
                  <Field label="Long-wait alert after" htmlFor="l-lw" hint="Admins get an alert when nobody claims a ticket in time."><NumberInput id="l-lw" value={draft.limits.long_wait_minutes} max={1440} onChange={(v) => up((d) => { d.limits.long_wait_minutes = v; })} suffix="minutes" /></Field>
                  <Field label="Vouch reminder after" htmlFor="l-vr" hint="Reminds the customer to vouch after a finished carry."><NumberInput id="l-vr" value={draft.limits.vouch_reminder_minutes} max={1440} onChange={(v) => up((d) => { d.limits.vouch_reminder_minutes = v; })} suffix="minutes" /></Field>
                  <Field label="Keep transcripts for" htmlFor="l-tk" hint="Older transcripts are deleted from storage. 0 = keep forever."><NumberInput id="l-tk" value={draft.limits.transcript_keep_days} max={3650} onChange={(v) => up((d) => { d.limits.transcript_keep_days = v; })} suffix="days" /></Field>
                </div>
              </Section>

              <Section id="autoclose" title="Auto-close" desc="Closes inactive tickets automatically after a warning.">
                <div className="flex flex-col gap-5">
                  <label className="flex items-center gap-3 text-sm"><Toggle checked={draft.auto_close.enabled} onChange={(v) => up((d) => { d.auto_close.enabled = v; })} label="Enable auto-close" />Enable auto-close</label>
                  <div className={cn('grid gap-5 sm:grid-cols-2', !draft.auto_close.enabled && 'pointer-events-none opacity-50')}>
                    <Field label="Close after" htmlFor="s-ah"><NumberInput id="s-ah" value={draft.auto_close.hours} min={1} onChange={(v) => up((d) => { d.auto_close.hours = v; })} suffix="hours of inactivity" /></Field>
                    <Field label="Warn after" htmlFor="s-aw" hint={draft.auto_close.warning_hours >= draft.auto_close.hours ? 'Must be lower than the close time.' : undefined}><NumberInput id="s-aw" value={draft.auto_close.warning_hours} min={1} onChange={(v) => up((d) => { d.auto_close.warning_hours = v; })} suffix="hours" /></Field>
                  </div>
                </div>
              </Section>

              <Section id="notifications" title="Customer DMs" desc="Direct messages the bot sends to customers about their ticket.">
                <div className="grid gap-2 sm:grid-cols-2">
                  {([
                    ['claimed', 'Ticket claimed', 'Who carries them and a link to the ticket'],
                    ['finished', 'Carry finished', 'Reminds them to vouch'],
                    ['next_in_queue', 'You’re next', 'When their ticket moves to #1 in the queue'],
                    ['ready', 'Cooldown done', 'When they sent enough messages for their next ticket'],
                  ] as const).map(([key, label, hint]) => (
                    <div key={key} className="flex items-start gap-3 rounded-xl border border-white/[0.07] bg-black/10 px-3 py-3">
                      <span className="min-w-0 flex-1"><span className="block text-sm font-medium">{label}</span><span className="block text-[11px] text-muted">{hint}</span></span>
                      <Toggle checked={draft.notifications[key]} label={label} onChange={(v) => up((d) => { d.notifications[key] = v; })} />
                    </div>
                  ))}
                </div>
              </Section>

              <Section id="profile" title="Bot profile" desc="What people see on the bot's Discord profile. The status is the little thought bubble, the bio is the About me. Both update right after saving.">
                <div className="flex flex-col gap-6 lg:flex-row lg:items-start">
                  <div className="flex min-w-0 flex-1 flex-col gap-5">
                    <Field label="Status (thought bubble)" htmlFor="bp-status" hint="One per line, up to 10. With more than one line the bot switches every minute. Max 128 characters each.">
                      <textarea id="bp-status" className="input min-h-[96px] resize-y" value={draft.bot_profile.status.join('\n')}
                        onChange={(e) => up((d) => { d.bot_profile.status = e.target.value.split('\n').slice(0, 10); })} placeholder="🌐 {link}" />
                    </Field>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-[11px] text-muted">Live values:</span>
                      {PLACEHOLDER_INFO.map(([k, label]) => (
                        <button key={k} type="button" title={label} className="btn btn-xs" onClick={() => up((d) => {
                          const lines = d.bot_profile.status.length ? [...d.bot_profile.status] : [''];
                          lines[lines.length - 1] = `${lines[lines.length - 1]}${lines[lines.length - 1] && !lines[lines.length - 1].endsWith(' ') ? ' ' : ''}${k}`;
                          d.bot_profile.status = lines;
                        })}>{k}</button>
                      ))}
                    </div>
                    <Field label="Bio (About me)" htmlFor="bp-bio" hint="Links are clickable on Discord. Use empty lines to make it easy to read.">
                      <textarea id="bp-bio" className="input min-h-[150px] resize-y" maxLength={400} value={draft.bot_profile.bio} onChange={(e) => up((d) => { d.bot_profile.bio = e.target.value; })} />
                      <span className={cn('tnum self-end text-[10px]', draft.bot_profile.bio.length > 380 ? 'text-st-progress' : 'text-muted')}>{draft.bot_profile.bio.length} / 400</span>
                    </Field>
                  </div>
                  <div className="flex flex-col items-center gap-2 lg:w-[340px] lg:shrink-0">
                    <ProfilePreview status={draft.bot_profile.status.find((x) => x.trim()) ?? ''} bio={draft.bot_profile.bio}
                      values={{ link: location.host || 'example.org', waiting: String(live?.waiting ?? 3), online: String(live?.helpers_online ?? 2), carries_today: String(live?.carries_today ?? 11), carries: (live?.carries ?? 1200).toLocaleString('en') }} />
                    <p className="text-[11px] text-muted">Preview with live numbers</p>
                  </div>
                </div>
              </Section>

              <Section id="ai" title="AI assistant" desc="A Gemini-powered bot greets customers in their ticket and chats with them. It knows the queue, wait time, game info and what you write below.">
                <div className="flex flex-col gap-5">
                  <AiStatusBar dirty={!!patch.ai} />
                  <label className="flex items-center gap-3 text-sm"><Toggle checked={draft.ai.enabled} onChange={(v) => up((d) => { d.ai.enabled = v; })} label="AI assistant" />{draft.ai.enabled ? 'The assistant is on' : 'The assistant is turned off'}</label>
                  <div className={cn(!draft.ai.enabled && 'pointer-events-none opacity-50')}>
                    <FeatureRow title="Always chat" hint={draft.ai.always ? 'Chats with the customer for the whole ticket, also after a helper claimed. Sees what the helper writes and never contradicts them. No limit per ticket, only the daily limit.' : 'Only answers while nobody claimed the ticket and stops as soon as a helper writes. Customers can turn it off with a button.'}
                      checked={draft.ai.always} onChange={(v) => up((d) => { d.ai.always = v; })} />
                  </div>
                  <div className={cn('grid gap-5 sm:grid-cols-2 lg:grid-cols-4', !draft.ai.enabled && 'pointer-events-none opacity-50')}>
                    <Field label="Answer after" htmlFor="ai-delay" hint="Waits this long after the customer's last message, so it answers several messages at once."><NumberInput id="ai-delay" value={draft.ai.reply_delay} min={5} max={600} onChange={(v) => up((d) => { d.ai.reply_delay = v; })} suffix="seconds" /></Field>
                    <Field label="Greet after" htmlFor="ai-greet" hint="Says hi with the queue position if nobody claimed yet. 0 = no greeting."><NumberInput id="ai-greet" value={draft.ai.greet_minutes} max={120} onChange={(v) => up((d) => { d.ai.greet_minutes = v; })} suffix="minutes" /></Field>
                    <Field label="Answers per ticket" htmlFor="ai-max" hint={draft.ai.always ? 'Not used while Always chat is on.' : 'After that it leaves the rest to the helpers.'}><NumberInput id="ai-max" value={draft.ai.max_replies} min={1} max={50} onChange={(v) => up((d) => { d.ai.max_replies = v; })} suffix="answers" /></Field>
                    <Field label="Daily limit" htmlFor="ai-day" hint="Protects your Gemini quota. 0 = no limit."><NumberInput id="ai-day" value={draft.ai.daily_limit} max={100000} onChange={(v) => up((d) => { d.ai.daily_limit = v; })} suffix="per day" /></Field>
                    <Field label="Name" htmlFor="ai-name"><input id="ai-name" className="input" maxLength={40} value={draft.ai.name} onChange={(e) => up((d) => { d.ai.name = e.target.value; })} /></Field>
                    <Field label="Gemini model" htmlFor="ai-model" hint={/^[a-z0-9][a-z0-9.-]{2,60}$/.test(draft.ai.model) ? 'Flash-Lite is the fastest and cheapest.' : 'Use a model id like gemini-3.5-flash-lite.'}>
                      <input id="ai-model" className="input" list="ai-models" value={draft.ai.model} onChange={(e) => up((d) => { d.ai.model = e.target.value.trim(); })} />
                      <datalist id="ai-models">{['gemini-3.5-flash-lite', 'gemini-3.1-flash-lite', 'gemini-3.6-flash', 'gemini-3.8-flash'].map((m) => <option key={m} value={m} />)}</datalist>
                    </Field>
                    <div className="sm:col-span-2 lg:col-span-2">
                      <FeatureRow title="Answer in chat when mentioned" hint="Members can @mention the bot in any channel (or reply to its answer) and ask about the server: helpers per game, who's on duty, the queue, requirements, commands, their own progress. Tickets keep their own assistant." checked={draft.ai.chat} onChange={(v) => up((d) => { d.ai.chat = v; })}>
                        <Field label="Only in this channel" htmlFor="ai-cc" hint="Empty = every channel the bot can see.">{channels.data ? <ChannelPicker id="ai-cc" channels={channels.data} value={draft.ai.chat_channels[0] ?? null} original={st.data?.ai.chat_channels[0] ?? null} onChange={(v) => up((d) => { d.ai.chat_channels = v ? [v] : []; })} /> : <Skeleton className="h-9" />}</Field>
                      </FeatureRow>
                      <FeatureRow title="Summary for helpers" hint="When a helper claims, they privately get a 1–2 sentence summary of what the customer wrote." checked={draft.ai.summary} onChange={(v) => up((d) => { d.ai.summary = v; })} />
                    </div>
                  </div>
                  <Field label="What the assistant should know" htmlFor="ai-kb" hint="Rules, how carries work, common questions. Plain text, the assistant treats it as facts. Ticket facts like queue position, wait time and game info are added automatically.">
                    <textarea id="ai-kb" className="input min-h-[160px] resize-y" maxLength={6000} value={draft.ai.knowledge} onChange={(e) => up((d) => { d.ai.knowledge = e.target.value; })}
                      placeholder={'e.g.\n- You need to be online in Roblox when the helper joins.\n- One open ticket per person.\n- Problems with a helper: use /report.'} />
                    <span className="tnum self-end text-[10px] text-muted">{draft.ai.knowledge.length} / 6000</span>
                  </Field>
                  {st.data?.ai.configured && <AiPlayground name={st.data.ai.name} />}
                </div>
              </Section>

              <Section id="features" title="Member features" desc="Turn single features on or off. Off means the command tells members it's turned off and the dashboard hides it.">
                <div className="grid gap-2.5 sm:grid-cols-2">
                  <FeatureRow title="Estimated wait time" hint="Shown on the ticket, in /queue and on the dashboard." checked={draft.extras.wait_time} onChange={(v) => up((d) => { d.extras.wait_time = v; })} />
                  <FeatureRow title="Favorite helper" hint="/favorite. The favorite gets pinged on new tickets when on duty." checked={draft.extras.favorite} onChange={(v) => up((d) => { d.extras.favorite = v; })} />
                  <FeatureRow title="Helper online alert" hint="/notify. One DM when a helper for a game goes on duty." checked={draft.extras.notify} onChange={(v) => up((d) => { d.extras.notify = v; })} />
                  <FeatureRow title="Customer levels" hint="Bronze to Legend for customers, one step closer with every finished ticket. Shown on tickets and in /profile. Set the numbers under Levels." checked={draft.extras.loyalty} onChange={(v) => up((d) => { d.extras.loyalty = v; })} />
                  <FeatureRow title="Carrier levels" hint="Rookie to Master for helpers, one step closer with every carry they finish. Roles, a level up post and /profile. Set the numbers under Levels." checked={draft.carrier_levels.enabled} onChange={(v) => up((d) => { d.carrier_levels.enabled = v; })} />
                  <FeatureRow title="Chat log by DM" hint="Customers get the chat log as a file after closing." checked={draft.extras.transcript_dm} onChange={(v) => up((d) => { d.extras.transcript_dm = v; })} />
                  <FeatureRow title="Vouch raffle" hint="/raffle. Every vouch is one entry. Draw it under Rewards." checked={draft.extras.raffle} onChange={(v) => up((d) => { d.extras.raffle = v; })}>
                    <Field label="Default prize" htmlFor="x-prize" hint="Used when a round has no own prize.">
                      <input id="x-prize" className="input" maxLength={120} placeholder="e.g. 1 free carry" value={draft.extras.raffle_prize} onChange={(e) => up((d) => { d.extras.raffle_prize = e.target.value; })} />
                    </Field>
                  </FeatureRow>
                  <FeatureRow title="Helper of the month" hint="Posted in the report channel on the 1st of every month (UTC)." checked={draft.extras.helper_of_month} onChange={(v) => up((d) => { d.extras.helper_of_month = v; })}>
                    <Field label="Post from" htmlFor="x-hh"><HourSelect id="x-hh" value={draft.extras.hotm_hour} onChange={(v) => up((d) => { d.extras.hotm_hour = v; })} /></Field>
                  </FeatureRow>
                </div>
              </Section>

              <Section id="fun" title="Member fun" desc="Things that keep members active between carries. Each one can be switched off on its own.">
                <div className="grid gap-2.5 sm:grid-cols-2">
                  <FeatureRow title="Item Rush" hint="A live quiz in voice channels: everyone guesses a blurry chest item, faster answers score more. Start it with /rush play or the rocket (🚀) in a voice channel. Results are posted in the voice chat." checked={draft.rush.enabled} onChange={(v) => up((d) => { d.rush.enabled = v; })}>
                    <div className="flex flex-wrap gap-3">
                      <Field label="Rounds" htmlFor="ru-r"><NumberInput id="ru-r" value={draft.rush.rounds} min={3} max={30} onChange={(v) => up((d) => { d.rush.rounds = v; })} suffix="rounds" /></Field>
                      <Field label="Time per round" htmlFor="ru-s"><NumberInput id="ru-s" value={draft.rush.round_seconds} min={8} max={40} onChange={(v) => up((d) => { d.rush.round_seconds = v; })} suffix="sec" /></Field>
                      <Field label="Winner gets" htmlFor="ru-c1"><NumberInput id="ru-c1" value={draft.rush.chests_first} max={20} onChange={(v) => up((d) => { d.rush.chests_first = v; })} suffix="chests" /></Field>
                      <Field label="Second place gets" htmlFor="ru-c2"><NumberInput id="ru-c2" value={draft.rush.chests_second} max={20} onChange={(v) => up((d) => { d.rush.chests_second = v; })} suffix="chests" /></Field>
                      <Field label="Chests need" htmlFor="ru-m" hint="Fewer players = no chests"><NumberInput id="ru-m" value={draft.rush.min_players} min={1} max={20} onChange={(v) => up((d) => { d.rush.min_players = v; })} suffix="players" /></Field>
                      <Field label="Max chest games" htmlFor="ru-d" hint="Per person per day"><NumberInput id="ru-d" value={draft.rush.daily_rewards} max={50} onChange={(v) => up((d) => { d.rush.daily_rewards = v; })} suffix="a day" /></Field>
                    </div>
                  </FeatureRow>
                  <FeatureRow title="Word game" hint="The bot posts letters, the longest word containing them wins. Rounds start automatically when the channel is active, or when an admin uses /wordgame start. Everyone in the channel plays the same round." checked={draft.fun.word_game} onChange={(v) => up((d) => { d.fun.word_game = v; })}>
                    <div className="flex flex-col gap-3">
                      <Field label="Channel" htmlFor="fn-wc">{channels.data ? <ChannelPicker id="fn-wc" channels={channels.data} value={draft.fun.word_channel_id} original={st.data?.fun.word_channel_id ?? null} onChange={(v) => up((d) => { d.fun.word_channel_id = v; })} /> : <Skeleton className="h-9" />}</Field>
                      <Field label="Ping role" htmlFor="fn-wp" hint="Pinged when a match starts. Members get it with the button under the ping or /wordgame ping. Empty = the bot creates a “Word Game” role.">{roles.data ? <RolePicker id="fn-wp" roles={roles.data} value={draft.fun.word_ping_role_id} original={st.data?.fun.word_ping_role_id ?? null} onChange={(v) => up((d) => { d.fun.word_ping_role_id = v; })} /> : <Skeleton className="h-9" />}</Field>
                      <div className="flex flex-wrap gap-3">
                        <Field label="Auto round every" htmlFor="fn-wi" hint="0 = only with /wordgame start"><NumberInput id="fn-wi" value={draft.fun.word_interval} max={1440} onChange={(v) => up((d) => { d.fun.word_interval = v; })} suffix="min" /></Field>
                        <Field label="Round length" htmlFor="fn-ws"><NumberInput id="fn-ws" value={draft.fun.word_seconds} min={10} max={180} onChange={(v) => up((d) => { d.fun.word_seconds = v; })} suffix="sec" /></Field>
                        <Field label="Rounds per match" htmlFor="fn-wr" hint="Round 1 has 1 letter, then 2, 3 … 1 = one classic round."><NumberInput id="fn-wr" value={draft.fun.word_rounds} min={1} max={5} onChange={(v) => up((d) => { d.fun.word_rounds = v; })} suffix="rounds" /></Field>
                      </div>
                    </div>
                  </FeatureRow>
                  <FeatureRow title="Chests" hint="Members earn a chest by chatting and open it with /chest open in the chest channel, where everyone sees what they pull. Inside: a collectible item from our games (Common to Mythic) or a perk like a cooldown skip, raffle entries or a bonus chest. The bot reacts with 🎁 when someone earns one." checked={draft.fun.chests} onChange={(v) => up((d) => { d.fun.chests = v; })}>
                    <div className="flex flex-col gap-3">
                      <Field label="Chest channel" htmlFor="fn-cc" hint="Where chests are opened and collections are shown.">{channels.data ? <ChannelPicker id="fn-cc" channels={channels.data} value={draft.fun.chest_channel_id} original={st.data?.fun.chest_channel_id ?? null} onChange={(v) => up((d) => { d.fun.chest_channel_id = v; })} /> : <Skeleton className="h-9" />}</Field>
                      <Field label="Messages count in" htmlFor="fn-ec">{channels.data ? <ChannelPicker id="fn-ec" channels={channels.data} value={draft.fun.chest_earn_channel_id} original={st.data?.fun.chest_earn_channel_id ?? null} onChange={(v) => up((d) => { d.fun.chest_earn_channel_id = v; })} /> : <Skeleton className="h-9" />}</Field>
                      <Field label="One chest every" htmlFor="fn-ce" hint="Only messages with 3+ characters count, at most one every 5 seconds per person. Admins can hand out extra chests with /chest give."><NumberInput id="fn-ce" value={draft.fun.chest_every} min={1} max={1000} onChange={(v) => up((d) => { d.fun.chest_every = v; })} suffix="messages" /></Field>
                    </div>
                  </FeatureRow>
                  <FeatureRow title="Suggestions" hint="Members post ideas with /suggest or on the dashboard, everyone votes with 👍 👎. You decide on the Suggestions page." checked={draft.fun.suggestions} onChange={(v) => up((d) => { d.fun.suggestions = v; })}>
                    <Field label="Channel" htmlFor="fn-sc">{channels.data ? <ChannelPicker id="fn-sc" channels={channels.data} value={draft.fun.suggest_channel_id} original={st.data?.fun.suggest_channel_id ?? null} onChange={(v) => up((d) => { d.fun.suggest_channel_id = v; })} /> : <Skeleton className="h-9" />}</Field>
                  </FeatureRow>
                  <FeatureRow title="Birthdays" hint="Members save their birthday with /birthday set, the bot wishes them in the channel on the day." checked={draft.fun.birthdays} onChange={(v) => up((d) => { d.fun.birthdays = v; })}>
                    <div className="flex flex-wrap items-end gap-3">
                      <div className="min-w-[200px] flex-1"><Field label="Channel" htmlFor="fn-bc">{channels.data ? <ChannelPicker id="fn-bc" channels={channels.data} value={draft.fun.birthday_channel_id} original={st.data?.fun.birthday_channel_id ?? null} onChange={(v) => up((d) => { d.fun.birthday_channel_id = v; })} /> : <Skeleton className="h-9" />}</Field></div>
                      <Field label="From (UTC)" htmlFor="fn-bh"><HourSelect id="fn-bh" value={draft.fun.birthday_hour} onChange={(v) => up((d) => { d.fun.birthday_hour = v; })} /></Field>
                    </div>
                  </FeatureRow>
                  <FeatureRow title="Achievements" hint="12 badges for carries, vouches, streaks, the word game and more. Shown in /profile and on the dashboard." checked={draft.fun.achievements} onChange={(v) => up((d) => { d.fun.achievements = v; })} />
                  <FeatureRow title="Giveaways" hint="Start giveaways on the Rewards page or with /giveaway. Members join with one button, winners are drawn automatically." checked={draft.engage.giveaways} onChange={(v) => up((d) => { d.engage.giveaways = v; })} />
                  <FeatureRow title="Level-up shoutouts" hint="When a member reaches a new level (Bronze, Silver …) the bot congratulates them in a channel." checked={draft.engage.levelup} onChange={(v) => up((d) => { d.engage.levelup = v; })}>
                    <Field label="Channel" htmlFor="en-lc">{channels.data ? <ChannelPicker id="en-lc" channels={channels.data} value={draft.engage.levelup_channel_id} original={st.data?.engage.levelup_channel_id ?? null} onChange={(v) => up((d) => { d.engage.levelup_channel_id = v; })} /> : <Skeleton className="h-9" />}</Field>
                  </FeatureRow>
                  <FeatureRow title="Counting game" hint="Members count up together, one number each. Wrong number or counting twice in a row resets it. Keeps the record." checked={draft.engage.counting} onChange={(v) => up((d) => { d.engage.counting = v; })}>
                    <Field label="Channel" htmlFor="en-cc">{channels.data ? <ChannelPicker id="en-cc" channels={channels.data} value={draft.engage.counting_channel_id} original={st.data?.engage.counting_channel_id ?? null} onChange={(v) => up((d) => { d.engage.counting_channel_id = v; })} /> : <Skeleton className="h-9" />}</Field>
                  </FeatureRow>
                  <FeatureRow title="Game ping roles" hint="A panel with a button per game. Members pick which game pings they want. Post it with /pingroles or below." checked={draft.engage.ping_roles} onChange={(v) => up((d) => { d.engage.ping_roles = v; })}>
                    <PingRoles draft={draft} saved={st.data} roles={roles.data} channels={channels.data} onChange={(code, v) => up((d) => { d.engage.ping_role_ids[code] = v; })} />
                  </FeatureRow>
                  <div className="sm:col-span-2">
                    <FeatureRow title="Welcome new members" hint="Greets new members and tells them how to get a carry. Placeholders: {user} {name} {members} {server} {messages}." checked={draft.engage.welcome} onChange={(v) => up((d) => { d.engage.welcome = v; })}>
                      <div className="grid gap-3 lg:grid-cols-[1fr_1.4fr]">
                        <div className="flex flex-col gap-3">
                          <Field label="Channel" htmlFor="en-wc">{channels.data ? <ChannelPicker id="en-wc" channels={channels.data} value={draft.engage.welcome_channel_id} original={st.data?.engage.welcome_channel_id ?? null} onChange={(v) => up((d) => { d.engage.welcome_channel_id = v; })} /> : <Skeleton className="h-9" />}</Field>
                          <label className="flex items-center gap-3 text-sm"><Toggle checked={draft.engage.welcome_dm} onChange={(v) => up((d) => { d.engage.welcome_dm = v; })} label="Also by DM" />Also send it as a DM</label>
                        </div>
                        <Field label="Message" htmlFor="en-wm">
                          <textarea id="en-wm" className="input min-h-[130px] resize-y" maxLength={1500} value={draft.engage.welcome_message} onChange={(e) => up((d) => { d.engage.welcome_message = e.target.value; })} />
                        </Field>
                      </div>
                    </FeatureRow>
                  </div>
                  <FeatureRow title="Daily streak" hint="Members claim /daily (or on the dashboard) once a day. Streaks unlock achievements at 7 and 30 days." checked={draft.fun.daily} onChange={(v) => up((d) => { d.fun.daily = v; })} />
                </div>
              </Section>

              <Section id="growth" title="Growth" desc="Bring new people in. Members earn chests for friends who stay and for bumping the server on Disboard.">
                <div className="grid gap-2.5 sm:grid-cols-2">
                  <FeatureRow title="Invite rewards" hint="Every member gets their own link with /invite link. When a friend joins with it, stays and chats, the inviter gets chests. New accounts and people who leave or rejoin don't count. Needs the Manage Server permission to read invites." checked={draft.growth.invites} onChange={(v) => up((d) => { d.growth.invites = v; })}>
                    <div className="flex flex-col gap-3">
                      <div className="flex flex-wrap gap-3">
                        <Field label="Chests per friend" htmlFor="gr-ic"><NumberInput id="gr-ic" value={draft.growth.invite_chests} max={50} onChange={(v) => up((d) => { d.growth.invite_chests = v; })} suffix="chests" /></Field>
                        <Field label="Friend must write" htmlFor="gr-im"><NumberInput id="gr-im" value={draft.growth.invite_messages} max={1000} onChange={(v) => up((d) => { d.growth.invite_messages = v; })} suffix="messages" /></Field>
                        <Field label="And stay for" htmlFor="gr-id"><NumberInput id="gr-id" value={draft.growth.invite_days} max={60} onChange={(v) => up((d) => { d.growth.invite_days = v; })} suffix="days" /></Field>
                        <Field label="Account at least" htmlFor="gr-ia" hint="Blocks fresh alt accounts"><NumberInput id="gr-ia" value={draft.growth.min_account_days} max={365} onChange={(v) => up((d) => { d.growth.min_account_days = v; })} suffix="days old" /></Field>
                      </div>
                      <Field label="Shoutout channel" htmlFor="gr-ch" hint="Where the bot thanks inviters. Empty = the chat channel where chests are earned.">{channels.data ? <ChannelPicker id="gr-ch" channels={channels.data} value={draft.growth.channel_id} original={st.data?.growth.channel_id ?? null} onChange={(v) => up((d) => { d.growth.channel_id = v; })} /> : <Skeleton className="h-9" />}</Field>
                      <Field label="Invite links point to" htmlFor="gr-ilc" hint="The channel new people land in. Empty = rules or welcome channel.">{channels.data ? <ChannelPicker id="gr-ilc" channels={channels.data} value={draft.growth.invite_channel_id} original={st.data?.growth.invite_channel_id ?? null} onChange={(v) => up((d) => { d.growth.invite_channel_id = v; })} /> : <Skeleton className="h-9" />}</Field>
                    </div>
                  </FeatureRow>
                  <FeatureRow title="Disboard bumps" hint="When someone uses /bump with the Disboard bot, they get chests and a thank you. Two hours later the bot reminds everyone to bump again in the same channel." checked={draft.growth.bump} onChange={(v) => up((d) => { d.growth.bump = v; })}>
                    <div className="flex flex-col gap-3">
                      <Field label="Chests per bump" htmlFor="gr-bc"><NumberInput id="gr-bc" value={draft.growth.bump_chests} max={20} onChange={(v) => up((d) => { d.growth.bump_chests = v; })} suffix="chests" /></Field>
                      <Field label="Ping role for the reminder" htmlFor="gr-br" hint="Optional. Leave empty to remind without a ping.">{roles.data ? <RolePicker id="gr-br" roles={roles.data} value={draft.growth.bump_ping_role_id} original={st.data?.growth.bump_ping_role_id ?? null} onChange={(v) => up((d) => { d.growth.bump_ping_role_id = v; })} /> : <Skeleton className="h-9" />}</Field>
                    </div>
                  </FeatureRow>
                </div>
              </Section>

              <Section id="tools" title="Helper tools" desc="Things that keep the queue moving and save helpers time.">
                <div className="grid gap-2.5 sm:grid-cols-2">
                  <FeatureRow title="Roblox accounts" hint="Members link their Roblox name with /roblox set. Helpers see it on the ticket." checked={draft.tools.roblox} onChange={(v) => up((d) => { d.tools.roblox = v; })} />
                  <FeatureRow title="Private server links" hint="Helpers save their links with /ps set and share them in a ticket with /ps send." checked={draft.tools.private_servers} onChange={(v) => up((d) => { d.tools.private_servers = v; })} />
                  <FeatureRow title="Claim without reply" hint="If a helper claims and doesn't write in the ticket, it goes back to the queue. They get a warning first." checked={draft.tools.claim_response_minutes > 0} onChange={(v) => up((d) => { d.tools.claim_response_minutes = v ? 15 : 0; })}>
                    <Field label="Back to the queue after" htmlFor="t-cr"><NumberInput id="t-cr" value={draft.tools.claim_response_minutes} min={1} max={240} onChange={(v) => up((d) => { d.tools.claim_response_minutes = v; })} suffix="minutes" /></Field>
                  </FeatureRow>
                  <FeatureRow title="Auto off-duty" hint="Helpers who are online in Discord but haven't done anything for a while go off duty, so the online count stays honest." checked={draft.tools.auto_off_duty_hours > 0} onChange={(v) => up((d) => { d.tools.auto_off_duty_hours = v ? 6 : 0; })}>
                    <Field label="Off duty after" htmlFor="t-od"><NumberInput id="t-od" value={draft.tools.auto_off_duty_hours} min={1} max={72} onChange={(v) => up((d) => { d.tools.auto_off_duty_hours = v; })} suffix="hours without activity" /></Field>
                  </FeatureRow>
                  <FeatureRow title="Private server links in tickets" hint="Add link / Show link buttons on tickets. Links and AOTR codes pasted in the ticket chat are hidden and saved privately. Only the customer, the helper and admins can open them, and they're deleted when the ticket closes." checked={draft.tools.ticket_links} onChange={(v) => up((d) => { d.tools.ticket_links = v; })} />
                  <FeatureRow title="Helper card when a ticket is claimed" hint="The helper's /view card with stars, hours and their team for the ticket's game is posted in the ticket when they claim it. Helpers fill it with /mycard." checked={draft.tools.helper_cards} onChange={(v) => up((d) => { d.tools.helper_cards = v; })} />
                  <FeatureRow title="Weekly recap for helpers" hint="Every week helpers who carried get a DM with their carries, vouches and rank. Sent with the weekly report." checked={draft.tools.helper_recap} onChange={(v) => up((d) => { d.tools.helper_recap = v; })} />
                </div>
              </Section>

              <Section id="levels" title="Levels & milestones" desc="Two paths: customers climb with every ticket they finish, carriers with every carry they do. Plus the vouch milestones helpers unlock.">
                <LevelsEditor
                  steps={draft.loyalty_steps}
                  onStep={(k, v) => up((d) => { d.loyalty_steps[k] = v; })}
                  roles={roles.data}
                  levelRoles={draft.level_roles}
                  savedRoles={st.data?.level_roles}
                  onRole={(k, v) => up((d) => { d.level_roles[k] = v; })}
                  milestones={draft.milestone_steps}
                  onMilestones={(v) => up((d) => { d.milestone_steps = v; })}
                  carrierSteps={draft.carrier_levels.steps}
                  onCarrierStep={(k, v) => up((d) => { d.carrier_levels.steps[k] = v; })}
                  carrierRoles={draft.carrier_levels.roles}
                  savedCarrierRoles={st.data?.carrier_levels.roles}
                  onCarrierRole={(k, v) => up((d) => { d.carrier_levels.roles[k] = v; })}
                />
              </Section>

              <Section id="community" title="Community" desc="Weekly report and vouch milestones.">
                <div className="grid gap-5 sm:grid-cols-2">
                  <div className="flex flex-col gap-3">
                    <label className="flex items-center gap-3 text-sm"><Toggle checked={draft.community.weekly_report} onChange={(v) => up((d) => { d.community.weekly_report = v; })} label="Weekly report" />Post a weekly report</label>
                    <div className={cn('flex flex-wrap gap-3', !draft.community.weekly_report && 'pointer-events-none opacity-50')}>
                      <Field label="Day" htmlFor="c-day">
                        <select id="c-day" className="input w-36" value={draft.community.weekly_report_day} onChange={(e) => up((d) => { d.community.weekly_report_day = Number(e.target.value); })}>
                          {DAYS.map((name, i) => <option key={name} value={i}>{name}</option>)}
                        </select>
                      </Field>
                      <Field label="From (UTC)" htmlFor="c-hour"><HourSelect id="c-hour" value={draft.community.weekly_report_hour} onChange={(v) => up((d) => { d.community.weekly_report_hour = v; })} /></Field>
                    </div>
                    <Field label="Report channel" htmlFor="c-rep" hint="Where the weekly report goes.">
                      {channels.data ? <ChannelPicker id="c-rep" channels={channels.data} value={draft.channels.report_channel_id} original={st.data?.channels.report_channel_id ?? null} onChange={(v) => up((d) => { d.channels.report_channel_id = v; })} /> : <Skeleton className="h-9" />}
                    </Field>
                    <Field label="Update channel" htmlFor="c-upd" hint="The bot posts what's new for members here after every update.">
                      {channels.data ? <ChannelPicker id="c-upd" channels={channels.data} value={draft.channels.updates_channel_id} original={st.data?.channels.updates_channel_id ?? null} onChange={(v) => up((d) => { d.channels.updates_channel_id = v; })} /> : <Skeleton className="h-9" />}
                    </Field>
                    <Field label="Update ping role" htmlFor="r-upd" hint="Pinged in every update post.">
                      {roles.data ? <RolePicker id="r-upd" roles={roles.data} value={draft.roles.updates_role_id} original={st.data?.roles.updates_role_id ?? null} onChange={(v) => up((d) => { d.roles.updates_role_id = v; })} /> : <Skeleton className="h-9" />}
                    </Field>
                  </div>
                  <div className="flex flex-col gap-3">
                    <label className="flex items-center gap-3 text-sm"><Toggle checked={draft.community.milestones} onChange={(v) => up((d) => { d.community.milestones = v; })} label="Milestones" />Celebrate vouch milestones</label>
                    <p className="text-[11px] leading-relaxed text-muted">At {draft.milestone_steps.join(', ')} vouches the bot congratulates the helper in the vouch channel and by DM. Change the numbers under Levels &amp; milestones.</p>
                  </div>
                </div>
              </Section>

              <Section id="stats" title="Stats channels" desc="Voice channels whose names show live numbers, like “Queue: 4”. Updated every 10 minutes (Discord's limit).">
                {channels.data ? (
                  <div className="flex flex-col gap-4">
                    {([['queue', 'Tickets waiting'], ['online', 'Helpers online'], ['carries', 'Carries done']] as const).map(([k, label]) => {
                      const tpl = draft.stats_channels[`${k}_template`];
                      return (
                        <div key={k} className="grid gap-3 sm:grid-cols-[1fr_1fr]">
                          <Field label={`${label} · channel`} htmlFor={`sc-${k}`}>
                            <ChannelPicker id={`sc-${k}`} type="voice" channels={channels.data!} value={draft.stats_channels[`${k}_channel_id`]} original={st.data?.stats_channels[`${k}_channel_id`] ?? null}
                              onChange={(v) => up((d) => { d.stats_channels[`${k}_channel_id`] = v; })} />
                          </Field>
                          <Field label="Name" htmlFor={`st-${k}`} hint={tpl.includes('{count}') ? `Shows as “${tpl.replace('{count}', String(preview?.[k] ?? 0))}”` : 'Needs {count} in it.'}>
                            <input id={`st-${k}`} className="input" maxLength={90} value={tpl} onChange={(e) => up((d) => { d.stats_channels[`${k}_template`] = e.target.value; })} />
                          </Field>
                        </div>
                      );
                    })}
                    <p className="text-[11px] text-muted">Tip: make the voice channels so nobody can join (deny Connect), they're only there to show the number.</p>
                  </div>
                ) : <SkeletonRows rows={3} />}
              </Section>

              <Section id="loa" title="LOA" desc="Leave of absence for helpers. While on LOA they don't count as available and can't claim tickets.">
                <div className="grid gap-5 sm:grid-cols-3">
                  <label className="flex items-center gap-3 text-sm sm:col-span-3"><Toggle checked={draft.loa.require_approval} onChange={(v) => up((d) => { d.loa.require_approval = v; })} label="Require approval" />{draft.loa.require_approval ? 'Admins approve every request' : 'Requests are approved automatically'}</label>
                  <Field label="Longest LOA" htmlFor="loa-max"><NumberInput id="loa-max" value={draft.loa.max_days} min={1} max={365} onChange={(v) => up((d) => { d.loa.max_days = v; })} suffix="days" /></Field>
                  <div className="sm:col-span-2">
                    <Field label="LOA role (optional)" htmlFor="loa-role" hint="Given while a helper is on LOA and removed afterwards.">
                      {roles.data ? <RolePicker id="loa-role" roles={roles.data} value={draft.roles.loa_role_id} original={st.data?.roles.loa_role_id ?? null} onChange={(v) => up((d) => { d.roles.loa_role_id = v; })} /> : <Skeleton className="h-9" />}
                    </Field>
                  </div>
                </div>
              </Section>

              <Section id="alerts" title="Admin alerts" desc="Which alerts admins also get as a Discord DM, and how often open alerts are repeated.">
                <div className="flex flex-col gap-5">
                  <div className="grid gap-2 sm:grid-cols-2">
                    {ALERT_TYPES.map((t) => {
                      const m = ALERT_META[t];
                      const on = draft.alerts.dm_types.includes(t);
                      return (
                        <div key={t} className={cn('flex items-center gap-3 rounded-xl border px-3 py-2.5 transition', on ? 'border-white/15 bg-white/[0.05]' : 'border-white/[0.06] bg-black/10')}>
                          <span className="icon-tile h-8 w-8" style={{ background: m.bg, color: m.fg }}><m.icon className="h-4 w-4" /></span>
                          <span className="flex-1 text-sm font-medium">{m.label}</span>
                          <Toggle checked={on} label={`DM for ${m.label}`} onChange={(v) => up((d) => { d.alerts.dm_types = v ? [...d.alerts.dm_types, t] : d.alerts.dm_types.filter((x) => x !== t); })} />
                        </div>
                      );
                    })}
                  </div>
                  <Field label="Who gets the DMs" htmlFor="a-users" hint="User IDs separated by commas. Empty = every admin gets them.">
                    <input id="a-users" className="input tnum" placeholder="e.g. Discord ID" value={draft.alerts.dm_user_ids.join(', ')}
                      onChange={(e) => up((d) => { d.alerts.dm_user_ids = e.target.value.split(/[\s,]+/).filter((x) => /^\d{15,21}$/.test(x)); })} />
                  </Field>
                  <Field label="Repeat open alerts every" htmlFor="a-rm" hint="0 = send the DM only once."><NumberInput id="a-rm" value={draft.alerts.remind_minutes} max={1440} onChange={(v) => up((d) => { d.alerts.remind_minutes = v; })} suffix="minutes" /></Field>
                </div>
              </Section>

              <Section id="games" title="Games" desc="Games customers can open tickets for, and the role helpers need.">
                <div className="flex flex-col divide-y divide-white/[0.06]">
                  {draft.games.map((g) => (
                    <div key={g.code} className="flex flex-wrap items-center gap-3 py-3 first:pt-0 last:pb-0">
                      <GameIcon code={g.code} size={34} />
                      <div className="flex min-w-[180px] flex-1 flex-col gap-1">
                        <label className="sr-only" htmlFor={`g-${g.code}`}>Display name for {g.code}</label>
                        <input id={`g-${g.code}`} className="input h-8" value={g.name} onChange={(e) => upGame(g.code, (x) => { x.name = e.target.value; })} />
                        <span className="tnum text-[11px] text-muted">code {g.code}</span>
                      </div>
                      <div className="w-full sm:w-56">
                        <label className="sr-only" htmlFor={`gr-${g.code}`}>Helper role for {g.name}</label>
                        <RolePicker id={`gr-${g.code}`} value={g.helper_role_id} original={st.data?.games.find((x) => x.code === g.code)?.helper_role_id ?? null} roles={roles.data ?? []} onChange={(v) => upGame(g.code, (x) => { x.helper_role_id = v; })} />
                      </div>
                      <input type="color" aria-label={`Color for ${g.name}`} title="Game color" className="h-8 w-10 cursor-pointer rounded-lg border border-white/10 bg-transparent" value={/^#[0-9a-f]{6}$/i.test(g.color) ? g.color : '#ED4245'} onChange={(e) => upGame(g.code, (x) => { x.color = e.target.value.toUpperCase(); })} />
                      <label className="flex items-center gap-2 text-xs text-muted"><Toggle checked={g.enabled} label={`${g.name} enabled`} onChange={(v) => upGame(g.code, (x) => { x.enabled = v; })} />{g.enabled ? 'Enabled' : 'Disabled'}</label>
                      <div className="grid w-full gap-3 pl-0 sm:grid-cols-[1fr_auto] sm:pl-[46px]">
                        <Field label="Info for customers (optional)" htmlFor={`gi-${g.code}`} hint="Shown when they pick the game and on the ticket, e.g. requirements.">
                          <textarea id={`gi-${g.code}`} className="input min-h-[60px] resize-y" maxLength={500} value={g.info ?? ''} placeholder="e.g. What you need before the carry, like a minimum level."
                            onChange={(e) => upGame(g.code, (x) => { x.info = e.target.value; })} />
                        </Field>
                        <Field label="Queue limit" htmlFor={`gq-${g.code}`} hint="0 = no limit. Boosters skip it.">
                          <NumberInput id={`gq-${g.code}`} value={g.queue_cap ?? 0} max={100} onChange={(v) => upGame(g.code, (x) => { x.queue_cap = v; })} suffix="waiting" />
                        </Field>
                      </div>
                    </div>
                  ))}
                </div>
              </Section>

              <Section id="channels" title="Channels & roles">
                {channels.error || roles.error ? <ErrorState compact error={channels.error ?? roles.error} onRetry={() => { channels.reload(); roles.reload(); }} /> : !channels.data || !roles.data ? <SkeletonRows rows={3} /> : (
                  <div className="grid gap-5 sm:grid-cols-2">
                    <Field label="Ticket category" htmlFor="c-cat"><ChannelPicker id="c-cat" type="category" channels={channels.data} value={draft.channels.ticket_category_id} original={st.data?.channels.ticket_category_id ?? null} onChange={(v) => up((d) => { d.channels.ticket_category_id = v; })} /></Field>
                    <Field label="Vouch channel" htmlFor="c-v"><ChannelPicker id="c-v" channels={channels.data} value={draft.channels.vouch_channel_id} original={st.data?.channels.vouch_channel_id ?? null} onChange={(v) => up((d) => { d.channels.vouch_channel_id = v; })} /></Field>
                    <Field label="Applications channel" htmlFor="c-a"><ChannelPicker id="c-a" channels={channels.data} value={draft.channels.application_channel_id} original={st.data?.channels.application_channel_id ?? null} onChange={(v) => up((d) => { d.channels.application_channel_id = v; })} /></Field>
                    <Field label="Transcript channel" htmlFor="c-t"><ChannelPicker id="c-t" channels={channels.data} value={draft.channels.transcript_channel_id} original={st.data?.channels.transcript_channel_id ?? null} onChange={(v) => up((d) => { d.channels.transcript_channel_id = v; })} /></Field>
                    <Field label="Event log channel" htmlFor="c-log" hint="Optional. Short log of what the bot does."><ChannelPicker id="c-log" channels={channels.data} value={draft.channels.log_channel_id} original={st.data?.channels.log_channel_id ?? null} onChange={(v) => up((d) => { d.channels.log_channel_id = v; })} /></Field>
                    <Field label="Status channel" htmlFor="c-st" hint="Optional. The bot keeps a live status card here."><ChannelPicker id="c-st" channels={channels.data} value={draft.channels.status_channel_id} original={st.data?.channels.status_channel_id ?? null} onChange={(v) => up((d) => { d.channels.status_channel_id = v; })} /></Field>
                    <Field label="Commands channel" htmlFor="c-cmd" hint="Member commands like /progress and /vouchcard only work here. Admins can use them anywhere."><ChannelPicker id="c-cmd" channels={channels.data} value={draft.channels.commands_channel_id} original={st.data?.channels.commands_channel_id ?? null} onChange={(v) => up((d) => { d.channels.commands_channel_id = v; })} /></Field>
                    <Field label="General helper role" htmlFor="r-h" hint="Optional. Helps in every game. Game roles are set under Games."><RolePicker id="r-h" roles={roles.data} value={draft.roles.helper_role_id} original={st.data?.roles.helper_role_id ?? null} onChange={(v) => up((d) => { d.roles.helper_role_id = v; })} /></Field>
                    <Field label="Admin role" htmlFor="r-a" hint="Full dashboard access, like Administrators."><RolePicker id="r-a" roles={roles.data} value={draft.roles.admin_role_id} original={st.data?.roles.admin_role_id ?? null} onChange={(v) => up((d) => { d.roles.admin_role_id = v; })} /></Field>
                    <Field label="Member role" htmlFor="r-m" hint="Only members with this role can open the community dashboard. Helpers and admins always can. Not set = everyone on the server."><RolePicker id="r-m" roles={roles.data} value={draft.roles.member_role_id} original={st.data?.roles.member_role_id ?? null} onChange={(v) => up((d) => { d.roles.member_role_id = v; })} /></Field>
                  </div>
                )}
              </Section>

              <Section id="imports" title="Import vouches" desc="Bring over vouches from the old bot. Same as /vouch_add in Discord.">
                <VouchImports />
              </Section>

              <Section id="commands" title="Slash commands" desc="Everything the bot can do in Discord, and who can use it.">
                <ul className="grid gap-2 md:grid-cols-2">
                  {COMMANDS.map((c) => {
                    const Icon = c.who === 'Admins' ? Shield : c.who === 'Helpers' ? Zap : UsersIcon;
                    return (
                      <li key={c.name} className="flex items-start gap-3 rounded-xl border border-white/[0.06] bg-black/10 px-3 py-2.5">
                        <Icon className={cn('mt-0.5 h-4 w-4 shrink-0', c.who === 'Admins' ? 'text-brand-orange' : c.who === 'Helpers' ? 'text-[#9AA3FF]' : 'text-st-open')} />
                        <span className="min-w-0 flex-1">
                          <code className="block truncate text-[13px] font-semibold text-white">{c.name}</code>
                          <span className="text-xs text-muted">{c.desc}</span>
                        </span>
                        <span className={cn('shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold', c.who === 'Admins' ? 'bg-brand-orange/15 text-[#9EDBFF]' : c.who === 'Helpers' ? 'bg-st-completed/20 text-[#9AA3FF]' : 'bg-st-open/15 text-st-open')}>{c.who}</span>
                      </li>
                    );
                  })}
                </ul>
              </Section>

              <Section id="branding" title="Branding" desc="Used in bot embeds and vouch cards.">
                <div className="flex flex-col gap-5 lg:flex-row">
                  <div className="grid flex-1 gap-5 sm:grid-cols-2">
                    <Field label="Brand name" htmlFor="b-n"><input id="b-n" className="input" value={draft.branding.name} onChange={(e) => up((d) => { d.branding.name = e.target.value; })} /></Field>
                    <Field label="Short name" htmlFor="b-s"><input id="b-s" className="input" value={draft.branding.short_name} onChange={(e) => up((d) => { d.branding.short_name = e.target.value; })} /></Field>
                    <Field label="Accent color" htmlFor="b-c" hint={!/^#[0-9a-f]{6}$/i.test(draft.branding.color) ? 'Use a 6-digit hex color like #EE5D61.' : undefined}>
                      <div className="flex items-center gap-2">
                        <input type="color" aria-label="Pick accent color" className="h-9 w-12 cursor-pointer rounded-lg border border-white/10 bg-transparent" value={/^#[0-9a-f]{6}$/i.test(draft.branding.color) ? draft.branding.color : '#EE5D61'} onChange={(e) => up((d) => { d.branding.color = e.target.value.toUpperCase(); })} />
                        <input id="b-c" className="input tnum w-32 uppercase" value={draft.branding.color} onChange={(e) => up((d) => { d.branding.color = e.target.value; })} />
                      </div>
                    </Field>
                    <p className="text-[11px] text-muted sm:col-span-2">The Christmas look is switched on the <a href="/christmas" className="text-brand hover:underline">Christmas</a> page.</p>
                  </div>
                  <div className="w-full max-w-sm overflow-hidden rounded-lg border-l-4 bg-[#2B2D31] p-4 text-[#DBDEE1]" style={{ borderColor: draft.branding.color }} aria-label="Embed preview">
                    <p className="text-[11px] font-semibold text-[#B5BAC1]">{draft.branding.short_name || 'Short name'}</p>
                    <p className="mt-1 text-sm font-semibold text-white">{draft.branding.name || 'Brand name'} · Carry panel</p>
                    <p className="mt-1 text-xs">Pick a game below to open a carry ticket. Boosters skip ahead in the queue.</p>
                    <span className="mt-3 inline-block rounded px-3 py-1.5 text-xs font-medium text-white" style={{ background: draft.branding.color }}>Open ticket</span>
                  </div>
                </div>
              </Section>
            </>
          )}

          <Section id="replies" title="Quick replies" desc="Saved messages helpers can send in a ticket with /reply. Placeholders are filled in automatically.">
            <QuickReplies />
          </Section>

          <Section id="emojis" title="Emojis" desc="Custom server emojis the bot uses, with their Unicode fallback.">
            {emojis.error ? <ErrorState compact error={emojis.error} onRetry={emojis.reload} /> : !emojis.data ? <SkeletonRows rows={3} /> : emojis.data.length === 0 ? <EmptyState title="No emoji keys" /> : (
              <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-4">
                {emojis.data.map((e) => (
                  <li key={e.key} className="flex items-center gap-3 rounded-xl border border-white/[0.07] bg-white/[0.03] p-2.5">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-white/[0.05] text-xl">
                      {e.custom_url ? <img src={e.custom_url} alt="" className="h-7 w-7" /> : <span aria-hidden="true">{e.fallback}</span>}
                    </span>
                    <span className="flex min-w-0 flex-col leading-tight">
                      <span className="truncate text-[13px] font-medium">{e.label}</span>
                      <code className="truncate text-[10px] text-muted">{e.key}</code>
                      <span className={cn('text-[10px] font-semibold', e.custom_url ? 'text-st-open' : 'text-st-progress')}>{e.custom_url ? 'Custom' : `Fallback ${e.fallback}`}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Section>

          <Section id="panel" title="Carry panel" desc="Posts the embed with game buttons customers use to open tickets.">
            <div className="flex flex-wrap items-end gap-3">
              <div className="w-full sm:w-72">
                <Field label="Channel" htmlFor="p-ch">{channels.data ? <ChannelPicker id="p-ch" channels={channels.data} value={panelChannel || null} onChange={(v) => setPanelChannel(v ?? '')} /> : <Skeleton className="h-9" />}</Field>
              </div>
              <button type="button" className="btn btn-primary" onClick={postPanelNow} disabled={!panelChannel || posting}>{posting ? <Spinner /> : <Megaphone className="h-4 w-4" />}Post carry panel</button>
            </div>
          </Section>

          <Section id="bot" title="Bot status">
            {bot.error ? <ErrorState compact error={bot.error} onRetry={bot.reload} /> : !bot.data ? <SkeletonRows rows={2} /> : (
              <div className="flex flex-wrap items-center gap-5">
                <div className="flex items-center gap-3">
                  {bot.data.guild.icon_url ? <img src={bot.data.guild.icon_url} alt="" className="h-12 w-12 rounded-full" /> : <Bot className="h-10 w-10 text-muted" />}
                  <div className="leading-tight"><p className="font-semibold">{bot.data.guild.name}</p><p className="tnum text-xs text-muted">{fmtNum(bot.data.guild.member_count)} members · {bot.data.guild.id}</p></div>
                </div>
                <dl className="grid flex-1 grid-cols-2 gap-3 sm:grid-cols-4">
                  {([
                    ['Status', <span key="s" className={cn('inline-flex items-center gap-1.5', bot.data.online ? 'text-st-open' : 'text-danger-soft')}><span className={cn('h-2 w-2 rounded-full', bot.data.online ? 'bg-st-open' : 'bg-danger')} />{bot.data.online ? 'Online' : 'Offline'}</span>],
                    ['Latency', `${bot.data.latency_ms} ms`], ['Uptime', duration(bot.data.uptime_seconds)], ['Version', `v${bot.data.version}`],
                  ] as [string, React.ReactNode][]).map(([k, v]) => (
                    <div key={k} className="rounded-xl bg-white/[0.04] px-3 py-2"><dt className="text-[11px] text-muted">{k}</dt><dd className="tnum text-sm font-semibold">{v}</dd></div>
                  ))}
                </dl>
                <button type="button" className="btn btn-sm" onClick={bot.reload}><RotateCcw className="h-3.5 w-3.5" />Refresh</button>
              </div>
            )}
          </Section>
        </div>
      </div>

      {dirty && (
        <div role="region" aria-label="Unsaved changes" className="fixed inset-x-3 bottom-20 z-40 mx-auto flex max-w-2xl animate-fade-up flex-wrap items-center gap-3 glass-pop rounded-full !border-brand/40 px-4 py-2.5 lg:bottom-6">
          <span className="h-2 w-2 rounded-full bg-brand-orange" />
          <span className="flex-1 text-sm font-medium">{invalid ? 'Fix the highlighted fields to save' : 'You have unsaved changes'}</span>
          <button type="button" className="btn btn-sm" onClick={() => setDraft(structuredClone(st.data!))} disabled={saving}>Discard</button>
          <button type="button" className="btn btn-sm btn-primary" onClick={save} disabled={saving || invalid}>{saving ? <Spinner /> : <Save className="h-3.5 w-3.5" />}Save changes</button>
        </div>
      )}
      {!dirty && st.data && draft && <span className="sr-only" role="status"><Check /> All changes saved</span>}
    </>
  );
}
