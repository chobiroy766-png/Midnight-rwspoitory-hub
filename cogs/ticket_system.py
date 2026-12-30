import asyncio
import logging
import time
from collections import Counter, defaultdict

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

import config
from cogs.vouch_system import vouch_prompt_view
from database import now
from emoji_map import get as E
from utils import priority
from utils.checks import blacklist_message, commands_channel, is_admin, is_game_helper, is_support, message_requirement, skips_messages
from utils.events import record
from utils.ticket_close import close_ticket_channel, is_closing, sweep_closed
from utils.ui import (BLURPLE, GREEN, GREY, RED, YELLOW, Card, divider, footer, notice, progress_bar, reply_error,
                      reply_success, reply_view)

log = logging.getLogger(__name__)

STATUS = {
    "OPEN": ("open", "Open", GREEN, "Waiting for a helper to claim this ticket. Add your in-game details below."),
    "IN_PROGRESS": ("progress", "In Progress", YELLOW, "Your helper is on it. Keep all communication in this channel."),
    "COMPLETED": ("completed", "Completed", BLURPLE, "Carry complete! Please vouch your helper below."),
    "CLOSED": ("closed", "Closed", GREY, "This ticket is closed."),
}
FLOW = ("OPEN", "IN_PROGRESS", "COMPLETED")

TOUCH_INTERVAL = 60
CATEGORY_LIMIT = 50

_locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
_shown: dict[int, tuple[int | None, int | None]] = {}

_open_channels: set[int] = set()
_touched: dict[int, float] = {}
_pending_messages: Counter[int] = Counter()
_category_lock = asyncio.Lock()


async def _flush_messages(db) -> dict[int, tuple[int, int]]:
    global _pending_messages
    batch, _pending_messages = _pending_messages, Counter()
    try:
        changes = await db.add_messages(dict(batch), detail=True)
    except Exception:
        _pending_messages.update(batch)
        log.exception("Flushing message counts failed, will retry")
        return {}
    if not config.NOTIFY_READY:
        return {}
    marks = {config.MESSAGE_COOLDOWN, min(config.LOYALIST_MESSAGES, config.MESSAGE_COOLDOWN)}
    return {uid: c for uid, c in changes.items() if any(c[0] < m <= c[1] for m in marks if m > 0)}


def ticket_channel(guild: discord.Guild | None) -> discord.TextChannel | None:
    if guild is None:
        return None
    if config.PANEL_CHANNEL_ID and (channel := guild.get_channel(config.PANEL_CHANNEL_ID)):
        return channel
    return next((c for c in guild.text_channels if "carry-ticket" in c.name), None)


def ready_card(channel: discord.TextChannel | None, sent: int | None = None) -> Card:
    where = channel.mention if channel else "the carry tickets channel"
    items: list[ui.Item] = [
        ui.TextDisplay(f"### {E('check')} Your cooldown is done\nYou sent your {sent or config.MESSAGE_COOLDOWN} messages, "
                       f"so you can open your next carry ticket in {where} whenever you want."),
    ]
    if channel:
        items.append(ui.ActionRow(ui.Button(label="Open a ticket", style=discord.ButtonStyle.link, url=channel.jump_url)))
    items.append(footer())
    return Card(*items, color=GREEN)


async def notify_ready(bot, changes: dict[int, tuple[int, int]]) -> None:
    user_ids = list(changes)
    if not user_ids or not config.NOTIFY_READY:
        return
    guild = bot.get_guild(config.GUILD_ID) if config.GUILD_ID else (bot.guilds[0] if bot.guilds else None)
    if guild is None:
        return
    try:
        ready = await bot.db.ready_to_notify(user_ids)
    except Exception:
        return log.exception("Checking finished cooldowns failed")
    channel = ticket_channel(guild)
    from utils.community import dm
    for user_id in ready:
        member = guild.get_member(user_id)
        if member is None or member.bot or skips_messages(member):
            continue
        need = message_requirement(member)
        old, new = changes[user_id]
        if not old < need <= new:
            continue
        await dm(bot, user_id, ready_card(channel, need))


def _tracker(status: str) -> str:
    steps = []
    for step in FLOW:
        emoji, label, *_ = STATUS[step]
        steps.append(f"{E(emoji)} **{label}**" if step == status else f"◦ {label}")
    return " ─── ".join(steps)


def game_name(code: str) -> str:
    return config.GAMES.get(code, code)


def ping_role(guild: discord.Guild, game: str) -> discord.Role | None:
    return guild.get_role(config.GAME_HELPER_ROLES.get(game, 0)) or guild.get_role(config.HELPER_ROLE_ID)


def view_roles(guild: discord.Guild) -> list[discord.Role]:
    return [role for role in (guild.get_role(i) for i in config.TICKET_VIEW_ROLE_IDS) if role]


async def queue_entry(db, ticket) -> tuple[int | None, int | None]:
    if ticket["status"] == "OPEN" and not ticket["closed_at"]:
        for index, row in enumerate(await db.open_queue(ticket["game"]), 1):
            if row["id"] == ticket["id"]:
                return index, row["priority_until"]
    return None, None


async def queue_position(db, ticket) -> int | None:
    position, _ = await queue_entry(db, ticket)
    return position


async def card_for(db, ticket, above: str | None = None) -> Card:
    from utils import extras
    position, until = await queue_entry(db, ticket)
    _shown[ticket["id"]] = (position, until)
    from utils import service
    try:
        eta = await extras.estimate_wait(db, ticket["game"], position)
        level = await extras.loyalty(db, ticket["requester_id"]) if config.LOYALTY_ENABLED else None
        roblox = await service.roblox_of(db, ticket["requester_id"]) if config.ROBLOX_ENABLED else None
    except Exception:
        eta, level, roblox = None, None, None
    return ticket_view(ticket, position, above, eta, level, roblox, until)


async def edit_card(bot, ticket) -> None:
    if not ticket["card_message_id"]:
        return
    channel = bot.get_channel(ticket["channel_id"])
    if channel is None:
        return
    try:
        await channel.get_partial_message(ticket["card_message_id"]).edit(view=await card_for(bot.db, ticket))
    except discord.NotFound:
        _shown.pop(ticket["id"], None)
    except discord.HTTPException as exc:
        _shown.pop(ticket["id"], None)
        log.warning("Could not update card of ticket #%s: %s", ticket["id"], exc)


