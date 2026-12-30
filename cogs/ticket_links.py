import logging

import discord
from discord import ui

import config
from discord.ext import commands, tasks

from emoji_map import get as E
from utils import ticket_links as L
from utils.checks import is_admin
from utils.events import record
from utils.ui import GREEN, YELLOW, Card, notice, reply_error

log = logging.getLogger(__name__)

ACTIVE = ("OPEN", "IN_PROGRESS", "COMPLETED")


def can_add(user: discord.abc.User, ticket) -> bool:
    return user.id in (ticket["requester_id"], ticket["helper_id"]) or is_admin(user)


def can_see(user: discord.abc.User, ticket, saved: dict) -> bool:
    return user.id in (ticket["requester_id"], ticket["helper_id"], saved["set_by"]) or is_admin(user)


def other_side(ticket, by: int) -> str:
    if by == ticket["requester_id"]:
        return f"<@{ticket['helper_id']}>" if ticket["helper_id"] else "your helper"
    return f"<@{ticket['requester_id']}>"


def word(game: str) -> str:
    return "code" if L.uses_code(game) else "link"


def link_row(game: str = "") -> ui.ActionRow:
    return ui.ActionRow(LinkButton("add", word(game)), LinkButton("show", word(game)))


def saved_notice(ticket, by: int, replaced: bool, from_chat: bool, value: str) -> Card:
    kind = "link" if L.is_link(value) else "code"
    head = f"### {E('tl_lock')} Server {kind} {'updated' if replaced else 'saved'}"
    hidden = "I removed it from the chat and saved it privately. " if from_chat else ""
    return Card(
        ui.TextDisplay(f"{head}\n{hidden}<@{by}> added the private server {kind}. {other_side(ticket, by)}, tap **Show {kind}** "
                       f"to see it. Only the two of you can open it, and it's deleted when the ticket closes."),
        ui.ActionRow(LinkButton("show", kind)),
        color=GREEN,
    )


async def store(bot, channel, ticket, user: discord.abc.User, link: str, from_chat: bool = False) -> None:
    replaced = await L.save(bot.db, ticket["id"], link, user.id)
    await record(bot, ticket, "link_set", user, replaced=replaced, via="chat" if from_chat else "button",
                 kind="link" if L.is_link(link) else "code")
    await channel.send(view=saved_notice(ticket, user.id, replaced, from_chat, link),
                       allowed_mentions=discord.AllowedMentions(users=[discord.Object(ticket["requester_id"])]
                                                               + ([discord.Object(ticket["helper_id"])] if ticket["helper_id"] else [])))


async def _ticket(interaction: discord.Interaction):
    ticket = await interaction.client.db.ticket_by_channel(interaction.channel_id)
    if ticket is None or ticket["closed_at"] or ticket["status"] not in ACTIVE:
        await reply_error(interaction, "This ticket is closed or no longer exists.")
        return None
    return ticket


class LinkModal(ui.Modal):
    def __init__(self, ticket_id: int, game: str):
        code = L.uses_code(game)
        super().__init__(title="Add the private server code" if code else "Add the private server link")
        self.ticket_id = ticket_id
        self.link = ui.TextInput(placeholder="The code you type in game" if code else "https://www.roblox.com/share?code=...",
                                 max_length=500)
        self.add_item(ui.Label(text="Private server code" if code else "Private server link (or code)", component=self.link))

    async def on_submit(self, interaction: discord.Interaction) -> None:
        ticket = await _ticket(interaction)
        if ticket is None or ticket["id"] != self.ticket_id:
            return
        if not can_add(interaction.user, ticket):
            return await reply_error(interaction, "Only the customer and the helper of this ticket can add a link.")
        link = L.clean(self.link.value)
        if link is None:
            return await reply_error(interaction, "That doesn't look right. Paste the full link starting with `https://`, "
                                                  "or just the server code without spaces.")
        await interaction.response.send_message(view=notice(f"{E('check')} Saved. Nobody else in the chat can see it.", GREEN), ephemeral=True)
        await store(interaction.client, interaction.channel, ticket, interaction.user, link)


