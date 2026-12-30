import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().with_name(".env"))

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"


def _id(name: str) -> int:
    value = os.getenv(name, "").strip()
    return int(value) if value else 0


TOKEN = os.getenv("DISCORD_TOKEN", "")
VOUCH_SECRET = os.getenv("VOUCH_SECRET", "")
GUILD_ID = _id("GUILD_ID")
TICKET_CATEGORY_ID = _id("TICKET_CATEGORY_ID")
HELPER_ROLE_ID = _id("HELPER_ROLE_ID")
ADMIN_ROLE_ID = _id("ADMIN_ROLE_ID")
TICKET_VIEW_ROLE_IDS = [int(v) for v in os.getenv("TICKET_VIEW_ROLE_IDS", "").split(",") if v.strip().isdigit()]
MEMBER_ROLE_ID = _id("MEMBER_ROLE_ID")
VOUCH_CHANNEL_ID = _id("VOUCH_CHANNEL_ID")
APPLICATION_CHANNEL_ID = _id("APPLICATION_CHANNEL_ID")
TRANSCRIPT_CHANNEL_ID = _id("TRANSCRIPT_CHANNEL_ID")

LOG_CHANNEL_ID = _id("LOG_CHANNEL_ID")
COMMANDS_CHANNEL_ID = _id("COMMANDS_CHANNEL_ID")
STATUS_CHANNEL_ID = _id("STATUS_CHANNEL_ID")
REPORT_CHANNEL_ID = _id("REPORT_CHANNEL_ID")
UPDATES_CHANNEL_ID = _id("UPDATES_CHANNEL_ID")
UPDATES_ROLE_ID = _id("UPDATES_ROLE_ID")
LOA_ROLE_ID = _id("LOA_ROLE_ID")
LOA_REQUIRE_APPROVAL = True
LOA_MAX_DAYS = 30
TRANSCRIPT_DM = True
RAFFLE_PRIZE = ""
HOTM_ENABLED = True
ETA_ENABLED = True
FAVORITE_ENABLED = True
NOTIFY_ENABLED = True
LOYALTY_ENABLED = True
RAFFLE_ENABLED = True
LOYALTY_STEPS = {"Bronze": 1, "Silver": 5, "Gold": 15, "Diamond": 30, "Legend": 60}
MILESTONE_STEPS = [10, 25, 50, 100, 250, 500, 1000]
WEEKLY_REPORT_DAY = 0
WEEKLY_REPORT_HOUR = 9
HOTM_HOUR = 10
ROBLOX_ENABLED = True
PS_ENABLED = True
AUTO_OFF_DUTY_HOURS = 6.0
CLAIM_RESPONSE_MINUTES = 15
HELPER_RECAP = True
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
AI_ENABLED = True
AI_ALWAYS = True
AI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
AI_NAME = "Midnight Assistant"
AI_REPLY_DELAY = 20
AI_GREET_MINUTES = 3.0
AI_MAX_REPLIES = 12
AI_DAILY_LIMIT = 500
AI_SUMMARY = True
AI_KNOWLEDGE = ""
CHAT_AI_ENABLED = True
CHAT_AI_CHANNELS: set[int] = set()
BOT_STATUS = ["🌐 {link}"]
BOT_BIO = ("The carry bot of Midnight 🌙\n\n"
           "Pick your game in the carry panel, a helper joins you and carries you through. After the carry, leave a vouch.\n\n"
           "📊 Live queue, top helpers and your progress:\n" + os.getenv("DASHBOARD_URL", ""))
LEVEL_ROLES = {"Bronze": 0, "Silver": 0, "Gold": 0, "Diamond": 0, "Legend": 0}
CARRIER_LEVELS_ENABLED = True
CARRIER_STEPS = {"Rookie": 5, "Skilled": 25, "Veteran": 75, "Elite": 150, "Master": 300}
CARRIER_ROLES = {"Rookie": 0, "Skilled": 0, "Veteran": 0, "Elite": 0, "Master": 0}
STATS_CHANNELS = {"queue_channel_id": 0, "online_channel_id": 0, "carries_channel_id": 0,
                  "queue_template": "Queue: {count}", "online_template": "Helpers online: {count}", "carries_template": "Carries: {count}"}

