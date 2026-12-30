import asyncio
import logging
import platform
import time
from dataclasses import dataclass

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

import config
import emoji_map
from cogs.ticket_system import ticket_category
from database import now
from emoji_map import get as E
from utils import files, storage
from utils.ui import GREEN, RED, YELLOW, Card, divider, heading

log = logging.getLogger(__name__)

STATUS_KEY = "status_message"
STALE_MINUTES = 3


class ErrorCounter(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.ERROR)
        self.count = 0

    def emit(self, record: logging.LogRecord) -> None:
        self.count += 1


@dataclass
class Check:
    name: str
    ok: bool | None
    detail: str


def _duration(seconds: int) -> str:
    days, rest = divmod(seconds, 86_400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    parts = [f"{days}d" if days else "", f"{hours}h" if hours or days else "", f"{minutes}m"]
    return " ".join(p for p in parts if p)


def _channel_check(guild: discord.Guild, name: str, channel_id: int, needs: tuple[str, ...], optional: bool) -> Check:
    if not channel_id:
        return Check(name, None if optional else False, "not configured" + ("" if optional else " — set it in .env"))
    channel = guild.get_channel(channel_id)
    if channel is None:
        return Check(name, False, f"channel `{channel_id}` not found")
    perms = channel.permissions_for(guild.me)
    missing = [p.replace("_", " ").title() for p in needs if not getattr(perms, p)]
    if missing:
        return Check(name, False, f"{channel.mention} · missing **{', '.join(missing)}**")
    return Check(name, True, channel.mention)


def health_checks(bot: commands.Bot, guild: discord.Guild) -> list[Check]:
    me = guild.me
    checks = []

    category = ticket_category(guild)
    if not (me.guild_permissions.manage_channels or me.guild_permissions.administrator):
        checks.append(Check("Tickets", False, "missing **Manage Channels**"))
    elif category is None:
        checks.append(Check("Tickets", True, "auto category **Tickets** (no TICKET_CATEGORY_ID category)"))
    else:
        checks.append(Check("Tickets", True, f"category **{category.name}** · {len(category.channels)}/50 channels"))

    send = ("view_channel", "send_messages", "attach_files")
    checks.append(_channel_check(guild, "Vouches", config.VOUCH_CHANNEL_ID, send, optional=False))
    checks.append(_channel_check(guild, "Transcripts", config.TRANSCRIPT_CHANNEL_ID, send, optional=True))
    checks.append(_channel_check(guild, "Applications", config.APPLICATION_CHANNEL_ID, ("view_channel", "send_messages"), optional=False))
    checks.append(_channel_check(guild, "Event log", config.LOG_CHANNEL_ID, ("view_channel", "send_messages"), optional=True))

    helper_roles = [r for r in (guild.get_role(rid) for rid in {config.HELPER_ROLE_ID, *config.GAME_HELPER_ROLES.values()} if rid) if r]
    too_high = [r for r in helper_roles if me.top_role <= r]
    if not helper_roles:
        checks.append(Check("Helper roles", False, "no helper role found · set them in the dashboard"))
    elif not (me.guild_permissions.manage_roles or me.guild_permissions.administrator):
        checks.append(Check("Helper roles", False, "missing **Manage Roles**"))
    elif too_high:
        checks.append(Check("Helper roles", False, f"move the bot's role above {', '.join(r.mention for r in too_high)}"))
    else:
        checks.append(Check("Helper roles", True, f"{len(helper_roles)} roles · bot can assign them"))

    admin_role = guild.get_role(config.ADMIN_ROLE_ID)
    checks.append(Check("Admin role", True if admin_role else None,
                        admin_role.mention if admin_role else "not set · only Administrators count as admins"))

    custom = sum(emoji_map.is_custom(key) for key in emoji_map.EMOJIS)
    total = len(emoji_map.EMOJIS)
    checks.append(Check("Emojis", custom == total or None, f"{custom}/{total} custom"))
    return checks


class Status(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.errors = ErrorCounter()

    async def cog_load(self) -> None:
        logging.getLogger().addHandler(self.errors)
        self.updater.start()

    async def cog_unload(self) -> None:
        self.updater.cancel()
        logging.getLogger().removeHandler(self.errors)
        try:
            await self._publish(self.offline_view())
        except Exception:
            log.warning("Could not post the offline status", exc_info=True)

    def _guild(self) -> discord.Guild | None:
        return self.bot.get_guild(config.GUILD_ID) if config.GUILD_ID else next(iter(self.bot.guilds), None)

    async def build_view(self) -> Card:
        guild = self._guild()
        db = self.bot.db
        started = time.perf_counter()
        counts = await db.status_counts()
        db_ms = (time.perf_counter() - started) * 1000
        db_size = await db.size()
        local = await asyncio.to_thread(storage.local_files_size)
        latency = round(self.bot.latency * 1000) if self.bot.latency == self.bot.latency else 0
        uptime = now() - self.bot.started_at

        checks = health_checks(self.bot, guild) if guild else [Check("Server", False, "bot is not in the configured server")]
        problems = [c for c in checks if c.ok is False]
        if problems:
            state, color, dot = "Degraded", YELLOW, E("progress")
            summary = f"{len(problems)} issue{'s' if len(problems) != 1 else ''} need{'s' if len(problems) == 1 else ''} attention"
        else:
            state, color, dot = "All systems operational", GREEN, E("open")
            summary = "Tickets, vouches and applications are running"

        speed = "excellent" if latency < 150 else "good" if latency < 300 else "slow"
        avatar = self.bot.user.display_avatar.url if self.bot.user else None
        header = [
            ui.TextDisplay(f"## {E('logo')} {config.BRAND_NAME}"),
            ui.TextDisplay(f"{dot} **{state}**\n-# {summary}"),
        ]
        items: list[ui.Item] = [ui.Section(*header, accessory=ui.Thumbnail(avatar)) if avatar else ui.TextDisplay("\n".join(h.content for h in header))]
        items += [
            divider(),
            ui.TextDisplay(
                f"> {E('clock')} **Latency** · {latency} ms *({speed})*\n"
                f"> {E('calendar')} **Uptime** · {_duration(uptime)} · since <t:{self.bot.started_at}:f>\n"
                f"> {E('chart')} **Storage** · database {storage.human(db_size)} ({db_ms:.0f} ms) · "
                f"{'files in Supabase' if files.remote() else 'files ' + storage.human(local)}\n"
                f"> {E('admin')} **Errors since start** · {self.errors.count}"
            ),
            divider(),
            heading("Services"),
            ui.TextDisplay("\n".join(
                f"{E('check') if c.ok else E('cross') if c.ok is False else E('info')} **{c.name}** · {c.detail}"
                for c in checks
            )),
            divider(),
            heading("Live"),
            ui.TextDisplay(await self._live_text(counts)),
            divider(),
            ui.TextDisplay(
                f"-# {config.BRAND_NAME} · {platform.python_implementation()} {platform.python_version()} · "
                f"discord.py {discord.__version__}\n"
                f"-# Updates every minute · last update <t:{now()}:R> · "
                f"no update for {STALE_MINUTES}+ minutes means the bot is offline"
            ),
        ]
        return Card(*items, color=color)

    async def _live_text(self, counts: dict) -> str:
        rating = f" · avg {counts['rating_24h']:.1f} {E('star')}" if counts["rating_24h"] else ""
        lines = [
            f"> {E('open')} **{counts['open']}** waiting · {E('progress')} **{counts['in_progress']}** in progress",
            f"> {E('completed')} **{counts['completed_24h']}** completed · {E('ticket')} **{counts['opened_24h']}** opened "
            f"· {E('star')} **{counts['vouches_24h']}** vouches{rating} *(24 h)*",
        ]
        queues = []
        for code, name in config.GAMES.items():
            queue = await self.bot.db.open_queue(code)
            if queue:
                oldest = min(row["created_at"] for row in queue)
                queues.append(f"> {E(config.game_emoji_key(code))} **{name}** · {len(queue)} waiting · oldest since <t:{oldest}:R>")
        lines.append("")
        lines += queues or [f"> {E('check')} *Nobody is waiting right now*"]
        return "\n".join(lines)

    def offline_view(self) -> Card:
        return Card(
            ui.TextDisplay(
                f"## {E('logo')} {config.BRAND_NAME}\n"
                f"{E('cross')} **Offline** · went offline <t:{now()}:R>\n"
                f"-# Tickets, vouches and applications are paused until the bot is back."
            ),
            color=RED,
        )

    async def _publish(self, view: Card) -> None:
        if not config.STATUS_CHANNEL_ID:
            return
        channel = self.bot.get_channel(config.STATUS_CHANNEL_ID)
        if channel is None:
            return
        stored = await self.bot.db.get_value(STATUS_KEY)
        if stored:
            channel_id, message_id = (int(part) for part in stored.split(":"))
            if channel_id == channel.id:
                try:
                    await channel.get_partial_message(message_id).edit(view=view)
                    return
                except discord.NotFound:
                    pass
        message = await channel.send(view=view, allowed_mentions=discord.AllowedMentions.none())
        await self.bot.db.set_value(STATUS_KEY, f"{channel.id}:{message.id}")

    @tasks.loop(minutes=1)
    async def updater(self) -> None:
        try:
            await self._publish(await self.build_view())
        except Exception:
            log.exception("Updating the status message failed")

    @updater.before_loop
    async def _wait_ready(self) -> None:
        await self.bot.wait_until_ready()

    @app_commands.command(name="status", description="Show the bot's live status and health checks")
    @app_commands.guild_only()
    async def status(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(view=await self.build_view(), ephemeral=True,
                                                allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Status(bot))
