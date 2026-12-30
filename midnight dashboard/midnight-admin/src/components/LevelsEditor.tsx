import { useState } from 'react';
import { Crown, Flame, Gem, HandHelping, Medal, Plus, RotateCcw, Shield, Sparkles, Swords, Trophy, Users, X, Zap, type LucideIcon } from 'lucide-react';
import { getLevelStats, syncLevelRoles } from '../api/client';
import type { CarrierLevel, DiscordRole, Snowflake } from '../api/types';
import { Skeleton, Spinner } from './ui/basics';
import { RolePicker } from './ui/Picker';
import { cn, fmtNum } from '../lib/format';
import { useApi } from '../lib/hooks';
import { useToast } from '../lib/toast';

export type LevelName = 'Bronze' | 'Silver' | 'Gold' | 'Diamond' | 'Legend';

type Tier<N extends string> = { name: N; color: string; deep: string; icon: LucideIcon };

const CARRIER_TIERS: Tier<CarrierLevel>[] = [
  { name: 'Rookie', color: '#7BD88F', deep: '#1F6B33', icon: Sparkles },
  { name: 'Skilled', color: '#4FC3F7', deep: '#0B5A82', icon: Zap },
  { name: 'Veteran', color: '#B388FF', deep: '#4A2391', icon: Swords },
  { name: 'Elite', color: '#FF8A65', deep: '#8A2F12', icon: Flame },
  { name: 'Master', color: '#FFD54F', deep: '#8A6407', icon: Crown },
];

const TIERS: Tier<LevelName>[] = [
  { name: 'Bronze', color: '#E39B62', deep: '#7A4320', icon: Shield },
  { name: 'Silver', color: '#D4D9E2', deep: '#5B6372', icon: Medal },
  { name: 'Gold', color: '#F1C45A', deep: '#8A5A07', icon: Trophy },
  { name: 'Diamond', color: '#5AB8FF', deep: '#0B4C85', icon: Gem },
  { name: 'Legend', color: '#F47FFF', deep: '#6B1E80', icon: Crown },
];

function Medallion({ color, deep, icon: Icon, size = 58 }: { color: string; deep: string; icon: LucideIcon; size?: number }) {
  return (
    <span className="relative flex shrink-0 items-center justify-center rounded-full" style={{ width: size, height: size }}>
      <span aria-hidden="true" className="absolute -inset-3 rounded-full opacity-40 blur-xl" style={{ background: color }} />
      <span className="absolute inset-0 rounded-full" style={{ background: `conic-gradient(from 210deg, ${deep}, ${color}, #ffffff, ${color}, ${deep})` }} />
      <span className="absolute inset-[3px] rounded-full" style={{ background: `radial-gradient(circle at 35% 30%, ${color}, ${deep} 78%)`, boxShadow: 'inset 0 2px 6px rgba(255,255,255,0.35), inset 0 -6px 12px rgba(0,0,0,0.35)' }} />
      <Icon className="relative h-[44%] w-[44%] text-white drop-shadow-[0_2px_4px_rgba(0,0,0,0.45)]" strokeWidth={2.2} />
    </span>
  );
}

function RoleSync() {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      const r = await syncLevelRoles();
      toast.success('Level roles updated', `${r.changed} member${r.changed === 1 ? '' : 's'} changed`);
    } catch (e) {
      toast.apiError(e, 'Could not update roles');
    } finally {
      setBusy(false);
    }
  };
  return <button type="button" className="btn btn-sm" onClick={run} disabled={busy}>{busy ? <Spinner /> : <RotateCcw className="h-3.5 w-3.5" />}Give roles to everyone now</button>;
}

