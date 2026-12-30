import type {
  Alert, Analytics, Application, ApplicationStatus, AuditFilters, AuditPage, BlacklistEntry, BotStatus,
  BoardEntry, BulkCloseResult, Community, DiscordChannel, DiscordRole, EmojiEntry, Game, HelperDetail, HelperQueue,
  AiStatus, Announcement, BossState, XmasState, ClaimCommand, ClaimsState, DailyStats, FunBoard, Giveaway, HelperSummary, PublicSummary, Suggestion, SuggestionStatus, HotmState, LoaEntry, LoaState, QuickReply, RaffleState, RobloxLink, UpdatePost, UserNote, ImportedVouch, LeaderboardPeriod, Report, WeeklyReport, Me, MyPortal, Overview, PortalTicket, PublicHelperProfile, Page, QueueColumn, Settings, SettingsPatch, Snowflake, StreamEventName, StreamMessage, Ticket,
  TicketDetail, TicketEvent, TicketFilters, Unix, UserProfile, UserRef, Vouch, VouchFilters,
} from './types';

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
    this.name = 'ApiError';
  }
}

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
type Query = Record<string, string | number | boolean | string[] | null | undefined>;

function qs(query?: Query): string {
  if (!query) return '';
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v === undefined || v === null || v === '') continue;
    if (Array.isArray(v)) {
      if (v.length) p.set(k, v.join(','));
    } else p.set(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : '';
}

export const AUTH_CODES = new Set(['admin_only', 'not_member']);

function emitAuth(status: 401 | 403) {
  window.dispatchEvent(new CustomEvent('midnight:auth', { detail: status }));
}

async function request<T>(method: Method, path: string, opts: { query?: Query; body?: unknown } = {}): Promise<T> {
  const url = `/api${path}${qs(opts.query)}`;
  let res: Response;
  try {
    res = await fetch(url, {
      method,
      credentials: 'same-origin',
      headers: opts.body !== undefined ? { 'Content-Type': 'application/json', Accept: 'application/json' } : { Accept: 'application/json' },
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    });
  } catch {
    throw new ApiError(0, 'network_error', 'Could not reach the server.');
  }
  const status = res.status;
  const text = status === 204 ? '' : await res.text();
  let payload: unknown;
  try {
    payload = text ? JSON.parse(text) : undefined;
  } catch {
    payload = undefined;
  }

  if (status >= 200 && status < 300) return payload as T;
  const err = (payload as { error?: { code?: string; message?: string } } | undefined)?.error;
  if (status === 401 || (status === 403 && AUTH_CODES.has(err?.code ?? ''))) emitAuth(status);
  throw new ApiError(status, err?.code ?? `http_${status}`, err?.message ?? `Request failed (${status})`);
}

export const loginUrl = '/auth/login';
export const logoutUrl = '/auth/logout';
export const getMe = () => request<Me>('GET', '/me');
export const getPublicSummary = () => request<PublicSummary>('GET', '/public/summary');

export function logout(): void {
  window.location.assign(logoutUrl);
}

export function login(): void {
  window.location.assign(loginUrl);
}

