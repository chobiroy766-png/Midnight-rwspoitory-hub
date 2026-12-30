export type Snowflake = string;
export type Unix = number;

export type HuntDifficulty = 'easy' | 'medium' | 'hard' | 'expert' | 'impossible';
export interface CodeHuntSettings {
  test_mode: boolean;
  difficulty: HuntDifficulty; theme: string; riddle: string; code: string; copies: number; hours: number;
  role_id: Snowflake | null; temporary_role_id: Snowflake | null; role_days: number;
  ping_everyone: boolean; spoiler: boolean; excluded_channel_ids: Snowflake[];
  winner_media_url: string; winner_message: string;
}
export interface CodeHuntRound {
  id: number; status: 'preparing' | 'active' | 'won' | 'cancelled' | 'expired' | 'failed';
  settings: CodeHuntSettings; created_at: Unix; ends_at: Unix; ended_at: Unix | null;
  winner: UserRef | null; announcement_url: string | null; error: string | null; finalized: boolean;
  winner_url: string | null; winning_entry: string | null;
  hiding_places: { channel_id: Snowflake; removed: boolean; url: string }[];
}
export interface CodeHuntState {
  channel: CodeHuntChannel | null;
  channel_id: Snowflake; test_channel_id: Snowflake; settings: CodeHuntSettings; warning: string | null;
  eligible_channels: { id: Snowflake; name: string }[]; difficulties: Record<HuntDifficulty, number>;
  active: CodeHuntRound | null; history: CodeHuntRound[]; temporary_rewards: number;
}

export interface CodeHuntChannel {
  locked: boolean; can_lock: boolean; can_clear: boolean;
  clear: { status: 'running' | 'completed' | 'failed' | 'interrupted'; deleted: number; started_at: Unix; finished_at: Unix | null; error: string | null } | null;
}
export type TicketStatus = 'OPEN' | 'IN_PROGRESS' | 'COMPLETED' | 'CLOSED';
export type Rating = 1 | 2 | 3 | 4 | 5;

