import asyncio
import logging
from datetime import datetime, timezone

import discord
from discord import app_commands, ui
from discord.ext import commands

import config
import emoji_map
from emoji_map import get as E
from utils import files, heavy, vouch_card, vouch_template
from utils.checks import commands_channel
from utils.events import record
from utils.ui import BLURPLE, GREEN, RED, Card, divider, footer, reply_error

log = logging.getLogger(__name__)
_background: set[asyncio.Task] = set()


async def _fetch_user(interaction: discord.Interaction, user_id: int) -> discord.abc.User:
    return interaction.guild.get_member(user_id) or await interaction.client.fetch_user(user_id)


async def _avatar_bytes(user: discord.abc.User) -> bytes | None:
    try:
        return await user.display_avatar.replace(size=256, format="png").read()
    except discord.HTTPException:
        return None


async def card_inputs(interaction: discord.Interaction, vouch) -> dict:
    helper, reviewer = await asyncio.gather(
        _fetch_user(interaction, vouch["helper_id"]), _fetch_user(interaction, vouch["requester_id"])
    )
    helper_avatar, reviewer_avatar, game_art, logo, badge = await asyncio.gather(
        _avatar_bytes(helper),
        _avatar_bytes(reviewer),
        emoji_map.image(config.game_emoji_key(vouch["game"])),
        emoji_map.image("logo"),
        emoji_map.image("helper"),
    )
    db = interaction.client.db
    stats, rank = await asyncio.gather(db.helper_stats(vouch["helper_id"]), db.helper_rank(vouch["helper_id"]))
    code = vouch_card.verification_code(vouch["id"], vouch["ticket_id"], vouch["created_at"]) if vouch["id"] else None
    return {
        "vouch": vouch, "helper": helper, "reviewer": reviewer, "stats": stats, "rank": rank, "code": code,
        "created_at": datetime.fromtimestamp(vouch["created_at"], tz=timezone.utc),
        "images": {"avatar_customer": reviewer_avatar, "avatar_helper": helper_avatar, "game_art": game_art,
                   "logo": logo, "helper_badge": badge},
    }


def template_values(inputs: dict) -> dict:
    vouch, stats = inputs["vouch"], inputs["stats"]
    return {
        "customer": vouch_card._clean(inputs["reviewer"].display_name) or "Customer",
        "helper": vouch_card._clean(inputs["helper"].display_name) or "Helper",
        "game": config.GAMES.get(vouch["game"], vouch["game"]),
        "runs": vouch["runs"],
        "rating": vouch["rating"],
        "rating_label": vouch_card.RATING_LABELS.get(vouch["rating"], ""),
        "comment": vouch_card._clean(vouch["comment"] or ""),
        "vouch_id": f"{vouch['id']:04d}",
        "date": f"{inputs['created_at']:%d %b %Y}",
        "code": inputs["code"] or f"{config.BRAND_SHORT}-PREVIEW",
        "helper_vouches": stats["total"],
        "helper_average": f"{stats['average']:.2f}" if stats["average"] else "-",
        "helper_rank": f"#{inputs['rank']}" if inputs["rank"] else "-",
        "brand": config.BRAND_NAME,
    }


async def render_vouch(interaction: discord.Interaction, vouch, template: dict | None = None, fmt: str = "png") -> discord.File:
    inputs = await card_inputs(interaction, vouch)
    db = interaction.client.db
    template = template or await vouch_template.live(db)
    if template:
        values, assets = template_values(inputs), await vouch_template.assets_for(db, template)
        image = await heavy.run(lambda: vouch_template.render(template, values, inputs["images"], assets, fmt))
        return discord.File(image, filename=f"vouch.{fmt}")

    stats, images = inputs["stats"], inputs["images"]
    image = await heavy.run(lambda: vouch_card.render(
        vouch_id=vouch["id"],
        ticket_id=vouch["ticket_id"],
        rating=vouch["rating"],
        comment=vouch["comment"],
        game=config.GAMES.get(vouch["game"], vouch["game"]),
        runs=vouch["runs"],
        reviewer_name=inputs["reviewer"].display_name,
        reviewer_avatar=images["avatar_customer"],
        helper_name=inputs["helper"].display_name,
        helper_avatar=images["avatar_helper"],
        created_at=inputs["created_at"],
        helper_stats=vouch_card.HelperStats(stats["total"], stats["average"], inputs["rank"]),
        game_art=images["game_art"],
        logo=images["logo"],
        helper_badge=images["helper_badge"],
        code=inputs["code"],
    ))
    return discord.File(image, filename="vouch.png")