TICKETS_PAUSED = False
PAUSE_REASON = ""
NOTIFY_CLAIMED = True
NOTIFY_FINISHED = True
NOTIFY_NEXT = True
NOTIFY_READY = True
PANEL_CHANNEL_ID = _id("PANEL_CHANNEL_ID")
WEEKLY_REPORT = os.getenv("WEEKLY_REPORT", "true").lower() not in ("0", "false", "no")
MILESTONES_ENABLED = True

AUTO_CLOSE_HOURS = float(os.getenv("AUTO_CLOSE_HOURS", "24") or 0)
AUTO_CLOSE_WARNING_HOURS = float(os.getenv("AUTO_CLOSE_WARNING_HOURS", "1") or 0)
AUTO_CLOSE_ENABLED = AUTO_CLOSE_HOURS > 0
AUTO_CLOSE_HOURS_SETTING = AUTO_CLOSE_HOURS or 24.0
LONG_WAIT_MINUTES = int(os.getenv("LONG_WAIT_MINUTES", "30") or 0)
ALERT_DM_TYPES = {t.strip() for t in os.getenv("ALERT_DM_TYPES", "admin_call,long_wait,report").split(",") if t.strip()}
ALERT_DM_USERS = {int(v) for v in os.getenv("ALERT_DM_USERS", "").replace(" ", "").split(",") if v.isdigit()}
ALERT_REMIND_MINUTES = int(os.getenv("ALERT_REMIND_MINUTES", "30") or 0)
TRANSCRIPT_KEEP_DAYS = int(os.getenv("TRANSCRIPT_KEEP_DAYS", "180") or 0)
CARD_CACHE_DAYS = int(os.getenv("CARD_CACHE_DAYS", "0") or 0)
MAX_ACTIVE_TICKETS = int(os.getenv("MAX_ACTIVE_TICKETS", "3") or 0)
TAKEOVER_IDLE_MINUTES = int(os.getenv("TAKEOVER_IDLE_MINUTES", "20") or 20)
TAKEOVER_ASK_MINUTES = int(os.getenv("TAKEOVER_ASK_MINUTES", "10") or 10)
VOUCH_REMINDER_MINUTES = int(os.getenv("VOUCH_REMINDER_MINUTES", "60") or 0)

DATABASE_PATH = os.getenv("DATABASE_PATH", str(ROOT / "midnight.db"))
DATABASE_URL = (os.getenv("PRISMA_DATABASE_URL", "").strip() or os.getenv("SUPABASE_DB_URL", "").strip())
DB_SCHEMA = os.getenv("DB_SCHEMA", "midnight").strip() or "midnight"
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
STORAGE_BUCKET = os.getenv("STORAGE_BUCKET", "midnight").strip() or "midnight"

