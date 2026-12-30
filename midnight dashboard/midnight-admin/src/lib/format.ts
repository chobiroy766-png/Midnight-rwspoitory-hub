import type { Unix, UserRef } from '../api/types';

export const nowUnix = () => Math.floor(Date.now() / 1000);

const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto', style: 'short' });

export function relTime(unix: Unix | null | undefined, now = nowUnix()): string {
  if (unix === null || unix === undefined) return '—';
  const diff = unix - now;
  const abs = Math.abs(diff);
  if (abs < 10) return 'just now';
  if (abs < 60) return rtf.format(Math.round(diff), 'second');
  if (abs < 3600) return rtf.format(Math.round(diff / 60), 'minute');
  if (abs < 86400) return rtf.format(Math.round(diff / 3600), 'hour');
  if (abs < 86400 * 30) return rtf.format(Math.round(diff / 86400), 'day');
  if (abs < 86400 * 365) return rtf.format(Math.round(diff / (86400 * 30)), 'month');
  return rtf.format(Math.round(diff / (86400 * 365)), 'year');
}

const exactFmt = new Intl.DateTimeFormat(undefined, { weekday: 'short', year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' });
const dateFmt = new Intl.DateTimeFormat(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
const shortDateFmt = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' });

export const exactTime = (unix: Unix | null | undefined) => (unix ? exactFmt.format(new Date(unix * 1000)) : '—');
export const dateOnly = (unix: Unix | null | undefined) => (unix ? dateFmt.format(new Date(unix * 1000)) : '—');
export function shortDay(iso: string) {
  const [y, m, d] = iso.split('-').map(Number);
  return shortDateFmt.format(new Date(y, m - 1, d));
}

export function duration(seconds: number | null | undefined, opts: { seconds?: boolean } = {}): string {
  if (seconds === null || seconds === undefined || Number.isNaN(seconds)) return '—';
  const s = Math.max(0, Math.round(seconds));
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (d) return `${d}d ${h}h`;
  if (h) return `${h}h ${m}m`;
  if (m) return opts.seconds === false ? `${m}m` : `${m}m ${String(r).padStart(2, '0')}s`;
  return `${r}s`;
}

const nf = new Intl.NumberFormat();
export const fmtNum = (n: number | null | undefined) => (n === null || n === undefined ? '—' : nf.format(n));
export const fmtRating = (n: number | null | undefined) => (n === null || n === undefined ? '—' : n.toFixed(2));
export const fmtPct = (n: number | null | undefined, digits = 0) => (n === null || n === undefined ? '—' : `${(n * 100).toFixed(digits)}%`);

export function initials(u: Pick<UserRef, 'name' | 'display_name'> | null | undefined) {
  if (!u) return '?';
  const src = (u.display_name || u.name).replace(/[^\p{L}\p{N} ]/gu, '').trim();
  const parts = src.split(/\s+/).filter(Boolean);
  if (parts.length > 1) return (parts[0][0] + parts[1][0]).toUpperCase();
  return src.slice(0, 2).toUpperCase() || '?';
}

export function colorFor(id: string) {
  const pal = ['#7E8CF4', '#EE5D61', '#3BA55C', '#FAA61A', '#9B59B6', '#1ABC9C', '#E67E22', '#EB459E'];
  let h = 0;
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) >>> 0;
  return pal[h % pal.length];
}

export function cn(...xs: (string | false | null | undefined)[]) {
  return xs.filter(Boolean).join(' ');
}

export function startOfDay(d: Date) {
  const x = new Date(d);
  x.setHours(0, 0, 0, 0);
  return Math.floor(x.getTime() / 1000);
}
export const toDateInput = (unix: Unix | undefined) => {
  if (!unix) return '';
  const d = new Date(unix * 1000);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};
export const fromDateInput = (v: string, endOfDay = false): Unix | undefined => {
  if (!v) return undefined;
  const [y, m, d] = v.split('-').map(Number);
  const dt = new Date(y, m - 1, d, endOfDay ? 23 : 0, endOfDay ? 59 : 0, endOfDay ? 59 : 0);
  return Math.floor(dt.getTime() / 1000);
};

export function downloadCsv(filename: string, rows: Record<string, unknown>[]) {
  if (!rows.length) return;
  const cols = Array.from(rows.reduce((s, r) => { Object.keys(r).forEach((k) => s.add(k)); return s; }, new Set<string>()));
  const cell = (v: unknown) => {
    const s = v === null || v === undefined ? '' : typeof v === 'object' ? JSON.stringify(v) : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const csv = [cols.join(','), ...rows.map((r) => cols.map((c) => cell(r[c])).join(','))].join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
