import { useEffect, useId, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Check, ChevronDown, X } from 'lucide-react';
import { cn } from '../../lib/format';
import { Spinner } from './basics';

function useEscape(open: boolean, onClose: () => void) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        onClose();
      }
    };
    window.addEventListener('keydown', h, true);
    return () => window.removeEventListener('keydown', h, true);
  }, [open, onClose]);
}

function useFocusTrap(open: boolean, ref: React.RefObject<HTMLElement>) {
  useEffect(() => {
    if (!open || !ref.current) return;
    const prev = document.activeElement as HTMLElement | null;
    const el = ref.current;
    const focusables = () => Array.from(el.querySelectorAll<HTMLElement>('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')).filter((x) => !x.hasAttribute('disabled'));
    (el.querySelector<HTMLElement>('[data-autofocus]') ?? el).focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Tab') return;
      const f = focusables();
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    el.addEventListener('keydown', onKey);
    return () => {
      el.removeEventListener('keydown', onKey);
      prev?.focus?.();
    };
  }, [open, ref]);
}

export function Modal({ open, onClose, title, children, footer, size = 'md' }: {
  open: boolean; onClose: () => void; title: React.ReactNode; children: React.ReactNode; footer?: React.ReactNode; size?: 'sm' | 'md' | 'lg' | 'xl';
}) {
  const ref = useRef<HTMLDivElement>(null);
  const id = useId();
  useEscape(open, onClose);
  useFocusTrap(open, ref);
  if (!open) return null;
  const w = { sm: 'max-w-sm', md: 'max-w-md', lg: 'max-w-2xl', xl: 'max-w-5xl' }[size];
  return createPortal(
    <div className="fixed inset-0 z-[80] flex items-end justify-center p-0 sm:items-center sm:p-4">
      <div className="absolute inset-0 bg-[#02040A]/60 backdrop-blur-md" onClick={onClose} aria-hidden="true" />
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-labelledby={id}
        tabIndex={-1}
        className={cn('glass-pop relative flex max-h-[92vh] w-full animate-fade-up outline-none flex-col rounded-t-[22px] sm:rounded-[22px]', w)}
      >
        <header className="flex items-center gap-3 border-b border-white/[0.07] px-5 py-4">
          <h2 id={id} className="flex-1 text-base font-semibold">{title}</h2>
          <button type="button" className="btn btn-ghost btn-icon btn-sm" onClick={onClose} aria-label="Close dialog"><X className="h-4 w-4" /></button>
        </header>
        <div className="flex-1 overflow-y-auto px-5 py-4">{children}</div>
        {footer && <footer className="flex flex-wrap justify-end gap-2 border-t border-white/[0.07] px-5 py-3">{footer}</footer>}
      </div>
    </div>,
    document.body,
  );
}

export function ConfirmDialog({ open, onClose, onConfirm, title, body, confirmLabel = 'Confirm', reason, reasonLabel = 'Reason', reasonPlaceholder, danger = true, children }: {
  open: boolean;
  onClose: () => void;
  onConfirm: (reason: string) => Promise<unknown> | void;
  title: React.ReactNode;
  body?: React.ReactNode;
  confirmLabel?: string;
  reason?: 'required' | 'optional';
  reasonLabel?: string;
  reasonPlaceholder?: string;
  danger?: boolean;
  children?: React.ReactNode;
}) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const id = useId();
  useEffect(() => {
    if (open) {
      setText('');
      setBusy(false);
    }
  }, [open]);
  const blocked = reason === 'required' && !text.trim();
  const submit = async () => {
    if (blocked || busy) return;
    setBusy(true);
    try {
      await onConfirm(text.trim());
      onClose();
    } catch {
      setBusy(false);
    }
  };
  return (
    <Modal
      open={open}
      onClose={busy ? () => {} : onClose}
      title={title}
      size="sm"
      footer={
        <>
          <button type="button" className="btn" onClick={onClose} disabled={busy}>Cancel</button>
          <button type="button" className={cn('btn', danger ? 'btn-danger' : 'btn-primary')} onClick={submit} disabled={blocked || busy}>
            {busy && <Spinner />} {confirmLabel}
          </button>
        </>
      }
    >
      <form onSubmit={(e) => { e.preventDefault(); submit(); }} className="flex flex-col gap-4">
        {body && <div className="text-sm leading-relaxed text-[#C5CCDB]">{body}</div>}
        {children}
        {reason && (
          <div>
            <label htmlFor={id} className="label">{reasonLabel}{reason === 'required' ? ' (required)' : ' (optional)'}</label>
            <textarea id={id} data-autofocus rows={3} className="input" value={text} onChange={(e) => setText(e.target.value)} placeholder={reasonPlaceholder} maxLength={500} />
          </div>
        )}
      </form>
    </Modal>
  );
}