async def refresh_queue(bot, game: str) -> None:
    async with _locks[game]:
        for position, ticket in enumerate(await bot.db.open_queue(game), start=1):
            if _shown.get(ticket["id"]) != (position, ticket["priority_until"]):
                await edit_card(bot, ticket)


async def _remember_card(interaction: discord.Interaction, ticket) -> None:
    if interaction.message and ticket["card_message_id"] != interaction.message.id:
        await interaction.client.db.set_card_message(ticket["id"], interaction.message.id)


async def _ticket(interaction: discord.Interaction):
    ticket = await interaction.client.db.ticket_by_channel(interaction.channel_id)
    if ticket is None or ticket["closed_at"]:
        await reply_error(interaction, "This ticket is closed or no longer exists.")
        return None
    return ticket


def _is_assigned(user: discord.abc.User, ticket) -> bool:
    return user.id == ticket["helper_id"] or is_admin(user)


async def _tell_helper(member: discord.Member, by: discord.abc.User, ticket) -> None:
    link = f"https://discord.com/channels/{member.guild.id}/{ticket['channel_id']}"
    view = Card(
        ui.TextDisplay(f"### {E('helper')} You got a ticket\n{by.mention} gave you ticket **#{ticket['id']:04d}** "
                       f"({game_name(ticket['game'])}, {ticket['runs']} run{'s' if ticket['runs'] != 1 else ''})."),
        ui.ActionRow(ui.Button(label="Open the ticket", style=discord.ButtonStyle.link, url=link)),
        color=YELLOW,
    )
    try:
        await member.send(view=view)
    except discord.HTTPException:
        pass


def _can_transfer(user: discord.abc.User, ticket) -> bool:
    return user.id == ticket["helper_id"] or is_support(user)


def _at_limit(active: int) -> bool:
    return config.MAX_ACTIVE_TICKETS > 0 and active >= config.MAX_ACTIVE_TICKETS


def _limit_message() -> str:
    return (f"You already have {config.MAX_ACTIVE_TICKETS} active tickets. "
            f"Finish or unclaim one before claiming another.")


async def _apply(interaction: discord.Interaction, ticket, change):
    db = interaction.client.db
    await interaction.response.defer()
    async with _locks[ticket["game"]]:
        if not await change():
            return None
        await db.touch_ticket(ticket["id"])
        await _remember_card(interaction, ticket)
        ticket = await db.ticket(ticket["id"])
        await interaction.edit_original_response(view=await card_for(db, ticket))
    interaction.client.dispatch("ticket_queue_changed", ticket["game"])
    return ticket


