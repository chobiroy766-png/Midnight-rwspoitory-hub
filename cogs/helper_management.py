import re

import discord
from discord import app_commands, ui
from discord.ext import commands

import config
from database import DAY, now
from emoji_map import get as E
from utils.checks import blacklist_message, commands_channel, is_admin, is_helper
from utils.ui import GREEN, RED, YELLOW, Card, divider, footer, reply_error, reply_success

async def start_application(interaction: discord.Interaction) -> None:
    if is_helper(interaction.user):
        return await reply_error(interaction, "You are already a helper.")
    if entry := await interaction.client.db.blacklist_entry(interaction.user.id):
        return await reply_error(interaction, blacklist_message(entry, "applying"))
    row = await interaction.client.db.helper(interaction.user.id)
    if row and row["status"] == "PENDING":
        return await reply_error(interaction, "Your application is still being reviewed.")
    await interaction.response.send_modal(HelperApplicationModal())


def application_view(row, user: discord.abc.User, decision: str | None = None) -> Card:
    color = {"PENDING": YELLOW, "APPROVED": GREEN, "DENIED": RED}[row["status"]]
    items: list[ui.Item] = [
        ui.Section(
            ui.TextDisplay(f"## {E('helper')} Helper Application"),
            ui.TextDisplay(f"{user.mention} wants to join the helper team.\n-# Applied <t:{row['applied_at']}:R> · ID {user.id}"),
            accessory=ui.Thumbnail(user.display_avatar.url),
        ),
        divider(),
        ui.TextDisplay(f"**{E('game')} Favorite games**\n> {row['favorite_games']}"),
        ui.TextDisplay(f"**{E('info')} Experience**\n>>> {row['experience']}"),
        ui.TextDisplay(f"**{E('calendar')} Availability**\n> {row['availability']}"),
        divider(),
    ]
    items.append(ui.TextDisplay(decision) if decision else ReviewRow())
    items.append(footer())
    return Card(*items, color=color)


class HelperApplicationModal(discord.ui.Modal, title="Become a Midnight Helper"):
    games = discord.ui.TextInput(label="Favorite games", placeholder="e.g. ASTD, AV, BF", max_length=100)
    experience = discord.ui.TextInput(
        label="Experience",
        style=discord.TextStyle.paragraph,
        placeholder="How long have you played? What can you carry?",
        max_length=500,
    )
    availability = discord.ui.TextInput(label="Availability", placeholder="e.g. Weekdays 16:00-22:00 CET", max_length=100)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        channel = interaction.guild.get_channel(config.APPLICATION_CHANNEL_ID) if config.APPLICATION_CHANNEL_ID else None
        await interaction.response.defer(ephemeral=True, thinking=True)
        db = interaction.client.db
        user = interaction.user
        await db.submit_application(user.id, self.games.value, self.experience.value, self.availability.value)
        if channel is not None:
            row = await db.helper(user.id)
            message = await channel.send(view=application_view(row, user), allowed_mentions=discord.AllowedMentions.none())
            await db.set_application_message(user.id, message.id)
        interaction.client.dispatch("application_changed", user.id)
        await reply_success(interaction, "Your application was sent. You'll get a DM once an admin has reviewed it.")


