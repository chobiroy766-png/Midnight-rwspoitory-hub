import asyncio
import json
import logging
import logging.handlers
import signal
import sys
import time
import urllib.request

import discord
from discord import app_commands
from discord.ext import commands

import config
import emoji_map
import settings
from database import Database
from utils import files
from utils.ui import reply_error

log = logging.getLogger("midnight")

COGS = (
    "cogs.watchdog",
    "cogs.vouch_system",
    "cogs.ticket_system",
    "cogs.ticket_links",
    "cogs.helper_management",
    "cogs.helper_cards",
    "cogs.carry_panel",
    "cogs.moderation",
    "cogs.status",
    "cogs.admin_tools",
    "cogs.community",
    "cogs.loa",
    "cogs.extras",
    "cogs.service",
    "cogs.assistant",
    "cogs.chat_ai",
    "cogs.presence",
    "cogs.fun",
    "cogs.chest",
    "cogs.trade",
    "cogs.boss",
    "cogs.growth",
    "cogs.rush",
    "cogs.xmas",
    "cogs.claims",
    "cogs.code_hunt",
    "cogs.engage",
    "cogs.dashboard",
)


GATEWAY_PRESENCE = (1 << 12) | (1 << 13)
GATEWAY_GUILD_MEMBERS = (1 << 14) | (1 << 15)
GATEWAY_MESSAGE_CONTENT = (1 << 18) | (1 << 19)


def available_intents() -> discord.Intents:
    intents = discord.Intents.default()
    try:
        request = urllib.request.Request("https://discord.com/api/v10/applications/@me",
                                         headers={"Authorization": f"Bot {config.TOKEN}", "User-Agent": "MidnightBot"})
        with urllib.request.urlopen(request, timeout=15) as response:
            flags = json.load(response).get("flags", 0)
    except Exception as exc:
        log.warning("Couldn't read the application's intent settings (%s), using default intents", exc)
        return intents
    intents.members = bool(flags & GATEWAY_GUILD_MEMBERS)
    intents.presences = bool(flags & GATEWAY_PRESENCE)
    intents.message_content = bool(flags & GATEWAY_MESSAGE_CONTENT)
    if not intents.members:
        log.warning("Server Members Intent is off in the Developer Portal: dashboard names and helper lists will be incomplete")
    if not intents.message_content:
        log.warning("Message Content Intent is off in the Developer Portal: the AI assistant can't read ticket messages")
    if not intents.presences:
        log.warning("Presence Intent is off in the Developer Portal: 'online helpers' in the dashboard will show 0")
    return intents


class MidnightBot(commands.Bot):
    def __init__(self, intents: discord.Intents | None = None):
        super().__init__(command_prefix=commands.when_mentioned, intents=intents or discord.Intents.default())
        self.db = Database(config.DATABASE_URL, config.DB_SCHEMA)
        self.started_at = int(time.time())

    async def setup_hook(self) -> None:
        if sys.platform != "win32":
            asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, lambda: asyncio.ensure_future(self.close()))
        await self.db.connect()
        await files.ensure_bucket()
        await settings.load(self.db)
        await emoji_map.sync(self)
        for cog in COGS:
            await self.load_extension(cog)

        self.tree.on_error = self.on_app_command_error
        try:
            if config.GUILD_ID:
                guild = discord.Object(id=config.GUILD_ID)
                self.tree.copy_global_to(guild=guild)
                await self.tree.sync(guild=guild)
            else:
                await self.tree.sync()
        except discord.Forbidden:
            log.error("Can't register slash commands on server %s: the bot isn't on that server or was invited without "
                      "the applications.commands scope. Invite it again: https://discord.com/oauth2/authorize?client_id=%s"
                      "&scope=bot+applications.commands&permissions=268823632&guild_id=%s",
                      config.GUILD_ID, self.application_id, config.GUILD_ID)

    async def on_ready(self) -> None:
        log.info("Logged in as %s (%s)", self.user, self.user.id)

    async def on_app_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        if isinstance(error, app_commands.CheckFailure):
            return await reply_error(interaction, str(error) or "You can't use this command.")
        original = getattr(error, "original", error)
        if isinstance(original, discord.NotFound) and original.code == 10062:
            log.warning("Interaction expired in /%s", interaction.command.qualified_name if interaction.command else "?")
            return
        log.exception("Command error", exc_info=error)
        try:
            await reply_error(interaction, "Something went wrong. Please try again.")
        except discord.HTTPException:
            pass

    async def on_command_error(self, context: commands.Context, error: commands.CommandError) -> None:
        if isinstance(error, commands.CommandNotFound):
            return
        await super().on_command_error(context, error)

    async def close(self) -> None:
        if watchdog := self.get_cog("Watchdog"):
            await watchdog.mark_clean()
        await super().close()
        await files.close()
        await self.db.close()


def main() -> None:
    if not config.TOKEN:
        raise SystemExit("DISCORD_TOKEN is missing. Copy SETUP-KEYS.txt to .env and fill it in.")
    if not config.DATABASE_URL:
        raise SystemExit("PRISMA_DATABASE_URL is missing in .env.")
    if not config.DATABASE_URL.startswith(("postgres://", "postgresql://")) or "pooled.db.prisma.io" in config.DATABASE_URL \
            or "pooled=true" in config.DATABASE_URL:
        raise SystemExit("PRISMA_DATABASE_URL must be the direct Prisma Postgres connection string: "
                         "postgres://USER:PASSWORD@db.prisma.io:5432/postgres?sslmode=require")
    discord.utils.setup_logging()
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(config.DATA_DIR / "bot.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(handler)
    log.info("Starting on Python %s", sys.version.split()[0])
    MidnightBot(available_intents()).run(config.TOKEN, log_handler=None)


if __name__ == "__main__":
    main()