class TicketActions(ui.ActionRow):
    def __init__(self, status: str = "OPEN"):
        super().__init__()
        self.claim.emoji = E("claim")
        self.finish.emoji = E("finish")
        self.close.emoji = E("close")
        self.claim.disabled = status != "OPEN"
        self.finish.disabled = status != "IN_PROGRESS"

    @ui.button(label="Claim", style=discord.ButtonStyle.success, custom_id="ticket:claim")
    async def claim(self, interaction: discord.Interaction, button: ui.Button) -> None:
        if not (ticket := await _ticket(interaction)):
            return
        user = interaction.user
        if not is_game_helper(user, ticket["game"]):
            return await reply_error(interaction, "Only helpers can claim tickets.")
        if user.id == ticket["requester_id"]:
            return await reply_error(interaction, "You can't claim your own ticket.")
        from utils import loa
        if loa.on_loa(user.id):
            return await reply_error(interaction, "You're on LOA right now. End it with `/loa end` if you want to take carries again.")
        db = interaction.client.db
        if _at_limit(await db.active_ticket_count(user.id)):
            return await reply_error(interaction, _limit_message())
        updated = await _apply(interaction, ticket, lambda: db.claim_ticket(ticket["id"], user.id, config.MAX_ACTIVE_TICKETS))
        if updated is None:
            if _at_limit(await db.active_ticket_count(user.id)):
                return await reply_error(interaction, _limit_message())
            if await priority.waiting_ahead(db, ticket, user.id):
                return await reply_error(interaction, "A Priority Carry is waiting for this game. Claim it first.")
            return await reply_error(interaction, "This ticket has already been claimed.")
        await record(interaction.client, updated, "claimed", user)
        await interaction.followup.send(
            view=notice(f"{E('helper')} {user.mention} claimed this ticket and will carry you, <@{ticket['requester_id']}>!", YELLOW),
            allowed_mentions=discord.AllowedMentions(users=True),
        )
        try:
            from cogs.service import claim_notes
            if private := await claim_notes(interaction.client, updated):
                await interaction.followup.send(view=private, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
        except Exception:
            log.exception("Claim notes for ticket #%s failed", ticket["id"])

    @ui.button(label="Finish", style=discord.ButtonStyle.primary, custom_id="ticket:finish")
    async def finish(self, interaction: discord.Interaction, button: ui.Button) -> None:
        if not (ticket := await _ticket(interaction)):
            return
        if not _is_assigned(interaction.user, ticket):
            return await reply_error(interaction, "Only the assigned helper can finish this ticket.")
        updated = await _apply(interaction, ticket, lambda: interaction.client.db.finish_ticket(ticket["id"]))
        if updated is None:
            return await reply_error(interaction, "Only claimed tickets can be finished.")
        await record(interaction.client, updated, "finished", interaction.user)
        await interaction.followup.send(view=vouch_prompt_view(updated), allowed_mentions=discord.AllowedMentions(users=True))
        if interaction.user.id != ticket["helper_id"]:
            await interaction.followup.send(
                view=notice(f"{E('info')} {interaction.user.mention} finished this ticket for <@{ticket['helper_id']}>, "
                            f"so the vouch goes to <@{ticket['helper_id']}>. If someone else did the carry, "
                            f"an admin can fix it after the vouch with `/vouch_move`.", YELLOW),
                allowed_mentions=discord.AllowedMentions.none(),
            )

    @ui.button(label="Close", style=discord.ButtonStyle.danger, custom_id="ticket:close")
    async def close(self, interaction: discord.Interaction, button: ui.Button) -> None:
        if not (ticket := await _ticket(interaction)):
            return
        user = interaction.user
        admin = is_admin(user)
        if user.id not in (ticket["requester_id"], ticket["helper_id"]) and not admin:
            return await reply_error(interaction, "You can't close this ticket.")
        if not admin and ticket["status"] == "IN_PROGRESS":
            return await reply_error(interaction, "This carry is still running. The helper has to press **Finish** first, "
                                                  "then the customer vouches and the ticket can be closed.")
        if not admin and ticket["status"] == "COMPLETED" and not await interaction.client.db.has_vouch(ticket["id"]):
            return await reply_error(interaction, f"<@{ticket['requester_id']}> has to vouch first. "
                                                  "Tap a star rating on the vouch message above, then close the ticket.")
        if is_closing(interaction.channel_id):
            return await reply_error(interaction, "This ticket is already closing.")
        await interaction.response.send_message(
            view=notice(f"{E('close')} **Closing ticket** · saving the transcript, this channel will be deleted shortly.", RED)
        )
        await close_ticket_channel(interaction.client, interaction.channel, ticket, user, f"Closed by {user.display_name}")


class TicketManageRow(ui.ActionRow):
    def __init__(self, status: str = "OPEN"):
        super().__init__()
        self.unclaim.emoji = E("unclaim")
        self.transfer.emoji = E("transfer")
        self.call_admin.emoji = E("admin")
        self.unclaim.disabled = status != "IN_PROGRESS"
        self.transfer.disabled = status != "IN_PROGRESS"

    @ui.button(label="Unclaim", style=discord.ButtonStyle.secondary, custom_id="ticket:unclaim")
    async def unclaim(self, interaction: discord.Interaction, button: ui.Button) -> None:
        if not (ticket := await _ticket(interaction)):
            return
        if not _can_transfer(interaction.user, ticket):
            return await reply_error(interaction, "Only the assigned helper, helper support or an admin can unclaim this ticket.")
        db = interaction.client.db
        updated = await _apply(interaction, ticket, lambda: db.unclaim_ticket(ticket["id"]))
        if updated is None:
            return await reply_error(interaction, "This ticket isn't claimed right now.")
        await record(interaction.client, updated, "unclaimed", interaction.user, previous_helper=ticket["helper_id"])
        role = ping_role(interaction.guild, ticket["game"])
        position = await queue_position(db, updated)
        await interaction.followup.send(
            view=notice(
                f"{E('unclaim')} {interaction.user.mention} unclaimed this ticket. It's back in the queue"
                f"{f' at **#{position}**' if position else ''}"
                f"{f' · {role.mention} a carry is waiting' if role else ''}.",
                YELLOW,
            ),
            allowed_mentions=discord.AllowedMentions(roles=True),
        )

    @ui.button(label="Transfer", style=discord.ButtonStyle.secondary, custom_id="ticket:transfer")
    async def transfer(self, interaction: discord.Interaction, button: ui.Button) -> None:
        if not (ticket := await _ticket(interaction)):
            return
        if ticket["status"] != "IN_PROGRESS":
            return await reply_error(interaction, "Only claimed tickets can be transferred.")
        if not _can_transfer(interaction.user, ticket):
            return await start_takeover(interaction, ticket)
        await _remember_card(interaction, ticket)
        view = Card(
            ui.TextDisplay(f"### {E('transfer')} Transfer ticket `#{ticket['id']:04d}`\nPick the helper who takes over."),
            TransferRow(ticket["id"]),
            color=BLURPLE,
        )
        await interaction.response.send_message(view=view, ephemeral=True)

    @ui.button(label="Call Admin", style=discord.ButtonStyle.secondary, custom_id="ticket:admin")
    async def call_admin(self, interaction: discord.Interaction, button: ui.Button) -> None:
        if not (ticket := await _ticket(interaction)):
            return
        if not is_admin(interaction.user) and not is_game_helper(interaction.user, ticket["game"]):
            ready = ticket["created_at"] + config.ADMIN_CALL_MIN_AGE * 60
            if now() < ready:
                return await reply_error(interaction, f"Give the helpers a moment first. You can call an admin <t:{ready}:R>.")
            wait = (ticket["admin_called_at"] or 0) + config.ADMIN_CALL_COOLDOWN * 60
            if ticket["admin_called_at"] and now() < wait:
                return await reply_error(interaction, f"An admin was already called. You can call again <t:{wait}:R>.")
        await interaction.response.send_modal(AdminCallModal(ticket["id"]))


class TransferRow(ui.ActionRow):
    def __init__(self, ticket_id: int):
        super().__init__()
        self.ticket_id = ticket_id

    @ui.select(cls=ui.UserSelect, placeholder="Choose the new helper", min_values=1, max_values=1)
    async def pick(self, interaction: discord.Interaction, select: ui.UserSelect) -> None:
        db = interaction.client.db
        ticket = await db.ticket(self.ticket_id)
        target = select.values[0]
        if ticket is None or ticket["closed_at"] or ticket["status"] != "IN_PROGRESS":
            return await reply_error(interaction, "This ticket can't be transferred anymore.")
        if not _can_transfer(interaction.user, ticket):
            return await reply_error(interaction, "Only the assigned helper, helper support or an admin can transfer this ticket.")
        if not isinstance(target, discord.Member) or target.bot:
            return await reply_error(interaction, "Pick a helper from this server.")
        if target.id == ticket["helper_id"]:
            return await reply_error(interaction, "That helper already has this ticket.")
        if target.id == ticket["requester_id"]:
            return await reply_error(interaction, "The customer can't carry their own ticket.")
        if not is_game_helper(target, ticket["game"]):
            return await reply_error(interaction, f"{target.mention} isn't a helper for {game_name(ticket['game'])}.")
        if _at_limit(await db.active_ticket_count(target.id)):
            return await reply_error(interaction, f"{target.mention} already has {config.MAX_ACTIVE_TICKETS} active tickets.")

        await interaction.response.defer()
        if await _move_ticket(interaction.client, ticket, target, interaction.user) is None:
            return await reply_error(interaction, "This ticket or the helper's workload changed in the meantime, please try again.")
        await interaction.edit_original_response(view=notice(f"{E('check')} Transferred to {target.mention}.", GREEN))


async def _move_ticket(client, ticket, target: discord.Member, actor: discord.abc.User, why: str | None = None):
    db = client.db
    previous = ticket["helper_id"]
    async with _locks[ticket["game"]]:
        if not await db.transfer_ticket(ticket["id"], target.id, config.MAX_ACTIVE_TICKETS):
            return None
        await db.touch_ticket(ticket["id"])
        ticket = await db.ticket(ticket["id"])
        await edit_card(client, ticket)
    await record(client, ticket, "transferred", actor, **{"from": previous, "to": target.id, **({"reason": why} if why else {})})
    channel = client.get_channel(ticket["channel_id"])
    if channel is not None:
        text = (f"{E('transfer')} {target.mention} took over this ticket from <@{previous}>{f' ({why})' if why else ''}. "
                if actor.id == target.id else f"{E('transfer')} {actor.mention} transferred this ticket to {target.mention}. ")
        await channel.send(view=notice(text + f"{target.mention} is your new helper, <@{ticket['requester_id']}>!", YELLOW),
                           allowed_mentions=discord.AllowedMentions(users=True))
    return ticket


async def _helper_idle_minutes(client, ticket) -> int:
    last = ticket["claimed_at"] or ticket["created_at"]
    channel = client.get_channel(ticket["channel_id"])
    if channel is not None:
        try:
            async for message in channel.history(limit=200):
                if message.author.id == ticket["helper_id"]:
                    last = max(last, int(message.created_at.timestamp()))
                    break
        except discord.HTTPException:
            pass
    return max(0, (now() - last) // 60)


def _takeover_checks(member: discord.abc.User, ticket) -> str | None:
    from utils import loa
    if not is_game_helper(member, ticket["game"]):
        return f"Only {game_name(ticket['game'])} helpers can take over this ticket."
    if member.id == ticket["requester_id"]:
        return "You can't carry your own ticket."
    if member.id == ticket["helper_id"]:
        return "This is already your ticket."
    if loa.on_loa(member.id):
        return "You're on LOA right now. End it with `/loa end` first."
    return None


async def _tell_previous(client, ticket, taker: discord.abc.User, why: str) -> None:
    user = client.get_user(ticket["helper_id"])
    if user is None:
        return
    link = f"https://discord.com/channels/{config.GUILD_ID}/{ticket['channel_id']}"
    try:
        await user.send(view=Card(
            ui.TextDisplay(f"### {E('transfer')} Ticket taken over\n{taker.mention} took over ticket **#{ticket['id']:04d}** "
                           f"({game_name(ticket['game'])}) because {why}. No worries, it's off your list now."),
            ui.ActionRow(ui.Button(label="Open the ticket", style=discord.ButtonStyle.link, url=link)),
            color=YELLOW,
        ))
    except discord.HTTPException:
        pass


async def start_takeover(interaction: discord.Interaction, ticket) -> None:
    from utils import loa
    if problem := _takeover_checks(interaction.user, ticket):
        return await reply_error(interaction, problem)
    db = interaction.client.db
    if _at_limit(await db.active_ticket_count(interaction.user.id)):
        return await reply_error(interaction, _limit_message())
    idle = await _helper_idle_minutes(interaction.client, ticket)
    away = "they're on LOA" if loa.on_loa(ticket["helper_id"]) else (
        f"they didn't write in the ticket for {idle} minutes" if idle >= config.TAKEOVER_IDLE_MINUTES else None)
    if away:
        await interaction.response.defer(ephemeral=True)
        updated = await _move_ticket(interaction.client, ticket, interaction.user, interaction.user, f"<@{ticket['helper_id']}> was away")
        if updated is None:
            return await reply_error(interaction, "This ticket changed in the meantime, please try again.")
        await _tell_previous(interaction.client, ticket, interaction.user, away)
        return await reply_success(interaction, f"It's your ticket now, because <@{ticket['helper_id']}> was away ({away}).")
    view = Card(
        ui.TextDisplay(f"### {E('transfer')} Take-over request\n{interaction.user.mention} would like to take over this ticket. "
                       f"<@{ticket['helper_id']}>, is that ok?\n-# If there's no answer in {config.TAKEOVER_ASK_MINUTES} minutes, "
                       f"{interaction.user.mention} can accept it themselves."),
        ui.ActionRow(TakeoverButton(ticket["id"], interaction.user.id, now(), True), TakeoverButton(ticket["id"], interaction.user.id, now(), False)),
        color=BLURPLE,
    )
    await interaction.response.send_message(view=view, allowed_mentions=discord.AllowedMentions(users=[discord.Object(ticket["helper_id"])]))


class TakeoverButton(ui.DynamicItem[ui.Button], template=r"tko:(?P<t>\d+):(?P<u>\d+):(?P<at>\d+):(?P<ok>[01])"):
    def __init__(self, ticket_id: int, user_id: int, asked_at: int, accept: bool):
        self.ticket_id, self.user_id, self.asked_at, self.accept = ticket_id, user_id, asked_at, accept
        super().__init__(ui.Button(
            label="Hand over" if accept else "Keep it",
            style=discord.ButtonStyle.success if accept else discord.ButtonStyle.secondary,
            custom_id=f"tko:{ticket_id}:{user_id}:{asked_at}:{int(accept)}",
        ))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["t"]), int(match["u"]), int(match["at"]), match["ok"] == "1")

    async def callback(self, interaction: discord.Interaction) -> None:
        db = interaction.client.db
        ticket = await db.ticket(self.ticket_id)
        if ticket is None or ticket["closed_at"] or ticket["status"] != "IN_PROGRESS":
            return await reply_error(interaction, "This ticket can't change helpers anymore.")
        user = interaction.user
        owner = user.id == ticket["helper_id"] or is_support(user)
        waited = now() - self.asked_at >= config.TAKEOVER_ASK_MINUTES * 60
        if not self.accept:
            if not owner and user.id != self.user_id:
                return await reply_error(interaction, "Only the assigned helper can answer this.")
            await interaction.response.edit_message(view=notice(
                f"{E('info')} {'Request withdrawn.' if user.id == self.user_id and not owner else f'{user.mention} keeps this ticket.'}", GREY))
            return
        if not (owner or (user.id == self.user_id and waited)):
            if user.id == self.user_id:
                ready = self.asked_at + config.TAKEOVER_ASK_MINUTES * 60
                return await reply_error(interaction, f"Give <@{ticket['helper_id']}> a moment to answer. You can accept it yourself <t:{ready}:R>.")
            return await reply_error(interaction, "Only the assigned helper or helper support can hand this ticket over.")
        guild = interaction.guild
        taker = guild.get_member(self.user_id) if guild else None
        if taker is None:
            return await reply_error(interaction, "That helper isn't in the server anymore.")
        if problem := _takeover_checks(taker, ticket):
            return await reply_error(interaction, problem)
        if _at_limit(await db.active_ticket_count(taker.id)):
            return await reply_error(interaction, f"{taker.mention} already has {config.MAX_ACTIVE_TICKETS} active tickets.")
        await interaction.response.edit_message(view=notice(f"{E('check')} Handing over to {taker.mention}…", GREEN))
        why = None if owner else f"no answer from <@{ticket['helper_id']}> in {config.TAKEOVER_ASK_MINUTES} minutes"
        if await _move_ticket(interaction.client, ticket, taker, user if owner else taker, why) is None:
            return await reply_error(interaction, "This ticket changed in the meantime, please try again.")
        if not owner:
            await _tell_previous(interaction.client, ticket, taker, f"you didn't answer their request for {config.TAKEOVER_ASK_MINUTES} minutes")


