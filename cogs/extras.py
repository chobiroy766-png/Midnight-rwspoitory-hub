import asyncio
import logging
import time

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

import config
from cogs import ticket_system as ts
from emoji_map import get as E
from utils import extras
from utils.checks import admin_only, commands_channel, is_helper
from utils.ui import BLURPLE, Card, divider, footer, progress_bar, reply_error, reply_success

log = logging.getLogger(__name__)

GAME_CHOICES = [app_commands.Choice(name=name, value=code) for code, name in config.GAMES.items()]


class Extras(commands.Cog):
    favorite = app_commands.Group(name="favorite", description="Your favorite helper", guild_only=True)
    raffle = app_commands.Group(name="raffle", description="The monthly vouch raffle", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self) -> None:
        if getattr(self.bot.db, "pool", None) is not None:
            await extras.setup(self.bot.db)
        else:
            asyncio.get_running_loop().create_task(self._setup_later())
        self.monthly.start()

    async def _setup_later(self) -> None:
        await self.bot.wait_until_ready()
        await extras.setup(self.bot.db)

    async def cog_unload(self) -> None:
        self.monthly.cancel()

    @app_commands.command(name="profile", description="Your Midnight profile: level, carries and more")
    @app_commands.describe(user="Look at someone else (optional)")
    @app_commands.guild_only()
    @commands_channel()
    async def profile(self, interaction: discord.Interaction, user: discord.Member | None = None) -> None:
        member = user or interaction.user
        db = self.bot.db
        level, favorite, given, round_row = await asyncio.gather(
            extras.loyalty(db, member.id), extras.favorite_of(db, member.id),
            db.fetch_one("SELECT COUNT(*) AS n FROM vouches WHERE requester_id = ?", member.id), extras.current_round(db))
        entries = await db.fetch_one("SELECT COUNT(*) AS n FROM vouches WHERE requester_id = ? AND created_at >= ?",
                                     member.id, round_row["started_at"])
        if level["next"]:
            done = level["carries"]
            goal = level["next_at"]
            progress = f"{progress_bar(done, goal)}  **{done}** / {goal} carries to **{level['next']}**"
        else:
            progress = f"{E('trophy')} Highest level reached"
        lines = [
            f"> {E('carry')} **Carries** · {level['carries']}",
            f"> {E('vouch')} **Vouches given** · {given['n']}",
            f"> {E('star')} **Raffle entries this round** · {entries['n']}",
            f"> {E('helper')} **Favorite helper** · {f'<@{favorite}>' if favorite else 'not set (use /favorite set)'}",
        ]
        from utils import fun as FN
        streak, words, badges = await asyncio.gather(FN.daily_stats(db, member.id), FN.word_stats(db, member.id), FN.achievements(db, member.id))
        unlocked = [b for b in badges if b["unlocked"]]
        from utils import carrier_levels as CL
        if config.CARRIER_LEVELS_ENABLED and (done := await CL.carries_of(db, member.id)):
            rank = CL.tier_for(done)
            step = f", {rank['next_at'] - done} more to **{rank['next']}**" if rank["next"] else ""
            lines.append(f"> {E('helper')} **Carrier level** · {rank['name'] if rank['ranked'] else 'Unranked'} ({done} carries done{step})")
        if config.DAILY_ENABLED:
            lines.append(f"> 🔥 **Daily streak** · {streak['streak']} (best {streak['best']})")
        if config.WORD_GAME and words["words"]:
            lines.append(f"> {E('star')} **Word game** · {words['points']} pts, {words['wins']} wins" + (f", best *{words['best_word']}*" if words["best_word"] else ""))
        if config.ACHIEVEMENTS_ENABLED:
            lines.append(f"> 🏅 **Achievements** · {len(unlocked)}/{len(badges)}" + (f" ({', '.join(b['name'] for b in unlocked[:4])}{'…' if len(unlocked) > 4 else ''})" if unlocked else ""))
        if config.ROBLOX_ENABLED:
            from utils import service
            linked = await service.roblox_of(db, member.id)
            lines.append(f"> {E('game')} **Roblox** · " + (f"[{linked['username']}]({linked['profile_url']})" if linked else "not linked (use /roblox set)"))
        if member.id == interaction.user.id:
            from utils.checks import message_requirement
            needed = await ts.messages_needed(db, member.id, message_requirement(member))
            lines.append(f"> {E('clock')} **Next ticket** · {'ready' if not needed else f'{needed} more messages'}")
        view = Card(
            ui.Section(ui.TextDisplay(f"## {member.display_name}\n**{level['name']}** member"), accessory=ui.Thumbnail(member.display_avatar.url)),
            ui.TextDisplay(progress),
            divider(),
            ui.TextDisplay("\n".join(lines)),
            footer(),
            color=int(level["color"].lstrip("#"), 16),
        )
        await interaction.response.send_message(view=view, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @favorite.command(name="set", description="Pick your favorite helper, they get pinged when you open a ticket")
    @app_commands.describe(helper="The helper you like the most")
    @commands_channel()
    async def favorite_set(self, interaction: discord.Interaction, helper: discord.Member) -> None:
        if not config.FAVORITE_ENABLED:
            return await reply_error(interaction, "Favorite helpers are turned off right now.")
        if helper.id == interaction.user.id:
            return await reply_error(interaction, "You can't pick yourself.")
        if not is_helper(helper):
            return await reply_error(interaction, f"{helper.mention} isn't a helper.")
        await extras.set_favorite(self.bot.db, interaction.user.id, helper.id)
        await reply_success(interaction, f"{helper.mention} is your favorite helper now. They get pinged when you open a ticket "
                                         f"for one of their games and they're on duty.")

    @favorite.command(name="clear", description="Remove your favorite helper")
    @commands_channel()
    async def favorite_clear(self, interaction: discord.Interaction) -> None:
        await extras.set_favorite(self.bot.db, interaction.user.id, None)
        await reply_success(interaction, "Favorite helper removed.")

    @app_commands.command(name="notify", description="Get a DM when a helper for a game goes on duty")
    @app_commands.describe(game="The game you're waiting for")
    @app_commands.choices(game=GAME_CHOICES)
    @app_commands.guild_only()
    @commands_channel()
    async def notify(self, interaction: discord.Interaction, game: app_commands.Choice[str]) -> None:
        if not config.NOTIFY_ENABLED:
            return await reply_error(interaction, "Helper alerts are turned off right now.")
        subs = await extras.subscriptions(self.bot.db, interaction.user.id)
        on = game.value not in subs
        await extras.set_subscription(self.bot.db, interaction.user.id, game.value, on)
        if on:
            await reply_success(interaction, f"Got it. You'll get a DM as soon as a **{game.name}** helper goes on duty. "
                                             f"Use the command again to cancel.")
        else:
            await reply_success(interaction, f"You won't get a DM for **{game.name}** anymore.")

    @raffle.command(name="info", description="See the current vouch raffle and your entries")
    async def raffle_info(self, interaction: discord.Interaction) -> None:
        if not config.RAFFLE_ENABLED:
            return await reply_error(interaction, "There's no raffle running right now.")
        round_row = await extras.current_round(self.bot.db)
        entries = await extras.raffle_entries(self.bot.db, round_row)
        mine = next((r["entries"] for r in entries if r["user_id"] == interaction.user.id), 0)
        total = sum(r["entries"] for r in entries)
        prize = round_row["prize"] or config.RAFFLE_PRIZE
        chance = f" · about **{mine * 100 / total:.0f}%** chance" if mine and total else ""
        view = Card(
            ui.TextDisplay(f"## {E('star')} Vouch raffle\nEvery vouch you leave is one entry. Admins draw a winner every month."
                           + (f"\nPrize: **{prize}**" if prize else "")),
            divider(),
            ui.TextDisplay(f"> {E('vouch')} **Your entries** · {mine}{chance}\n"
                           f"> {E('user')} **Total** · {total} entries from {len(entries)} members\n"
                           f"> {E('calendar')} **Round started** · <t:{round_row['started_at']}:D>"),
            footer(),
            color=BLURPLE,
        )
        await interaction.response.send_message(view=view, ephemeral=True)

    @raffle.command(name="draw", description="Admins: draw the winner and start a new round")
    @app_commands.describe(channel="Where to announce the winner (default: this channel)")
    @admin_only()
    async def raffle_draw(self, interaction: discord.Interaction, channel: discord.TextChannel | None = None) -> None:
        try:
            result = await extras.draw_raffle(self.bot, interaction.user.id)
        except ValueError as exc:
            return await reply_error(interaction, str(exc))
        target = channel or interaction.channel
        await target.send(view=extras.raffle_winner_card(result), allowed_mentions=discord.AllowedMentions(users=True))
        await reply_success(interaction, f"Winner: <@{result['winner_id']}> ({result['entries']} entries). A new round started.")

    @raffle.command(name="prize", description="Admins: set the prize for the raffle")
    @app_commands.describe(prize="e.g. 1 free carry, Nitro, Robux …")
    @admin_only()
    async def raffle_prize(self, interaction: discord.Interaction, prize: app_commands.Range[str, 1, 120]) -> None:
        round_row = await extras.current_round(self.bot.db)
        await self.bot.db.execute("UPDATE raffle_rounds SET prize = ? WHERE id = ?", prize, round_row["id"])
        await reply_success(interaction, f"The prize for this round is now **{prize}**.")

    @app_commands.command(name="helper_of_month", description="Admins: post last month's helper of the month now")
    @app_commands.guild_only()
    @admin_only()
    async def helper_of_month(self, interaction: discord.Interaction) -> None:
        channel = self.bot.get_channel(config.REPORT_CHANNEL_ID) if config.REPORT_CHANNEL_ID else interaction.channel
        await interaction.response.defer(ephemeral=True, thinking=True)
        result = await extras.post_helper_of_month(self.bot, channel, force=True)
        if result is None:
            return await reply_error(interaction, "Nobody got a vouch last month.")
        await reply_success(interaction, f"Posted in {channel.mention}: <@{result['helper_id']}> with {result['vouches']} vouches.")

    @tasks.loop(hours=1)
    async def monthly(self) -> None:
        try:
            if not (config.HOTM_ENABLED and config.REPORT_CHANNEL_ID):
                return
            t = time.gmtime()
            if t.tm_mday != 1 or t.tm_hour < config.HOTM_HOUR:
                return
            channel = self.bot.get_channel(config.REPORT_CHANNEL_ID)
            if channel is not None:
                await extras.post_helper_of_month(self.bot, channel)
        except Exception:
            log.exception("Helper of the month failed")

    @monthly.before_loop
    async def _ready(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Extras(bot))

