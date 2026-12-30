import logging

import discord
from discord import app_commands, ui
from discord.ext import commands

from database import now
from emoji_map import get as E
from utils import rush as R
from utils.ui import BLURPLE, Card, divider, footer, reply_error

log = logging.getLogger(__name__)


class Rush(commands.Cog):
    rush = app_commands.Group(name="rush", description="Item Rush: guess blurry chest items live in a voice channel", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @rush.command(name="play", description="Start Item Rush in your voice channel")
    async def play(self, interaction: discord.Interaction) -> None:
        if not R.ENABLED:
            return await reply_error(interaction, "Item Rush is turned off right now.")
        try:
            await interaction.response.launch_activity()
        except discord.HTTPException as exc:
            log.warning("Launching Item Rush failed: %s", exc)
            await reply_error(interaction, "Couldn't start the game here. Join a voice channel, press the rocket (🚀) and pick **Item Rush**.")

    @rush.command(name="top", description="Best Item Rush players this month")
    async def top(self, interaction: discord.Interaction) -> None:
        rows = await R.leaderboard(self.bot.db, R.month_start(now()))
        medals = ["🥇", "🥈", "🥉"]
        lines = [f"{medals[i] if i < 3 else f'`#{i + 1}`'} <@{r['id']}> · **{r['wins']}** wins · {r['points']:,} points · "
                 f"{r['games']} games" + (f" · best streak {r['best']} 🔥" if r["best"] >= 3 else "") for i, r in enumerate(rows)]
        await interaction.response.send_message(view=Card(
            ui.TextDisplay(f"## {E('star')} Item Rush · this month"),
            divider(),
            ui.TextDisplay("\n".join(lines) or "Nobody played yet. Be the first with `/rush play`!"),
            ui.TextDisplay("-# Wins only count in games with 2 or more players."),
            footer(),
            color=BLURPLE,
        ), allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Rush(bot))