class AdminCallModal(discord.ui.Modal, title="Call an admin"):
    reason = discord.ui.TextInput(
        label="What's the problem? (optional)",
        style=discord.TextStyle.paragraph,
        placeholder="e.g. helper isn't responding, scam suspicion, payment issue…",
        max_length=300,
        required=False,
    )

    def __init__(self, ticket_id: int):
        super().__init__()
        self.ticket_id = ticket_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        db = interaction.client.db
        ticket = await db.ticket(self.ticket_id)
        if ticket is None or ticket["closed_at"]:
            return await reply_error(interaction, "This ticket is closed or no longer exists.")
        if not await db.claim_admin_call(ticket["id"], config.ADMIN_CALL_COOLDOWN * 60):
            wait = (ticket["admin_called_at"] or 0) + config.ADMIN_CALL_COOLDOWN * 60
            return await reply_error(interaction, f"An admin was already called. You can call again <t:{wait}:R>.")
        role = interaction.guild.get_role(config.ADMIN_ROLE_ID)
        reason = self.reason.value.strip()
        await interaction.response.send_message(
            view=Card(
                ui.TextDisplay(
                    f"### {E('admin')} Admin requested\n"
                    f"{interaction.user.mention} needs help in this ticket"
                    f"{f' · {role.mention}' if role else ''}"
                ),
                *([ui.TextDisplay(f">>> {reason}")] if reason else []),
                footer(),
                color=RED,
            ),
            allowed_mentions=discord.AllowedMentions(roles=True, users=False),
        )
        await record(interaction.client, ticket, "admin_called", interaction.user, reason=reason or None)
        if role is None:
            await reply_success(interaction, "Request posted. No admin role is configured, so nobody was pinged.")

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        log.exception("Admin call failed", exc_info=error)
        await reply_error(interaction, "Couldn't call an admin, please try again.")