export const portal = {
  games: () => request<Game[]>('GET', '/portal/games'),
  community: () => request<Community>('GET', '/portal/community'),
  leaderboard: (period: LeaderboardPeriod) => request<BoardEntry[]>('GET', '/portal/leaderboard', { query: { period } }),
  vouches: (opts: { before_id?: number; helper_id?: string; limit?: number } = {}) =>
    request<{ items: Vouch[]; has_more: boolean }>('GET', '/portal/vouches', { query: opts }),
  helper: (id: Snowflake) => request<PublicHelperProfile>('GET', `/portal/helpers/${id}`),
  me: () => request<MyPortal>('GET', '/portal/me'),
  queue: () => request<HelperQueue>('GET', '/portal/queue'),
  claim: (id: number) => request<PortalTicket>('POST', `/portal/tickets/${id}/claim`),
  unclaim: (id: number) => request<PortalTicket>('POST', `/portal/tickets/${id}/unclaim`),
  duty: (on_duty: boolean) => request<{ on_duty: boolean }>('POST', '/portal/duty', { body: { on_duty } }),
  claimDaily: () => request<{ daily: DailyStats; lost: boolean; next_reset: Unix }>('POST', '/portal/daily'),
  setBirthday: (month: number | null, day: number | null) => request<{ birthday: { month: number; day: number } | null }>('POST', '/portal/birthday', { body: { month, day } }),
  suggest: (text: string) => request<{ id: number; url: string }>('POST', '/portal/suggestions', { body: { text } }),
  fun: () => request<FunBoard>('GET', '/portal/fun'),
  setRoblox: (username: string | null) => request<{ roblox: RobloxLink | null }>('POST', '/portal/roblox', { body: { username } }),
  setPrivateServer: (game: string, link: string | null) => request<{ private_servers: Record<string, string> }>('POST', '/portal/private-servers', { body: { game, link } }),
  setFavorite: (helper_id: Snowflake | null) => request<{ favorite: UserRef | null }>('POST', '/portal/favorite', { body: { helper_id } }),
  notify: (game: string, on: boolean) => request<{ notify_games: string[] }>('POST', '/portal/notify', { body: { game, on } }),
  transcriptUrl: (ticketId: number) => `/api/portal/tickets/${ticketId}/transcript.txt`,
  requestLoa: (body: { days: number; starts_in: number; reason: string }) => request<LoaEntry>('POST', '/portal/loa', { body }),
  endLoa: (id: number) => request<LoaEntry>('POST', `/portal/loa/${id}/end`),
};

export const getOverview = () => request<Overview>('GET', '/overview');

export const codeHunt = {
  get: () => request<import('./types').CodeHuntState>('GET', '/code-hunt'),
  roles: () => request<DiscordRole[]>('GET', '/code-hunt/roles'),
  channels: () => request<DiscordChannel[]>('GET', '/code-hunt/channels'),
  save: (body: import('./types').CodeHuntSettings) => request<import('./types').CodeHuntSettings>('PUT', '/code-hunt/settings', { body }),
  start: () => request<{ id: number }>('POST', '/code-hunt/start'),
  stop: () => request<void>('POST', '/code-hunt/stop'),
  channel: (action: 'lock' | 'unlock' | 'clear', confirmation?: string) =>
    request<import('./types').CodeHuntChannel>('POST', `/code-hunt/channel/${action}`, { body: { confirmation } }),
};

export const getTickets = (f: TicketFilters = {}) =>
  request<Page<Ticket>>('GET', '/tickets', {
    query: {
      status: f.status, game: f.game, helper_id: f.helper_id, booster: f.booster ? true : undefined, q: f.q,
      from: f.from, to: f.to, attention: f.attention ? true : undefined, sort: f.sort, page: f.page, page_size: f.page_size,
    },
  });
export const getTicket = (id: number) => request<TicketDetail>('GET', `/tickets/${id}`);
export const assignTicket = (id: number, helper_id: Snowflake) => request<Ticket>('POST', `/tickets/${id}/assign`, { body: { helper_id } });
export const unclaimTicket = (id: number) => request<Ticket>('POST', `/tickets/${id}/unclaim`);
export const closeTicket = (id: number, reason: string) => request<Ticket>('POST', `/tickets/${id}/close`, { body: { reason } });
export const bulkCloseTickets = (ids: number[], reason: string) => request<BulkCloseResult>('POST', '/tickets/bulk-close', { body: { ids, reason } });
export const addTicketNote = (id: number, text: string) => request<TicketEvent>('POST', `/tickets/${id}/notes`, { body: { text } });

export interface PriorityAward {
  id: number;
  user: UserRef;
  admin: UserRef;
  granted_at: Unix;
  expires_at: Unix;
  reason: string;
  grant_dm: string;
  expiry_dm: string;
}

export const getPriority = (before?: number) =>
  request<{ entries: PriorityAward[]; next: number | null }>('GET', '/queue/priority', { query: { before } });
export const grantPriority = (user_id: string, hours: number, reason: string) =>
  request<{ expires_at: Unix }>('POST', '/queue/priority', { body: { user_id, hours, reason } });

export const getQueue = () => request<QueueColumn[]>('GET', '/queue');

