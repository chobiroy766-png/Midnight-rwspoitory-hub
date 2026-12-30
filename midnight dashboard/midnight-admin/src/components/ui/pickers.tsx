import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { Search } from 'lucide-react';
import { getHelpers, searchUsers } from '../../api/client';
import type { HelperSummary, UserRef } from '../../api/types';
import { cn, fmtRating } from '../../lib/format';
import { useDebounced } from '../../lib/hooks';
import { Avatar, GameIcon, Spinner } from './basics';

export function HelperPicker({ game, excludeId, onPick, selectedId }: { game?: string; excludeId?: string | null; onPick: (h: HelperSummary) => void; selectedId?: string }) {
  const [list, setList] = useState<HelperSummary[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [q, setQ] = useState('');
  const [onlyGame, setOnlyGame] = useState(true);
  const [active, setActive] = useState(0);
  const id = useId();

  useEffect(() => {
    setList(null);
    getHelpers({ game: onlyGame ? game : undefined, sort: '-active_tickets' }).then(setList, (e) => setErr(e.message));
  }, [game, onlyGame]);

  const filtered = useMemo(() => {
    const s = q.trim().toLowerCase();
    return (list ?? [])
      .filter((h) => h.user.id !== excludeId)
      .filter((h) => !s || h.user.name.toLowerCase().includes(s) || h.user.display_name.toLowerCase().includes(s))
      .sort((a, b) => a.active_tickets - b.active_tickets || (b.average_rating ?? 0) - (a.average_rating ?? 0));
  }, [list, q, excludeId]);

  useEffect(() => {
    setActive(0);
  }, [q, list]);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex h-9 flex-1 items-center gap-2 rounded-lg border border-white/10 bg-white/[0.04] px-3 focus-within:border-brand-orange/60">
          <Search className="h-4 w-4 text-muted" />
          <span className="sr-only">Search helpers</span>
          <input
            data-autofocus
            className="h-full flex-1 bg-transparent text-sm outline-none placeholder:text-muted/80"
            placeholder="Search helpers…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            aria-controls={id}
            onKeyDown={(e) => {
              if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, filtered.length - 1)); }
              if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
              if (e.key === 'Enter' && filtered[active]) { e.preventDefault(); onPick(filtered[active]); }
            }}
          />
        </label>
        {game && (
          <label className="flex items-center gap-2 text-xs text-muted">
            <input type="checkbox" checked={onlyGame} onChange={(e) => setOnlyGame(e.target.checked)} className="accent-[#0A84FF]" />
            Only <GameIcon code={game} size={14} /> {game} helpers
          </label>
        )}
      </div>
      <div id={id} role="listbox" aria-label="Helpers" className="flex max-h-80 flex-col gap-1 overflow-y-auto">
        {err && <p className="py-4 text-center text-sm text-brand-soft">{err}</p>}
        {!list && !err && <div className="flex justify-center py-6"><Spinner /></div>}
        {list && filtered.length === 0 && <p className="py-6 text-center text-sm text-muted">No helpers match.</p>}
        {filtered.map((h, i) => (
          <button
            key={h.user.id}
            type="button"
            role="option"
            aria-selected={h.user.id === selectedId || i === active}
            onClick={() => onPick(h)}
            onMouseEnter={() => setActive(i)}
            className={cn('flex items-center gap-3 rounded-lg px-2.5 py-2 text-left', i === active ? 'bg-white/[0.07]' : 'hover:bg-white/[0.05]', h.user.id === selectedId && 'ring-1 ring-brand-orange/60')}
          >
            <Avatar user={h.user} size={30} helper />
            <span className="flex min-w-0 flex-1 flex-col leading-tight">
              <span className="truncate text-sm font-medium">{h.user.display_name}</span>
              <span className="flex items-center gap-1 text-[11px] text-muted">{h.games.map((g) => <GameIcon key={g} code={g} size={12} />)}</span>
            </span>
            <span className="tnum text-right text-[11px] leading-tight text-muted">
              <span className={cn('block font-semibold', h.active_tickets ? 'text-st-progress' : 'text-st-open')}>{h.active_tickets} active</span>
              <span className="text-gold">{fmtRating(h.average_rating)}★</span>
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}

export function UserSearch({ onPick, placeholder = 'Search by name or ID…', autoFocus }: { onPick: (u: UserRef) => void; placeholder?: string; autoFocus?: boolean }) {
  const [q, setQ] = useState('');
  const dq = useDebounced(q, 220);
  const [res, setRes] = useState<UserRef[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const id = useId();

  useEffect(() => {
    if (!dq.trim()) {
      setRes(null);
      return;
    }
    let alive = true;
    setLoading(true);
    searchUsers(dq.trim()).then(
      (r) => { if (alive) { setRes(r); setLoading(false); setActive(0); } },
      () => { if (alive) { setRes([]); setLoading(false); } },
    );
    return () => { alive = false; };
  }, [dq]);

  return (
    <div className="relative">
      <label className="flex h-10 items-center gap-2 rounded-lg border border-white/10 bg-white/[0.04] px-3 focus-within:border-brand-orange/60">
        <Search className="h-4 w-4 text-muted" />
        <span className="sr-only">{placeholder}</span>
        <input
          ref={inputRef}
          autoFocus={autoFocus}
          data-autofocus={autoFocus ? '' : undefined}
          role="combobox"
          aria-expanded={!!res}
          aria-controls={id}
          className="h-full flex-1 bg-transparent text-sm outline-none placeholder:text-muted/80"
          placeholder={placeholder}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (!res) return;
            if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, res.length - 1)); }
            if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
            if (e.key === 'Enter' && res[active]) { e.preventDefault(); onPick(res[active]); setQ(''); setRes(null); }
          }}
        />
        {loading && <Spinner />}
      </label>
      {res && (
        <div id={id} role="listbox" className="glass-pop absolute left-0 right-0 top-full z-40 mt-1.5 max-h-72 overflow-y-auto rounded-2xl p-1.5">
          {res.length === 0 && <p className="px-3 py-4 text-center text-sm text-muted">No users found.</p>}
          {res.map((u, i) => (
            <button
              key={u.id}
              type="button"
              role="option"
              aria-selected={i === active}
              onMouseEnter={() => setActive(i)}
              onClick={() => { onPick(u); setQ(''); setRes(null); }}
              className={cn('flex w-full items-center gap-3 rounded-lg px-2.5 py-2 text-left', i === active && 'bg-white/[0.07]')}
            >
              <Avatar user={u} size={28} />
              <span className="flex min-w-0 flex-col leading-tight">
                <span className="truncate text-sm font-medium">{u.display_name}</span>
                <span className="tnum truncate text-[11px] text-muted">@{u.name} · {u.id}</span>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
