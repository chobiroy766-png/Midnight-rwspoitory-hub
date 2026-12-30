import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, Hash, ListOrdered, Megaphone, Search, User } from 'lucide-react';
import { getHelpers, getTickets, searchUsers } from '../../api/client';
import type { HelperSummary, Ticket, UserRef } from '../../api/types';
import { cn } from '../../lib/format';
import { useDebounced } from '../../lib/hooks';
import { Avatar, GameIcon, Kbd, Spinner, StatusBadge } from '../ui/basics';
import { NAV } from './nav';

interface Item {
  id: string;
  group: string;
  label: React.ReactNode;
  hint?: React.ReactNode;
  icon: React.ReactNode;
  run: () => void;
}

export function CommandPalette({ open, onClose, initialQuery }: { open: boolean; onClose: () => void; initialQuery: string }) {
  const navigate = useNavigate();
  const [q, setQ] = useState('');
  const dq = useDebounced(q, 180);
  const [active, setActive] = useState(0);
  const [helpers, setHelpers] = useState<HelperSummary[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [users, setUsers] = useState<UserRef[]>([]);
  const [loading, setLoading] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    setQ(initialQuery);
    setActive(0);
    setTimeout(() => inputRef.current?.focus(), 0);
    getHelpers().then(setHelpers, () => {});
  }, [open, initialQuery]);

  useEffect(() => {
    if (!open) return;
    const s = dq.trim();
    if (!s) {
      setTickets([]);
      setUsers([]);
      return;
    }
    let alive = true;
    setLoading(true);
    Promise.allSettled([getTickets({ q: s, page_size: 5, sort: '-created_at' }), searchUsers(s)]).then(([t, u]) => {
      if (!alive) return;
      setTickets(t.status === 'fulfilled' ? t.value.items : []);
      setUsers(u.status === 'fulfilled' ? u.value.slice(0, 5) : []);
      setLoading(false);
    });
    return () => {
      alive = false;
    };
  }, [dq, open]);

  const items = useMemo<Item[]>(() => {
    const s = q.trim().toLowerCase();
    const go = (to: string) => () => {
      navigate(to);
      onClose();
    };
    const out: Item[] = [];
    const num = s.replace(/^#/, '');
    if (/^\d{1,7}$/.test(num)) out.push({ id: 'goto-ticket', group: 'Tickets', label: <>Open ticket <b>#{num}</b></>, icon: <Hash className="h-4 w-4" />, run: go(`/tickets/${num}`) });
    const actions: Item[] = [
      { id: 'a-panel', group: 'Actions', label: 'Post carry panel', icon: <Megaphone className="h-4 w-4" />, run: go('/settings?section=panel') },
      { id: 'a-queue', group: 'Actions', label: 'Open queue', icon: <ListOrdered className="h-4 w-4" />, run: go('/queue') },
    ];
    out.push(...actions.filter((a) => !s || String(a.label).toLowerCase().includes(s)));
    out.push(
      ...NAV.filter((n) => !s || n.label.toLowerCase().includes(s)).map((n) => ({
        id: `nav-${n.to}`, group: 'Pages', label: n.label, hint: n.shortcut ? <span className="flex gap-1">{n.shortcut.split(' ').map((k) => <Kbd key={k}>{k}</Kbd>)}</span> : undefined,
        icon: <n.icon className="h-4 w-4" />, run: go(n.to),
      })),
    );
    if (s) {
      out.push(...tickets.filter((t) => String(t.id) !== num).map((t) => ({
        id: `t-${t.id}`, group: 'Tickets', label: <span className="flex items-center gap-2"><GameIcon code={t.game} size={14} /> #{t.id} · {t.customer.display_name}</span>,
        hint: <StatusBadge status={t.status} />, icon: <Hash className="h-4 w-4" />, run: go(`/tickets/${t.id}`),
      })));
      out.push(...helpers.filter((h) => h.user.name.toLowerCase().includes(s) || h.user.display_name.toLowerCase().includes(s) || h.user.id.startsWith(s)).slice(0, 5).map((h) => ({
        id: `h-${h.user.id}`, group: 'Helpers', label: h.user.display_name, hint: <span className="text-[11px] text-muted">@{h.user.name}</span>,
        icon: <Avatar user={h.user} size={20} helper />, run: go(`/helpers/${h.user.id}`),
      })));
      const helperIds = new Set(helpers.map((h) => h.user.id));
      out.push(...users.filter((u) => !helperIds.has(u.id)).map((u) => ({
        id: `u-${u.id}`, group: 'Users', label: u.display_name, hint: <span className="tnum text-[11px] text-muted">{u.id}</span>,
        icon: u.avatar_url ? <Avatar user={u} size={20} /> : <User className="h-4 w-4" />, run: go(`/users/${u.id}`),
      })));
    }
    return out;
  }, [q, tickets, users, helpers, navigate, onClose]);

  useEffect(() => {
    setActive(0);
  }, [q]);
  useEffect(() => {
    listRef.current?.querySelector(`[data-idx="${active}"]`)?.scrollIntoView({ block: 'nearest' });
  }, [active]);

  if (!open) return null;

  let lastGroup = '';
  return createPortal(
    <div className="fixed inset-0 z-[90] flex items-start justify-center px-3 pt-[10vh]">
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} aria-hidden="true" />
      <div role="dialog" aria-modal="true" aria-label="Command palette" className="glass-pop relative w-full max-w-xl animate-fade-up overflow-hidden rounded-[22px]">
        <div className="flex items-center gap-3 border-b border-white/[0.07] px-4">
          <Search className="h-4 w-4 text-muted" />
          <input
            ref={inputRef}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') onClose();
              if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, items.length - 1)); }
              if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
              if (e.key === 'Enter') { e.preventDefault(); items[active]?.run(); }
            }}
            placeholder="Jump to a page, ticket #, user or helper…"
            aria-label="Command"
            aria-controls="cmdk-list"
            aria-activedescendant={items[active] ? `cmdk-${items[active].id}` : undefined}
            className="h-14 flex-1 bg-transparent text-[15px] outline-none placeholder:text-muted/80"
          />
          {loading && <Spinner className="text-muted" />}
          <Kbd>Esc</Kbd>
        </div>
        <div ref={listRef} id="cmdk-list" role="listbox" className="max-h-[56vh] overflow-y-auto p-2">
          {items.length === 0 && <p className="px-3 py-8 text-center text-sm text-muted">{loading ? 'Searching…' : 'No matches.'}</p>}
          {items.map((it, i) => {
            const header = it.group !== lastGroup ? it.group : null;
            lastGroup = it.group;
            return (
              <div key={it.id}>
                {header && <p className="px-3 pb-1 pt-3 text-[11px] font-semibold uppercase tracking-wide text-muted">{header}</p>}
                <button
                  id={`cmdk-${it.id}`}
                  data-idx={i}
                  type="button"
                  role="option"
                  aria-selected={i === active}
                  onMouseMove={() => setActive(i)}
                  onClick={it.run}
                  className={cn('flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm', i === active ? 'bg-white/[0.08]' : '')}
                >
                  <span className="flex h-6 w-6 items-center justify-center text-muted">{it.icon}</span>
                  <span className="min-w-0 flex-1 truncate">{it.label}</span>
                  {it.hint}
                  {i === active && <ArrowRight className="h-3.5 w-3.5 text-muted" />}
                </button>
              </div>
            );
          })}
        </div>
      </div>
    </div>,
    document.body,
  );
}
