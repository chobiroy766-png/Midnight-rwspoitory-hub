import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Bell, ExternalLink, Gamepad2, Gift, Heart, Medal, X } from 'lucide-react';
import { portal } from '../api/client';
import type { MyPortal } from '../api/types';
import { Avatar, GameIcon, RelTime, Spinner, Toggle } from '../components/ui/basics';
import { cn } from '../lib/format';
import { useGames } from '../lib/games';
import { useToast } from '../lib/toast';

function Card({ icon: Icon, color, title, children, className }: { icon: typeof Bell; color: string; title: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={cn('glass flex flex-col gap-3 p-4 sm:p-5', className)}>
      <div className="flex items-center gap-2.5">
        <span className="icon-tile h-8 w-8" style={{ background: `${color}22`, color }}><Icon className="h-4 w-4" /></span>
        <h2 className="text-sm font-semibold">{title}</h2>
      </div>
      {children}
    </section>
  );
}

function Level({ l }: { l: MyPortal['loyalty'] }) {
  const from = l.from ?? 0;
  const pct = l.next_at ? Math.min(100, Math.round(((l.carries - from) / (l.next_at - from)) * 100)) : 100;
  return (
    <Card icon={Medal} color={l.color} title="Customer level">
      <div className="flex items-baseline gap-2">
        <span className="text-2xl font-bold" style={{ color: l.color }}>{l.name}</span>
        <span className="tnum text-xs text-muted">{l.carries} carr{l.carries === 1 ? 'y' : 'ies'} received</span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-white/[0.07]" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
        <div className="h-full rounded-full transition-all" style={{ width: `${pct}%`, background: l.color }} />
      </div>
      <p className="text-xs text-muted">{l.next && l.next_at ? `${l.next_at - l.carries} more until ${l.next}` : 'Top level reached. Legend.'} Counts the carries you got as a customer, not the ones you did as a helper.</p>
    </Card>
  );
}