export const getHelpers = (opts: { game?: string; sort?: string } = {}) => request<HelperSummary[]>('GET', '/helpers', { query: opts });
export const getHelper = (id: Snowflake) => request<HelperDetail>('GET', `/helpers/${id}`);
export const getLeaderboard = (period: LeaderboardPeriod) => request<HelperSummary[]>('GET', '/leaderboard', { query: { period } });
export const setHelperGames = (id: Snowflake, games: string[]) => request<HelperSummary>('PUT', `/helpers/${id}/games`, { body: { games } });
export const removeHelper = (id: Snowflake, reason: string) => request<void>('POST', `/helpers/${id}/remove`, { body: { reason } });

export const setHelperDuty = (id: Snowflake, on_duty: boolean) => request<HelperSummary>('PUT', `/helpers/${id}/duty`, { body: { on_duty } });
export const getReports = (status?: 'open' | 'resolved') => request<Report[]>('GET', '/reports', { query: { status } });
export const resolveReport = (id: number, note?: string) => request<void>('POST', `/reports/${id}/resolve`, { body: { note: note ?? '' } });
export const getAnnouncements = () => request<Announcement[]>('GET', '/announcements');
export const sendAnnouncement = (body: { channel_id: Snowflake; title: string; body: string; color: string | null; ping_role_id: Snowflake | null }) =>
  request<{ id: number }>('POST', '/announcements', { body });
export const getWeeklyReport = (week: 'last' | 'current' = 'last') => request<WeeklyReport>('GET', '/weekly-report', { query: { week: week === 'current' ? 'current' : undefined } });
export const postWeeklyReport = () => request<void>('POST', '/weekly-report/post');

export const getLoa = (state: Exclude<LoaState, 'ended' | 'denied' | 'cancelled'> | 'history', user_id?: Snowflake) =>
  request<LoaEntry[]>('GET', '/loa', { query: { state, user_id } });
export const createLoa = (body: { user_id: Snowflake; days: number; starts_in: number; reason: string }) => request<LoaEntry>('POST', '/loa', { body });
export const reviewLoa = (id: number, action: 'approve' | 'deny', note?: string) => request<LoaEntry>('POST', `/loa/${id}/${action}`, { body: { note: note ?? '' } });
export const endLoa = (id: number) => request<LoaEntry>('POST', `/loa/${id}/end`);

export const getXmas = () => request<XmasState>('GET', '/xmas');
export const startXmas = (days: number) => request<{ ends_at: number }>('POST', '/xmas/start', { body: { days } });
export const endXmas = () => request<{ winner: string | null }>('POST', '/xmas/end');
export const xmasFrenzy = (minutes: number) => request<{ frenzy_until: number }>('POST', '/xmas/frenzy', { body: { minutes } });
export const xmasGive = (b: { user_id?: string; team?: string; amount: number; reason: string }) => request<{ total?: number }>('POST', '/xmas/give', { body: b });
export const xmasDrop = (amount: number | null) => request<void>('POST', '/xmas/drop', { body: { amount } });
export const xmasBoard = () => request<void>('POST', '/xmas/board');
export const xmasReset = () => request<void>('POST', '/xmas/reset');
export const xmasCleanup = (b: { roles: boolean; card: boolean }) => request<{ roles: number; card: boolean }>('POST', '/xmas/cleanup', { body: b });
export const getClaims = () => request<ClaimsState>('GET', '/claims');
export const saveClaim = (b: Omit<ClaimCommand, 'uses' | 'people'> & { original?: string | null }) => request<ClaimCommand>('POST', '/claims', { body: b });
export const deleteClaim = (name: string) => request<void>('DELETE', `/claims/${encodeURIComponent(name)}`);
export const resetClaim = (name: string) => request<void>('POST', `/claims/${encodeURIComponent(name)}/reset`);
export const getBoss = () => request<BossState>('GET', '/boss');
export const startBoss = (b: { boss: string; hp: number; days: number; channel_id: Snowflake | null; ping: boolean }) => request<{ id: number; channel_name: string | null }>('POST', '/boss', { body: b });
export const stopBoss = () => request<void>('POST', '/boss/stop');
export const bossCardUrl = (bust: number) => `/api/boss/card.png?v=${bust}`;
export const bossArtUrl = (key: string) => `/api/boss/art/${key}`;
export const getGiveaways = () => request<Giveaway[]>('GET', '/giveaways');
export const createGiveaway = (b: { prize: string; minutes: number; winners: number; channel_id: Snowflake }) => request<{ id: number; url: string }>('POST', '/giveaways', { body: b });
export const endGiveaway = (id: number, action: 'end' | 'reroll') => request<{ winners: Snowflake[] }>('POST', `/giveaways/${id}/${action}`);
export const postPingPanel = (channel_id: Snowflake) => request<void>('POST', '/ping-panel', { body: { channel_id } });
export const getSuggestions = (status?: string) => request<Suggestion[]>('GET', '/suggestions', { query: { status } });
export const decideSuggestion = (id: number, status: SuggestionStatus, note?: string) => request<void>('POST', `/suggestions/${id}/decide`, { body: { status, note } });
export const getAiStatus = () => request<AiStatus>('GET', '/ai/status');
export const testAi = (game: string, question: string) => request<{ answer: string; seconds: number; model: string }>('POST', '/ai/test', { body: { game, question } });
export const getQuickReplies = () => request<QuickReply[]>('GET', '/quick-replies');
export const saveQuickReply = (r: { id?: number; name: string; body: string }) =>
  request<QuickReply>(r.id ? 'PATCH' : 'POST', r.id ? `/quick-replies/${r.id}` : '/quick-replies', { body: { name: r.name, body: r.body } });
