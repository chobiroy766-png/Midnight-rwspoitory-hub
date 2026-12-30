import logging

import discord
from discord import ui

import config
from database import now
from emoji_map import get as E
from utils.checks import is_admin
from utils.events import record
from utils.ui import GREEN, GREY, RED, YELLOW, Card, divider, footer, reply_error

log = logging.getLogger(__name__)

TITLES = {
    "admin_call": ("admin", "Admin needed", RED),
    "long_wait": ("clock", "Ticket waiting too long", YELLOW),
    "transcript_failed": ("cross", "Transcript failed", RED),
    "auto_close_soon": ("clock", "Ticket closes soon", YELLOW),
    "report": ("cross", "Helper reported", RED),
    "loa": ("calendar", "LOA request", YELLOW),
}


def _guild(bot) -> discord.Guild | None:
    return bot.get_guild(config.GUILD_ID) if config.GUILD_ID else next(iter(bot.guilds), None)


def admin_members(guild: discord.Guild) -> list[discord.Member]:
    return [m for m in guild.members if not m.bot and is_admin(m)]


def recipients(guild: discord.Guild) -> list[discord.Member]:
    if config.ALERT_DM_USERS:
        return [m for m in (guild.get_member(i) for i in config.ALERT_DM_USERS) if m and not m.bot]
    return admin_members(guild)