async def cache_card(bot, vouch_id: int, png: bytes) -> None:
    await files.put(files.card_path(vouch_id), await heavy.to_webp(png), "image/webp")
    await bot.db.mark_card_cached(vouch_id)


async def post_vouch(interaction: discord.Interaction, vouch_id: int) -> bool:
    channel = interaction.guild.get_channel(config.VOUCH_CHANNEL_ID)
    if channel is None:
        log.warning("VOUCH_CHANNEL_ID is not set or not found")
        return False

    vouch = await interaction.client.db.vouch(vouch_id)
    async with heavy.card_lock(vouch_id):
        file = await render_vouch(interaction, vouch)
        png = file.fp.getvalue()
        file.filename = f"vouch-{vouch_id:04d}.png"
        await channel.send(file=file)
        try:
            await cache_card(interaction.client, vouch_id, png)
        except Exception:
            log.warning("Could not cache the card of vouch #%s", vouch_id, exc_info=True)
    return True


class VouchModal(discord.ui.Modal):
    comment = discord.ui.TextInput(
        label="Your review (optional)",
        style=discord.TextStyle.paragraph,
        placeholder="Fast, friendly, would recommend!",
        max_length=300,
        required=False,
    )

    def __init__(self, ticket, rating: int):
        super().__init__(title=f"Vouch · {'★' * rating}{'☆' * (5 - rating)}")
        self.ticket = ticket
        self.rating = rating

    async def on_submit(self, interaction: discord.Interaction) -> None:
        comment = self.comment.value.strip() or None
        vouch_id = await interaction.client.db.add_vouch(
            self.ticket["id"], self.ticket["helper_id"], self.ticket["requester_id"], self.rating, comment
        )
        if vouch_id is None:
            return await reply_error(interaction, "You already vouched for this carry.")

        done = Card(
            ui.TextDisplay(
                f"### {E('vouch')} Vouched {E('star') * self.rating}\n"
                f"Thanks {interaction.user.mention}! This ticket can be closed now."
            ),
            footer(),
            color=BLURPLE,
        )
        if interaction.message:
            await interaction.response.edit_message(view=done)
        else:
            await interaction.response.send_message(view=done)
        task = asyncio.create_task(self._publish(interaction, vouch_id))
        _background.add(task)
        task.add_done_callback(_background.discard)

    async def _publish(self, interaction: discord.Interaction, vouch_id: int) -> None:
        try:
            await record(interaction.client, self.ticket, "vouched", interaction.user, rating=self.rating, vouch_id=vouch_id)
            if not await post_vouch(interaction, vouch_id):
                log.warning("Vouch #%s saved but not posted, the vouch channel isn't set up", vouch_id)
        except Exception:
            log.exception("Posting vouch #%s failed", vouch_id)


class RatingRow(ui.ActionRow):
    def __init__(self):
        super().__init__()
        for rating in range(1, 6):
            button = ui.Button(
                label=str(rating),
                emoji=E("star"),
                style=discord.ButtonStyle.primary if rating == 5 else discord.ButtonStyle.secondary,
                custom_id=f"vouch:rate:{rating}",
            )
            button.callback = self._handler(rating)
            self.add_item(button)

    @staticmethod
    def _handler(rating: int):
        async def callback(interaction: discord.Interaction) -> None:
            db = interaction.client.db
            ticket = await db.ticket_by_channel(interaction.channel_id)
            if not ticket or ticket["status"] != "COMPLETED":
                return await reply_error(interaction, "This ticket can't be vouched for.")
            if interaction.user.id != ticket["requester_id"]:
                return await reply_error(interaction, "Only the customer who requested this carry can vouch.")
            if await db.has_vouch(ticket["id"]):
                return await reply_error(interaction, "You already vouched for this carry.")
            await interaction.response.send_modal(VouchModal(ticket, rating))

        return callback