function Favorite({ fav, onChange }: { fav: MyPortal['favorite']; onChange: (f: MyPortal['favorite']) => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const clear = async () => {
    setBusy(true);
    try {
      onChange((await portal.setFavorite(null)).favorite);
    } catch (e) {
      toast.apiError(e, 'Could not remove');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card icon={Heart} color="#FF6B8A" title="Favorite helper">
      {fav ? (
        <div className="flex items-center gap-2.5">
          <Avatar user={fav} size={34} helper />
          <Link to={`/helpers/${fav.id}`} className="min-w-0 flex-1 truncate text-sm font-semibold hover:underline">{fav.display_name}</Link>
          <button type="button" className="btn btn-xs" onClick={clear} disabled={busy} aria-label="Remove favorite">{busy ? <Spinner className="h-3 w-3" /> : <X className="h-3 w-3" />}</button>
        </div>
      ) : <p className="text-sm text-muted">None yet. Open a helper’s profile and tap the heart.</p>}
      <p className="text-xs text-muted">They get pinged on your tickets when they’re on duty.</p>
    </Card>
  );
}

function Alerts({ subs, onChange }: { subs: string[]; onChange: (s: string[]) => void }) {
  const { games } = useGames();
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const flip = async (code: string, on: boolean) => {
    setBusy(code);
    try {
      onChange((await portal.notify(code, on)).notify_games);
    } catch (e) {
      toast.apiError(e, 'Could not change the alert');
    } finally {
      setBusy(null);
    }
  };
  return (
    <Card icon={Bell} color="#7C86FF" title="Helper online alert" className="sm:col-span-2 xl:col-span-4">
      <p className="-mt-1 text-xs text-muted">Get one DM the moment a helper for that game goes on duty. Same as /notify in Discord.</p>
      <ul className="grid gap-x-6 gap-y-2 sm:grid-cols-2 lg:grid-cols-4">
        {games.filter((g) => g.enabled).map((g) => (
          <li key={g.code} className="flex items-center gap-2.5 text-sm">
            <GameIcon code={g.code} size={18} />
            <span className="min-w-0 flex-1 truncate">{g.name}</span>
            {busy === g.code && <Spinner className="h-3 w-3" />}
            <Toggle checked={subs.includes(g.code)} label={`Alert for ${g.name}`} onChange={(v) => flip(g.code, v)} />
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Roblox({ r, onChange }: { r: MyPortal['roblox']; onChange: (r: MyPortal['roblox']) => void }) {
  const toast = useToast();
  const [name, setName] = useState('');
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const save = async (username: string | null) => {
    setBusy(true);
    try {
      const res = await portal.setRoblox(username);
      onChange(res.roblox);
      setEditing(false);
      setName('');
      if (res.roblox) toast.success(`Linked ${res.roblox.username}`, 'Helpers see it on your tickets now.');
    } catch (e) {
      toast.apiError(e, 'Could not link that account');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card icon={Gamepad2} color="#5ED39B" title="Roblox account">
      {r && !editing ? (
        <>
          <div className="flex items-center gap-2.5">
            {r.avatar_url ? <img src={r.avatar_url} alt="" className="h-9 w-9 rounded-lg bg-white/10" /> : null}
            <div className="min-w-0 flex-1 leading-tight">
              <a href={r.profile_url} target="_blank" rel="noreferrer" className="flex items-center gap-1 truncate text-sm font-semibold hover:underline">{r.display_name}<ExternalLink className="h-3 w-3 text-muted" /></a>
              <p className="truncate text-xs text-muted">@{r.username}</p>
            </div>
          </div>
          <div className="flex gap-2">
            <button type="button" className="btn btn-xs" onClick={() => setEditing(true)}>Change</button>
            <button type="button" className="btn btn-xs" onClick={() => save(null)} disabled={busy}>Unlink</button>
          </div>
        </>
      ) : (
        <form className="flex flex-col gap-2" onSubmit={(e) => { e.preventDefault(); if (name.trim()) save(name.trim()); }}>
          <p className="text-xs text-muted">Helpers see it on your ticket and can add you right away.</p>
          <div className="flex gap-2">
            <label htmlFor="rbx" className="sr-only">Roblox username</label>
            <input id="rbx" className="input h-8 min-w-0 flex-1" placeholder="Roblox username" maxLength={20} value={name} onChange={(e) => setName(e.target.value)} />
            <button type="submit" className="btn btn-sm btn-primary" disabled={busy || name.trim().length < 3}>{busy ? <Spinner /> : 'Link'}</button>
          </div>
          {editing && <button type="button" className="self-start text-xs text-muted hover:text-white" onClick={() => setEditing(false)}>Cancel</button>}
        </form>
      )}
    </Card>
  );
}

function Raffle({ r }: { r: MyPortal['raffle'] }) {
  const chance = r.total ? Math.round((r.entries / r.total) * 100) : 0;
  return (
    <Card icon={Gift} color="#FFC42E" title="Vouch raffle">
      <div className="flex items-baseline gap-2">
        <span className="tnum text-2xl font-bold">{r.entries}</span>
        <span className="text-xs text-muted">entr{r.entries === 1 ? 'y' : 'ies'}{r.entries > 0 && ` · ${chance}% chance`}</span>
      </div>
      <p className="text-xs text-muted">{r.prize ? <>This month’s prize: <span className="text-white">{r.prize}</span>. </> : ''}Every vouch you leave is one entry. Round started <RelTime unix={r.started_at} />.</p>
    </Card>
  );
}

export function Perks({ d, onChange }: { d: MyPortal; onChange: (patch: Partial<MyPortal>) => void }) {
  const f = d.features ?? { favorite: true, notify: true, loyalty: true, raffle: true, roblox: true };
  if (!f.favorite && !f.notify && !f.loyalty && !f.raffle && !f.roblox) return null;
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {f.roblox !== false && <Roblox r={d.roblox ?? null} onChange={(roblox) => onChange({ roblox })} />}
      {f.loyalty && <Level l={d.loyalty} />}
      {f.favorite && <Favorite fav={d.favorite} onChange={(favorite) => onChange({ favorite })} />}
      {f.raffle && <Raffle r={d.raffle} />}
      {f.notify && <Alerts subs={d.notify_games} onChange={(notify_games) => onChange({ notify_games })} />}
    </div>
  );
}
