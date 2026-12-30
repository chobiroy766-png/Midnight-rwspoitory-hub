import { AlarmClock, CalendarClock, FileWarning, Flag, Hourglass, Siren, type LucideIcon } from 'lucide-react';
import type { AlertType } from '../api/types';

export const ALERT_META: Record<AlertType, { label: string; icon: LucideIcon; fg: string; bg: string }> = {
  admin_call: { label: 'Admin called', icon: Siren, fg: '#FF8A80', bg: 'rgba(255,69,58,0.16)' },
  long_wait: { label: 'Long wait, no claim', icon: Hourglass, fg: '#FFB65C', bg: 'rgba(255,159,10,0.16)' },
  auto_close_soon: { label: 'Auto-close soon', icon: AlarmClock, fg: '#E9C86A', bg: 'rgba(233,200,106,0.14)' },
  transcript_failed: { label: 'Transcript failed', icon: FileWarning, fg: '#C9CDFB', bg: 'rgba(126,140,244,0.18)' },
  report: { label: 'Helper reported', icon: Flag, fg: '#F47FFF', bg: 'rgba(244,127,255,0.14)' },
  loa: { label: 'LOA request', icon: CalendarClock, fg: '#5AB8FF', bg: 'rgba(90,184,255,0.14)' },
};