def vouch_prompt_view(ticket) -> Card:
    game = config.GAMES.get(ticket["game"], ticket["game"])
    return Card(
        ui.TextDisplay(
            f"## {E('vouch')} How was your carry?\n"
            f"<@{ticket['helper_id']}> finished your **{game}** carry. Tap a rating to leave a vouch."
        ),
        divider(),
        ui.TextDisplay(
            f"> {E('star')} Only <@{ticket['requester_id']}> can vouch, once per ticket.\n"
            f"> {E('close')} The ticket can only be closed after the vouch."
        ),
        RatingRow(),
        footer(),
        color=BLURPLE,
        above=f"<@{ticket['requester_id']}>",
    )


class VouchSystem(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_view(Card(RatingRow()))

    @app_commands.command(name="vouch_request", description="Helpers: ask the customer in this ticket for a vouch")
    @app_commands.guild_only()
    async def vouch_request(self, interaction: discord.Interaction) -> None:
        from utils.checks import is_admin
        db = self.bot.db
        ticket = await db.ticket_by_channel(interaction.channel_id)
        if ticket is None or ticket["closed_at"]:
            return await reply_error(interaction, "Use this inside an open carry ticket.")
        if interaction.user.id != ticket["helper_id"] and not is_admin(interaction.user):
            return await reply_error(interaction, "Only the helper who claimed this ticket can ask for the vouch.")
        if await db.has_vouch(ticket["id"]):
            return await reply_error(interaction, "The customer already vouched for this carry.")
        if ticket["status"] == "OPEN":
            return await reply_error(interaction, "Claim the ticket and do the carry first.")
        await interaction.response.defer()
        if ticket["status"] == "IN_PROGRESS":
            if not await db.finish_ticket(ticket["id"]):
                return await interaction.followup.send(view=Card(ui.TextDisplay("This ticket changed just now, try again."), color=RED), ephemeral=True)
            ticket = await db.ticket(ticket["id"])
            await record(self.bot, ticket, "finished", interaction.user)
        await interaction.followup.send(view=vouch_prompt_view(ticket), allowed_mentions=discord.AllowedMentions(users=True))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None or self.bot.user is None:
            return
        text = message.content.strip().lower()
        pinged = self.bot.user in message.mentions and message.reference is None
        prefix = text.startswith(("?vouch", "?carry", "!vouch", "!carry", "?help", "!help"))
        if not pinged and not prefix:
            return
        from cogs import ticket_system as ts
        if not pinged and message.channel.id not in ts._open_channels:
            return
        if pinged and not prefix and message.channel.id not in ts._open_channels:
            from utils import ai
            if config.CHAT_AI_ENABLED and ai.configured() and (not config.CHAT_AI_CHANNELS or message.channel.id in config.CHAT_AI_CHANNELS):
                return
        panel = f"<#{config.PANEL_CHANNEL_ID}>" if config.PANEL_CHANNEL_ID else "the carry panel"
        view = Card(
            ui.TextDisplay(
                f"### {E('vouch')} I only use slash commands\n"
                f"**Helpers:** when the carry is done, press **Finish** in the ticket or type `/vouch_request`. "
                f"The customer then gets the rating buttons to leave the vouch.\n"
                f"**Members:** open a ticket in {panel} to get a carry, and vouch with the buttons at the end.\n"
                f"Type `/` in the chat to see all my commands."
            ),
            color=BLURPLE,
        )
        try:
            await message.reply(view=view, mention_author=False)
        except discord.HTTPException:
            log.warning("Could not answer a help ping in #%s", getattr(message.channel, "name", "?"))

    @app_commands.command(name="vouchcard", description="View a vouch card: your latest one, or any vouch by ID")
    @app_commands.describe(vouch_id="Vouch number to show (defaults to your latest received vouch)")
    @app_commands.guild_only()
    @commands_channel()
    async def vouchcard(self, interaction: discord.Interaction, vouch_id: int | None = None) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        db = self.bot.db
        user = interaction.user

        if vouch_id is not None:
            vouch = await db.vouch(vouch_id)
            if vouch is None:
                return await reply_error(interaction, f"Vouch `#{vouch_id}` doesn't exist.")
            title = f"{E('vouch')} Vouch `#{vouch_id}`"
        else:
            vouch = await db.latest_vouch(user.id)
            title = f"{E('vouch')} Your latest vouch" if vouch else f"{E('vouch')} Vouch card preview"
        if vouch is None:
            vouch = {
                "id": 0, "ticket_id": 0, "rating": 5, "game": next(iter(config.GAMES)), "runs": 1,
                "helper_id": user.id, "requester_id": user.id, "created_at": int(discord.utils.utcnow().timestamp()),
                "comment": "This is a preview of how your vouch card looks. Real vouches show the customer's "
                           "avatar top left and yours bottom right.",
            }

        stats = await db.helper_stats(vouch["helper_id"])
        rating = f"{stats['average']:.2f} {E('star')}" if stats["average"] else "no ratings yet"
        view = Card(
            ui.TextDisplay(
                f"### {title}\n"
                f"<@{vouch['helper_id']}> · **{stats['total']}** vouches · {rating} · "
                f"**{stats['week']}** this week · **{stats['day']}** today"
            ),
            ui.MediaGallery(discord.MediaGalleryItem("attachment://vouch.png")),
            footer(),
        )
        await interaction.followup.send(view=view, file=await render_vouch(interaction, vouch), ephemeral=True)

    @app_commands.command(name="verify", description="Check whether a vouch card is genuine")
    @app_commands.describe(code=f"The code printed on the card, e.g. {config.BRAND_SHORT}-7F3A9C")
    @app_commands.guild_only()
    @commands_channel()
    async def verify(self, interaction: discord.Interaction, code: str) -> None:
        wanted = code.strip().upper().replace(" ", "")
        if not wanted.startswith(f"{config.BRAND_SHORT}-"):
            wanted = f"{config.BRAND_SHORT}-{wanted}"
        match = next(
            (row for row in await self.bot.db.vouch_keys()
             if vouch_card.verification_code(row["id"], row["ticket_id"], row["created_at"]) == wanted),
            None,
        )
        if match is None:
            view = Card(
                ui.TextDisplay(
                    f"### {E('cross')} Not genuine\n"
                    f"No vouch matches `{wanted}`. This card was not issued by {config.BRAND_NAME}."
                ),
                footer(),
                color=RED,
            )
            return await interaction.response.send_message(view=view, ephemeral=True)

        vouch = await self.bot.db.vouch(match["id"])
        view = Card(
            ui.TextDisplay(
                f"### {E('check')} Genuine vouch `#{vouch['id']:04d}`\n"
                f"`{wanted}` was issued by {config.BRAND_NAME}."
            ),
            divider(),
            ui.TextDisplay(
                f"> {E('helper')} **Helper** · <@{vouch['helper_id']}>\n"
                f"> {E('user')} **Customer** · <@{vouch['requester_id']}>\n"
                f"> {E('star')} **Rating** · {E('star') * vouch['rating']}\n"
                f"> {E(config.game_emoji_key(vouch['game']))} **Game** · {config.GAMES.get(vouch['game'], vouch['game'])}"
                f" · {vouch['runs']} runs · ticket `#{vouch['ticket_id']:04d}`\n"
                f"> {E('calendar')} **Date** · <t:{vouch['created_at']}:f>"
            ),
            footer(),
            color=GREEN,
        )
        await interaction.response.send_message(view=view, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(VouchSystem(bot))
