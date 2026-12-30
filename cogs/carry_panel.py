import discord
from discord import app_commands, ui
from discord.ext import commands

import config
import emoji_map
from cogs.helper_management import start_application
from cogs.ticket_system import CarryRequestModal, ticket_block_view
from emoji_map import get as E
from utils.checks import admin_only, is_admin
from utils.ui import Card, divider, footer, heading, reply_error, reply_success, reply_view

BANNER = config.ASSETS / "banner.png"


class GameRow(ui.ActionRow):
    def __init__(self, selections: dict[int, str]):
        super().__init__()
        self.selections = selections
        self.game.options = [
            discord.SelectOption(label=name, value=code, description=code, emoji=E(config.game_emoji_key(code)))
            for code, name in config.enabled_games().items()
        ]

    @ui.select(placeholder="Select a game for your carry ticket", custom_id="panel:game",
               options=[discord.SelectOption(label="-")])
    async def game(self, interaction: discord.Interaction, select: ui.Select) -> None:
        code = select.values[0]
        self.selections[interaction.user.id] = code
        info = config.GAME_INFO.get(code)
        await reply_success(
            interaction,
            f"{E(config.game_emoji_key(code))} **{config.GAMES[code]}** selected. "
            f"Now tap **Carry Request**, or **Booster Ticket** if you boost the server."
            + (f"\n\n**{E('info')} Before your carry**\n{info}" if info else ""),
        )


class ButtonRow(ui.ActionRow):
    def __init__(self, selections: dict[int, str]):
        super().__init__()
        self.selections = selections
        self.carry.emoji = E("carry")
        self.booster.emoji = E("booster")
        self.helper.emoji = E("helper")

    async def _request(self, interaction: discord.Interaction, booster: bool) -> None:
        game = self.selections.get(interaction.user.id)
        if game not in config.enabled_games():
            return await reply_error(interaction, "Pick a game from the dropdown first.")
        if blocked := await ticket_block_view(interaction, booster, game):
            return await reply_view(interaction, blocked)
        await interaction.response.send_modal(CarryRequestModal(game, booster))

    @ui.button(label="Carry Request", style=discord.ButtonStyle.success, custom_id="panel:carry")
    async def carry(self, interaction: discord.Interaction, button: ui.Button) -> None:
        await self._request(interaction, booster=False)

    @ui.button(label="Booster Ticket", style=discord.ButtonStyle.primary, custom_id="panel:booster")
    async def booster(self, interaction: discord.Interaction, button: ui.Button) -> None:
        if getattr(interaction.user, "premium_since", None) is None and not is_admin(interaction.user):
            return await reply_error(interaction, "Booster tickets are reserved for server boosters.")
        await self._request(interaction, booster=True)

    @ui.button(label="Become Helper", style=discord.ButtonStyle.secondary, custom_id="panel:helper")
    async def helper(self, interaction: discord.Interaction, button: ui.Button) -> None:
        await start_application(interaction)


def panel_view(selections: dict[int, str]) -> Card:
    logo = E("logo")
    games = "\n".join(
        f"> {E(config.game_emoji_key(code))} **{name}** · `{code}`" for code, name in config.enabled_games().items()
    )
    items: list[ui.Item] = []
    if BANNER.exists():
        items += [ui.MediaGallery(discord.MediaGalleryItem("attachment://banner.png"))]
    items += [
        ui.TextDisplay(
            f"## {logo} {config.BRAND_NAME} Carry Panel\n"
            f"> **Welcome to {config.BRAND_NAME} — where carries begin.** {logo}\n\n"
            f"Pick a game from the dropdown, then tap a button below to open your ticket."
        ),
        divider(),
        heading("How it works"),
        ui.TextDisplay(
            f"> {E('carry')} **Carry Request** — open a regular carry ticket\n"
            f"> {E('booster')} **Booster Ticket** — server boosters only (priority placement)\n"
            f"> {E('helper')} **Become Helper** — apply to join the helper team"
        ),
        divider(),
        heading("Supported Games"),
        ui.TextDisplay(games),
        divider(),
        ui.TextDisplay(
            f"*Boosters skip the message requirement. Midnight Loyalists only need {min(config.LOYALIST_MESSAGES, config.MESSAGE_COOLDOWN)} messages.*\n"
            f"*Please vouch your helper after a successful carry — it helps them climb the leaderboard.*\n"
            f"-# Regular tickets need {config.MESSAGE_COOLDOWN} messages in the server between tickets."
        ),
        divider(large=True),
        GameRow(selections),
        ButtonRow(selections),
        footer(),
    ]
    return Card(*items)


class CarryPanel(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.selections: dict[int, str] = {}

    async def cog_load(self) -> None:
        self.bot.add_view(Card(GameRow(self.selections), ButtonRow(self.selections)))

    @app_commands.command(name="panel", description="Post the carry service panel in this channel")
    @app_commands.guild_only()
    @admin_only()
    async def panel(self, interaction: discord.Interaction) -> None:
        files = [discord.File(BANNER, filename="banner.png")] if BANNER.exists() else []
        await interaction.channel.send(view=panel_view(self.selections), files=files)
        await reply_success(interaction, "Carry panel posted.")

    @app_commands.command(name="emojis", description="Show which custom emojis the bot resolved")
    @app_commands.guild_only()
    @admin_only()
    async def emojis(self, interaction: discord.Interaction) -> None:
        found = [f"{E(key)} `{key}`" for key in emoji_map.EMOJIS if emoji_map.is_custom(key)]
        missing = [f"`{key}` → `{custom}`" for key, (custom, _) in emoji_map.EMOJIS.items() if not emoji_map.is_custom(key)]
        view = Card(
            ui.TextDisplay(
                f"## {E('info')} Emojis\n"
                f"-# The bot can use **{len(self.bot.emojis)}** emojis from **{len(self.bot.guilds)}** servers "
                f"plus its application emojis."
            ),
            divider(),
            ui.TextDisplay(f"**Custom ({len(found)})**\n{' '.join(found) or '*none*'}"),
            ui.TextDisplay(f"**Unicode fallback ({len(missing)})**\n{', '.join(missing) or '*none*'}"[:3000]),
            footer(),
        )
        await interaction.response.send_message(view=view, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(CarryPanel(bot))
