import logging

import aiohttp
import discord
from discord.ext import commands, tasks

import config
from database import DAY, now

log = logging.getLogger(__name__)


async def live_values(bot) -> dict[str, str]:
    from utils import community as C
    from web import serialize as S
    row = await bot.db.fetch_one(
        "SELECT COUNT(*) FILTER (WHERE status = 'OPEN' AND closed_at IS NULL) AS waiting, "
        "COUNT(*) FILTER (WHERE status = 'COMPLETED' AND completed_at >= ?) AS today, "
        "COUNT(*) FILTER (WHERE status = 'COMPLETED') AS total FROM tickets", now() - now() % DAY)
    guild = bot.get_guild(config.GUILD_ID) if config.GUILD_ID else None
    online = 0
    if guild is not None:
        for user_id in S.helper_ids(bot):
            member = guild.get_member(user_id)
            if member is not None and member.status != discord.Status.offline and C.on_duty(user_id):
                online += 1
    link = config.DASHBOARD_URL.removeprefix("https://").removeprefix("http://")
    return {"waiting": str(row["waiting"]), "online": str(online), "carries_today": str(row["today"]),
            "carries": f"{row['total']:,}", "link": link or "midnight"}


def render(template: str, values: dict[str, str]) -> str:
    text = template
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text[:128]


async def push_bio(bot, text: str) -> bool:
    text = text.strip()[:400]
    headers = {"Authorization": f"Bot {config.TOKEN}", "User-Agent": "MidnightBot"}
    try:
        async with aiohttp.ClientSession(headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.get("https://discord.com/api/v10/applications/@me") as response:
                if response.status == 200 and ((await response.json()).get("description") or "").strip() == text:
                    return False
            async with session.patch("https://discord.com/api/v10/applications/@me", json={"description": text}) as response:
                if response.status >= 300:
                    log.warning("Could not update the bot bio: %s %s", response.status, (await response.text())[:200])
                    return False
    except (aiohttp.ClientError, TimeoutError) as exc:
        log.warning("Could not update the bot bio: %s", exc)
        return False
    log.info("Bot bio updated")
    return True


class Presence(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.index = 0
        self.last = None

    async def cog_load(self) -> None:
        self.rotate.start()

    async def cog_unload(self) -> None:
        self.rotate.cancel()

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        await self.apply_status(force=True)
        if config.BOT_BIO.strip():
            await push_bio(self.bot, config.BOT_BIO)

    @commands.Cog.listener()
    async def on_bot_profile_changed(self) -> None:
        self.index = 0
        await self.apply_status(force=True)
        if config.BOT_BIO.strip():
            await push_bio(self.bot, config.BOT_BIO)

    async def apply_status(self, force: bool = False) -> None:
        lines = [line for line in config.BOT_STATUS if line.strip()]
        from utils import theme
        if festive := theme.status_line():
            lines.append(festive)
        if not lines or not self.bot.is_ready():
            return
        try:
            text = render(lines[self.index % len(lines)], await live_values(self.bot))
        except Exception:
            log.exception("Building the bot status failed")
            return
        if text == self.last and not force:
            return
        self.last = text
        await self.bot.change_presence(status=discord.Status.online, activity=discord.CustomActivity(name=text))

    @tasks.loop(seconds=60)
    async def rotate(self) -> None:
        try:
            self.index += 1
            await self.apply_status()
        except Exception:
            log.exception("Rotating the bot status failed")

    @rotate.before_loop
    async def _ready(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Presence(bot))