def inactivity_warning(close_at: int) -> Card:
    return Card(
        ui.TextDisplay(
            f"### {E('clock')} This ticket is inactive\n"
            f"It will be closed automatically <t:{close_at}:R>. Send a message or press **Keep open** to keep it."
        ),
        KeepOpenRow(),
        footer(),
        color=YELLOW,
    )


class KeepOpenRow(ui.ActionRow):
    def __init__(self):
        super().__init__()
        self.keep.emoji = E("check")

    @ui.button(label="Keep open", style=discord.ButtonStyle.success, custom_id="ticket:keep")
    async def keep(self, interaction: discord.Interaction, button: ui.Button) -> None:
        if not (ticket := await _ticket(interaction)):
            return
        await interaction.client.db.touch_ticket(ticket["id"])
        await interaction.response.edit_message(view=notice(f"{E('check')} Kept open by {interaction.user.mention}.", GREEN))


def _human_wait(seconds: int) -> str:
    from utils.extras import human_wait
    return human_wait(seconds)


def ticket_view(ticket, position: int | None = None, above: str | None = None, eta: int | None = None,
                level: dict | None = None, roblox: dict | None = None, priority_until: int | None = None) -> Card:
    emoji, _, color, hint = STATUS[ticket["status"]]
    code = ticket["game"]
    subtitle = f"-# Opened <t:{ticket['created_at']}:R>"
    if priority_until:
        subtitle += f" · {E('trophy')} Priority Carry · ends <t:{priority_until}:R>"
    if ticket["is_booster"]:
        subtitle += f" · {E('booster')} Booster priority"
    helper = f"<@{ticket['helper_id']}>" if ticket["helper_id"] else "*Waiting for a helper…*"
    loyal = f" · {level['name']} customer ({level['carries']} carries)" if level and level["carries"] else ""

    items: list[ui.Item] = [
        ui.TextDisplay(f"## {E('ticket')} Carry Ticket `#{ticket['id']:04d}`\n{subtitle}"),
        divider(),
        ui.TextDisplay(_tracker(ticket["status"])),
    ]
    if position is not None:
        wait = f" · estimated wait **{_human_wait(eta)}**" if eta else ""
        items.append(ui.TextDisplay(f"{E('clock')} You're **#{position}** in the **{game_name(code)}** queue{wait}"))
    items += [
        divider(),
        ui.TextDisplay(
            f"> {E(config.game_emoji_key(code))} **Game** · {game_name(code)} `{code}`\n"
            f"> {E('runs')} **Runs** · {ticket['runs']}\n"
            f"> {E('user')} **Customer** · <@{ticket['requester_id']}>{loyal}\n"
            + (f"> {E('game')} **Roblox** · [{roblox['username']}]({roblox['profile_url']})\n" if roblox else "")
            + f"> {E('helper')} **Helper** · {helper}"
        ),
    ]
    info = config.GAME_INFO.get(code)
    if info and ticket["status"] in ("OPEN", "IN_PROGRESS"):
        items += [divider(), ui.TextDisplay(f"**{E('info')} Before your carry**\n{info}")]
    if ticket["notes"]:
        items += [divider(), ui.TextDisplay(f"**{E('info')} Details**\n>>> {ticket['notes']}")]
    items += [divider(), ui.TextDisplay(f"*{hint}*")]
    if ticket["status"] in ("OPEN", "IN_PROGRESS") and config.TICKET_LINKS_ENABLED:
        from cogs.ticket_links import link_row
        items.append(link_row(ticket["game"]))
    items += [
        TicketActions(ticket["status"]),
        TicketManageRow(ticket["status"]),
        footer(),
    ]
    return Card(*items, color=color, above=above)