function LevelPath<N extends string>({ tiers, steps, onStep, roles, levelRoles, savedRoles, onRole, counts, title, desc, badge, unit, sync }: {
  tiers: Tier<N>[];
  steps: Record<N, number>;
  onStep: (k: N, v: number) => void;
  roles: DiscordRole[] | undefined;
  levelRoles: Record<N, Snowflake | null>;
  savedRoles: Record<N, Snowflake | null> | undefined;
  onRole: (k: N, v: Snowflake | null) => void;
  counts: Record<string, number> | undefined;
  title: string;
  desc: string;
  badge: string | null;
  unit: string;
  sync: boolean;
}) {
  const total = counts ? tiers.reduce((a, t) => a + (counts[t.name] ?? 0), 0) : 0;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-white">{title}</p>
          <p className="text-[11.5px] text-muted">{desc}</p>
        </div>
        <div className="flex items-center gap-2">
          {badge && <span className="tnum inline-flex items-center gap-1.5 rounded-full bg-white/[0.06] px-3 py-1 text-xs text-[#C5CCDB] ring-1 ring-inset ring-white/10"><Users className="h-3.5 w-3.5" />{badge}</span>}
          {sync && <RoleSync />}
        </div>
      </div>

      <div className="relative">
        <span aria-hidden="true" className="absolute left-[10%] right-[10%] top-[52px] hidden h-[3px] rounded-full lg:block"
          style={{ background: `linear-gradient(90deg, ${tiers.map((t) => t.color).join(', ')})`, opacity: 0.55 }} />
        <ol className="relative grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {tiers.map((t, i) => {
            const prev = i > 0 ? steps[tiers[i - 1].name] : 0;
            const bad = Number.isNaN(steps[t.name]) || steps[t.name] < 1 || (i > 0 && steps[t.name] <= prev);
            const count = counts?.[t.name] ?? 0;
            return (
              <li key={t.name} className={cn('relative flex flex-col items-center gap-3 overflow-hidden rounded-[22px] border bg-gradient-to-b from-white/[0.07] to-white/[0.02] px-3.5 pb-4 pt-5 text-center shadow-[inset_0_1px_0_rgba(255,255,255,0.08)] transition',
                bad ? 'border-danger/50' : 'border-white/[0.09] hover:border-white/20')}>
                <span aria-hidden="true" className="pointer-events-none absolute inset-x-0 top-0 h-24 opacity-25" style={{ background: `radial-gradient(60% 100% at 50% 0%, ${t.color}, transparent)` }} />
                <Medallion color={t.color} deep={t.deep} icon={t.icon} />
                <div className="relative">
                  <p className="text-[15px] font-bold tracking-tight" style={{ color: t.color }}>{t.name}</p>
                  <p className="tnum text-[11px] text-muted">{counts ? `${fmtNum(count)} ${unit}${count === 1 ? '' : 's'}${total ? ` · ${Math.round((count / total) * 100)}%` : ''}` : ' '}</p>
                </div>
                <label className="relative flex w-full items-center justify-center gap-2 rounded-2xl border border-white/10 bg-black/30 px-3 py-2 shadow-[inset_0_1px_2px_rgba(0,0,0,0.4)] focus-within:border-brand/60">
                  <span className="text-[11px] text-muted">from</span>
                  <input type="number" min={1} aria-label={`Carries needed for ${t.name}`}
                    className="tnum w-14 bg-transparent text-center text-lg font-bold text-white outline-none [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none"
                    value={Number.isNaN(steps[t.name]) ? '' : steps[t.name]}
                    onChange={(e) => onStep(t.name, e.target.value === '' ? NaN : Number(e.target.value))} />
                  <span className="text-[11px] text-muted">carries</span>
                </label>
                {bad && <p className="relative -mt-1 text-[11px] text-danger-soft">{i > 0 ? `Needs more than ${tiers[i - 1].name} (${prev})` : 'At least 1'}</p>}
                <div className="relative w-full text-left">
                  {roles ? <RolePicker id={`lr-${t.name}`} roles={roles} value={levelRoles[t.name]} original={savedRoles?.[t.name] ?? null} onChange={(v) => onRole(t.name, v)} /> : <Skeleton className="h-9" />}
                </div>
              </li>
            );
          })}
        </ol>
      </div>

      {counts && total > 0 && (
        <div className="flex flex-col gap-2">
          <div className="flex h-2.5 gap-[2px] overflow-hidden rounded-full" role="img" aria-label={`How ${unit}s are spread over the levels`}>
            {tiers.map((t) => {
              const n = counts[t.name] ?? 0;
              return n ? <span key={t.name} className="h-full" style={{ width: `${(n / total) * 100}%`, background: t.color }} title={`${t.name}: ${n}`} /> : null;
            })}
          </div>
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[#C5CCDB]">
            {tiers.map((t) => <li key={t.name} className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-[3px]" style={{ background: t.color }} />{t.name} <span className="tnum text-muted">{counts[t.name] ?? 0}</span></li>)}
          </ul>
        </div>
      )}
    </div>
  );
}

export function LevelsEditor({ steps, onStep, roles, levelRoles, savedRoles, onRole, milestones, onMilestones, carrierSteps, onCarrierStep, carrierRoles, savedCarrierRoles, onCarrierRole }: {
  steps: Record<LevelName, number>;
  onStep: (k: LevelName, v: number) => void;
  roles: DiscordRole[] | undefined;
  levelRoles: Record<LevelName, Snowflake | null>;
  savedRoles: Record<LevelName, Snowflake | null> | undefined;
  onRole: (k: LevelName, v: Snowflake | null) => void;
  milestones: number[];
  onMilestones: (v: number[]) => void;
  carrierSteps: Record<CarrierLevel, number>;
  onCarrierStep: (k: CarrierLevel, v: number) => void;
  carrierRoles: Record<CarrierLevel, Snowflake | null>;
  savedCarrierRoles: Record<CarrierLevel, Snowflake | null> | undefined;
  onCarrierRole: (k: CarrierLevel, v: Snowflake | null) => void;
}) {
  const stats = useApi(getLevelStats, []).data;
  const anyRole = [...Object.values(savedRoles ?? {}), ...Object.values(savedCarrierRoles ?? {})].some(Boolean);
  const [add, setAdd] = useState('');
  const addValue = Number(add);
  const canAdd = /^\d+$/.test(add) && addValue > 0 && !milestones.includes(addValue) && milestones.length < 20;
  const doAdd = () => {
    if (!canAdd) return;
    onMilestones([...milestones, addValue].sort((a, b) => a - b));
    setAdd('');
  };

  return (
    <div className="flex flex-col gap-7">
      <LevelPath tiers={TIERS} steps={steps} onStep={onStep} roles={roles} levelRoles={levelRoles} savedRoles={savedRoles} onRole={onRole}
        counts={stats?.tiers} title="Customer levels" unit="member"
        desc="Customers only. Every ticket they open and finish brings them one step closer. Pick a role to hand it out automatically."
        badge={stats ? `${fmtNum(stats.customers)} customers ranked` : null} sync={anyRole} />

      <div className="flex flex-col gap-4 border-t border-white/[0.06] pt-6">
        <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wider text-muted"><HandHelping className="h-3.5 w-3.5" />Helpers</div>
        <LevelPath tiers={CARRIER_TIERS} steps={carrierSteps} onStep={onCarrierStep} roles={roles} levelRoles={carrierRoles} savedRoles={savedCarrierRoles} onRole={onCarrierRole}
          counts={stats?.carrier?.tiers} title="Carrier levels" unit="carrier"
          desc="Carriers only. Every carry a helper finishes counts. They get the role, a DM and a level up post in the level up channel."
          badge={stats?.carrier ? `${fmtNum(stats.carrier.carriers)} carriers` : null} sync={false} />
      </div>

      <div className="flex flex-col gap-4 border-t border-white/[0.06] pt-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-sm font-semibold text-white">Vouch milestones</p>
            <p className="text-[11.5px] text-muted">Helpers get a shoutout in the vouch channel, a DM and a badge when they reach one.</p>
          </div>
          <form className="flex items-center gap-2" onSubmit={(e) => { e.preventDefault(); doAdd(); }}>
            <label htmlFor="ms-add" className="sr-only">Add a milestone</label>
            <input id="ms-add" inputMode="numeric" className="input tnum h-8 w-28 rounded-full" placeholder="e.g. 75" value={add} onChange={(e) => setAdd(e.target.value.replace(/\D/g, ''))} />
            <button type="submit" className="btn btn-sm btn-primary rounded-full" disabled={!canAdd}><Plus className="h-3.5 w-3.5" />Add</button>
          </form>
        </div>
        {milestones.length === 0 ? <p className="rounded-2xl border border-dashed border-danger/40 px-4 py-5 text-center text-xs text-danger-soft">Add at least one milestone.</p> : (
          <div className="relative overflow-x-auto pb-1">
            <div className="relative flex min-w-max items-start gap-3 px-1 pt-1">
              <span aria-hidden="true" className="absolute left-6 right-6 top-[23px] h-[2px] rounded-full bg-gradient-to-r from-[#E39B62] via-[#F1C45A] to-[#F47FFF] opacity-50" />
              {milestones.map((m, i) => {
                const reached = stats?.milestones[String(m)] ?? 0;
                const hue = TIERS[Math.min(TIERS.length - 1, Math.floor((i / Math.max(1, milestones.length - 1)) * (TIERS.length - 1)))];
                return (
                  <div key={m} className="group relative flex w-[92px] shrink-0 flex-col items-center gap-2">
                    <span className="relative flex h-[46px] min-w-[46px] items-center justify-center rounded-full px-2.5 text-[13px] font-bold text-white ring-2 ring-[#0B1120]"
                      style={{ background: `radial-gradient(circle at 35% 30%, ${hue.color}, ${hue.deep} 85%)`, boxShadow: `0 6px 18px -6px ${hue.color}` }}>
                      <span className="tnum">{m}</span>
                      <button type="button" onClick={() => onMilestones(milestones.filter((x) => x !== m))} aria-label={`Remove milestone ${m}`}
                        className="absolute -right-1 -top-1 hidden h-5 w-5 items-center justify-center rounded-full bg-[#0B1120] text-muted ring-1 ring-white/15 hover:text-white group-hover:flex group-focus-within:flex">
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                    <span className="text-center text-[10.5px] leading-tight text-muted">{stats ? <><b className="tnum text-[#C5CCDB]">{reached}</b> helper{reached === 1 ? '' : 's'}</> : 'vouches'}</span>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
