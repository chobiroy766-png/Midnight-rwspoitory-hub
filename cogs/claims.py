import asyncio
import json
import logging
import time
from datetime import datetime, timezone

import discord
from discord import ui
from discord.ext import commands, tasks

import config
from emoji_map import get as E
from utils import claims as C, code_hunt as H
from utils.ui import GREEN, YELLOW, Card, notice

log = logging.getLogger(__name__)

GAP = 3.0
SEED = (
    {"name": "christmasmonth", "role": "Midnight's Christmas 2026", "chests": 1, "ends": datetime(2027, 1, 1, tzinfo=timezone.utc)},
    {"name": "midnightontop", "role": None, "chests": 10, "ends": None},
)


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def wears_tag(user: discord.abc.User, guild: discord.Guild) -> bool:
    pg = getattr(user, "primary_guild", None)
    return bool(pg and pg.id == guild.id and pg.identity_enabled)


class Claims(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.last: dict[int, float] = {}
        self.started = False

    async def cog_load(self) -> None:
        await C.setup(self.bot.db)
        self.sweep.start()

    async def cog_unload(self) -> None:
        self.sweep.cancel()

    def guild(self) -> discord.Guild | None:
        return self.bot.get_guild(config.GUILD_ID) if config.GUILD_ID else (self.bot.guilds[0] if self.bot.guilds else None)

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self.started:
            return
        self.started = True
        try:
            await self.seed()
        except Exception:
            log.exception("Seeding claim commands failed")

    async def seed(self) -> None:
        db = self.bot.db
        guild = self.guild()
        if not await db.get_value("claims_seeded"):
            for s in SEED:
                if s["name"] in C.CACHE:
                    continue
                role = discord.utils.get(guild.roles, name=s["role"]) if guild and s["role"] else None
                await C.save(db, s["name"], {"chests": s["chests"], "presents": 0, "role_id": role.id if role else None,
                                             "repeat_hours": 0, "max_uses": 0, "enabled": True, "message": None,
                                             "ends_at": int(s["ends"].timestamp()) if s["ends"] else None,
                                             "needs_tag": s.get("tag", False), "auto_tag": s.get("tag", False)})
            await db.set_value("claims_seeded", "3")
        elif await db.get_value("claims_seeded") in ("1", "2") and "midnightontop" in C.CACHE:
            await C.save(db, "midnightontop", {**C.CACHE["midnightontop"], "chests": 10, "needs_tag": False, "auto_tag": False})
            await db.set_value("claims_seeded", "3")

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None or not message.content.startswith(C.PREFIX):
            return
        name = C.parse(message.content)
        if name is None:
            return
        if message.channel.id in (H.CHANNEL_ID, H.TEST_CHANNEL_ID):
            hunt = await H.active(self.bot.db, message.guild.id)
            if hunt and message.channel.id == H.channel_id(json.loads(hunt["settings"])):
                return
        t = time.monotonic()
        if t - self.last.get(message.author.id, 0) < GAP:
            return
        self.last[message.author.id] = t
        try:
            result = await C.claim(self.bot.db, name, message.author.id, tag=wears_tag(message.author, message.guild))
        except Exception:
            log.exception("Claim %s failed", name)
            return
        await self.answer(message, name, result)

    async def give_role(self, member: discord.Member, role_id: int | None, name: str) -> str | None:
        role = member.guild.get_role(role_id) if role_id else None
        if role is None:
            return None
        if role in member.roles:
            return f"{E('star')} you already have the **{role.name}** role"
        try:
            await member.add_roles(role, reason=f"{C.PREFIX}{name}")
            return f"{E('star')} the **{role.name}** role"
        except discord.HTTPException:
            log.warning("Couldn't give role %s for %s%s", role_id, C.PREFIX, name)
            return None

    async def rewards(self, member: discord.abc.User, name: str, result: dict) -> list[str]:
        got = []
        if result["chests"]:
            got.append(f"{E('cv_gift')} **{plural(result['chests'], 'chest')}** · open with `/chest open`")
        if result["presents"]:
            got.append(f"🎁 **{plural(result['presents'], 'present')}** for your Christmas team")
        if isinstance(member, discord.Member) and (line := await self.give_role(member, result["role_id"], name)):
            got.append(line)
        return got

    async def answer(self, message: discord.Message, name: str, result: dict) -> None:
        mention = discord.AllowedMentions.none()
        error = result.get("error")
        if error:
            text = {
                "off": "This one is switched off right now.",
                "ended": "This one has ended.",
                "gone": "Too late, everything from this one has been claimed.",
                "tag": f"This one is only for members who wear our server tag. Put on the **{message.guild.name}** tag in "
                       f"your profile (User Settings → Profiles → Server Tag) and try again.",
                "done": f"You already claimed `{C.PREFIX}{name}` <t:{result.get('at', 0)}:R>. It only works once.",
                "wait": f"You already claimed `{C.PREFIX}{name}`. You can claim it again <t:{result.get('at', 0)}:R>.",
            }[error]
            try:
                await message.reply(view=notice(f"{E('clock')} {text}", YELLOW), allowed_mentions=mention, delete_after=20)
            except discord.HTTPException:
                pass
            return
        got = await self.rewards(message.author, name, result)
        lines = [f"### {E('check')} {message.author.display_name} claimed `{C.PREFIX}{name}`"]
        if result.get("message"):
            lines.append(result["message"])
        lines.append("\n".join(got) if got else "Nothing to give this time.")
        if result.get("next"):
            lines.append(f"-# You can claim it again <t:{result['next']}:R>.")
        try:
            await message.reply(view=Card(ui.TextDisplay("\n".join(lines)), color=GREEN), allowed_mentions=mention)
        except discord.HTTPException:
            pass

    async def auto(self, member: discord.Member) -> None:
        for name in C.auto_commands():
            result = await C.claim(self.bot.db, name, member.id, tag=True)
            if result.get("error"):
                continue
            got = await self.rewards(member, name, result)
            lines = [f"### {E('check')} Thanks for wearing the {member.guild.name} tag!", "You got this automatically:"]
            if result.get("message"):
                lines.insert(1, result["message"])
            lines.append("\n".join(got) if got else "Nothing to give this time.")
            try:
                await member.send(view=Card(ui.TextDisplay("\n".join(lines)), color=GREEN))
            except discord.HTTPException:
                pass

    async def drop_tag_roles(self, member: discord.Member) -> None:
        roles = [r for r in member.roles if r.id in C.tag_roles()]
        if roles:
            try:
                await member.remove_roles(*roles, reason="Took off the server tag")
            except discord.HTTPException:
                log.warning("Couldn't remove tag roles from %s", member.id)

    @commands.Cog.listener()
    async def on_user_update(self, before: discord.User, after: discord.User) -> None:
        guild = self.guild()
        if guild is None:
            return
        was, now_on = wears_tag(before, guild), wears_tag(after, guild)
        if was == now_on:
            return
        member = guild.get_member(after.id)
        if member is None or member.bot:
            return
        try:
            if now_on:
                await self.auto(member)
            else:
                await self.drop_tag_roles(member)
        except Exception:
            log.exception("Tag change for %s failed", after.id)

    @tasks.loop(minutes=30)
    async def sweep(self) -> None:
        guild = self.guild()
        if guild is None or not (C.auto_commands() or C.tag_roles()):
            return
        for member in list(guild.members):
            if member.bot:
                continue
            try:
                if wears_tag(member, guild):
                    if C.auto_commands():
                        await self.auto(member)
                elif any(r.id in C.tag_roles() for r in member.roles):
                    await self.drop_tag_roles(member)
            except Exception:
                log.exception("Tag sweep failed for %s", member.id)
            await asyncio.sleep(0)

    @sweep.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()
        await asyncio.sleep(60)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Claims(bot))
