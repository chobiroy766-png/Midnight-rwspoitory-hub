import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Check, ChevronDown, Folder, Hash, Search, Undo2, Volume2, X } from 'lucide-react';
import type { DiscordChannel, DiscordRole, Snowflake } from '../../api/types';
import { cn } from '../../lib/format';

export interface PickerOption {
  id: string;
  label: string;
  group?: string;
  hint?: string;
  icon: React.ReactNode;
}

function Picker({ id, value, original, onChange, options, placeholder, empty }: {
  id: string; value: string | null; original?: string | null; onChange: (v: string | null) => void;
  options: PickerOption[]; placeholder: string; empty: string;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState('');
  const [active, setActive] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const pop = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const selected = options.find((o) => o.id === value) ?? null;
  const before = original !== undefined && (original ?? null) !== (value ?? null) ? options.find((o) => o.id === original) ?? null : undefined;

  const shown = useMemo(() => {
    const t = q.trim().toLowerCase();
    return t ? options.filter((o) => o.label.toLowerCase().includes(t) || o.group?.toLowerCase().includes(t) || o.id === t) : options;
  }, [options, q]);

  const place = () => trigger.current && setRect(trigger.current.getBoundingClientRect());
  useLayoutEffect(() => {
    if (!open) return;
    place();
    const i = shown.findIndex((o) => o.id === value);
    setActive(i < 0 ? 0 : i);
  }, [open]);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (!pop.current?.contains(e.target as Node) && !trigger.current?.contains(e.target as Node)) setOpen(false);
    };
    window.addEventListener('mousedown', close);
    window.addEventListener('scroll', place, true);
    window.addEventListener('resize', place);
    return () => {
      window.removeEventListener('mousedown', close);
      window.removeEventListener('scroll', place, true);
      window.removeEventListener('resize', place);
    };
  }, [open]);
  useEffect(() => {
    list.current?.querySelector(`[data-i="${active}"]`)?.scrollIntoView({ block: 'nearest' });
  }, [active, open]);

  const pick = (v: string | null) => {
    onChange(v);
    setOpen(false);
    setQ('');
    trigger.current?.focus();
  };
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(shown.length - 1, a + 1)); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(0, a - 1)); }
    else if (e.key === 'Enter') { e.preventDefault(); if (shown[active]) pick(shown[active].id); }
    else if (e.key === 'Escape') { e.preventDefault(); setOpen(false); trigger.current?.focus(); }
  };

  const below = rect ? window.innerHeight - rect.bottom > 340 || rect.top < 340 : true;
  let lastGroup: string | undefined;

  return (
    <div className="flex flex-col gap-1">
      <div className="relative">
        <button
          ref={trigger} id={id} type="button" aria-haspopup="listbox" aria-expanded={open}
          onClick={() => setOpen((o) => !o)}
          onKeyDown={(e) => { if (e.key === 'ArrowDown' && !open) { e.preventDefault(); setOpen(true); } }}
          className={cn('input flex h-9 w-full items-center gap-2 pr-16 text-left', open && 'border-brand-orange/50 ring-2 ring-brand-orange/15', before !== undefined && 'border-brand-orange/40')}
        >
          {selected ? <span className="flex h-4 w-4 shrink-0 items-center justify-center">{selected.icon}</span> : null}
          <span className={cn('min-w-0 flex-1 truncate', !selected && 'text-muted')}>{selected ? selected.label : value ? `Unknown (${value})` : placeholder}</span>
          {selected?.group && <span className="hidden max-w-[40%] truncate text-[11px] text-muted sm:inline">{selected.group}</span>}
        </button>
        <span className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-muted"><ChevronDown className={cn('h-4 w-4 transition', open && 'rotate-180')} /></span>
        {value && (
          <button type="button" onClick={() => pick(null)} aria-label="Clear" title="Clear"
            className="absolute right-8 top-1/2 flex h-5 w-5 -translate-y-1/2 items-center justify-center rounded text-muted hover:bg-white/10 hover:text-white">
            <X className="h-3.5 w-3.5" />
          </button>
        )}
      </div>
      {before !== undefined && (
        <p className="flex items-center gap-1.5 text-[11px] text-muted">
          <span>was <span className="text-[#C5CCDB]">{before ? before.label : original ? `unknown (${original})` : 'not set'}</span></span>
          <button type="button" className="inline-flex items-center gap-1 font-medium text-brand-orange hover:text-[#9EDBFF]" onClick={() => onChange(original ?? null)}>
            <Undo2 className="h-3 w-3" />Undo
          </button>
        </p>
      )}
      {open && rect && createPortal(
        <div
          ref={pop}
          className="glass-pop fixed z-[80] flex animate-fade-up flex-col overflow-hidden rounded-2xl"
          style={{ left: rect.left, width: Math.max(rect.width, 260), ...(below ? { top: rect.bottom + 6 } : { bottom: window.innerHeight - rect.top + 6 }) }}
        >
          <div className="flex items-center gap-2 border-b border-white/[0.07] px-3">
            <Search className="h-3.5 w-3.5 shrink-0 text-muted" />
            <input autoFocus value={q} onChange={(e) => { setQ(e.target.value); setActive(0); }} onKeyDown={onKey}
              placeholder="Search…" aria-label="Search" className="h-10 w-full bg-transparent text-sm outline-none placeholder:text-muted" />
          </div>
          <ul ref={list} role="listbox" aria-labelledby={id} className="max-h-[300px] overflow-y-auto py-1">
            {shown.length === 0 && <li className="px-3 py-6 text-center text-xs text-muted">{empty}</li>}
            {shown.map((o, i) => {
              const header = o.group !== lastGroup ? o.group : undefined;
              lastGroup = o.group;
              return (
                <li key={o.id} role="presentation">
                  {header && <p className="px-3 pb-1 pt-2.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-muted">{header}</p>}
                  <button
                    type="button" role="option" aria-selected={o.id === value} data-i={i}
                    onMouseEnter={() => setActive(i)} onClick={() => pick(o.id)}
                    className={cn('flex w-full items-center gap-2.5 px-3 py-1.5 text-left text-sm', i === active ? 'bg-brand/20 text-white' : 'text-[#C5CCDB]')}
                  >
                    <span className="flex h-4 w-4 shrink-0 items-center justify-center">{o.icon}</span>
                    <span className="min-w-0 flex-1 truncate">{o.label}</span>
                    {o.hint && <span className="text-[11px] text-muted">{o.hint}</span>}
                    {o.id === value && <Check className="h-3.5 w-3.5 text-brand" />}
                  </button>
                </li>
              );
            })}
          </ul>
        </div>,
        document.body,
      )}
    </div>
  );
}

