import {
  Ban, BarChart3, Brush, Bell, CalendarClock, FileCheck2, Flag, Gift, Lightbulb, Megaphone, LayoutDashboard, ListOrdered, ScrollText, Search, Settings, Star, Ticket, TreePine, Users,
  type LucideIcon,
} from 'lucide-react';

export type CountKey = 'openTickets' | 'pendingApplications' | 'openAlerts' | 'openReports' | 'pendingLoa';

export type NavSection = 'Operations' | 'Team' | 'Community' | 'Insights';

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  section: NavSection;
  count?: CountKey;
  tone?: 'green' | 'orange' | 'red';
  mobile?: boolean;
  shortcut?: string;
}

export const NAV: NavItem[] = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, section: 'Operations', mobile: true, shortcut: 'g o' },
  { to: '/tickets', label: 'Tickets', icon: Ticket, section: 'Operations', count: 'openTickets', tone: 'green', mobile: true, shortcut: 'g t' },
  { to: '/queue', label: 'Queue', icon: ListOrdered, section: 'Operations', mobile: true, shortcut: 'g q' },
  { to: '/alerts', label: 'Alerts', icon: Bell, section: 'Operations', count: 'openAlerts', tone: 'red', mobile: true },
  { to: '/helpers', label: 'Helpers', icon: Users, section: 'Team', shortcut: 'g h' },
  { to: '/applications', label: 'Applications', icon: FileCheck2, section: 'Team', count: 'pendingApplications', tone: 'orange' },
  { to: '/vouches', label: 'Vouches', icon: Star, section: 'Team' },
  { to: '/vouch-editor', label: 'Vouch editor', icon: Brush, section: 'Team' },
  { to: '/reports', label: 'Reports', icon: Flag, section: 'Team', count: 'openReports', tone: 'red' },
  { to: '/loa', label: 'LOA', icon: CalendarClock, section: 'Team', count: 'pendingLoa', tone: 'orange' },
  { to: '/users', label: 'Users', icon: Search, section: 'Community' },
  { to: '/blacklist', label: 'Blacklist', icon: Ban, section: 'Community' },
  { to: '/announcements', label: 'Announcements', icon: Megaphone, section: 'Community' },
  { to: '/rewards', label: 'Rewards', icon: Gift, section: 'Community' },
  { to: '/code-hunt', label: 'Code Hunt', icon: Search, section: 'Team' },
  { to: '/christmas', label: 'Christmas', icon: TreePine, section: 'Community' },
  { to: '/suggestions', label: 'Suggestions', icon: Lightbulb, section: 'Community' },
  { to: '/analytics', label: 'Analytics', icon: BarChart3, section: 'Insights' },
  { to: '/audit', label: 'Audit log', icon: ScrollText, section: 'Insights' },
  { to: '/settings', label: 'Settings', icon: Settings, section: 'Insights' },
];

export const NAV_SECTIONS = [...new Set(NAV.map((n) => n.section))];
