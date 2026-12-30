import discord
from discord import app_commands, ui
from discord.ext import commands

from database import DAY, now
from emoji_map import get as E
from utils.checks import support_only
from utils.ui import GREEN, RED, Card, divider, footer, reply_error, reply_success


def _until(expires_at: int | None) -> str:
    return f"until <t:{expires_at}:f> (<t:{expires_at}:R>)" if expires_at else "permanently"


@app_commands.guild_only()
@support_only()
class Blacklist(commands.GroupCog, group_name="blacklist", group_description="Block users from opening tickets and applying"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="add", description="Block a user from opening tickets and applying")
    @app_commands.describe(user="Who to block", reason="Why (shown to the user)", days="How many days (leave empty for permanent)")
    async def add(self, interaction: discord.Interaction, user: discord.User, reason: app_commands.Range[str, 3, 200],
                  days: app_commands.Range[int, 1, 3650] | None = None) -> None:
        if user.bot:
            return await reply_error(interaction, "Bots can't be blacklisted.")
        if user.id == interaction.user.id:
            return await reply_error(interaction, "You can't blacklist yourself.")
        expires_at = now() + days * DAY if days else None
        await self.bot.db.blacklist_add(user.id, reason, interaction.user.id, expires_at)
        await self.bot.db.audit(interaction.user.id, "blacklist.added", f"<@{user.id}>", {"reason": reason, "days": days})
        await reply_success(interaction, f"{user.mention} is blacklisted {_until(expires_at)}. Reason: {reason}")

    @app_commands.command(name="ticket", description="Block the customer of this ticket, and close it if you want")
    @app_commands.describe(reason="Why (shown to the user)", days="How many days (leave empty for permanent)",
                           close="Close this ticket right away")
    async def ticket(self, interaction: discord.Interaction, reason: app_commands.Range[str, 3, 200],
                     days: app_commands.Range[int, 1, 3650] | None = None, close: bool = True) -> None:
        ticket = await self.bot.db.ticket_by_channel(interaction.channel_id)
        if ticket is None or ticket["closed_at"]:
            return await reply_error(interaction, "Use this inside an open carry ticket.")
        user_id = ticket["requester_id"]
        if user_id == interaction.user.id:
            return await reply_error(interaction, "You can't blacklist yourself.")
        expires_at = now() + days * DAY if days else None
        await self.bot.db.blacklist_add(user_id, reason, interaction.user.id, expires_at)
        await self.bot.db.audit(interaction.user.id, "blacklist.added", f"<@{user_id}>",
                                {"reason": reason, "days": days, "ticket_id": ticket["id"]})
        await reply_success(interaction, f"<@{user_id}> is blacklisted {_until(expires_at)}. Reason: {reason}"
                            + (" The ticket closes now." if close else ""))
        if close and isinstance(interaction.channel, discord.TextChannel):
            from utils.ticket_close import close_ticket_channel
            await close_ticket_channel(self.bot, interaction.channel, ticket, interaction.user, f"Blacklisted: {reason}")

    @app_commands.command(name="remove", description="Unblock a user")
    async def remove(self, interaction: discord.Interaction, user: discord.User) -> None:
        if await self.bot.db.blacklist_remove(user.id):
            await self.bot.db.audit(interaction.user.id, "blacklist.removed", f"<@{user.id}>", {})
            return await reply_success(interaction, f"{user.mention} was removed from the blacklist.")
        await reply_error(interaction, f"{user.mention} isn't blacklisted.")

    @app_commands.command(name="check", description="Check whether a user is blacklisted")
    async def check(self, interaction: discord.Interaction, user: discord.User) -> None:
        entry = await self.bot.db.blacklist_entry(user.id)
        if entry is None:
            return await reply_success(interaction, f"{user.mention} isn't blacklisted.")
        await reply_error(
            interaction,
            f"{user.mention} is blacklisted {_until(entry['expires_at'])}, added by <@{entry['added_by']}> "
            f"<t:{entry['added_at']}:R>. Reason: {entry['reason']}",
        )

    @app_commands.command(name="list", description="Show all blacklisted users")
    async def list(self, interaction: discord.Interaction) -> None:
        entries = await self.bot.db.blacklist_all()
        lines = [
            f"> <@{e['user_id']}> · {_until(e['expires_at'])} · {discord.utils.escape_markdown(e['reason'])}"
            for e in entries[:40]
        ]
        if len(entries) > 40:
            lines.append(f"-# …and {len(entries) - 40} more")
        view = Card(
            ui.TextDisplay(f"## {E('cross')} Blacklist\n-# {len(entries)} user{'s' if len(entries) != 1 else ''}"),
            divider(),
            ui.TextDisplay("\n".join(lines) or "*Nobody is blacklisted.*"),
            footer(),
            color=RED if entries else GREEN,
        )
        await interaction.response.send_message(view=view, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Blacklist(bot))