class LinkButton(ui.DynamicItem[ui.Button], template=r"tl:(?P<action>add|show)"):
    def __init__(self, action: str, kind: str = "link"):
        add = action == "add"
        super().__init__(ui.Button(
            label=f"{'Add' if add else 'Show'} {kind}",
            style=discord.ButtonStyle.secondary if add else discord.ButtonStyle.success,
            emoji=E("tl_lock" if add else "tl_eye"),
            custom_id=f"tl:{action}",
        ))
        self.action = action

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["action"])

    async def callback(self, interaction: discord.Interaction) -> None:
        ticket = await _ticket(interaction)
        if ticket is None:
            return
        if self.action == "add":
            if not can_add(interaction.user, ticket):
                return await reply_error(interaction, "Only the customer and the helper of this ticket can add a link.")
            return await interaction.response.send_modal(LinkModal(ticket["id"], ticket["game"]))
        db = interaction.client.db
        saved = await L.load(db, ticket["id"])
        if saved is None:
            k = word(ticket["game"])
            return await reply_error(interaction, f"No {k} yet. Whoever hosts the server can add it with **Add {k}**.")
        if not can_see(interaction.user, ticket, saved):
            await record(interaction.client, ticket, "link_denied", interaction.user)
            return await reply_error(interaction, "Only the customer and the helper of this ticket can see the link.")
        if not saved["link"]:
            return await reply_error(interaction, "This link can't be opened anymore. Please add it again with **Add link**.")
        value = saved["link"]
        added = f"Added by <@{saved['set_by']}> <t:{saved['set_at']}:R>."
        if L.is_link(value):
            body = [ui.TextDisplay(f"### {E('tl_link')} Join link · ticket #{ticket['id']:04d}\n{added}\n"
                                   f"-# Don't share it. It's deleted when the ticket closes."),
                    ui.ActionRow(ui.Button(label="Join server", style=discord.ButtonStyle.link, url=value, emoji=E("tl_link")))]
        else:
            body = [ui.TextDisplay(f"### {E('tl_link')} Server code · ticket #{ticket['id']:04d}\n{added}\n"
                                   f"Type this code in game to join:\n```\n{value}\n```\n"
                                   f"-# Don't share it. It's deleted when the ticket closes.")]
        await interaction.response.send_message(view=Card(*body, color=YELLOW), ephemeral=True,
                                                allowed_mentions=discord.AllowedMentions.none())
        if await L.first_view(db, ticket["id"], interaction.user.id, saved["set_at"]):
            await record(interaction.client, ticket, "link_viewed", interaction.user)


class TicketLinks(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self) -> None:
        await L.setup(self.bot.db)
        self.bot.add_dynamic_items(LinkButton)
        self.cleanup.start()

    async def cog_unload(self) -> None:
        self.cleanup.cancel()
        self.bot.remove_dynamic_items(LinkButton)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None or not config.TICKET_LINKS_ENABLED:
            return
        link = L.find(message.content)
        code = None if link else L.find_code(message.content)
        if not link and not code:
            return
        ticket = await self.bot.db.ticket_by_channel(message.channel.id)
        if ticket is None or ticket["closed_at"] or ticket["status"] not in ACTIVE:
            return
        if code:
            if not L.uses_code(ticket["game"]) or not can_add(message.author, ticket):
                return
            link = code
        try:
            await message.delete()
        except discord.HTTPException:
            log.warning("Couldn't hide a link in ticket #%s", ticket["id"])
            return
        if can_add(message.author, ticket):
            await store(self.bot, message.channel, ticket, message.author, link, from_chat=True)
        else:
            await record(self.bot, ticket, "link_blocked", message.author)
            await message.channel.send(view=notice(f"{E('tl_lock')} {message.author.mention}, only the customer and the helper "
                                                   f"can share a server link here, so I removed it.", YELLOW),
                                       allowed_mentions=discord.AllowedMentions(users=[message.author]))

    @tasks.loop(minutes=5)
    async def cleanup(self) -> None:
        if gone := await L.purge(self.bot.db):
            log.info("Deleted %s join links of closed tickets", gone)

    @cleanup.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(TicketLinks(bot))