def ticket_category(guild: discord.Guild) -> discord.CategoryChannel | None:
    channel = guild.get_channel(config.TICKET_CATEGORY_ID)
    if isinstance(channel, discord.CategoryChannel):
        return channel
    return getattr(channel, "category", None)


async def category_with_room(guild: discord.Guild) -> discord.CategoryChannel:
    base = ticket_category(guild)
    name = base.name if base else "Tickets"

    def is_overflow(category: discord.CategoryChannel) -> bool:
        return category.name.startswith(f"{name} ") and category.name[len(name) + 1:].isdigit()

    family = [base] if base else [c for c in guild.categories if c.name == name][:1]
    family += sorted((c for c in guild.categories if c not in family and is_overflow(c)), key=lambda c: c.position)
    for category in family:
        if len(category.channels) < CATEGORY_LIMIT:
            return category

    overwrites = base.overwrites if base else {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        guild.me: discord.PermissionOverwrite(view_channel=True, manage_channels=True, send_messages=True),
    }
    new_name = f"{name} {len(family) + 1}" if family else name
    position = (family[-1].position + 1) if family else None
    kwargs = {"position": position} if position is not None else {}
    log.info("Creating ticket category %s", new_name)
    return await guild.create_category(new_name, overwrites=overwrites, reason="Ticket categories are full", **kwargs)


async def messages_needed(db, user_id: int, required: int | None = None) -> int:
    required = config.MESSAGE_COOLDOWN if required is None else required
    if required <= 0:
        return 0
    needed = await db.messages_needed(user_id, required, config.FIRST_TICKET_FREE)
    return max(0, needed - _pending_messages[user_id]) if needed else 0


def progress_view(needed: int, required: int | None = None) -> Card:
    required = required or config.MESSAGE_COOLDOWN
    sent = required - needed
    if needed == 0:
        title, text, color = f"{E('check')} You're ready", "You can open a new ticket now.", GREEN
    else:
        title = f"{E('clock')} Almost there!" if sent >= required / 2 else f"{E('clock')} Keep chatting"
        text = f"Send **{needed}** more message{'s' if needed != 1 else ''} in the server to open a new ticket."
        color = YELLOW
    return Card(
        ui.TextDisplay(f"### {title}\n{text}"),
        ui.TextDisplay(f"{progress_bar(sent, required)}  **{sent}** / {required}"),
        ui.TextDisplay(f"-# {round(sent * 100 / required)} % · messages in ticket channels don't count · "
                       f"{E('booster')} boosters skip this, Midnight Loyalists only need {min(config.LOYALIST_MESSAGES, config.MESSAGE_COOLDOWN)}"),
        color=color,
    )


async def ticket_block_view(interaction: discord.Interaction, booster: bool, game: str | None = None) -> Card | None:
    if config.TICKETS_PAUSED and not is_admin(interaction.user):
        from utils.community import pause_notice
        return notice(pause_notice(), YELLOW)
    db = interaction.client.db
    entry, active, needed = await asyncio.gather(
        db.blacklist_entry(interaction.user.id),
        db.active_ticket(interaction.user.id),
        messages_needed(db, interaction.user.id, message_requirement(interaction.user)) if not (booster or skips_messages(interaction.user)) else asyncio.sleep(0, 0),
    )
    if entry:
        return notice(f"{E('cross')} {blacklist_message(entry, 'opening tickets')}", RED)
    if active:
        if interaction.guild.get_channel(active["channel_id"]):
            return notice(f"{E('cross')} You already have an open ticket: <#{active['channel_id']}>", RED)
        await db.close_ticket(active["id"], None, "Channel deleted")
        interaction.client.dispatch("ticket_queue_changed", active["game"])
    if needed:
        return progress_view(needed, message_requirement(interaction.user))
    if game and not booster and not is_admin(interaction.user):
        from utils import service
        if cap := await service.queue_full(db, game):
            return notice(f"{E('clock')} The **{game_name(game)}** queue is full right now ({cap} waiting). "
                          f"Please try again in a bit, a spot opens as soon as a helper claims a ticket.", YELLOW)
    return None


async def open_ticket(interaction: discord.Interaction, game: str, runs: int, notes: str | None, booster: bool) -> None:
    if blocked := await ticket_block_view(interaction, booster, game):
        return await reply_view(interaction, blocked)

    guild = interaction.guild
    await interaction.response.defer(ephemeral=True, thinking=True)
    db = interaction.client.db
    user = interaction.user
    helper_role = guild.get_role(config.HELPER_ROLE_ID)
    game_role = guild.get_role(config.GAME_HELPER_ROLES.get(game, 0))
    admin_role = guild.get_role(config.ADMIN_ROLE_ID)
    pinged = game_role or helper_role

    member_access = discord.PermissionOverwrite(
        view_channel=True, send_messages=True, read_message_history=True, attach_files=True, embed_links=True
    )
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True,
                                              read_message_history=True, attach_files=True, embed_links=True),
        user: member_access,
    }
    for role in (helper_role, game_role, admin_role, *view_roles(guild)):
        if role:
            overwrites[role] = member_access

    prefix = f"boost-{game}" if booster else game
    try:
        async with _category_lock:
            channel = await guild.create_text_channel(
                name=f"{prefix}-{user.name}".lower()[:90],
                category=await category_with_room(guild),
                overwrites=overwrites,
                topic=f"Carry ticket for {user} · {game} · {runs} runs",
                reason=f"Carry ticket opened by {user}",
            )
        _open_channels.add(channel.id)
    except discord.HTTPException as exc:
        log.exception("Failed to create ticket channel")
        return await reply_error(interaction, f"Couldn't create your ticket channel ({exc.status}). Please contact an admin.")

    ping = f"{user.mention} your ticket is open" + (f" · {pinged.mention} a new carry is waiting" if pinged else "")
    async with _locks[game]:
        ticket_id = await db.create_ticket(channel.id, user.id, game, runs, notes, booster, channel.guild.id)
        _pending_messages.pop(user.id, None)
        await db.reset_messages(user.id)
        ticket = await db.ticket(ticket_id)
        message = await channel.send(
            view=await card_for(db, ticket, above=ping),
            allowed_mentions=discord.AllowedMentions(users=True, roles=True),
        )
        await db.set_card_message(ticket_id, message.id)
    interaction.client.dispatch("ticket_queue_changed", game)
    await record(interaction.client, ticket, "opened", user, game=game, runs=runs, booster=booster)
    await interaction.followup.send(
        view=notice(f"{E('ticket')} **Ticket created** · {channel.mention}", GREEN),
        ephemeral=True,
    )