def games_in(text: str) -> list[str]:
    lowered = text.lower()
    found = []
    for code, name in config.GAMES.items():
        words = {code.lower(), name.lower(), "".join(w[0] for w in name.split()).lower()}
        if any(re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", lowered) for w in words if len(w) >= 2):
            found.append(code)
    return found


async def review_application(bot, guild: discord.Guild, user_id: int, approve: bool, reviewer: discord.abc.User,
                             reason: str | None = None) -> str | None:
    db = bot.db
    if not await db.review_application(user_id, "APPROVED" if approve else "DENIED", reviewer.id, None if approve else reason):
        return "This application was already reviewed."

    member = guild.get_member(user_id)
    if member is None:
        try:
            member = await guild.fetch_member(user_id)
        except discord.HTTPException:
            member = None

    note = ""
    application = await db.helper(user_id)
    roles = [guild.get_role(config.HELPER_ROLE_ID)] if config.HELPER_ROLE_ID else []
    roles += [guild.get_role(config.GAME_HELPER_ROLES[code]) for code in games_in(application["favorite_games"] or "")
              if config.GAME_HELPER_ROLES.get(code)]
    roles = [r for r in roles if r is not None]
    if approve and member and roles:
        try:
            await member.add_roles(*roles, reason=f"Helper application approved by {reviewer}")
            note = "\n-# Roles: " + ", ".join(r.mention for r in roles)
        except discord.Forbidden:
            note = "\n-# Couldn't assign the helper roles. Move the bot's role above them."
    elif approve and member is None:
        note = "\n-# The user left the server."
    elif approve:
        note = "\n-# No game from the application matched, assign game roles in the dashboard."

    if member:
        if approve:
            text = f"{E('check')} Your helper application was **approved**. Welcome to the team!"
        else:
            text = f"{E('cross')} Your helper application was **denied**. You're welcome to apply again later."
            if reason:
                text += f"\n>>> {reason}"
        try:
            await member.send(view=Card(ui.TextDisplay(f"### {E('helper')} {config.BRAND_NAME}\n{text}"), footer()))
        except discord.HTTPException:
            pass

    row = await db.helper(user_id)
    verdict = f"{E('check')} **Approved**" if approve else f"{E('cross')} **Denied**"
    decision = f"{verdict} by {reviewer.mention} <t:{now()}:R>{note}"
    channel = guild.get_channel(config.APPLICATION_CHANNEL_ID)
    if channel is not None and row["message_id"]:
        user = member or await bot.fetch_user(user_id)
        try:
            await channel.get_partial_message(row["message_id"]).edit(view=application_view(row, user, decision))
        except discord.HTTPException:
            pass
    await db.audit(reviewer.id, "application.approved" if approve else "application.denied", f"<@{user_id}>",
                   {"user_id": str(user_id), "reason": reason})
    bot.dispatch("application_changed", user_id)
    return None


class ReviewRow(ui.ActionRow):
    def __init__(self):
        super().__init__()
        self.approve.emoji = E("check")
        self.deny.emoji = E("cross")

    async def _review(self, interaction: discord.Interaction, approve: bool) -> None:
        if not is_admin(interaction.user):
            return await reply_error(interaction, "Only admins can review applications.")
        row = await interaction.client.db.application_by_message(interaction.message.id)
        if not row or row["status"] != "PENDING":
            return await reply_error(interaction, "This application was already reviewed.")
        await interaction.response.defer()
        error = await review_application(interaction.client, interaction.guild, row["user_id"], approve, interaction.user)
        if error:
            await reply_error(interaction, error)

    @ui.button(label="Approve", style=discord.ButtonStyle.success, custom_id="helper:approve")
    async def approve(self, interaction: discord.Interaction, button: ui.Button) -> None:
        await self._review(interaction, approve=True)

    @ui.button(label="Deny", style=discord.ButtonStyle.danger, custom_id="helper:deny")
    async def deny(self, interaction: discord.Interaction, button: ui.Button) -> None:
        await self._review(interaction, approve=False)


class HelperManagement(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_view(Card(ReviewRow()))

    @app_commands.command(name="stats", description="Show vouch stats for a helper")
    @app_commands.describe(helper="The helper to look up (defaults to you)")
    @app_commands.guild_only()
    @commands_channel()
    async def stats(self, interaction: discord.Interaction, helper: discord.Member | None = None) -> None:
        member = helper or interaction.user
        stats = await self.bot.db.helper_stats(member.id)
        profile = await self.bot.db.helper(member.id)
        rating = f"**{stats['average']:.2f}** / 5 {E('star')}" if stats["average"] else "*No ratings yet*"

        items: list[ui.Item] = [
            ui.Section(
                ui.TextDisplay(f"## {E('chart')} Helper Stats"),
                ui.TextDisplay(f"{member.mention}\n{rating} · **{stats['carries']}** carries completed"),
                accessory=ui.Thumbnail(member.display_avatar.url),
            ),
            divider(),
            ui.TextDisplay(
                f"> {E('clock')} **Last 24h** · {stats['day']} vouches\n"
                f"> {E('calendar')} **Last 7d** · {stats['week']} vouches\n"
                f"> {E('trophy')} **Overall** · {stats['total']} vouches"
            ),
        ]
        if profile and profile["favorite_games"]:
            items += [
                divider(),
                ui.TextDisplay(
                    f"> {E('game')} **Favorite games** · {profile['favorite_games']}\n"
                    f"> {E('calendar')} **Availability** · {profile['availability'] or '—'}"
                ),
            ]
        items.append(footer())
        await interaction.response.send_message(view=Card(*items), allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="leaderboard", description="Top helpers ranked by vouches")
    @commands_channel()
    @app_commands.describe(period="Time range")
    @app_commands.choices(period=[
        app_commands.Choice(name="Overall", value="overall"),
        app_commands.Choice(name="Last 7 days", value="7d"),
        app_commands.Choice(name="Last 24 hours", value="1d"),
    ])
    @app_commands.guild_only()
    async def leaderboard(self, interaction: discord.Interaction, period: app_commands.Choice[str] | None = None) -> None:
        key = period.value if period else "overall"
        since = {"overall": 0, "7d": now() - 7 * DAY, "1d": now() - DAY}[key]
        rows = await self.bot.db.leaderboard(since)

        lines = [
            f"{E(f'rank_{i + 1}') if i < 3 else f'`#{i + 1}`'} <@{row['helper_id']}> · **{row['vouches']}** vouches · "
            f"{row['average']:.1f} {E('star')}"
            for i, row in enumerate(rows)
        ]
        view = Card(
            ui.TextDisplay(f"## {E('trophy')} Helper Leaderboard\n-# {period.name if period else 'Overall'}"),
            divider(),
            ui.TextDisplay("\n".join(lines) or "*No vouches yet.*"),
            footer(),
        )
        await interaction.response.send_message(view=view, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(HelperManagement(bot))
