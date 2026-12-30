import discord
from discord import app_commands, ui
from discord.ext import commands

import config
from cogs import ticket_system as ts
from emoji_map import get as E
from utils.checks import admin_only, commands_channel
from utils.ui import GREEN, Card, divider, footer, reply_error, reply_success

GAME_CHOICES = [app_commands.Choice(name=name, value=code) for code, name in config.GAMES.items()]


async def import_vouches(bot, helper: discord.abc.User, amount: int, rating: int, game: str | None,
                         note: str | None, actor: discord.abc.User) -> dict:
    import_id = await bot.db.add_imported_vouches(helper.id, amount, rating, game, note, actor.id)
    await bot.db.audit(actor.id, "vouch.imported", f"<@{helper.id}>",
                       {"import_id": import_id, "amount": amount, "rating": rating, "game": game, "note": note})
    return {"id": import_id, **await bot.db.helper_stats(helper.id)}


class AdminTools(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="vouch_add", description="Add old vouches to a helper (from a previous bot)")
    @app_commands.describe(helper="The helper who earned the vouches", amount="How many vouches (1-100)",
                           rating="Star rating for these vouches (default 5)", game="Game they were for (optional)",
                           note="Where they come from, e.g. 'old bot' (optional)")
    @app_commands.choices(game=GAME_CHOICES)
    @app_commands.guild_only()
    @admin_only()
    async def vouch_add(self, interaction: discord.Interaction, helper: discord.Member,
                        amount: app_commands.Range[int, 1, 100], rating: app_commands.Range[int, 1, 5] = 5,
                        game: app_commands.Choice[str] | None = None, note: app_commands.Range[str, 1, 200] | None = None) -> None:
        if helper.bot:
            return await reply_error(interaction, "Bots can't receive vouches.")
        stats = await import_vouches(self.bot, helper, amount, rating, game.value if game else None, note, interaction.user)
        view = Card(
            ui.TextDisplay(f"### {E('vouch')} {amount} vouches added\n{helper.mention} received **{amount}** imported vouches "
                           f"({E('star') * rating})."),
            divider(),
            ui.TextDisplay(f"> {E('trophy')} **Total** · {stats['total']} vouches ({stats['imported']} imported)\n"
                           f"> {E('star')} **Average** · {stats['average']:.2f}\n"
                           f"> {E('info')} Import `#{stats['id']}` · remove it with `/vouch_import_remove` or in the dashboard"),
            footer(),
            color=GREEN,
        )
        await interaction.response.send_message(view=view, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="vouch_imports", description="List the imported vouches of a helper")
    @app_commands.describe(helper="The helper to look up")
    @app_commands.guild_only()
    @admin_only()
    async def vouch_imports(self, interaction: discord.Interaction, helper: discord.Member) -> None:
        rows = await self.bot.db.imported_vouches(helper.id)
        if not rows:
            return await reply_error(interaction, f"{helper.mention} has no imported vouches.")
        lines = [f"`#{r['id']}` · **{r['amount']}** × {r['rating']}{E('star')}"
                 f"{f' · {config.GAMES.get(r['game'], r['game'])}' if r['game'] else ''}"
                 f"{f' · {r['note']}' if r['note'] else ''} · <t:{r['created_at']}:d>" for r in rows[:25]]
        view = Card(
            ui.TextDisplay(f"### {E('vouch')} Imported vouches\n{helper.mention} · **{sum(r['amount'] for r in rows)}** in total"),
            divider(),
            ui.TextDisplay("\n".join(lines)),
            footer(),
        )
        await interaction.response.send_message(view=view, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="vouch_import_remove", description="Remove an import of old vouches")
    @app_commands.describe(import_id="The import number shown by /vouch_imports")
    @app_commands.guild_only()
    @admin_only()
    async def vouch_import_remove(self, interaction: discord.Interaction, import_id: int) -> None:
        row = await self.bot.db.delete_imported_vouches(import_id)
        if row is None:
            return await reply_error(interaction, f"Import `#{import_id}` doesn't exist.")
        await self.bot.db.audit(interaction.user.id, "vouch.import_removed", f"<@{row['helper_id']}>",
                                {"import_id": import_id, "amount": row["amount"]})
        await reply_success(interaction, f"Removed import `#{import_id}` ({row['amount']} vouches) from <@{row['helper_id']}>.")

    @app_commands.command(name="vouch_repost", description="Post a vouch card to the vouch channel again")
    @app_commands.describe(vouch_id="The vouch number")
    @app_commands.guild_only()
    @admin_only()
    async def vouch_repost(self, interaction: discord.Interaction, vouch_id: int) -> None:
        from cogs.vouch_system import post_vouch
        if await self.bot.db.vouch(vouch_id) is None:
            return await reply_error(interaction, f"Vouch `#{vouch_id}` doesn't exist.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        if not await post_vouch(interaction, vouch_id):
            return await reply_error(interaction, "The vouch channel isn't set up.")
        await reply_success(interaction, f"Vouch `#{vouch_id}` was posted in <#{config.VOUCH_CHANNEL_ID}>.")

    @app_commands.command(name="vouch_move", description="Give a vouch to the helper who really did the carry")
    @app_commands.describe(vouch_id="The vouch number", helper="The helper who did the carry", repost="Post the corrected card in the vouch channel")
    @app_commands.guild_only()
    @admin_only()
    async def vouch_move(self, interaction: discord.Interaction, vouch_id: int, helper: discord.Member, repost: bool = True) -> None:
        from cogs.vouch_system import post_vouch
        vouch = await self.bot.db.vouch(vouch_id)
        if vouch is None:
            return await reply_error(interaction, f"Vouch `#{vouch_id}` doesn't exist.")
        if helper.bot or helper.id == vouch["requester_id"]:
            return await reply_error(interaction, "Pick the helper who did the carry, not the customer or a bot.")
        if helper.id == vouch["helper_id"]:
            return await reply_error(interaction, f"Vouch `#{vouch_id}` already belongs to {helper.mention}.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        previous = await self.bot.db.move_vouch(vouch_id, helper.id)
        await self.bot.db.audit(interaction.user.id, "vouch.moved", f"Vouch #{vouch_id}",
                                {"from": str(previous), "to": str(helper.id), "ticket_id": vouch["ticket_id"]})
        posted = repost and await post_vouch(interaction, vouch_id)
        await reply_success(
            interaction,
            f"Vouch `#{vouch_id}` now belongs to {helper.mention} instead of <@{previous}>, and so does ticket `#{vouch['ticket_id']:04d}`."
            + (f" The corrected card is in <#{config.VOUCH_CHANNEL_ID}>, you can delete the old one there." if posted else ""),
        )

    @app_commands.command(name="cooldown_reset", description="Let a user open their next ticket right away")
    @app_commands.describe(user="The user whose message requirement should be skipped")
    @app_commands.guild_only()
    @admin_only()
    async def cooldown_reset(self, interaction: discord.Interaction, user: discord.Member) -> None:
        await self.bot.db.execute(
            "INSERT INTO message_counts (user_id, count) VALUES (?, ?) ON CONFLICT (user_id) DO UPDATE SET count = EXCLUDED.count",
            user.id, config.MESSAGE_COOLDOWN)
        ts._pending_messages.pop(user.id, None)
        await self.bot.db.audit(interaction.user.id, "user.cooldown_reset", f"<@{user.id}>", {"via": "command"})
        await reply_success(interaction, f"{user.mention} can open a new ticket now.")

    @app_commands.command(name="queue", description="See how many carries are waiting for each game")
    @app_commands.guild_only()
    @commands_channel()
    async def queue(self, interaction: discord.Interaction) -> None:
        from web.api import _game_online_helpers
        queues = await self.bot.db.open_queues()
        lines = []
        for code, name in config.enabled_games().items():
            waiting = len(queues.get(code, []))
            online = _game_online_helpers(self.bot, code)
            from utils import extras
            eta = await extras.estimate_wait(self.bot.db, code, waiting + 1)
            wait = f" · next wait {extras.human_wait(eta)}" if eta else ""
            lines.append(f"> {E(config.game_emoji_key(code))} **{name}** · {waiting} waiting · {online} helpers online{wait}")
        total = sum(len(rows) for rows in queues.values())
        view = Card(
            ui.TextDisplay(f"### {E('ticket')} Carry queue\n**{total}** carries waiting right now"),
            divider(),
            ui.TextDisplay("\n".join(lines)),
            footer(),
        )
        await interaction.response.send_message(view=view, ephemeral=True)

    @app_commands.command(name="dashboard", description="Open the Midnight dashboard")
    @app_commands.guild_only()
    async def dashboard(self, interaction: discord.Interaction) -> None:
        if not config.DASHBOARD_URL:
            return await reply_error(interaction, "The dashboard isn't set up yet.")
        view = Card(
            ui.TextDisplay(f"### {E('logo')} Midnight dashboard\nTop helpers, your carries and your progress to the next ticket. "
                           "Log in with Discord."),
            ui.ActionRow(ui.Button(label="Open dashboard", url=config.DASHBOARD_URL, emoji=E("open"))),
            footer(),
        )
        await interaction.response.send_message(view=view, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AdminTools(bot))