class CarryRequestModal(discord.ui.Modal):
    runs = discord.ui.TextInput(label="How many runs?", placeholder="e.g. 3", max_length=3)
    notes = discord.ui.TextInput(
        label="Details (optional)",
        style=discord.TextStyle.paragraph,
        placeholder="Mode, difficulty, Roblox username, anything the helper should know",
        max_length=500,
        required=False,
    )

    def __init__(self, game: str, booster: bool):
        name = game_name(game)
        super().__init__(title=(f"Booster Ticket · {name}" if booster else f"Carry Request · {name}")[:45])
        self.game = game
        self.booster = booster

    async def on_submit(self, interaction: discord.Interaction) -> None:
        runs = int(self.runs.value) if self.runs.value.strip().isdigit() else 0
        if not 1 <= runs <= config.MAX_RUNS:
            return await reply_error(interaction, f"Runs must be a number between 1 and {config.MAX_RUNS}.")
        await open_ticket(interaction, self.game, runs, self.notes.value.strip() or None, self.booster)

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        log.exception("Ticket creation failed", exc_info=error)
        await reply_error(interaction, "Something went wrong while creating your ticket. Please contact an admin.")


class TicketSystem(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_view(Card(TicketActions(), TicketManageRow()))
        self.bot.add_view(Card(KeepOpenRow()))
        self.bot.add_dynamic_items(TakeoverButton)
        self.priority_updates.start()
        self.maintenance.start()
        self.flush.start()
        self.sweep.start()

    async def cog_unload(self) -> None:
        self.priority_updates.cancel()
        self.maintenance.cancel()
        self.flush.cancel()
        self.sweep.cancel()
        await _flush_messages(self.bot.db)

    @app_commands.command(name="assign", description="Helper support: give this ticket to a helper")
    @app_commands.describe(helper="The helper who should carry this ticket (best picks first)")
    @app_commands.guild_only()
    async def assign(self, interaction: discord.Interaction, helper: str) -> None:
        if not is_support(interaction.user):
            return await reply_error(interaction, "Only admins and helper support staff can assign tickets.")
        ticket = await self.bot.db.ticket_by_channel(interaction.channel_id)
        if ticket is None or ticket["closed_at"]:
            return await reply_error(interaction, "Use this inside an open carry ticket.")
        member = None
        if helper.strip("<@!>").isdigit():
            member = interaction.guild.get_member(int(helper.strip("<@!>")))
        if member is None:
            wanted = helper.lower().lstrip("@")
            member = next((m for m in interaction.guild.members if wanted in (m.name.lower(), m.display_name.lower())), None)
        if member is None:
            return await reply_error(interaction, "I can't find that helper. Pick one from the list.")
        from web.actions import ActionError, assign
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            await assign(self.bot, ticket["id"], member.id, interaction.user, via="discord")
        except ActionError as exc:
            return await reply_error(interaction, exc.message)
        await self.bot.db.audit(interaction.user.id, "ticket.assigned", f"Ticket #{ticket['id']:04d}", {"helper": str(member.id)})
        if member.id != interaction.user.id:
            await _tell_helper(member, interaction.user, ticket)
        await reply_success(interaction, f"{member.mention} now has ticket `#{ticket['id']:04d}` and got a DM about it.")

    @assign.autocomplete("helper")
    async def assign_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        ticket = await self.bot.db.ticket_by_channel(interaction.channel_id)
        if ticket is None or interaction.guild is None:
            return []
        from utils import community as C
        from utils import loa
        role = interaction.guild.get_role(config.GAME_HELPER_ROLES.get(ticket["game"]) or 0)
        pool = {m.id: m for m in (role.members if role else []) if not m.bot}
        general = interaction.guild.get_role(config.HELPER_ROLE_ID)
        pool.update({m.id: m for m in (general.members if general else []) if not m.bot})
        pool.pop(ticket["requester_id"], None)
        rows = await self.bot.db.fetch_all("SELECT helper_id, COUNT(*) AS n FROM tickets WHERE status = 'IN_PROGRESS' "
                                           "AND closed_at IS NULL AND helper_id IS NOT NULL GROUP BY helper_id")
        busy = {r["helper_id"]: r["n"] for r in rows}
        current = current.lower()
        picks = []
        for m in pool.values():
            if current and current not in m.display_name.lower() and current not in m.name.lower():
                continue
            away = loa.on_loa(m.id)
            duty = not away and C.on_duty(m.id)
            online = m.status != discord.Status.offline
            limit = f"/{config.MAX_ACTIVE_TICKETS}" if config.MAX_ACTIVE_TICKETS else ""
            state = "on LOA" if away else "on duty" if duty else "off duty"
            label = f"{m.display_name} · {state}{' · online' if online and not away else ''} · {busy.get(m.id, 0)}{limit} tickets"
            score = (away, not duty, not online, busy.get(m.id, 0), m.display_name.lower())
            picks.append((score, app_commands.Choice(name=label[:100], value=str(m.id))))
        picks.sort(key=lambda p: p[0])
        return [c for _, c in picks[:25]]

    @app_commands.command(name="progress", description="See how many messages you still need before your next ticket")
    @app_commands.guild_only()
    @commands_channel()
    async def progress(self, interaction: discord.Interaction) -> None:
        await reply_view(interaction, progress_view(await messages_needed(self.bot.db, interaction.user.id)))

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        legacy = await self.bot.db.fetch_all("SELECT channel_id FROM tickets WHERE closed_at IS NULL AND guild_id IS NULL")
        for row in legacy:
            channel = self.bot.get_channel(row["channel_id"])
            if isinstance(channel, discord.TextChannel):
                await self.bot.db.execute("UPDATE tickets SET guild_id = ? WHERE channel_id = ? AND guild_id IS NULL",
                                          channel.guild.id, channel.id)
        for game in config.GAMES:
            await self.on_ticket_queue_changed(game)
        await self._grant_view_roles()

    async def _grant_view_roles(self) -> None:
        try:
            ids = await self.bot.db.open_channel_ids()
        except Exception:
            log.exception("Loading open tickets for staff access failed")
            return
        access = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True,
                                             attach_files=True, embed_links=True)
        for channel_id in ids:
            channel = self.bot.get_channel(channel_id)
            if not isinstance(channel, discord.TextChannel):
                continue
            for role in view_roles(channel.guild):
                if channel.overwrites_for(role).view_channel:
                    continue
                try:
                    await channel.set_permissions(role, overwrite=access, reason="Staff can see every ticket")
                except discord.HTTPException as exc:
                    log.warning("Could not give %s access to %s: %s", role, channel, exc)

    @commands.Cog.listener()
    async def on_ticket_queue_changed(self, game: str) -> None:
        try:
            await refresh_queue(self.bot, game)
        except Exception:
            log.exception("Queue refresh for %s failed", game)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        ticket = await self.bot.db.ticket_by_channel(channel.id)
        if ticket and not ticket["closed_at"] and not is_closing(channel.id):
            await self.bot.db.close_ticket(ticket["id"], None, "Channel deleted")
            self.bot.dispatch("ticket_queue_changed", ticket["game"])
            await record(self.bot, ticket, "closed", None, reason="Channel deleted")

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        if config.GUILD_ID and message.guild.id != config.GUILD_ID:
            return
        channel_id = message.channel.id
        if channel_id in _open_channels:
            if time.monotonic() - _touched.get(channel_id, 0) >= TOUCH_INTERVAL:
                _touched[channel_id] = time.monotonic()
                if ticket := await self.bot.db.ticket_by_channel(channel_id):
                    await self.bot.db.touch_ticket(ticket["id"])
            return
        _pending_messages[message.author.id] += 1

    @tasks.loop(seconds=15)
    async def priority_updates(self) -> None:
        try:
            await priority.sweep(self.bot)
        except Exception:
            log.exception("Checking Priority Carry awards failed")

    @priority_updates.before_loop
    async def _priority_ready(self) -> None:
        await self.bot.wait_until_ready()

    @tasks.loop(seconds=15)
    async def flush(self) -> None:
        await notify_ready(self.bot, await _flush_messages(self.bot.db))
        try:
            _open_channels.clear()
            _open_channels.update(await self.bot.db.open_channel_ids())
        except Exception:
            log.exception("Refreshing open ticket channels failed")

    @tasks.loop(minutes=2)
    async def sweep(self) -> None:
        try:
            await sweep_closed(self.bot)
        except Exception:
            log.exception("Cleaning up closed ticket channels failed")

    @sweep.before_loop
    async def _sweep_ready(self) -> None:
        await self.bot.wait_until_ready()

    @tasks.loop(minutes=5)
    async def maintenance(self) -> None:
        if config.AUTO_CLOSE_HOURS > 0:
            await self._run_auto_close()
        if config.VOUCH_REMINDER_MINUTES > 0:
            await self._run_vouch_reminders()

    async def _run_auto_close(self) -> None:
        close_after = int(config.AUTO_CLOSE_HOURS * 3600)
        grace = min(int(config.AUTO_CLOSE_WARNING_HOURS * 3600), close_after)
        t = now()
        try:
            idle_tickets = await self.bot.db.idle_tickets(t - (close_after - grace))
        except Exception:
            return log.exception("Auto-close: loading idle tickets failed")
        for ticket in idle_tickets:
            try:
                await self._auto_close_one(ticket, t, close_after, grace)
            except Exception:
                log.exception("Auto-close of ticket #%s failed", ticket["id"])

    async def _run_vouch_reminders(self) -> None:
        try:
            due = await self.bot.db.vouch_reminders_due(now() - config.VOUCH_REMINDER_MINUTES * 60)
        except Exception:
            return log.exception("Vouch reminders: loading tickets failed")
        for ticket in due:
            try:
                await self.bot.db.mark_vouch_reminded(ticket["id"])
                user = self.bot.get_user(ticket["requester_id"]) or await self.bot.fetch_user(ticket["requester_id"])
                view = Card(
                    ui.TextDisplay(
                        f"### {E('vouch')} How was your carry?\n"
                        f"<@{ticket['helper_id']}> finished your **{game_name(ticket['game'])}** carry. "
                        f"Leave a quick vouch in <#{ticket['channel_id']}>, it only takes a few seconds and helps them a lot!"
                    ),
                    footer(),
                    color=BLURPLE,
                )
                try:
                    await user.send(view=view)
                except discord.HTTPException:
                    pass
                await record(self.bot, ticket, "vouch_reminded", None)
            except Exception:
                log.exception("Vouch reminder for ticket #%s failed", ticket["id"])

    async def _auto_close_one(self, ticket, t: int, close_after: int, grace: int) -> None:
        channel = self.bot.get_channel(ticket["channel_id"])
        if channel is None:
            await self.bot.db.close_ticket(ticket["id"], None, "Channel deleted")
            self.bot.dispatch("ticket_queue_changed", ticket["game"])
            await record(self.bot, ticket, "closed", None, reason="Channel deleted")
            return
        if is_closing(channel.id):
            return
        idle = t - (ticket["last_activity_at"] or ticket["created_at"])
        if grace and ticket["warned_at"] is None:
            await self.bot.db.mark_warned(ticket["id"])
            await channel.send(
                view=inactivity_warning(t + max(grace, close_after - idle)),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            await record(self.bot, ticket, "auto_warned", None)
            return
        if idle >= close_after and (not grace or t - ticket["warned_at"] >= grace):
            hours = f"{config.AUTO_CLOSE_HOURS:g}"
            await close_ticket_channel(self.bot, channel, ticket, None, f"Auto-closed after {hours}h of inactivity")

    @maintenance.before_loop
    async def _wait_ready(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(TicketSystem(bot))