export function ChannelPicker({ id, value, original, onChange, channels, type = 'text' }: {
  id: string; value: Snowflake | null; original?: Snowflake | null; onChange: (v: Snowflake | null) => void;
  channels: DiscordChannel[]; type?: 'text' | 'category' | 'voice';
}) {
  const options = useMemo<PickerOption[]>(() => {
    const cats = channels.filter((c) => c.type === 'category');
    if (type === 'category') return cats.map((c) => ({ id: c.id, label: c.name, icon: <Folder className="h-3.5 w-3.5 text-muted" /> }));
    const icon = type === 'voice' ? <Volume2 className="h-3.5 w-3.5 text-muted" /> : <Hash className="h-3.5 w-3.5 text-muted" />;
    return [
      ...channels.filter((c) => c.type === type && !c.parent_id).map((c) => ({ id: c.id, label: c.name, icon })),
      ...cats.flatMap((cat) => channels.filter((c) => c.type === type && c.parent_id === cat.id).map((c) => ({ id: c.id, label: c.name, group: cat.name, icon }))),
    ];
  }, [channels, type]);
  return <Picker id={id} value={value} original={original} onChange={onChange} options={options}
    placeholder={type === 'category' ? 'Pick a category' : type === 'voice' ? 'Pick a voice channel' : 'Pick a channel'} empty="No channel found" />;
}

export function RolePicker({ id, value, original, onChange, roles }: {
  id: string; value: Snowflake | null; original?: Snowflake | null; onChange: (v: Snowflake | null) => void; roles: DiscordRole[];
}) {
  const options = useMemo<PickerOption[]>(() => [...roles].sort((a, b) => b.position - a.position).map((r) => ({
    id: r.id, label: r.name,
    icon: <span className="h-2.5 w-2.5 rounded-full border border-white/20" style={{ background: r.color && r.color !== '#000000' ? r.color : '#99AAB5' }} />,
  })), [roles]);
  return <Picker id={id} value={value} original={original} onChange={onChange} options={options} placeholder="Pick a role" empty="No role found" />;
}
