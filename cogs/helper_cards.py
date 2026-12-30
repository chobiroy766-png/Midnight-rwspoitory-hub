import io
import logging

import discord
from discord import app_commands, ui
from discord.ext import commands

import config
from emoji_map import get as E
from utils import carrier_levels as CL
from utils import helper_cards as H
from utils.checks import helper_games, is_admin
from utils.ui import BLURPLE, Card, divider, footer, reply_error, reply_success

log = logging.getLogger(__name__)

HOURS = [app_commands.Choice(name=f"{h:02d}:00", value=h) for h in range(24)]


def game_label(code: str) -> str:
    return f"{E(config.game_emoji_key(code))} {config.GAMES.get(code, code)}"


def hours_line(row, on_duty: bool) -> str:
    if row is None:
        return f"{E('clock')} **Hours** · not set yet" + (" · 🟢 **on duty now**" if on_duty else "")
    w = H.window(row)
    if w["start"] is None:
        return f"{E('clock')} **Hours** · {w['days']}, {w['region']}"
    when = f"<t:{w['start']}:t> to <t:{w['end']}:t>"
    state = "🟢 **on duty now**" if on_duty else ("usually around right now" if w["now"] else f"next time <t:{w['start']}:R>")
    return f"{E('clock')} **Helps {w['days']}** · {when} your time ({w['region']}) · {state}"


