import asyncio
import logging
import time

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

import config
import settings
from database import now
from emoji_map import get as E
import changelog
from utils import community as C, updates
from utils.checks import admin_only, commands_channel, is_admin, is_game_helper, is_helper
from utils.events import record
from utils.ui import BLURPLE, GREEN, YELLOW, notice, reply_error, reply_success

log = logging.getLogger(__name__)

REPORT_COOLDOWN = 600


class AnnouncementModal(ui.Modal, title="New announcement"):
    headline = ui.TextInput(label="Title", max_length=120)
    body = ui.TextInput(label="Message", style=discord.TextStyle.paragraph, max_length=3000)

    def __init__(self, channel: discord.TextChannel, role: discord.Role | None, color: str | None):
        super().__init__()
        self.channel, self.role, self.color = channel, role, color

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            await C.send_announcement(interaction.client, self.channel, self.headline.value.strip(), self.body.value.strip(),
                                      self.color, self.role.id if self.role else None, interaction.user)
        except discord.HTTPException as exc:
            return await reply_error(interaction, f"Couldn't post in {self.channel.mention} ({exc.status}).")
        await reply_success(interaction, f"Announcement posted in {self.channel.mention}.")


class Community(commands.Cog):
    tickets = app_commands.Group(name="tickets", description="Pause or resume ticket creation", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._report_times: dict[int, float] = {}
        self._positions: dict[int, int] = {}
        self._announced = False

    async def cog_load(self) -> None:
        if getattr(self.bot.db, "pool", None) is not None:
            await C.setup(self.bot.db)
        else:
            asyncio.get_running_loop().create_task(self._setup_later())
        self.weekly.start()

    async def _setup_later(self) -> None:
        await self.bot.wait_until_ready()
        await C.setup(self.bot.db)

    async def cog_unload(self) -> None:
        self.weekly.cancel()

    async def _save(self, patch: dict, actor: discord.abc.User) -> None:
        await settings.save(self.bot.db, patch)
        await self.bot.db.audit(actor.id, "settings.updated", "Settings", patch)

    @tickets.command(name="pause", description="Stop new tickets for now (maintenance, events, ...)")
    @app_commands.describe(reason="Shown to members who try to open a ticket")
    @admin_only()
    async def pause(self, interaction: discord.Interaction, reason: app_commands.Range[str, 1, 200] | None = None) -> None:
        await self._save({"tickets": {"paused": True, "pause_reason": reason or ""}}, interaction.user)
        await reply_success(interaction, f"Tickets are **paused**{f' · {reason}' if reason else ''}. Use `/tickets resume` to open them again.")

    @tickets.command(name="resume", description="Allow new tickets again")
    @admin_only()
    async def resume(self, interaction: discord.Interaction) -> None:
        await self._save({"tickets": {"paused": False, "pause_reason": ""}}, interaction.user)
        await reply_success(interaction, "Tickets are **open** again.")

    @app_commands.command(name="duty", description="Go on or off duty as a helper")
    @app_commands.describe(status="Leave empty to switch")
    @app_commands.choices(status=[app_commands.Choice(name="On duty", value="on"), app_commands.Choice(name="Off duty", value="off")])
    @app_commands.guild_only()
    async def duty(self, interaction: discord.Interaction, status: app_commands.Choice[str] | None = None) -> None:
        if not is_helper(interaction.user):
            return await reply_error(interaction, "Only helpers can go on duty.")
        from utils import loa
        if loa.on_loa(interaction.user.id):
            return await reply_error(interaction, "You're on LOA right now. End it with `/loa end` first.")
        value = (status.value == "on") if status else not C.on_duty(interaction.user.id)
        await C.set_duty(self.bot, interaction.user.id, value)
        text = (f"{E('check')} You're **on duty**. New tickets for your games count you as available."
                if value else f"{E('clock')} You're **off duty**. You won't count as available until you switch back.")
        await interaction.response.send_message(view=notice(text, GREEN if value else YELLOW), ephemeral=True)

    @app_commands.command(name="report", description="Report a helper to the admins")
    @app_commands.describe(helper="The helper you want to report", reason="What happened")
    @app_commands.guild_only()
    @commands_channel()
    async def report(self, interaction: discord.Interaction, helper: discord.Member, reason: app_commands.Range[str, 10, 500]) -> None:
        if helper.id == interaction.user.id:
            return await reply_error(interaction, "You can't report yourself.")
        if not is_helper(helper):
            return await reply_error(interaction, f"{helper.mention} isn't a helper.")
        last = self._report_times.get(interaction.user.id, 0)
        if time.monotonic() - last < REPORT_COOLDOWN:
            return await reply_error(interaction, "You already sent a report a few minutes ago. Please wait before sending another one.")
        self._report_times[interaction.user.id] = time.monotonic()
        report_id = await C.create_report(self.bot, interaction.user, helper.id, reason)
        await reply_success(interaction, f"Thanks, your report `#{report_id}` was sent to the admins. They'll look into it.")

    @app_commands.command(name="announce", description="Post an announcement as the bot")
    @app_commands.describe(channel="Where to post", ping="Role to ping (optional)", color="Hex color, e.g. #ED4245 (optional)")
    @app_commands.guild_only()
    @admin_only()
    async def announce(self, interaction: discord.Interaction, channel: discord.TextChannel, ping: discord.Role | None = None,
                       color: app_commands.Range[str, 4, 7] | None = None) -> None:
        await interaction.response.send_modal(AnnouncementModal(channel, ping, color))

    @app_commands.command(name="weekly_report", description="Post last week's report now")
    @app_commands.guild_only()
    @admin_only()
    async def weekly_report(self, interaction: discord.Interaction) -> None:
        channel = self.bot.get_channel(config.REPORT_CHANNEL_ID) if config.REPORT_CHANNEL_ID else interaction.channel
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            await C.post_weekly(self.bot, channel)
        except discord.HTTPException as exc:
            return await reply_error(interaction, f"Couldn't post the report ({exc.status}).")
        await reply_success(interaction, f"Weekly report posted in {channel.mention}.")

    @app_commands.command(name="note", description="Add an internal note to this ticket (only staff can see it)")
    @app_commands.describe(text="The note")
    @app_commands.guild_only()
    async def note(self, interaction: discord.Interaction, text: app_commands.Range[str, 2, 1000]) -> None:
        ticket = await self.bot.db.ticket_by_channel(interaction.channel_id)
        if ticket is None or ticket["closed_at"]:
            return await reply_error(interaction, "Use this inside an open ticket channel.")
        user = interaction.user
        if not (is_admin(user) or user.id == ticket["helper_id"] or is_game_helper(user, ticket["game"])):
            return await reply_error(interaction, "Only staff can add notes.")
        await record(self.bot, ticket, "note", user, text=text)
        await reply_success(interaction, "Note saved. Staff can see it in the dashboard.")

    @commands.Cog.listener()
    async def on_ticket_event(self, event: dict) -> None:
        try:
            await self._handle(event)
        except Exception:
            log.exception("Community event handling failed")

    async def _handle(self, event: dict) -> None:
        type_ = event["type"]
        if type_ not in ("opened", "claimed", "finished", "vouched"):
            return
        ticket = await self.bot.db.ticket(event["ticket_id"])
        if ticket is None:
            return
        game = config.GAMES.get(ticket["game"], ticket["game"])
        if type_ == "opened":
            guild = self.bot.get_guild(config.GUILD_ID) if config.GUILD_ID else None
            channel = self.bot.get_channel(ticket["channel_id"])
            await self._ping_favorite(guild, channel, ticket)
            if guild and channel and not C.available_helpers(guild, ticket["game"]):
                await channel.send(view=notice(
                    f"{E('clock')} No **{game}** helper is on duty right now. Your ticket stays in the queue and "
                    f"you'll be pinged as soon as someone claims it.", YELLOW))
        elif type_ == "claimed" and config.NOTIFY_CLAIMED and ticket["helper_id"]:
            await C.dm(self.bot, ticket["requester_id"], C.customer_card(
                f"{E('helper')} Your carry was claimed", f"<@{ticket['helper_id']}> will carry your **{game}** ticket "
                f"`#{ticket['id']:04d}`. Head to the ticket channel.", ticket))
        elif type_ == "finished" and config.NOTIFY_FINISHED:
            await C.dm(self.bot, ticket["requester_id"], C.customer_card(
                f"{E('finish')} Carry finished", f"Your **{game}** carry is done. Please leave a vouch in the ticket "
                f"so it can be closed. Thank you!", ticket, BLURPLE))
        elif type_ == "vouched" and ticket["helper_id"]:
            await C.check_milestones(self.bot, ticket["helper_id"])

    async def _ping_favorite(self, guild, channel, ticket) -> None:
        from utils import extras, loa
        if not config.FAVORITE_ENABLED:
            return
        favorite = await extras.favorite_of(self.bot.db, ticket["requester_id"])
        member = guild.get_member(favorite) if guild and favorite else None
        if channel is None or member is None or loa.on_loa(member.id) or not C.on_duty(member.id):
            return
        if not is_game_helper(member, ticket["game"]):
            return
        await channel.send(view=notice(f"{E('helper')} {member.mention} you're <@{ticket['requester_id']}>'s favorite helper. "
                                       f"Claim it if you have time!", BLURPLE),
                           allowed_mentions=discord.AllowedMentions(users=[member]))

    @commands.Cog.listener()
    async def on_duty_changed(self, user_id: int) -> None:
        from utils import extras
        from utils.checks import claimable_games
        guild = self.bot.get_guild(config.GUILD_ID) if config.GUILD_ID else None
        member = guild.get_member(user_id) if guild else None
        if member is None or not C.on_duty(user_id) or not config.NOTIFY_ENABLED:
            return
        try:
            await extras.notify_helper_online(self.bot, claimable_games(member))
        except Exception:
            log.exception("Helper online notifications failed")

    @commands.Cog.listener()
    async def on_ticket_queue_changed(self, game: str) -> None:
        if not config.NOTIFY_NEXT:
            return
        try:
            queues = await self.bot.db.open_queues()
            queue = queues.get(game, [])
            alive = {row["id"] for rows in queues.values() for row in rows}
            for ticket_id in list(self._positions):
                if ticket_id not in alive:
                    del self._positions[ticket_id]
            for position, row in enumerate(queue, start=1):
                before = self._positions.get(row["id"])
                self._positions[row["id"]] = position
                if position == 1 and before is not None and before > 1:
                    await C.dm(self.bot, row["requester_id"], C.customer_card(
                        f"{E('ticket')} You're next!", f"Your **{config.GAMES.get(game, game)}** ticket "
                        f"`#{row['id']:04d}` is now first in the queue.", row))
        except Exception:
            log.exception("Queue notification failed")

    @tasks.loop(minutes=30)
    async def weekly(self) -> None:
        try:
            if not (config.WEEKLY_REPORT and config.REPORT_CHANNEL_ID):
                return
            t = now()
            if time.gmtime(t).tm_wday != config.WEEKLY_REPORT_DAY or time.gmtime(t).tm_hour < config.WEEKLY_REPORT_HOUR:
                return
            label = C.week_label(t)
            if await self.bot.db.get_value("weekly_report_last") == label:
                return
            channel = self.bot.get_channel(config.REPORT_CHANNEL_ID)
            if channel is None:
                return
            await C.post_weekly(self.bot, channel)
            await self.bot.db.set_value("weekly_report_last", label)
        except Exception:
            log.exception("Weekly report failed")

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if not self._announced:
            self._announced = True
            await updates.post_latest_if_new(self.bot)

    @app_commands.command(name="update_post", description="Post an update announcement for members")
    @app_commands.describe(version="Leave empty for the newest update")
    @app_commands.guild_only()
    @admin_only()
    async def update_post(self, interaction: discord.Interaction, version: str | None = None) -> None:
        entry = changelog.find(version) if version else changelog.latest()
        if entry is None:
            return await reply_error(interaction, f"There is no update `{version}`.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            message = await updates.post(self.bot, entry, interaction.user.id)
        except Exception as exc:
            return await reply_error(interaction, f"Couldn't post the update: {exc}")
        await reply_success(interaction, f"Update {entry['version']} posted: {message.jump_url}")

    @weekly.before_loop
    async def _ready(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Community(bot))