class AckButton(ui.DynamicItem[ui.Button], template=r"alert:ack:(?P<id>\d+)"):
    def __init__(self, alert_id: int):
        super().__init__(ui.Button(label="I'm on it", style=discord.ButtonStyle.success,
                                   custom_id=f"alert:ack:{alert_id}", emoji=E("check")))
        self.alert_id = alert_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: ui.Button, match):
        return cls(int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        bot = interaction.client
        guild = _guild(bot)
        member = guild.get_member(interaction.user.id) if guild else None
        if member is None or not (is_admin(member) or member.id in config.ALERT_DM_USERS):
            return await reply_error(interaction, "Only admins can take alerts.")
        alert = await bot.db.fetch_one("SELECT * FROM alerts WHERE id = ?", self.alert_id)
        if alert is None:
            return await reply_error(interaction, "This alert no longer exists.")
        if alert["status"] != "open":
            who = f"<@{alert['resolved_by']}>" if alert["resolved_by"] else "the bot"
            return await reply_error(interaction, f"Already handled by {who}.")
        await interaction.response.defer()
        await bot.db.execute("UPDATE alerts SET status = 'resolved', resolved_by = ?, resolved_at = ?, note = ? "
                             "WHERE id = ? AND status = 'open'", member.id, now(), "Taken in Discord", self.alert_id)
        await bot.db.audit(member.id, "alert.resolved", f"Alert #{self.alert_id}", {"type": alert["type"], "via": "discord"})
        if alert["type"] == "admin_call" and alert["ticket_id"]:
            if ticket := await bot.db.ticket(alert["ticket_id"]):
                await record(bot, ticket, "admin_call_resolved", member, note="Taken in Discord")
        bot.dispatch("alerts_changed", [self.alert_id])


async def build_card(bot, alert, reminder: bool = False) -> Card:
    emoji, title, color = TITLES.get(alert["type"], ("info", "Alert", YELLOW))
    ticket = await bot.db.ticket(alert["ticket_id"]) if alert["ticket_id"] else None
    guild = _guild(bot)
    label = f" · Ticket `#{ticket['id']:04d}`" if ticket else ""

    lines = []
    if alert["type"] == "admin_call" and alert["raised_by"]:
        where = f" in <#{ticket['channel_id']}>" if ticket and not ticket["closed_at"] else ""
        lines.append(f"<@{alert['raised_by']}> needs an admin{where}.")
        if alert["message"]:
            lines.append(f">>> {alert['message']}")
    else:
        lines.append(alert["message"])

    items: list[ui.Item] = []
    if reminder and alert["status"] == "open":
        minutes = (now() - alert["created_at"]) // 60
        items.append(ui.TextDisplay(f"-# {E('clock')} Reminder · still open after {minutes} min"))
    items += [ui.TextDisplay(f"### {E(emoji)} {title}{label}\n" + "\n".join(lines))]

    if ticket:
        helper = f"<@{ticket['helper_id']}>" if ticket["helper_id"] else "unclaimed"
        game = config.GAMES.get(ticket["game"], ticket["game"])
        items.append(ui.TextDisplay(
            f"-# {E(config.game_emoji_key(ticket['game']))} {game} · {ticket['runs']} runs · "
            f"customer <@{ticket['requester_id']}> · helper {helper} · raised <t:{alert['created_at']}:R>"
        ))

    if alert["status"] != "open":
        who = f"<@{alert['resolved_by']}>" if alert["resolved_by"] else "automatically"
        items += [divider(), ui.TextDisplay(f"{E('check')} **Handled** by {who} <t:{alert['resolved_at'] or now()}:R>")]
        color = GREEN if alert["resolved_by"] else GREY

    buttons: list[ui.Item] = []
    if alert["status"] == "open":
        buttons.append(AckButton(alert["id"]))
    if ticket and not ticket["closed_at"] and guild:
        buttons.append(ui.Button(label="Open ticket", style=discord.ButtonStyle.link,
                                 url=f"https://discord.com/channels/{guild.id}/{ticket['channel_id']}"))
    if config.DASHBOARD_URL:
        path = f"/tickets/{ticket['id']}" if ticket else ({"report": "/reports", "loa": "/loa"}.get(alert["type"], "/alerts"))
        buttons.append(ui.Button(label="Dashboard", style=discord.ButtonStyle.link, url=f"{config.DASHBOARD_URL}{path}"))
    if buttons:
        items.append(ui.ActionRow(*buttons))
    items.append(footer())
    return Card(*items, color=color)


async def notify(bot, alert_id: int, reminder: bool = False) -> int:
    alert = await bot.db.fetch_one("SELECT * FROM alerts WHERE id = ?", alert_id)
    guild = _guild(bot)
    if alert is None or alert["status"] != "open" or guild is None:
        return 0
    if alert["type"] not in config.ALERT_DM_TYPES:
        return 0
    if not reminder and await bot.db.fetch_one("SELECT 1 FROM alert_notifications WHERE alert_id = ?", alert_id):
        return 0
    view = await build_card(bot, alert, reminder)
    sent = 0
    for member in recipients(guild):
        if member.id == alert["raised_by"]:
            continue
        try:
            message = await member.send(view=view)
        except discord.HTTPException:
            continue
        await bot.db.execute("INSERT INTO alert_notifications (alert_id, user_id, channel_id, message_id) "
                             "VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING", alert_id, member.id, message.channel.id, message.id)
        sent += 1
    if sent == 0:
        log.warning("Alert #%s: no admin could be reached by DM", alert_id)
    return sent


async def refresh(bot, alert_id: int) -> None:
    alert = await bot.db.fetch_one("SELECT * FROM alerts WHERE id = ?", alert_id)
    if alert is None:
        return
    rows = await bot.db.fetch_all("SELECT * FROM alert_notifications WHERE alert_id = ?", alert_id)
    if not rows:
        return
    view = await build_card(bot, alert)
    for row in rows:
        channel = bot.get_channel(row["channel_id"]) or await _dm_channel(bot, row["user_id"])
        if channel is None:
            continue
        try:
            await channel.get_partial_message(row["message_id"]).edit(view=view)
        except discord.HTTPException:
            pass


async def _dm_channel(bot, user_id: int):
    try:
        user = bot.get_user(user_id) or await bot.fetch_user(user_id)
        return user.dm_channel or await user.create_dm()
    except discord.HTTPException:
        return None