async def build_card(bot, member: discord.Member, game: str | None, compact: bool = False) -> tuple[Card, list[discord.File]]:
    from utils.community import on_duty
    db = bot.db
    stats = await db.helper_stats(member.id)
    games = helper_games(member)
    pics = await H.team_games(db, member.id)
    game = game if game in pics else (next((g for g in games if g in pics), None) or (pics[0] if pics else None))
    hours = await H.hours(db, member.id)
    duty = on_duty(member.id)
    avg = stats["average"]
    rating = f"{H.stars(avg)} **{avg:.1f}** / 5 from **{stats['total']}** vouches" if avg else f"{H.stars(None)} no vouches yet"
    rank = CL.tier_for(stats["carries"])
    level = f" · {rank['name']} carrier" if config.CARRIER_LEVELS_ENABLED and rank["ranked"] else ""

    head = f"## {E('helper')} {member.display_name}" if not compact else f"### {E('helper')} Your helper: {member.display_name}"
    items: list[ui.Item] = [
        ui.Section(
            ui.TextDisplay(f"{head}\n{member.mention}{level}"),
            ui.TextDisplay(f"{rating}\n{E('carry')} **{stats['carries']}** carries done"),
            accessory=ui.Thumbnail(member.display_avatar.url),
        ),
        divider(),
        ui.TextDisplay(hours_line(hours, duty)
                       + (f"\n{E('game')} **Helps in** · {' · '.join(game_label(g) for g in games)}" if games and not compact else "")),
    ]
    files: list[discord.File] = []
    if game:
        row = await H.team(db, member.id, game)
        files.append(discord.File(fp=io.BytesIO(row["image"]), filename=f"team_{game.lower()}.jpg"))
        items += [divider(), ui.TextDisplay(f"**{E('star')} Team for {config.GAMES.get(game, game)}**" + (f"\n> {row['note']}" if row["note"] else "")),
                  ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{files[0].filename}"))]
    if not compact:
        comments = await H.latest_comments(db, member.id)
        if comments:
            lines = [f"> {H.stars(c['rating'])} “{c['comment'][:140]}” · <t:{c['created_at']}:R>" for c in comments]
            items += [divider(), ui.TextDisplay(f"**{E('vouch')} Latest vouches**\n" + "\n".join(lines))]
        if len(pics) > 1:
            items.append(ui.ActionRow(TeamPick(member.id, pics, game)))
    items.append(footer())
    return Card(*items, color=BLURPLE), files


class TeamPick(ui.DynamicItem[ui.Select], template=r"hc:(?P<uid>\d+)"):
    def __init__(self, user_id: int, games: list[str] | None = None, current: str | None = None):
        games = games or list(config.GAMES)
        super().__init__(ui.Select(
            custom_id=f"hc:{user_id}", placeholder="See the team for another game",
            options=[discord.SelectOption(label=config.GAMES.get(g, g)[:100], value=g, default=g == current) for g in games[:25]],
        ))
        self.user_id = user_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["uid"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        member = interaction.guild.get_member(self.user_id) if interaction.guild else None
        if member is None:
            return await reply_error(interaction, "That helper isn't on the server anymore.")
        card, files = await build_card(interaction.client, member, self.item.values[0])
        await interaction.response.edit_message(view=card, attachments=files, allowed_mentions=discord.AllowedMentions.none())


def is_helper(member: discord.abc.User) -> bool:
    return bool(helper_games(member)) or is_admin(member)


class HelperCards(commands.Cog):
    mycard = app_commands.Group(name="mycard", description="Helpers: what customers see on your /view card", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self) -> None:
        await H.setup(self.bot.db)
        self.bot.add_dynamic_items(TeamPick)

    async def cog_unload(self) -> None:
        self.bot.remove_dynamic_items(TeamPick)

    @app_commands.command(name="view", description="See a helper: rating, vouches, when they help and their team")
    @app_commands.describe(helper="The helper you want to see", game="Show their team for this game")
    @app_commands.guild_only()
    async def view(self, interaction: discord.Interaction, helper: discord.Member, game: str | None = None) -> None:
        row = await self.bot.db.helper(helper.id)
        if helper.bot or not (helper_games(helper) or (row and row["status"] == "APPROVED")):
            return await reply_error(interaction, f"{helper.mention} isn't a helper.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        card, files = await build_card(self.bot, helper, game.upper() if game else None)
        await interaction.followup.send(view=card, files=files, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @view.autocomplete("game")
    async def view_game(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        member = getattr(interaction.namespace, "helper", None)
        codes = await H.team_games(self.bot.db, member.id) if member else list(config.GAMES)
        return [app_commands.Choice(name=config.GAMES.get(c, c), value=c) for c in codes
                if current.lower() in config.GAMES.get(c, c).lower() or current.upper() in c][:25]

    async def games_for(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        codes = helper_games(interaction.user) or (list(config.GAMES) if is_admin(interaction.user) else [])
        return [app_commands.Choice(name=config.GAMES.get(c, c), value=c) for c in codes
                if current.lower() in config.GAMES.get(c, c).lower() or current.upper() in c][:25]

    @mycard.command(name="team", description="Upload a picture of the team you use for a game")
    @app_commands.describe(game="The game this team is for", picture="A screenshot of your team", note="Optional, e.g. 'can solo Act 3'")
    async def team(self, interaction: discord.Interaction, game: str, picture: discord.Attachment, note: app_commands.Range[str, 0, 120] | None = None) -> None:
        game = game.upper()
        if not is_helper(interaction.user):
            return await reply_error(interaction, "Only helpers can set up a card.")
        if game not in config.GAMES or (game not in helper_games(interaction.user) and not is_admin(interaction.user)):
            return await reply_error(interaction, "Pick one of the games you help in.")
        if not (picture.content_type or "").startswith("image/") or picture.size > 10_000_000:
            return await reply_error(interaction, "That has to be a picture (PNG or JPG) under 10 MB.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            data = await H.shrink(await picture.read())
        except Exception:
            return await interaction.followup.send("I couldn't read that picture. Try a normal screenshot.", ephemeral=True)
        await H.save_team(self.bot.db, interaction.user.id, game, data, (note or "").strip() or None)
        card, files = await build_card(self.bot, interaction.user, game)
        await interaction.followup.send(f"{E('check')} Saved. This is what customers see with `/view`:", ephemeral=True)
        await interaction.followup.send(view=card, files=files, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @team.autocomplete("game")
    async def team_game(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        return await self.games_for(interaction, current)

    @mycard.command(name="hours", description="Set when you usually help, customers see it in their own time")
    @app_commands.describe(region="Your time zone", start="When you usually start (your time)", end="When you usually stop (your time)", days="Which days")
    @app_commands.choices(region=[app_commands.Choice(name=f"{label} ({zone.split('/')[-1].replace('_', ' ')})", value=zone) for zone, label in H.ZONES.items()],
                          start=HOURS, end=HOURS,
                          days=[app_commands.Choice(name=v.capitalize(), value=k) for k, v in H.DAYS.items()])
    async def hours(self, interaction: discord.Interaction, region: app_commands.Choice[str], start: app_commands.Choice[int],
                    end: app_commands.Choice[int], days: app_commands.Choice[str] | None = None) -> None:
        if not is_helper(interaction.user):
            return await reply_error(interaction, "Only helpers can set up a card.")
        if start.value == end.value:
            return await reply_error(interaction, "Start and end can't be the same hour.")
        await H.save_hours(self.bot.db, interaction.user.id, region.value, start.value, end.value, days.value if days else "daily")
        w = H.window(await H.hours(self.bot.db, interaction.user.id))
        await reply_success(interaction, f"Saved. Customers now see: helps {w['days']} <t:{w['start']}:t> to <t:{w['end']}:t> in their own time ({w['region']}).")

    @mycard.command(name="remove", description="Remove your team picture for a game, or your hours")
    @app_commands.describe(what="A game, or 'hours'")
    async def remove(self, interaction: discord.Interaction, what: str) -> None:
        if what.lower() == "hours":
            done = await H.clear_hours(self.bot.db, interaction.user.id)
        else:
            done = await H.remove_team(self.bot.db, interaction.user.id, what.upper())
        if not done:
            return await reply_error(interaction, "There was nothing to remove.")
        await reply_success(interaction, "Removed.")

    @remove.autocomplete("what")
    async def remove_what(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        options = [app_commands.Choice(name="My hours", value="hours")] + [
            app_commands.Choice(name=f"Team: {config.GAMES.get(g, g)}", value=g) for g in await H.team_games(self.bot.db, interaction.user.id)]
        return [o for o in options if current.lower() in o.name.lower()][:25]

    @commands.Cog.listener()
    async def on_ticket_event(self, event: dict) -> None:
        if event["type"] not in ("claimed", "transferred") or not config.HELPER_CARDS_ON_CLAIM:
            return
        try:
            ticket = await self.bot.db.ticket(event["ticket_id"])
            if ticket is None or not ticket["helper_id"]:
                return
            channel = self.bot.get_channel(ticket["channel_id"])
            member = channel.guild.get_member(ticket["helper_id"]) if channel else None
            if member is None:
                return
            if not await H.team(self.bot.db, member.id, ticket["game"]) and not await H.hours(self.bot.db, member.id):
                return
            card, files = await build_card(self.bot, member, ticket["game"], compact=True)
            await channel.send(view=card, files=files, allowed_mentions=discord.AllowedMentions.none())
        except Exception:
            log.exception("Helper card on claim failed")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(HelperCards(bot))
