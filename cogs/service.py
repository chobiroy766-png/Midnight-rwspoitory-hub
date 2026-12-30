import asyncio
import logging
import time

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

import config
from cogs import ticket_system as ts
from database import now
from emoji_map import get as E
from utils import community as C
from utils import service as SV
from utils.checks import admin_only, commands_channel, is_admin, is_helper
from utils.events import record
from utils.ui import BLURPLE, YELLOW, Card, divider, footer, notice, reply_error, reply_success

log = logging.getLogger(__name__)

GAME_CHOICES = [app_commands.Choice(name=name, value=code) for code, name in config.GAMES.items()]


def helper_check():
    async def predicate(interaction: discord.Interaction) -> bool:
        if is_helper(interaction.user):
            return True
        await reply_error(interaction, "Only helpers can use this.")
        return False
    return app_commands.check(predicate)


class Service(commands.Cog):
    roblox = app_commands.Group(name="roblox", description="Your Roblox account", guild_only=True)
    ps = app_commands.Group(name="ps", description="Your private server links", guild_only=True)
    usernote = app_commands.Group(name="usernote", description="Internal notes about a customer", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.started = now()
        self.active: dict[int, int] = {}
        self.claims: dict[int, dict] = {}

    async def cog_load(self) -> None:
        if getattr(self.bot.db, "pool", None) is not None:
            await SV.setup(self.bot.db)
        else:
            asyncio.get_running_loop().create_task(self._setup_later())
        for loop in (self.claim_watch, self.idle_duty, self.stats, self.recap):
            loop.start()

    async def _setup_later(self) -> None:
        await self.bot.wait_until_ready()
        await SV.setup(self.bot.db)

    async def cog_unload(self) -> None:
        for loop in (self.claim_watch, self.idle_duty, self.stats, self.recap):
            loop.cancel()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        if config.GUILD_ID and message.guild.id != config.GUILD_ID:
            return
        for ticket_id, claim in list(self.claims.items()):
            if claim["channel"] == message.channel.id and claim["helper"] == message.author.id:
                self.claims.pop(ticket_id, None)
        if is_helper(message.author):
            self.active[message.author.id] = now()

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.user is None or interaction.channel_id is None:
            return
        for ticket_id, claim in list(self.claims.items()):
            if claim["channel"] == interaction.channel_id and claim["helper"] == interaction.user.id and claim["at"] < now():
                self.claims.pop(ticket_id, None)

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        try:
            await self.heal_game_roles()
        except Exception:
            log.exception("Checking the game helper roles failed")

    async def heal_game_roles(self) -> list[str]:
        import re
        import settings
        guild = self.bot.get_guild(config.GUILD_ID) if config.GUILD_ID else None
        if guild is None:
            return []
        fixes, fixed = [], []
        for code in config.GAMES:
            role_id = config.GAME_HELPER_ROLES.get(code) or 0
            if role_id and guild.get_role(role_id):
                continue
            wanted = re.compile(rf"(^|[^a-z0-9]){re.escape(code.lower())}\s*helpers?($|[^a-z0-9])")
            matches = [r for r in guild.roles if wanted.search(r.name.lower())]
            if len(matches) == 1:
                fixes.append({"code": code, "helper_role_id": str(matches[0].id)})
                fixed.append(f"{code} -> {matches[0].name}")
            elif role_id:
                log.warning("Helper role for %s (%s) doesn't exist on the server", code, role_id)
        if fixes:
            await settings.save(self.bot.db, {"games": fixes})
            await self.bot.db.audit(None, "settings.updated", "Settings", {"games": fixes, "reason": "missing helper role replaced"})
            log.info("Fixed missing helper roles: %s", ", ".join(fixed))
        return fixed

    @commands.Cog.listener()
    async def on_duty_changed(self, user_id: int) -> None:
        self.active[user_id] = now()

    @commands.Cog.listener()
    async def on_ticket_event(self, event: dict) -> None:
        try:
            await self._on_event(event)
        except Exception:
            log.exception("Service event handling failed")

    async def _on_event(self, event: dict) -> None:
        type_ = event["type"]
        if event.get("actor_id"):
            self.active[event["actor_id"]] = now()
        if type_ in ("claimed", "transferred"):
            ticket = await self.bot.db.ticket(event["ticket_id"])
            if ticket and ticket["helper_id"] and config.CLAIM_RESPONSE_MINUTES > 0:
                self.claims[ticket["id"]] = {"helper": ticket["helper_id"], "channel": ticket["channel_id"], "at": now(), "warned": False}
        elif type_ in ("unclaimed", "finished", "closed", "auto_closed"):
            self.claims.pop(event["ticket_id"], None)
        if type_ == "finished":
            ticket = await self.bot.db.ticket(event["ticket_id"])
            if ticket and ticket["helper_id"]:
                from utils import carrier_levels
                await carrier_levels.on_finished(self.bot, ticket["helper_id"])
        if type_ == "finished" and SV.level_role_ids():
            guild = self.bot.get_guild(config.GUILD_ID) if config.GUILD_ID else None
            member = guild.get_member(ticket["requester_id"]) if guild and ticket else None
            if member is not None:
                await SV.sync_level_role(self.bot, member)

    @tasks.loop(minutes=1)
    async def claim_watch(self) -> None:
        limit = config.CLAIM_RESPONSE_MINUTES * 60
        if limit <= 0:
            self.claims.clear()
            return
        t = now()
        for ticket_id, claim in list(self.claims.items()):
            try:
                age = t - claim["at"]
                if age >= limit:
                    self.claims.pop(ticket_id, None)
                    await self._release(ticket_id, claim["helper"])
                elif not claim["warned"] and age >= limit * 2 // 3:
                    claim["warned"] = True
                    await self._warn(claim, limit - age)
            except Exception:
                log.exception("Claim check for ticket #%s failed", ticket_id)

    async def _warn(self, claim: dict, left: int) -> None:
        channel = self.bot.get_channel(claim["channel"])
        if channel is None:
            return
        minutes = max(1, round(left / 60))
        await channel.send(view=notice(f"{E('clock')} <@{claim['helper']}> say hi to your customer. If nobody from you writes here "
                                       f"in the next **{minutes} min**, the ticket goes back to the queue.", YELLOW),
                           allowed_mentions=discord.AllowedMentions(users=[discord.Object(claim["helper"])]))

    async def _release(self, ticket_id: int, helper_id: int) -> None:
        db = self.bot.db
        ticket = await db.ticket(ticket_id)
        if ticket is None or ticket["closed_at"] or ticket["status"] != "IN_PROGRESS" or ticket["helper_id"] != helper_id:
            return
        async with ts._locks[ticket["game"]]:
            if not await db.unclaim_ticket(ticket_id, helper_id):
                return
            await db.touch_ticket(ticket_id)
            updated = await db.ticket(ticket_id)
            await ts.edit_card(self.bot, updated)
        self.bot.dispatch("ticket_queue_changed", updated["game"])
        await record(self.bot, updated, "unclaimed", None, previous_helper=helper_id, reason="No reply from the helper")
        minutes = config.CLAIM_RESPONSE_MINUTES
        channel = self.bot.get_channel(updated["channel_id"])
        if channel is not None:
            guild = channel.guild
            role = ts.ping_role(guild, updated["game"])
            try:
                await channel.send(view=notice(f"{E('unclaim')} <@{helper_id}> didn't write here within {minutes} min, so the ticket "
                                               f"is back in the queue{f' · {role.mention} a carry is waiting' if role else ''}.", YELLOW),
                                   allowed_mentions=discord.AllowedMentions(roles=True))
            except discord.HTTPException:
                pass
        await C.dm(self.bot, helper_id, notice(f"{E('unclaim')} Ticket `#{ticket_id:04d}` went back to the queue because you didn't "
                                               f"write in it within {minutes} min after claiming. No worries, just claim the next one "
                                               f"when you're ready.", YELLOW))

    @tasks.loop(minutes=10)
    async def idle_duty(self) -> None:
        hours = config.AUTO_OFF_DUTY_HOURS
        guild = self.bot.get_guild(config.GUILD_ID) if config.GUILD_ID else None
        if hours <= 0 or guild is None:
            return
        from web import serialize as S
        try:
            changed = {r["user_id"]: r["changed_at"] for r in await self.bot.db.fetch_all("SELECT user_id, changed_at FROM duty")}
            cutoff = now() - int(hours * 3600)
            for user_id in S.helper_ids(self.bot):
                member = guild.get_member(user_id)
                if member is None or member.status == discord.Status.offline or not C.on_duty(user_id):
                    continue
                last = max(self.active.get(user_id, 0), changed.get(user_id) or 0, self.started)
                if last >= cutoff or await self.bot.db.active_ticket_count(user_id):
                    continue
                await C.set_duty(self.bot, user_id, False)
                await C.dm(self.bot, user_id, notice(f"{E('clock')} You're off duty now because you weren't active for {hours:g}h. "
                                                     f"Type `/duty on` when you're back.", BLURPLE))
        except Exception:
            log.exception("Auto off-duty failed")

    @tasks.loop(minutes=10)
    async def stats(self) -> None:
        try:
            await SV.update_stats_channels(self.bot)
        except Exception:
            log.exception("Stats channels failed")

    @tasks.loop(minutes=30)
    async def recap(self) -> None:
        if not config.HELPER_RECAP:
            return
        t = now()
        gm = time.gmtime(t)
        if gm.tm_wday != config.WEEKLY_REPORT_DAY or gm.tm_hour < config.WEEKLY_REPORT_HOUR:
            return
        label = C.week_label(t)
        db = self.bot.db
        try:
            if await db.get_value("helper_recap_last") == label:
                return
            await db.set_value("helper_recap_last", label)
            from web import serialize as S
            start, end = C.week_bounds(t)
            sent = 0
            for user_id in S.helper_ids(self.bot):
                stats = await SV.recap_for(db, user_id, start, end)
                if not stats["carries"] and not stats["vouches"]:
                    continue
                user = self.bot.get_user(user_id)
                if user is not None and await C.dm(self.bot, user_id, SV.recap_card(user, stats, label)):
                    sent += 1
                await asyncio.sleep(1)
            log.info("Sent %s helper recaps for %s", sent, label)
        except Exception:
            log.exception("Helper recaps failed")

    @claim_watch.before_loop
    @idle_duty.before_loop
    @stats.before_loop
    @recap.before_loop
    async def _ready(self) -> None:
        await self.bot.wait_until_ready()

    @roblox.command(name="set", description="Link your Roblox account so helpers can find you")
    @app_commands.describe(username="Your Roblox username (not the display name)")
    @commands_channel()
    async def roblox_set(self, interaction: discord.Interaction, username: str) -> None:
        if not config.ROBLOX_ENABLED:
            return await reply_error(interaction, "Roblox linking is turned off right now.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            info = await SV.lookup_roblox(username)
            if info is None:
                return await interaction.followup.send(view=notice(f"{E('cross')} There's no Roblox user called **{username}**."), ephemeral=True)
            linked = await SV.link_roblox(self.bot.db, interaction.user.id, info)
        except SV.ServiceError as exc:
            return await interaction.followup.send(view=notice(f"{E('cross')} {exc}"), ephemeral=True)
        await interaction.followup.send(view=self._roblox_card(interaction.user, linked, "Linked! Helpers see it on your tickets."), ephemeral=True)

    @roblox.command(name="remove", description="Unlink your Roblox account")
    @commands_channel()
    async def roblox_remove(self, interaction: discord.Interaction) -> None:
        await SV.unlink_roblox(self.bot.db, interaction.user.id)
        await reply_success(interaction, "Your Roblox account is unlinked.")

    @roblox.command(name="show", description="See the Roblox account linked to someone")
    @app_commands.describe(user="Who to look up (default: you)")
    async def roblox_show(self, interaction: discord.Interaction, user: discord.Member | None = None) -> None:
        member = user or interaction.user
        if member.id != interaction.user.id and not is_helper(interaction.user):
            return await reply_error(interaction, "You can only look up your own account.")
        linked = await SV.roblox_of(self.bot.db, member.id)
        if linked is None:
            text = "You haven't linked a Roblox account yet. Use `/roblox set`." if member.id == interaction.user.id else f"{member.mention} has no Roblox account linked."
            return await reply_error(interaction, text)
        await interaction.response.send_message(view=self._roblox_card(member, linked), ephemeral=True)

    def _roblox_card(self, member: discord.abc.User, linked: dict, line: str | None = None) -> Card:
        text = f"### {E('user')} {linked['display_name']}\n@{linked['username']} · linked to {member.mention}"
        if line:
            text += f"\n-# {line}"
        head = ui.Section(ui.TextDisplay(text), accessory=ui.Thumbnail(linked["avatar_url"])) if linked["avatar_url"] else ui.TextDisplay(text)
        return Card(head, ui.ActionRow(ui.Button(label="Roblox profile", style=discord.ButtonStyle.link, url=linked["profile_url"])), color=BLURPLE)

    @ps.command(name="set", description="Save your private server link for a game")
    @app_commands.describe(game="The game", link="The private server link from Roblox")
    @app_commands.choices(game=GAME_CHOICES)
    @helper_check()
    async def ps_set(self, interaction: discord.Interaction, game: app_commands.Choice[str], link: str) -> None:
        try:
            await SV.set_ps(self.bot.db, interaction.user.id, game.value, link)
        except SV.ServiceError as exc:
            return await reply_error(interaction, str(exc))
        await reply_success(interaction, f"Saved your **{game.name}** private server. Use `/ps send` in a ticket to share it.")

    @ps.command(name="remove", description="Remove a saved private server link")
    @app_commands.choices(game=GAME_CHOICES)
    @helper_check()
    async def ps_remove(self, interaction: discord.Interaction, game: app_commands.Choice[str]) -> None:
        await SV.set_ps(self.bot.db, interaction.user.id, game.value, None)
        await reply_success(interaction, f"Removed your **{game.name}** private server link.")

    @ps.command(name="list", description="See your saved private server links")
    @helper_check()
    async def ps_list(self, interaction: discord.Interaction) -> None:
        links = await SV.ps_links(self.bot.db, interaction.user.id)
        if not links:
            return await reply_error(interaction, "You haven't saved any private server yet. Use `/ps set`.")
        lines = "\n".join(f"> {E(config.game_emoji_key(g))} **{config.GAMES[g]}** · [link]({link})" for g, link in links.items())
        await interaction.response.send_message(view=Card(ui.TextDisplay(f"### Your private servers\n{lines}"), color=BLURPLE), ephemeral=True)

    @ps.command(name="send", description="Share your private server for this ticket's game")
    @helper_check()
    async def ps_send(self, interaction: discord.Interaction) -> None:
        if not config.PS_ENABLED:
            return await reply_error(interaction, "Private server links are turned off right now.")
        ticket = await self.bot.db.ticket_by_channel(interaction.channel_id)
        if ticket is None or ticket["closed_at"]:
            return await reply_error(interaction, "Use this inside a ticket.")
        if ticket["helper_id"] != interaction.user.id and not is_admin(interaction.user):
            return await reply_error(interaction, "Claim the ticket first.")
        link = (await SV.ps_links(self.bot.db, interaction.user.id)).get(ticket["game"])
        if not link:
            return await reply_error(interaction, f"You have no private server saved for **{config.GAMES[ticket['game']]}**. Add it with `/ps set`.")
        view = Card(
            ui.TextDisplay(f"### {E(config.game_emoji_key(ticket['game']))} Join the private server\n"
                           f"<@{ticket['requester_id']}> join {interaction.user.mention}'s server for your carry."),
            ui.ActionRow(ui.Button(label="Join server", style=discord.ButtonStyle.link, url=link)),
            color=BLURPLE,
        )
        await interaction.response.send_message(view=view, allowed_mentions=discord.AllowedMentions(users=[discord.Object(ticket["requester_id"])]))

    @app_commands.command(name="reply", description="Send a saved quick reply in this ticket")
    @app_commands.describe(name="Which quick reply")
    @app_commands.guild_only()
    @helper_check()
    async def reply(self, interaction: discord.Interaction, name: str) -> None:
        ticket = await self.bot.db.ticket_by_channel(interaction.channel_id)
        if ticket is None or ticket["closed_at"]:
            return await reply_error(interaction, "Quick replies only work inside a ticket.")
        row = await self.bot.db.fetch_one("SELECT * FROM quick_replies WHERE name = ?", name.strip().lower())
        if row is None:
            return await reply_error(interaction, f"There's no quick reply called “{name}”. Admins add them in the dashboard.")
        await self.bot.db.execute("UPDATE quick_replies SET uses = uses + 1 WHERE id = ?", row["id"])
        text = SV.fill_reply(row["body"], ticket, interaction.user)
        await interaction.response.send_message(view=Card(ui.TextDisplay(text), ui.TextDisplay(f"-# {interaction.user.display_name}"), color=BLURPLE),
                                                allowed_mentions=discord.AllowedMentions(users=[discord.Object(ticket["requester_id"])]))

    @reply.autocomplete("name")
    async def _reply_names(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        rows = await self.bot.db.fetch_all("SELECT name, body FROM quick_replies ORDER BY uses DESC, name LIMIT 100")
        current = current.lower()
        return [app_commands.Choice(name=f"{r['name']} · {r['body'][:60]}"[:100], value=r["name"])
                for r in rows if current in r["name"]][:25]

    @usernote.command(name="add", description="Add an internal note about a customer (only staff can see it)")
    @app_commands.describe(user="The customer", text="What should other helpers know?")
    @helper_check()
    async def note_add(self, interaction: discord.Interaction, user: discord.Member, text: app_commands.Range[str, 1, 500]) -> None:
        try:
            note_id = await SV.add_note(self.bot.db, user.id, interaction.user.id, text)
        except SV.ServiceError as exc:
            return await reply_error(interaction, str(exc))
        await self.bot.db.audit(interaction.user.id, "user.note_added", f"<@{user.id}>", {"note_id": note_id})
        await reply_success(interaction, f"Note saved for {user.mention}. Helpers see it when they claim their ticket.")

    @usernote.command(name="list", description="See the internal notes about a customer")
    @helper_check()
    async def note_list(self, interaction: discord.Interaction, user: discord.Member) -> None:
        rows = await SV.notes_for(self.bot.db, user.id)
        if not rows:
            return await reply_error(interaction, f"There are no notes about {user.mention}.")
        lines = "\n".join(f"`#{r['id']}` <t:{r['created_at']}:d> <@{r['author_id']}>: {r['body']}" for r in rows[:15])
        await interaction.response.send_message(view=Card(ui.TextDisplay(f"### Notes about {user.display_name}\n{lines}"[:3900]), color=BLURPLE),
                                                ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @usernote.command(name="remove", description="Delete a note (your own, or any as admin)")
    @app_commands.describe(note_id="The number shown in /usernote list")
    @helper_check()
    async def note_remove(self, interaction: discord.Interaction, note_id: int) -> None:
        row = await self.bot.db.fetch_one("SELECT * FROM user_notes WHERE id = ?", note_id)
        if row is None:
            return await reply_error(interaction, "That note doesn't exist.")
        if row["author_id"] != interaction.user.id and not is_admin(interaction.user):
            return await reply_error(interaction, "You can only delete your own notes.")
        await SV.delete_note(self.bot.db, note_id)
        await self.bot.db.audit(interaction.user.id, "user.note_removed", f"<@{row['user_id']}>", {"note_id": note_id})
        await reply_success(interaction, "Note deleted.")

    @app_commands.command(name="levelroles", description="Admins: give everyone the role for their level now")
    @app_commands.guild_only()
    @admin_only()
    async def levelroles(self, interaction: discord.Interaction) -> None:
        from utils import carrier_levels
        if not SV.level_role_ids() and not carrier_levels.role_ids():
            return await reply_error(interaction, "No level roles are set. Pick them in the dashboard under Settings → Levels.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        changed = await SV.sync_all_level_roles(self.bot, interaction.guild) if SV.level_role_ids() else 0
        carriers = await carrier_levels.sync_all(self.bot, interaction.guild) if carrier_levels.role_ids() else 0
        await interaction.followup.send(view=notice(f"{E('check')} Level roles are up to date. Changed **{changed}** customers "
                                                    f"and **{carriers}** carriers."), ephemeral=True)


async def claim_notes(bot, ticket) -> Card | None:
    from utils import ai
    rows, links = await asyncio.gather(SV.notes_for(bot.db, ticket["requester_id"]), SV.ps_links(bot.db, ticket["helper_id"]))
    parts = []
    if config.AI_SUMMARY and ai.available():
        if summary := await ai.summarize(bot, ticket):
            parts.append(f"**{E('info')} What the customer needs** (AI summary)\n{summary}")
    if rows:
        lines = "\n".join(f"- {r['body']} · <@{r['author_id']}>" for r in rows[:3])
        more = f"\n-# and {len(rows) - 3} more, see `/usernote list`" if len(rows) > 3 else ""
        parts.append(f"**{E('info')} Notes about this customer**\n{lines}{more}")
    if config.PS_ENABLED and links.get(ticket["game"]):
        parts.append(f"{E('game')} Share your private server with `/ps send`.")
    if not parts:
        return None
    return Card(ui.TextDisplay("\n\n".join(parts)), divider(), footer(), color=BLURPLE)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Service(bot))