export const deleteQuickReply = (id: number) => request<void>('DELETE', `/quick-replies/${id}`);
export const addUserNote = (userId: Snowflake, body: string) => request<UserNote[]>('POST', `/users/${userId}/notes`, { body: { body } });
export const deleteUserNote = (userId: Snowflake, noteId: number) => request<UserNote[]>('DELETE', `/users/${userId}/notes/${noteId}`);
export const getLevelStats = () => request<{ tiers: Record<string, number>; customers: number; milestones: Record<string, number>; carrier?: { tiers: Record<string, number>; carriers: number } }>('GET', '/levels/stats');
export const syncLevelRoles = () => request<{ changed: number }>('POST', '/levels/sync-roles');
export const previewStats = () => request<{ queue: number; online: number; carries: number }>('GET', '/stats-channels/preview');

export const getRaffle = () => request<RaffleState>('GET', '/raffle');
export const drawRaffle = (announce: boolean) => request<{ winner: UserRef | null; entries: number; people: number; prize: string | null }>('POST', '/raffle/draw', { body: { announce } });
export const setRafflePrize = (prize: string) => request<void>('POST', '/raffle/prize', { body: { prize } });
export const getHotm = () => request<HotmState>('GET', '/hotm');
export const postHotm = () => request<void>('POST', '/hotm/post');

export const getUpdates = () => request<{ channel_id: Snowflake | null; role_id: Snowflake | null; updates: UpdatePost[] }>('GET', '/updates');
export const postUpdate = (version: string) => request<void>('POST', `/updates/${encodeURIComponent(version)}/post`);
export const editUpdate = (version: string) => request<void>('POST', `/updates/${encodeURIComponent(version)}/edit`);
export const updateBannerUrl = (version: string) => `/api/updates/${encodeURIComponent(version)}/banner.png`;

export const getImports = (id: Snowflake) => request<ImportedVouch[]>('GET', `/helpers/${id}/imports`);
export const addImport = (id: Snowflake, body: { amount: number; rating: number; game: string | null; note: string | null }) =>
  request<{ import_id: number; summary: HelperSummary }>('POST', `/helpers/${id}/imports`, { body });
export const deleteImport = (importId: number) => request<void>('DELETE', `/imports/${importId}`);

export const getApplications = (status: ApplicationStatus) => request<Application[]>('GET', '/applications', { query: { status } });
export const approveApplication = (userId: Snowflake) => request<Application>('POST', `/applications/${userId}/approve`);
export const denyApplication = (userId: Snowflake, reason?: string) =>
  request<Application>('POST', `/applications/${userId}/deny`, { body: reason ? { reason } : {} });