export interface ApiErrorBody {
  error: { code: string; message: string };
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface DailyStats { streak: number; best: number; total: number; claimed_today: boolean; alive: boolean }
export interface Achievement { key: string; name: string; description: string; progress: number; goal: number; unlocked: boolean }
export interface FunState {
  daily: DailyStats;
  next_reset: Unix;
  birthday: { month: number; day: number } | null;
  word: { points: number; wins: number; words: number; best_word: string | null; best_len: number; rank: number | null };
  achievements: Achievement[];
  enabled: { daily: boolean; achievements?: boolean; birthdays: boolean; word_game: boolean; suggestions: boolean };
}
export type SuggestionStatus = 'open' | 'accepted' | 'declined' | 'done';
export interface Suggestion { id: number; text: string; status: SuggestionStatus; note: string | null; user: UserRef | null; up: number; down: number; created_at: Unix; decided_at: Unix | null }
export interface FunBoard {
  words: { user: UserRef | null; points: number; wins: number; rounds?: number; best_word: string | null }[];
  words_week?: { user: UserRef | null; points: number; wins: number; rounds?: number; best_word: string | null }[];
  longest?: { user: UserRef | null; word: string; played_at: Unix }[];
  week_reset?: Unix;
  suggestions: Suggestion[];
  birthdays: { user: UserRef | null; month: number; day: number; in_days: number }[];
}

export interface PublicSummary {
  name: string;
  icon_url: string | null;
  members: number | null;
  helpers: number;
  helpers_online: number;
  carries: number;
  carries_today: number;
  waiting: number;
  vouches: number;
  rating: number | null;
}

export interface UserRef {
  id: Snowflake;
  name: string;
  display_name: string;
  avatar_url: string | null;
}

export interface Game {
  code: string;
  name: string;
  icon_url: string | null;
  color: string;
  helper_role_id: Snowflake | null;
  enabled: boolean;
  info?: string;
  queue_cap?: number;
}

export interface RobloxLink {
  id: string;
  username: string;
  display_name: string;
  avatar_url: string | null;
  profile_url: string;
  linked_at: Unix;
}

export interface UserNote {
  id: number;
  body: string;
  author: UserRef | null;
  created_at: Unix;
}

export interface AiStatus {
  configured: boolean;
  enabled: boolean;
  model: string;
  models: string[];
  today: { requests: number; tokens: number };
  daily_limit: number;
  tickets_helped: number;
  replies_total: number;
}

export interface QuickReply {
  id: number;
  name: string;
  body: string;
  uses: number;
  created_by: Snowflake | null;
  created_at: Unix;
}

export interface Ticket {
  id: number;
  status: TicketStatus;
  game: string;
  runs: number;
  notes: string | null;
  is_booster: boolean;
  priority_until?: Unix | null;
  customer: UserRef;
  helper: UserRef | null;
  channel_id: Snowflake;
  discord_url: string | null;
  created_at: Unix;
  claimed_at: Unix | null;
  completed_at: Unix | null;
  closed_at: Unix | null;
  closed_by: UserRef | null;
  close_reason: string | null;
  last_activity_at: Unix;
  queue_position: number | null;
  admin_call_open: boolean;
  vouch: { id: number; rating: Rating } | null;
  roblox?: RobloxLink | null;
}

export type TicketEventType =
  | 'opened'
  | 'claimed'
  | 'unclaimed'
  | 'transferred'
  | 'finished'
  | 'closed'
  | 'auto_warned'
  | 'auto_closed'
  | 'admin_called'
  | 'admin_call_resolved'
  | 'note'
  | 'vouched'
  | 'transcript_failed'
  | 'link_set'
  | 'link_viewed'
  | 'link_denied'
  | 'link_blocked';

export interface TicketEvent {
  id: number;
  ticket_id: number;
  type: TicketEventType;
  actor: UserRef | null;
  data: Record<string, unknown>;
  created_at: Unix;
}

export interface Vouch {
  id: number;
  ticket_id: number;
  game: string;
  rating: Rating;
  comment: string | null;
  helper: UserRef;
  customer: UserRef;
  card_url: string;
  created_at: Unix;
}

export interface HelperSummary {
  user: UserRef;
  games: string[];
  vouches: { day: number; week: number; month: number; total: number };
  average_rating: number | null;
  carries_completed: number;
  imported_vouches?: number;
  active_tickets: number;
  last_active_at: Unix | null;
  rank: number | null;
  on_duty: boolean;
  milestones: number[];
  loa_until?: Unix | null;
  helper_of_month?: string[];
}

export interface Report {
  id: number;
  reporter: UserRef | null;
  helper: UserRef | null;
  ticket_id: number | null;
  reason: string;
  status: 'open' | 'resolved';
  note: string | null;
  created_at: Unix;
  resolved_by: UserRef | null;
  resolved_at: Unix | null;
}

export interface Announcement {
  id: number;
  channel_id: Snowflake;
  channel_name: string | null;
  title: string;
  body: string;
  color: string | null;
  ping_role_id: Snowflake | null;
  author: UserRef | null;
  created_at: Unix;
  url: string | null;
}

export interface RaffleState {
  round: { id: number; prize: string | null; started_at: Unix; total_entries: number; people: number };
  entries: { user: UserRef | null; entries: number; chance: number }[];
  history: { id: number; prize: string | null; winner: UserRef | null; entries: number | null; started_at: Unix; ended_at: Unix }[];
  channel_id: Snowflake | null;
}

export interface HotmState {
  history: { month: string; helper: UserRef | null; vouches: number; average: number | null; posted_at: Unix }[];
  candidate: { month: string; helper: UserRef | null; vouches: number; average: number | null } | null;
  channel_id: Snowflake | null;
}

export interface UpdateSection {
  emoji?: string;
  title: string;
  points: string[];
}

export interface UpdatePost {
  version: string;
  date: string;
  title: string;
  intro: string;
  sections: UpdateSection[];
  commands?: string[];
  posted_at: Unix | null;
  url: string | null;
}

export interface WeeklyReport {
  start: Unix;
  end: Unix;
  opened: number;
  completed: number;
  avg_claim_seconds: number | null;
  vouches: number;
  average_rating: number | null;
  top_helpers: { helper_id: Snowflake; helper: UserRef | null; vouches: number; average: number }[];
  games: { game: string; completed: number }[];
  last_posted: string | null;
  channel_id: Snowflake | null;
}

export interface ImportedVouch {
  id: number;
  amount: number;
  rating: Rating;
  game: string | null;
  note: string | null;
  added_by: UserRef | null;
  created_at: Unix;
}

export type AlertType = 'admin_call' | 'long_wait' | 'auto_close_soon' | 'transcript_failed' | 'report' | 'loa';

export type LoaState = 'pending' | 'upcoming' | 'active' | 'ended' | 'denied' | 'cancelled';

export interface LoaEntry {
  id: number;
  user: UserRef | null;
  start_at: Unix;
  end_at: Unix;
  reason: string;
  status: 'pending' | 'approved' | 'denied' | 'cancelled' | 'ended';
  state: LoaState;
  created_at: Unix;
  created_by: UserRef | null;
  reviewed_by: UserRef | null;
  reviewed_at: Unix | null;
  review_note: string | null;
  ended_at: Unix | null;
}

export interface Alert {
  id: number;
  type: AlertType;
  ticket_id: number | null;
  raised_by: UserRef | null;
  message: string;
  status: 'open' | 'resolved';
  created_at: Unix;
  resolved_by: UserRef | null;
  resolved_at: Unix | null;
}

export type AccessLevel = 'admin' | 'helper' | 'member';

export interface Me {
  can_manage_code_hunt?: boolean;
  user: UserRef;
  is_admin: boolean;
  level: AccessLevel | null;
  games: string[];
}

export interface PublicHelper {
  user: UserRef;
  games: string[];
  vouches: { day: number; week: number; month: number; total: number };
  average_rating: number | null;
  carries_completed: number;
  rank: number | null;
  on_duty: boolean;
  milestones: number[];
  loa_until?: Unix | null;
  helper_of_month?: string[];
}

export interface BoardEntry extends PublicHelper {
  position: number;
  period_vouches: number;
  period_rating: number | null;
}

export type PortalTicket = Pick<Ticket, 'id' | 'status' | 'game' | 'runs' | 'is_booster' | 'priority_until' | 'customer' | 'helper' | 'discord_url' |
  'created_at' | 'claimed_at' | 'completed_at' | 'closed_at' | 'queue_position' | 'vouch' | 'roblox'> & { notes?: string | null; has_transcript?: boolean };

export interface Community {
  members: number | null;
  helpers: number;
  helpers_online: number;
  carries_completed: number;
  carries_today: number;
  in_progress: number;
  avg_claim_seconds_7d: number | null;
  vouches: number;
  vouches_week: number;
  average_rating: number | null;
  tickets_paused: boolean;
  pause_reason: string;
  latest_update: Pick<UpdatePost, 'version' | 'date' | 'title' | 'intro' | 'sections'> | null;
  games: { code: string; name: string; waiting: number; online_helpers: number; eta_seconds: number | null }[];
  helper_of_month: { month: string; helper: UserRef | null; vouches: number } | null;
  claim_hours?: { hour: number; avg_seconds: number | null; tickets: number }[];
  recent_vouches: Vouch[];
}

export interface PublicHelperProfile {
  summary: PublicHelper;
  is_helper: boolean;
  rating_distribution: { rating: Rating; count: number }[];
  vouches_over_time: { date: string; count: number }[];
  avg_claim_seconds: number | null;
  avg_carry_seconds: number | null;
  recent_vouches: Vouch[];
}

export interface Loyalty {
  name: string;
  color: string;
  carries: number;
  from?: number;
  next: string | null;
  next_at: number | null;
}

export interface MyPortal {
  user: UserRef;
  loyalty: Loyalty;
  favorite: UserRef | null;
  notify_games: string[];
  features?: { favorite: boolean; notify: boolean; loyalty: boolean; raffle: boolean; roblox?: boolean; private_servers?: boolean };
  roblox?: RobloxLink | null;
  fun?: FunState;
  raffle: { entries: number; total: number; prize: string | null; started_at: Unix };
  level: AccessLevel;
  tickets: PortalTicket[];
  vouches_given: Vouch[];
  progress: { booster: boolean; tag?: boolean; required: number; sent: number; ready: boolean };
  blocked: { reason: string; expires_at: Unix | null } | null;
  helper: {
    summary: PublicHelper;
    games: string[];
    on_duty: boolean;
    loa: LoaEntry | null;
    loa_history: LoaEntry[];
    limit: number;
    private_servers?: Record<string, string>;
    active_tickets: PortalTicket[];
    recent_vouches: Vouch[];
    rating_distribution: { rating: Rating; count: number }[];
  } | null;
}

export interface HelperQueue {
  active: number;
  limit: number;
  columns: { game: string; online_helpers: number; tickets: PortalTicket[] }[];
}

export type KpiKey =
  | 'open'
  | 'in_progress'
  | 'completed_today'
  | 'avg_claim_seconds_today'
  | 'avg_carry_seconds_today'
  | 'vouches_today'
  | 'avg_rating_7d'
  | 'helpers_active_now';

export interface Kpis {
  open: number;
  in_progress: number;
  completed_today: number;
  avg_claim_seconds_today: number | null;
  avg_carry_seconds_today: number | null;
  vouches_today: number;
  avg_rating_7d: number | null;
  helpers_active_now: number;
  trends: Record<string, number | null>;
}

export interface QueueSummary {
  game: string;
  waiting: number;
  boosters: number;
  longest_wait_seconds: number | null;
}

export interface TicketsDay {
  date: string;
  OPEN: number;
  IN_PROGRESS: number;
  COMPLETED: number;
  CLOSED: number;
}

export interface Overview {
  kpis: Kpis;
  queue: QueueSummary[];
  alerts: Alert[];
  activity: TicketEvent[];
  tickets_14d: TicketsDay[];
  ratings_30d: { rating: Rating; count: number }[];
  top_helpers_week: HelperSummary[];
  tickets_paused: boolean;
  pause_reason: string;
  open_reports: number;
}

export interface TicketFilters {
  status?: TicketStatus[];
  game?: string[];
  helper_id?: Snowflake;
  booster?: boolean;
  q?: string;
  from?: Unix;
  to?: Unix;
  attention?: boolean;
  sort?: string;
  page?: number;
  page_size?: number;
}

export interface TicketDetail {
  ticket: Ticket;
  events: TicketEvent[];
  transcript: { pages: string[]; txt_url: string } | null;
  vouch: Vouch | null;
  notes: TicketEvent[];
  customer_notes?: UserNote[];
}

export interface BulkCloseResult {
  closed: number[];
  failed: { id: number; error: string }[];
}

export interface QueueColumn {
  game: string;
  online_helpers: number;
  tickets: Ticket[];
}

export interface HelperDetail {
  summary: HelperSummary;
  rating_distribution: { rating: number; count: number }[];
  vouches_over_time: { date: string; count: number }[];
  avg_claim_seconds: number | null;
  avg_carry_seconds: number | null;
  completion_rate: number | null;
  recent_vouches: Vouch[];
  active_tickets: Ticket[];
  history: Ticket[];
  application: Application | null;
}

export type LeaderboardPeriod = 'day' | 'week' | 'month' | 'all';

export type ApplicationStatus = 'PENDING' | 'APPROVED' | 'DENIED';

export interface Application {
  user: UserRef;
  status: ApplicationStatus;
  favorite_games: string;
  experience: string;
  availability: string;
  account_created_at: Unix;
  joined_at: Unix | null;
  applied_at: Unix;
  reviewed_by: UserRef | null;
  reviewed_at: Unix | null;
  deny_reason: string | null;
  previous_applications: number;
}

export interface UserProfile {
  user: UserRef;
  account_created_at: Unix;
  joined_at: Unix | null;
  tickets_total: number;
  last_ticket_at: Unix | null;
  cooldown: { messages: number; required: number; ready: boolean };
  blacklist: BlacklistEntry | null;
  tickets: Ticket[];
  vouches_given: Vouch[];
  roblox?: RobloxLink | null;
  notes?: UserNote[];
}

export interface BlacklistEntry {
  user: UserRef;
  reason: string;
  added_by: UserRef;
  added_at: Unix;
  expires_at: Unix | null;
}

export interface VouchFilters {
  helper_id?: Snowflake;
  game?: string;
  rating?: number;
  max_rating?: number;
  from?: Unix;
  to?: Unix;
  page?: number;
}

export interface Analytics {
  tickets_per_day: { date: string; [game: string]: number | string }[];
  completion_rate: { date: string; rate: number }[];
  durations: { date: string; avg_claim_seconds: number | null; avg_carry_seconds: number | null }[];
  heatmap: { weekday: 0 | 1 | 2 | 3 | 4 | 5 | 6; hour: number; count: number }[];
  ratings: { rating: number; count: number }[];
  by_game: { game: string; count: number }[];
  booster: { booster: number; regular: number };
  helper_workload: { helper: UserRef; carries: number }[];
  unclaimed: number;
  auto_closed: number;
}

export interface AuditItem {
  id: number;
  actor: UserRef | null;
  action: string;
  target: string;
  details: Record<string, unknown>;
  created_at: Unix;
}

export interface AuditPage {
  items: AuditItem[];
  next_before_id: number | null;
}

export interface AuditFilters {
  actor_id?: Snowflake;
  action?: string;
  from?: Unix;
  to?: Unix;
  before_id?: number;
}

export type CarrierLevel = 'Rookie' | 'Skilled' | 'Veteran' | 'Elite' | 'Master';

export interface XmasSettings {
  channel_id: Snowflake | null; drop_channel_id: Snowflake | null; elf_role_id: Snowflake | null; deer_role_id: Snowflake | null; top_role_id: Snowflake | null;
  per_message: number; message_gap: number; drop_minutes: number; drop_min: number; drop_max: number; gold_chance: number; gold_amount: number;
  advent: number; frenzy_mult: number; frenzy_minutes: number; prize_days: number; top_chests: number; team_chests: number; team_min: number;
}

export interface XmasTeam { key: 'elves' | 'reindeer'; name: string; icon: string; hex: string; members: number; presents: number; bonus: number; total: number }

export interface ClaimCommand {
  name: string;
  chests: number;
  presents: number;
  role_id: Snowflake | null;
  repeat_hours: number;
  max_uses: number;
  ends_at: Unix | null;
  message: string | null;
  enabled: boolean;
  needs_tag: boolean;
  auto_tag: boolean;
  uses: number;
  people: number;
}

export interface ClaimsState {
  prefix: string;
  commands: ClaimCommand[];
}

export interface XmasState {
  status: 'off' | 'live' | 'ended'; started_at: Unix | null; ends_at: Unix | null; winner: 'elves' | 'reindeer' | null; perk_until: Unix | null;
  frenzy_until: Unix | null; multiplier: number; advent_day: number | null; channel_name: string | null; next_drop: Unix | null;
  has_card: boolean; perk_members: number; roles: number;
  teams: XmasTeam[];
  top: { user: UserRef | null; team: 'elves' | 'reindeer'; presents: number; msgs: number }[];
  log: { user: UserRef | null; team: string; amount: number; reason: string; created_at: Unix }[];
}

export interface RushSettings {
  enabled: boolean; rounds: number; round_seconds: number; chests_first: number; chests_second: number; min_players: number; daily_rewards: number;
}

export interface GrowthSettings {
  invites: boolean; bump: boolean; channel_id: Snowflake | null; invite_channel_id: Snowflake | null; bump_ping_role_id: Snowflake | null;
  invite_chests: number; invite_messages: number; invite_days: number; min_account_days: number; bump_chests: number;
}

export interface BossSettings {
  channel_id: Snowflake | null; ping_role_id: Snowflake | null; hp: number; days: number;
  chest: number; trade: number; vouch: number; vouch_helper: number; five_star: number; carry: number; carry_run: number;
  reward_top: number; reward_big: number; reward_all: number; reward_escape: number; big_share: number; attack_min: number; attack_max: number; attack_hours: number; crit_chance: number; crit_mult: number; final_blow: number;
}

export interface BossInfo { key: string; name: string; title: string; game: string; game_name: string; color: string; item: string | null }

export interface BossFight {
  id: number; boss: string; name: string; status: 'active' | 'defeated' | 'escaped'; hp: number; damage: number; hp_left_pct: number;
  started_at: Unix; ends_at: Unix; ended_at: Unix | null; channel_name: string | null; fighters: number; enraged: boolean;
  top: { user: UserRef | null; damage: number; hits: number }[];
}

export interface BossState { roster: BossInfo[]; fight: BossFight | null }

export interface Giveaway {
  id: number; prize: string; winners: number; channel_id: Snowflake; channel_name: string | null; ends_at: Unix; ended: boolean;
  winner_ids: Snowflake[]; winners_list: (UserRef | null)[]; entries: number; created_at: Unix;
}

export interface Settings {
  admin_call: { min_age: number; cooldown: number };
  engage: {
    giveaways: boolean; ping_roles: boolean; ping_role_ids: Record<string, Snowflake | null>; levelup: boolean; levelup_channel_id: Snowflake | null;
    counting: boolean; counting_channel_id: Snowflake | null; welcome: boolean; welcome_channel_id: Snowflake | null; welcome_dm: boolean; welcome_message: string;
  };
  fun: {
    word_game: boolean; word_channel_id: Snowflake | null; word_interval: number; word_seconds: number; word_rounds: number; word_ping_role_id: Snowflake | null; chests: boolean; chest_every: number; chest_channel_id: Snowflake | null; chest_earn_channel_id: Snowflake | null; daily: boolean; achievements: boolean;
    birthdays: boolean; birthday_channel_id: Snowflake | null; birthday_hour: number; suggestions: boolean; suggest_channel_id: Snowflake | null;
  };
  boss: BossSettings;
  growth: GrowthSettings;
  rush: RushSettings;
  xmas: XmasSettings;
  message_cooldown: number;
  first_ticket_free: boolean;
  tag_bypass: boolean;
  loyalist: { messages: number; role_id: Snowflake | null };
  max_runs: number;
  close_delay: number;
  auto_close: { enabled: boolean; hours: number; warning_hours: number };
  limits: { max_active_tickets: number; long_wait_minutes: number; vouch_reminder_minutes: number; transcript_keep_days: number };
  tickets: { paused: boolean; pause_reason: string };
  notifications: { claimed: boolean; finished: boolean; next_in_queue: boolean; ready: boolean };
  community: { weekly_report: boolean; milestones: boolean; weekly_report_day: number; weekly_report_hour: number };
  loa: { require_approval: boolean; max_days: number };
  extras: {
    transcript_dm: boolean; raffle_prize: string; helper_of_month: boolean; wait_time: boolean; favorite: boolean;
    notify: boolean; loyalty: boolean; raffle: boolean; hotm_hour: number;
  };
  loyalty_steps: Record<'Bronze' | 'Silver' | 'Gold' | 'Diamond' | 'Legend', number>;
  milestone_steps: number[];
  level_roles: Record<'Bronze' | 'Silver' | 'Gold' | 'Diamond' | 'Legend', Snowflake | null>;
  carrier_levels: { enabled: boolean; steps: Record<CarrierLevel, number>; roles: Record<CarrierLevel, Snowflake | null> };
  bot_profile: { status: string[]; bio: string };
  ai: {
    configured: boolean; enabled: boolean; always: boolean; model: string; name: string; reply_delay: number; greet_minutes: number;
    max_replies: number; daily_limit: number; summary: boolean; knowledge: string; chat: boolean; chat_channels: Snowflake[];
  };
  tools: { roblox: boolean; private_servers: boolean; auto_off_duty_hours: number; claim_response_minutes: number; helper_recap: boolean; helper_cards: boolean; ticket_links: boolean };
  stats_channels: {
    queue_channel_id: Snowflake | null; online_channel_id: Snowflake | null; carries_channel_id: Snowflake | null;
    queue_template: string; online_template: string; carries_template: string;
  };
  alerts: { dm_types: AlertType[]; remind_minutes: number; dm_user_ids: Snowflake[] };
  games: Game[];
  channels: {
    ticket_category_id: Snowflake | null;
    vouch_channel_id: Snowflake | null;
    application_channel_id: Snowflake | null;
    transcript_channel_id: Snowflake | null;
    commands_channel_id: Snowflake | null;
    report_channel_id: Snowflake | null;
    updates_channel_id: Snowflake | null;
    log_channel_id: Snowflake | null;
    status_channel_id: Snowflake | null;
  };
  roles: { helper_role_id: Snowflake | null; admin_role_id: Snowflake | null; member_role_id: Snowflake | null; updates_role_id: Snowflake | null; loa_role_id: Snowflake | null };
  branding: { name: string; short_name: string; color: string; theme: 'auto' | 'christmas' | 'off' };
}

export type SettingsPatch = Partial<{
  admin_call: Partial<Settings['admin_call']>;
  engage: Partial<Settings['engage']>;
  fun: Partial<Settings['fun']>;
  boss: Partial<BossSettings>;
  growth: Partial<GrowthSettings>;
  rush: Partial<RushSettings>;
  xmas: Partial<XmasSettings>;
  message_cooldown: number;
  first_ticket_free: boolean;
  tag_bypass: boolean;
  loyalist: Partial<Settings['loyalist']>;
  max_runs: number;
  close_delay: number;
  auto_close: Partial<Settings['auto_close']>;
  limits: Partial<Settings['limits']>;
  tickets: Partial<Settings['tickets']>;
  notifications: Partial<Settings['notifications']>;
  community: Partial<Settings['community']>;
  loa: Partial<Settings['loa']>;
  extras: Partial<Settings['extras']>;
  loyalty_steps: Partial<Settings['loyalty_steps']>;
  milestone_steps: number[];
  level_roles: Partial<Settings['level_roles']>;
  carrier_levels: Partial<Settings['carrier_levels']>;
  ai: Partial<Settings['ai']>;
  bot_profile: Partial<Settings['bot_profile']>;
  tools: Partial<Settings['tools']>;
  stats_channels: Partial<Settings['stats_channels']>;
  alerts: Partial<Settings['alerts']>;
  games: Game[];
  channels: Partial<Settings['channels']>;
  roles: Partial<Settings['roles']>;
  branding: Partial<Settings['branding']>;
}>;

export interface EmojiEntry {
  key: string;
  label: string;
  custom_url: string | null;
  fallback: string;
}

export interface DiscordChannel {
  id: Snowflake;
  name: string;
  type: 'text' | 'category' | 'voice';
  parent_id: Snowflake | null;
}

export interface DiscordRole {
  id: Snowflake;
  name: string;
  color: string;
  position: number;
}

export interface BotStatus {
  online: boolean;
  latency_ms: number;
  uptime_seconds: number;
  version: string;
  guild: { id: Snowflake; name: string; icon_url: string | null; member_count: number };
}

export interface StreamEventMap {
  'ticket.updated': Ticket;
  'ticket.event': TicketEvent;
  'queue.updated': QueueColumn[];
  'alert.created': Alert;
  'alert.resolved': Alert;
  'vouch.created': Vouch;
  'application.created': Application;
  'application.updated': Application;
  'stats.updated': { kpis: Kpis };
  'vouch_template.updated': { what: 'draft' | 'live' | 'designs'; by: string };
  'card_submission.updated': { id: number; status: string };
}

export type StreamEventName = keyof StreamEventMap;

export type StreamMessage = {
  [K in StreamEventName]: { event: K; data: StreamEventMap[K] };
}[StreamEventName];