MESSAGE_COOLDOWN = 30
FIRST_TICKET_FREE = False
TAG_BYPASS = True
LOYALIST_ROLE_ID = _id("LOYALIST_ROLE_ID")
LOYALIST_MESSAGES = 15
XMAS_CHANNEL_ID = 0
XMAS_DROP_CHANNEL_ID = 0
XMAS_ELF_ROLE_ID = 0
XMAS_DEER_ROLE_ID = 0
XMAS_TOP_ROLE_ID = 0
ADMIN_CALL_MIN_AGE = 10
ADMIN_CALL_COOLDOWN = 15
WORD_GAME = True
WORD_CHANNEL_ID = _id("WORD_CHANNEL_ID")
WORD_INTERVAL = 20
WORD_SECONDS = 30
WORD_ROUNDS = 3
WORD_PING_ROLE_ID = 0
CHEST_ENABLED = False
CHEST_EVERY = 15
CHEST_EARN_CHANNEL_ID = _id("CHEST_EARN_CHANNEL_ID")
CHEST_CHANNEL_ID = _id("CHEST_CHANNEL_ID")
CHEST_OWNER_ID = _id("CHEST_OWNER_ID")
CHEST_OWNER_ROLE_ID = _id("CHEST_OWNER_ROLE_ID")
HELPER_SUPPORT_ROLE_ID = _id("HELPER_SUPPORT_ROLE_ID")
HELPER_LEAD_ROLE_ID = _id("HELPER_LEAD_ROLE_ID")
MANAGEMENT_ROLE_ID = _id("MANAGEMENT_ROLE_ID")
CHEST_TEST_CHANNEL_ID = _id("CHEST_TEST_CHANNEL_ID")
BOSS_CHANNEL_ID = _id("BOSS_CHANNEL_ID")
INVITES_ENABLED = True
BUMP_ENABLED = True
GROWTH_CHANNEL_ID = 0
INVITE_CHANNEL_ID = 0
BUMP_PING_ROLE_ID = 0
BOSS_PING_ROLE_ID = _id("BOSS_PING_ROLE_ID")
DAILY_ENABLED = False
ACHIEVEMENTS_ENABLED = False
BIRTHDAY_ENABLED = False
BIRTHDAY_CHANNEL_ID = 0
BIRTHDAY_HOUR = 9
SUGGEST_ENABLED = False
SUGGEST_CHANNEL_ID = 0
GIVEAWAYS_ENABLED = False
PING_ROLES_ENABLED = False
PING_ROLES: dict[str, int] = {}
LEVELUP_ENABLED = False
LEVELUP_CHANNEL_ID = 0
COUNTING_ENABLED = False
COUNTING_CHANNEL_ID = 0
WELCOME_ENABLED = False
WELCOME_CHANNEL_ID = 0
WELCOME_DM = False
WELCOME_MESSAGE = ("Hey {user}, welcome! You're member #{members}.\n\n"
                   "**How to get a carry**\n"
                   "1. Chat in the server, after {messages} messages you can open a ticket (boosters and the server tag skip this)\n"
                   "2. Pick your game in the carry panel and fill in your details\n"
                   "3. A helper claims it and carries you, then leave a vouch")
MAX_RUNS = 100
CLOSE_DELAY = 5

BRAND_NAME = "Midnight Carry Bot"
BRAND_SHORT = "MCB"
THEME = "off"
HELPER_CARDS_ON_CLAIM = True
TICKET_LINKS_ENABLED = True
BRAND_COLOR = 0xED4245

GAMES = {
    "ASTD": "All Star Tower Defense",
    "AV": "Anime Vanguards",
    "AZ": "Anime Zero",
    "AOTR": "Attack on Titan Revolution",
    "AA": "Anime Adventures",
    "ACX": "Anime Crusaders X",
    "BF": "Blox Fruits",
    "DQR": "Dungeon Quest Reborn",
    "PS2": "Project Slayers 2",
}


def game_emoji_key(code: str) -> str:
    return f"game_{code.lower()}"


GAME_HELPER_ROLES = {code: _id(f"HELPER_ROLE_{code}") for code in GAMES}
GAME_COLORS = {"ASTD": "#F5A524", "AV": "#8B5CF6", "AZ": "#EF4444", "AOTR": "#B45309", "AA": "#E879F9", "ACX": "#A855F7",
               "BF": "#3B82F6", "DQR": "#10B981", "PS2": "#F97316"}
DISABLED_GAMES: set[str] = set()
GAME_INFO: dict[str, str] = {}
GAME_QUEUE_CAPS: dict[str, int] = {}


def enabled_games() -> dict[str, str]:
    return {code: name for code, name in GAMES.items() if code not in DISABLED_GAMES}


DASHBOARD_URL = os.getenv("DASHBOARD_URL", "").rstrip("/")
DISCORD_CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET", "")
SERVER_PORT = _id("SERVER_PORT")
WEB_HOST = "0.0.0.0" if SERVER_PORT else os.getenv("WEB_HOST", "127.0.0.1")
WEB_PORT = SERVER_PORT or int(os.getenv("WEB_PORT", "8080") or 8080)
BACKEND_URL = os.getenv("BACKEND_URL", "").strip().rstrip("/")
PROXY_SECRET = os.getenv("PROXY_SECRET", "")
CLOUDFLARE_ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
CLOUDFLARE_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN", "")
CLOUDFLARE_KV_NAMESPACE_ID = os.getenv("CLOUDFLARE_KV_NAMESPACE_ID", "")
TUNNEL_ENABLED = os.getenv("TUNNEL_ENABLED", "true").lower() not in ("0", "false", "no", "")
DATA_DIR = ROOT / "data"