export const getVouches = (f: VouchFilters = {}) => request<Page<Vouch>>('GET', '/vouches', { query: { ...f } });
export const deleteVouch = (id: number, reason: string) => request<void>('DELETE', `/vouches/${id}`, { body: { reason } });

export const searchUsers = (q: string) => request<UserRef[]>('GET', '/users/search', { query: { q } });
export const getUser = (id: Snowflake) => request<UserProfile>('GET', `/users/${id}`);
export const resetCooldown = (id: Snowflake) => request<void>('POST', `/users/${id}/reset-cooldown`);

export const getBlacklist = () => request<BlacklistEntry[]>('GET', '/blacklist');
export const addBlacklist = (user_id: Snowflake, reason: string, expires_at: Unix | null) =>
  request<BlacklistEntry>('POST', '/blacklist', { body: { user_id, reason, expires_at } });
export const removeBlacklist = (user_id: Snowflake) => request<void>('DELETE', `/blacklist/${user_id}`);

export const getAnalytics = (from: Unix, to: Unix) => request<Analytics>('GET', '/analytics', { query: { from, to } });
export const getAlerts = (opts: { status?: 'open' | 'resolved'; type?: string } = {}) => request<Alert[]>('GET', '/alerts', { query: opts });
export const resolveAlert = (id: number, note?: string) => request<Alert>('POST', `/alerts/${id}/resolve`, { body: note ? { note } : {} });
export const getAudit = (f: AuditFilters = {}) => request<AuditPage>('GET', '/audit', { query: { ...f } });

export const getSettings = () => request<Settings>('GET', '/settings');
export const patchSettings = (patch: SettingsPatch) => request<Settings>('PATCH', '/settings', { body: patch });
export const getEmojis = () => request<EmojiEntry[]>('GET', '/emojis');
export const getDiscordChannels = () => request<DiscordChannel[]>('GET', '/discord/channels');
export const getDiscordRoles = () => request<DiscordRole[]>('GET', '/discord/roles');
export const postPanel = (channel_id: Snowflake) => request<void>('POST', '/panel', { body: { channel_id } });
export const getBot = () => request<BotStatus>('GET', '/bot');

const STREAM_EVENTS: StreamEventName[] = [
  'ticket.updated', 'ticket.event', 'queue.updated', 'alert.created', 'alert.resolved',
  'vouch.created', 'application.created', 'application.updated', 'stats.updated',
];

export type StreamStatus = 'connecting' | 'open' | 'error';

export function subscribeStream(onMessage: (m: StreamMessage) => void, onStatus?: (s: StreamStatus) => void): () => void {
  let stopped = false;
  let after: number | null = null;
  let failures = 0;
  const controller = new AbortController();
  onStatus?.('connecting');

  (async () => {
    while (!stopped) {
      try {
        const res = await fetch(after === null ? '/api/events' : `/api/events?after=${after}`, {
          credentials: 'same-origin',
          headers: { Accept: 'application/json' },
          signal: controller.signal,
        });
        if (res.status === 401 || res.status === 403) {
          emitAuth(res.status);
          onStatus?.('error');
          return;
        }
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const body = (await res.json()) as { events: { id: number; event: StreamEventName; data: unknown }[]; last_id: number };
        failures = 0;
        onStatus?.('open');
        for (const e of body.events) {
          if (STREAM_EVENTS.includes(e.event)) onMessage({ event: e.event, data: e.data } as StreamMessage);
        }
        after = body.last_id;
      } catch {
        if (stopped) return;
        failures += 1;
        if (failures >= 2) onStatus?.('error');
        await new Promise((r) => setTimeout(r, Math.min(15_000, 1000 * 2 ** Math.min(failures, 4))));
      }
    }
  })();

  return () => {
    stopped = true;
    controller.abort();
  };
}

export interface McpConnector { active: boolean; created_by?: string; created_at?: number; last_used?: number | null; hint?: string; token?: string }

export const mcpConnector = {
  get: () => request<McpConnector>('GET', '/mcp-connector'),
  create: () => request<McpConnector>('POST', '/mcp-connector'),
  revoke: () => request<McpConnector>('DELETE', '/mcp-connector'),
};

