import asyncio
import json
import logging
import time
from collections import Counter

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

import config
from database import now
from emoji_map import get as E
from utils import growth as G
from utils.ui import Card, divider, progress_bar, reply_error, reply_view

log = logging.getLogger(__name__)

DISBOARD_ID = 302050872383242240
MIN_LENGTH = 3
GAP = 5.0
GREEN = 0x57F287
BLURPLE = 0x5865F2


def in_guild(guild: discord.Guild | None) -> bool:
    return guild is not None and (not config.GUILD_ID or guild.id == config.GUILD_ID)


def shout_channel(bot: commands.Bot):
    return bot.get_channel(config.GROWTH_CHANNEL_ID or config.CHEST_EARN_CHANNEL_ID or 0)


def how_it_works() -> str:
    return (f"Your friend joins with your link, stays **{G.INVITE_DAYS:g} days** and writes **{G.INVITE_MESSAGES}** messages. "
            f"Then you get **{G.INVITE_CHESTS}** chest{'s' if G.INVITE_CHESTS != 1 else ''}.")


class Growth(commands.Cog):
    invite = app_commands.Group(name="invite", description="Invite friends and earn chests", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.uses: dict[str, int] = {}
        self.owners: dict[str, int] = {}
        self.vanity_uses = 0
        self.join_lock = asyncio.Lock()
        self.pending: set[int] = set()
        self.counts: Counter = Counter()
        self.last_counted: dict[int, float] = {}
        self.can_track = True

    async def cog_load(self) -> None:
        asyncio.get_running_loop().create_task(self._start())

    async def cog_unload(self) -> None:
        for loop in (self.flush, self.check, self.bump_reminder):
            loop.cancel()

    async def _start(self) -> None:
        await self.bot.wait_until_ready()
        await G.setup(self.bot.db)
        self.pending = await G.pending_ids(self.bot.db)
        await self._snapshot()
        for loop in (self.flush, self.check, self.bump_reminder):
            if not loop.is_running():
                loop.start()

    def _guild(self) -> discord.Guild | None:
        if config.GUILD_ID:
            return self.bot.get_guild(config.GUILD_ID)
        return self.bot.guilds[0] if self.bot.guilds else None

    async def _snapshot(self) -> dict[str, discord.Invite]:
        guild = self._guild()
        if guild is None:
            return {}
        try:
            invites = await guild.invites()
        except discord.Forbidden:
            if self.can_track:
                log.warning("Invite tracking needs the Manage Server permission")
            self.can_track = False
            return {}
        except discord.HTTPException as exc:
            log.warning("Could not load invites: %s", exc)
            return {}
        self.can_track = True
        found = {i.code: i for i in invites}
        self.uses = {code: i.uses or 0 for code, i in found.items()}
        self.owners = {code: i.inviter.id for code, i in found.items() if i.inviter}
        if "VANITY_URL" in guild.features:
            try:
                self.vanity_uses = (await guild.vanity_invite()).uses or 0
            except discord.HTTPException:
                pass
        return found

    @commands.Cog.listener()
    async def on_invite_create(self, invite: discord.Invite) -> None:
        if in_guild(invite.guild):
            self.uses[invite.code] = invite.uses or 0
            if invite.inviter:
                self.owners[invite.code] = invite.inviter.id

    @commands.Cog.listener()
    async def on_invite_delete(self, invite: discord.Invite) -> None:
        if in_guild(invite.guild):
            self.uses.pop(invite.code, None)

    async def _who_invited(self) -> tuple[int | None, str | None]:
        before, owners_before, vanity_before = dict(self.uses), dict(self.owners), self.vanity_uses
        found = await self._snapshot()
        used = [code for code, inv in found.items() if (inv.uses or 0) > before.get(code, 0)]
        if not used:
            gone = [code for code in before if code not in found]
            used = gone if len(gone) == 1 else []
        if len(used) == 1:
            code = used[0]
            owner = await G.link_owner(self.bot.db, code)
            inv = found.get(code)
            return owner or (inv.inviter.id if inv and inv.inviter else owners_before.get(code)), code
        if self.vanity_uses > vanity_before:
            return None, "vanity"
        return None, None

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if not config.INVITES_ENABLED or member.bot or not in_guild(member.guild):
            return
        async with self.join_lock:
            try:
                inviter_id, code = await self._who_invited()
            except Exception:
                log.exception("Finding the inviter failed")
                return
        flagged = None
        age_days = (discord.utils.utcnow() - member.created_at).total_seconds() / 86400
        if age_days < G.MIN_ACCOUNT_DAYS:
            flagged = f"account {age_days:.0f} days old"
        inviter = member.guild.get_member(inviter_id) if inviter_id else None
        if inviter is not None and inviter.bot:
            inviter_id = None
        try:
            status = await G.record_join(self.bot.db, member.id, inviter_id, code, flagged)
        except Exception:
            log.exception("Saving the invite for %s failed", member.id)
            return
        if status == "pending":
            self.pending.add(member.id)
            if inviter is not None:
                await self._dm(inviter, f"### {E('cv_gift')} {member.display_name} joined with your invite!\n"
                                        f"{how_it_works()}\n-# check your progress with `/invite stats`")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if member.id in self.pending and in_guild(member.guild):
            self.pending.discard(member.id)
            self.counts.pop(member.id, None)
            try:
                await G.mark_left(self.bot.db, member.id)
            except Exception:
                log.exception("Marking %s as left failed", member.id)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.guild is None or not in_guild(message.guild):
            return
        if message.author.id == DISBOARD_ID:
            await self._maybe_bump(message)
            return
        if message.author.bot or message.author.id not in self.pending or len(message.content.strip()) < MIN_LENGTH:
            return
        t = time.monotonic()
        if t - self.last_counted.get(message.author.id, 0) < GAP:
            return
        self.last_counted[message.author.id] = t
        self.counts[message.author.id] += 1

    @tasks.loop(seconds=60)
    async def flush(self) -> None:
        if not self.counts:
            return
        batch, self.counts = dict(self.counts), Counter()
        try:
            await G.add_messages(self.bot.db, batch)
        except Exception:
            log.exception("Saving invite messages failed")
            self.counts.update(batch)

    @tasks.loop(minutes=10)
    async def check(self) -> None:
        if not config.INVITES_ENABLED:
            return
        guild = self._guild()
        if guild is None:
            return
        try:
            rows = await G.ready(self.bot.db)
        except Exception:
            log.exception("Checking invites failed")
            return
        for row in rows:
            member = guild.get_member(row["member_id"])
            if member is None:
                await G.mark_left(self.bot.db, row["member_id"])
                self.pending.discard(row["member_id"])
                continue
            result = await G.reward(self.bot.db, row["member_id"])
            self.pending.discard(row["member_id"])
            if result is None:
                continue
            await self.bot.db.audit(None, "invite.rewarded", f"<@{result['inviter_id']}>", {"member": row["member_id"], "chests": G.INVITE_CHESTS})
            await self._celebrate(guild, result["inviter_id"], member, result["total"])

    async def _celebrate(self, guild: discord.Guild, inviter_id: int, member: discord.Member, total: int) -> None:
        inviter = guild.get_member(inviter_id)
        chests = f"**{G.INVITE_CHESTS}** chest{'s' if G.INVITE_CHESTS != 1 else ''}"
        if inviter is not None:
            await self._dm(inviter, f"### {E('cv_gift')} You earned {chests}!\n{member.display_name} is now a real member of "
                                    f"{guild.name}. That's **{total}** friend{'s' if total != 1 else ''} you brought in.\n"
                                    f"-# open them with `/chest open`")
        channel = shout_channel(self.bot)
        if channel is None:
            return
        try:
            await channel.send(view=Card(
                ui.Section(ui.TextDisplay(f"### {E('cv_gift')} <@{inviter_id}> brought a friend!\n"
                                          f"{member.mention} is here to stay, so <@{inviter_id}> gets {chests}. "
                                          f"That's invite **#{total}**.\n-# get your own link with `/invite link`"),
                           accessory=ui.Thumbnail(member.display_avatar.url)), color=GREEN),
                allowed_mentions=discord.AllowedMentions(users=[discord.Object(inviter_id)]))
        except discord.HTTPException:
            log.warning("Invite shoutout failed", exc_info=True)

    async def _dm(self, user: discord.abc.User, text: str) -> None:
        try:
            await user.send(view=Card(ui.TextDisplay(text), color=GREEN))
        except discord.HTTPException:
            pass

    def _bumper(self, message: discord.Message) -> discord.abc.User | None:
        meta = getattr(message, "interaction_metadata", None)
        if meta is not None and getattr(meta, "user", None):
            return meta.user
        legacy = getattr(message, "interaction", None)
        return getattr(legacy, "user", None)

    async def _maybe_bump(self, message: discord.Message) -> None:
        if not config.BUMP_ENABLED:
            return
        text = " ".join(filter(None, [message.content] + [(e.description or "") + " " + (e.title or "") for e in message.embeds])).lower()
        if "bump done" not in text:
            return
        user = self._bumper(message)
        if user is None or user.bot:
            return
        try:
            total = await G.log_bump(self.bot.db, user.id)
            if G.BUMP_CHESTS:
                await G.give_chests(self.bot.db, user.id, G.BUMP_CHESTS)
            next_at = now() + G.BUMP_EVERY
            await self.bot.db.set_value("bump", json.dumps({"next_at": next_at, "channel_id": message.channel.id, "reminded": False}))
        except Exception:
            log.exception("Saving the bump failed")
            return
        gift = f" and got **{G.BUMP_CHESTS}** chest{'s' if G.BUMP_CHESTS != 1 else ''}" if G.BUMP_CHESTS else ""
        try:
            await message.channel.send(view=Card(
                ui.TextDisplay(f"### {E('star')} Thanks for the bump, {user.mention}!\nYou helped new people find us{gift}. "
                               f"That's bump **#{total}** from you.\n-# next bump <t:{next_at}:R>"), color=BLURPLE),
                allowed_mentions=discord.AllowedMentions(users=[user]))
        except discord.HTTPException:
            pass

    @tasks.loop(minutes=1)
    async def bump_reminder(self) -> None:
        if not config.BUMP_ENABLED:
            return
        try:
            state = json.loads(await self.bot.db.get_value("bump") or "{}")
        except (ValueError, TypeError):
            return
        if not state or state.get("reminded") or now() < state.get("next_at", 0):
            return
        channel = self.bot.get_channel(state.get("channel_id") or 0)
        if channel is None:
            return
        state["reminded"] = True
        await self.bot.db.set_value("bump", json.dumps(state))
        role = channel.guild.get_role(config.BUMP_PING_ROLE_ID) if config.BUMP_PING_ROLE_ID else None
        gift = f" The first one to bump gets **{G.BUMP_CHESTS}** chest{'s' if G.BUMP_CHESTS != 1 else ''}." if G.BUMP_CHESTS else ""
        try:
            await channel.send(view=Card(ui.TextDisplay(f"### {E('clock')} Time to bump!\nType `/bump` to push us back to the top "
                                                        f"of Disboard.{gift}"), color=BLURPLE, above=role.mention if role else None),
                               allowed_mentions=discord.AllowedMentions(roles=[role] if role else False))
        except discord.HTTPException:
            log.warning("Bump reminder failed", exc_info=True)

    @flush.before_loop
    @check.before_loop
    @bump_reminder.before_loop
    async def _ready(self) -> None:
        await self.bot.wait_until_ready()

    def _invite_channel(self, guild: discord.Guild):
        for channel in (guild.get_channel(config.INVITE_CHANNEL_ID) if config.INVITE_CHANNEL_ID else None,
                        guild.rules_channel, guild.system_channel, *guild.text_channels):
            if isinstance(channel, discord.TextChannel) and channel.permissions_for(guild.me).create_instant_invite:
                return channel
        return None

    @invite.command(name="link", description="Get your own invite link and earn chests for every friend")
    async def link(self, interaction: discord.Interaction) -> None:
        if not config.INVITES_ENABLED:
            return await reply_error(interaction, "Invite rewards are turned off right now.")
        db = self.bot.db
        guild = interaction.guild
        code = await G.link_of(db, interaction.user.id)
        if code and code not in self.uses and self.can_track:
            code = None
        if code is None:
            channel = self._invite_channel(guild)
            if channel is None:
                return await reply_error(interaction, "I can't make invite links here. An admin needs to give me the Create Invite permission.")
            try:
                invite = await channel.create_invite(max_age=0, max_uses=0, unique=True, reason=f"Personal invite for {interaction.user}")
            except discord.HTTPException:
                return await reply_error(interaction, "I couldn't make an invite link right now. Try again in a minute.")
            code = invite.code
            await G.save_link(db, code, interaction.user.id)
            self.uses[code] = 0
        s = await G.stats(db, interaction.user.id)
        await reply_view(interaction, Card(
            ui.TextDisplay(f"## {E('cv_gift')} Your invite link\n**https://discord.gg/{code}**\n{how_it_works()}"),
            divider(),
            ui.TextDisplay(f"{E('check')} **{s['rewarded']}** counted  ·  {E('clock')} **{s['pending']}** on the way\n"
                           f"-# only real friends count: new accounts and people who leave don't. See `/invite stats`."),
            color=GREEN))

    @invite.command(name="stats", description="How many friends you brought in")
    @app_commands.describe(user="Whose invites to show")
    async def stats(self, interaction: discord.Interaction, user: discord.Member | None = None) -> None:
        member = user or interaction.user
        s = await G.stats(self.bot.db, member.id)
        lines = [f"## {E('cv_gift')} {member.display_name}'s invites",
                 f"{E('check')} **{s['rewarded']}** counted  ·  {E('clock')} **{s['pending']}** on the way  ·  "
                 f"{E('cross')} **{s['left']}** left again", f"{E('star')} **{s['bumps']}** Disboard bump{'s' if s['bumps'] != 1 else ''}"]
        body: list[ui.Item] = [ui.TextDisplay("\n".join(lines))]
        if s["waiting"]:
            rows = []
            for w in s["waiting"]:
                days = (now() - w["joined_at"]) / 86400
                msgs = min(w["msgs"], G.INVITE_MESSAGES)
                rows.append(f"<@{w['member_id']}> · {progress_bar(msgs, max(1, G.INVITE_MESSAGES), 6)} {msgs}/{G.INVITE_MESSAGES} messages · "
                            f"day {min(days, G.INVITE_DAYS):.0f}/{G.INVITE_DAYS:g}")
            body += [divider(), ui.TextDisplay("**On the way**\n" + "\n".join(rows))]
        body.append(ui.TextDisplay(f"-# {how_it_works()} Get your link with `/invite link`."))
        await interaction.response.send_message(view=Card(*body, color=GREEN), ephemeral=True,
                                                allowed_mentions=discord.AllowedMentions.none())

    @invite.command(name="top", description="Who brought the most friends, and the top bumpers this month")
    async def top(self, interaction: discord.Interaction) -> None:
        db = self.bot.db
        inviters = await G.leaderboard(db, 10)
        month = time.gmtime()
        start = int(time.mktime((month.tm_year, month.tm_mon, 1, 0, 0, 0, 0, 0, 0))) - time.timezone
        bumpers = await G.bump_leaderboard(db, start, 5)
        marks = [E("rank_1"), E("rank_2"), E("rank_3")]
        inv = [f"{marks[i] if i < 3 else f'`{i + 1}.`'} <@{r['user_id']}> · **{r['n']}** friend{'s' if r['n'] != 1 else ''}"
               for i, r in enumerate(inviters)] or ["Nobody yet. Be the first with `/invite link`!"]
        bmp = [f"{marks[i] if i < 3 else f'`{i + 1}.`'} <@{r['user_id']}> · **{r['n']}** bump{'s' if r['n'] != 1 else ''}"
               for i, r in enumerate(bumpers)] or ["No bumps this month yet. Type `/bump`!"]
        await interaction.response.send_message(view=Card(
            ui.TextDisplay(f"### {E('trophy')} Top inviters"), ui.TextDisplay("\n".join(inv)), divider(),
            ui.TextDisplay(f"### {E('star')} Top bumpers this month"), ui.TextDisplay("\n".join(bmp)), color=GREEN),
            ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Growth(bot))