export function Drawer({ open, onClose, children, label, width = 'max-w-xl' }: { open: boolean; onClose: () => void; children: React.ReactNode; label: string; width?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useEscape(open, onClose);
  useFocusTrap(open, ref);
  if (!open) return null;
  return createPortal(
    <div className="fixed inset-0 z-[70] flex justify-end">
      <div className="absolute inset-0 bg-[#02040A]/50 backdrop-blur-sm" onClick={onClose} aria-hidden="true" />
      <aside ref={ref} role="dialog" aria-modal="true" aria-label={label} tabIndex={-1} className={cn('glass-pop relative flex h-full w-full animate-slide-in outline-none flex-col rounded-l-[22px] border-r-0', width)}>
        {children}
      </aside>
    </div>,
    document.body,
  );
}

export function Popover({ trigger, children, align = 'left', className }: {
  trigger: (p: { open: boolean; toggle: () => void }) => React.ReactNode; children: (close: () => void) => React.ReactNode; align?: 'left' | 'right'; className?: string;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEscape(open, () => setOpen(false));
  useEffect(() => {
    if (!open) return;
    const h = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', h);
    return () => document.removeEventListener('mousedown', h);
  }, [open]);
  return (
    <div ref={ref} className="relative">
      {trigger({ open, toggle: () => setOpen((o) => !o) })}
      {open && (
        <div className={cn('glass-pop absolute top-full z-50 mt-2 min-w-[220px] animate-fade-up rounded-2xl p-1.5', align === 'right' ? 'right-0' : 'left-0', className)}>
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  );
}

export function MultiSelect<T extends string>({ label, options, value, onChange, renderOption }: {
  label: string; options: { value: T; label: string; color?: string }[]; value: T[]; onChange: (v: T[]) => void; renderOption?: (o: { value: T; label: string }) => React.ReactNode;
}) {
  const summary = value.length === 0 ? 'All' : value.length <= 2 ? options.filter((o) => value.includes(o.value)).map((o) => o.label).join(', ') : `${value.length} selected`;
  return (
    <Popover
      trigger={({ open, toggle }) => (
        <button type="button" className={cn('chip', value.length > 0 && 'chip-on')} onClick={toggle} aria-expanded={open} aria-haspopup="listbox">
          <span className="text-muted">{label}:</span> <span className="max-w-[160px] truncate">{summary}</span> <ChevronDown className="h-3.5 w-3.5 text-muted" />
        </button>
      )}
    >
      {() => (
        <div role="listbox" aria-multiselectable="true" aria-label={label} className="flex max-h-72 flex-col overflow-y-auto">
          {options.map((o) => {
            const on = value.includes(o.value);
            return (
              <button
                key={o.value}
                type="button"
                role="option"
                aria-selected={on}
                onClick={() => onChange(on ? value.filter((v) => v !== o.value) : [...value, o.value])}
                className="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] hover:bg-white/[0.06]"
              >
                <span className={cn('flex h-4 w-4 items-center justify-center rounded border', on ? 'border-brand bg-brand text-white' : 'border-white/20')}>{on && <Check className="h-3 w-3" strokeWidth={3} />}</span>
                {renderOption ? renderOption(o) : <>{o.color && <span className="h-2 w-2 rounded-full" style={{ background: o.color }} />}{o.label}</>}
              </button>
            );
          })}
          {value.length > 0 && (
            <button type="button" className="mt-1 rounded-lg px-2.5 py-1.5 text-left text-xs text-muted hover:bg-white/[0.06] hover:text-white" onClick={() => onChange([])}>Clear</button>
          )}
        </div>
      )}
    </Popover>
  );
}

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  const nums: (number | '…')[] = [];
  for (let p = 1; p <= pages; p++) {
    if (p === 1 || p === pages || Math.abs(p - page) <= 1) nums.push(p);
    else if (nums[nums.length - 1] !== '…') nums.push('…');
  }
  return (
    <nav aria-label="Pagination" className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs text-muted">
      <span className="tnum">{from}–{to} of {total}</span>
      <div className="flex items-center gap-1">
        <button type="button" className="btn btn-xs" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page">‹</button>
        {nums.map((n, i) =>
          n === '…' ? <span key={`e${i}`} className="px-1">…</span> : (
            <button key={n} type="button" aria-current={n === page ? 'page' : undefined} className={cn('btn btn-xs tnum hidden sm:inline-flex', n === page && 'border-brand/50 bg-brand/15 text-white')} onClick={() => onPage(n)}>{n}</button>
          ),
        )}
        <span className="tnum px-2 sm:hidden">{page}/{pages}</span>
        <button type="button" className="btn btn-xs" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Next page">›</button>
      </div>
    </nav>
  );
}