export const vouchTemplate = {
  get: () => request<import('../vouch-editor/types').TemplateState>('GET', '/vouch-template'),
  saveDraft: (template: import('../vouch-editor/types').Template) =>
    request<import('../vouch-editor/types').TemplateState>('PUT', '/vouch-template/draft', { body: { template } }),
  publish: (template: import('../vouch-editor/types').Template) =>
    request<import('../vouch-editor/types').TemplateState>('POST', '/vouch-template/publish', { body: { template } }),
  setEnabled: (enabled: boolean) =>
    request<import('../vouch-editor/types').TemplateState>('POST', '/vouch-template/enabled', { body: { enabled } }),
  upload: (data: string) => request<{ id: string }>('POST', '/vouch-template/assets', { body: { data } }),
  assetUrl: (id: string) => `/api/vouch-template/assets/${id}`,
  designs: () => request<{ designs: import('../vouch-editor/types').DesignSummary[] }>('GET', '/vouch-template/designs'),
  design: (id: string) => request<import('../vouch-editor/types').DesignSummary & { template: import('../vouch-editor/types').Template }>('GET', `/vouch-template/designs/${id}`),
  saveDesign: (name: string, template: import('../vouch-editor/types').Template, id?: string) =>
    request<{ designs: import('../vouch-editor/types').DesignSummary[]; id: string }>('POST', '/vouch-template/designs', { body: { name, template, id } }),
  deleteDesign: (id: string) => request<{ designs: import('../vouch-editor/types').DesignSummary[] }>('DELETE', `/vouch-template/designs/${id}`),
  sample: (vouchId?: number) => request<import('../vouch-editor/types').SampleData>('GET', '/vouch-template/sample', { query: { vouch_id: vouchId } }),
  preview: (template: import('../vouch-editor/types').Template, vouchId?: number) => renderPreview('/api/vouch-template/preview', template, vouchId),
};

async function renderPreview(path: string, template: import('../vouch-editor/types').Template, vouchId?: number): Promise<string> {
  const res = await fetch(path, {
    method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ template, vouch_id: vouchId }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => null) as { error?: { code?: string; message?: string } } | null;
    throw new ApiError(res.status, err?.error?.code ?? `http_${res.status}`, err?.error?.message ?? 'The preview failed.');
  }
  return URL.createObjectURL(await res.blob());
}

export interface CardSubmission {
  id: number; name: string; note: string | null; status: 'PENDING' | 'ACCEPTED' | 'REJECTED'; review_note: string | null;
  design_id: string | null; created_at: number; reviewed_at: number | null; layers: number;
  user: import('./types').UserRef | null; reviewer: import('./types').UserRef | null;
  template?: import('../vouch-editor/types').Template;
}

export const cardStudio = {
  get: () => request<import('../vouch-editor/types').TemplateState>('GET', '/portal/card-studio'),
  sample: (vouchId?: number) => request<import('../vouch-editor/types').SampleData>('GET', '/portal/card-studio/sample', { query: { vouch_id: vouchId } }),
  upload: (data: string) => request<{ id: string }>('POST', '/portal/card-studio/assets', { body: { data } }),
  assetUrl: (id: string) => `/api/portal/card-studio/assets/${id}`,
  preview: (template: import('../vouch-editor/types').Template, vouchId?: number) => renderPreview('/api/portal/card-studio/preview', template, vouchId),
  mine: () => request<{ submissions: CardSubmission[]; max_pending: number }>('GET', '/portal/card-studio/submissions'),
  submit: (name: string, note: string, template: import('../vouch-editor/types').Template) =>
    request<CardSubmission>('POST', '/portal/card-studio/submissions', { body: { name, note, template } }),
  withdraw: (id: number) => request<{ ok: boolean }>('DELETE', `/portal/card-studio/submissions/${id}`),
};

export const cardSubmissions = {
  list: (status: 'PENDING' | 'ACCEPTED' | 'REJECTED' | 'ALL' = 'PENDING') =>
    request<{ submissions: CardSubmission[]; pending: number }>('GET', '/card-submissions', { query: { status } }),
  get: (id: number) => request<CardSubmission>('GET', `/card-submissions/${id}`),
  review: (id: number, accept: boolean, note?: string) => request<CardSubmission>('POST', `/card-submissions/${id}/review`, { body: { accept, note } }),
};
