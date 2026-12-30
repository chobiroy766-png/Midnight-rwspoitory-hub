import asyncio

import discord

import config
from cogs import ticket_system as ts
from emoji_map import get as E
from utils.checks import is_game_helper
from utils.events import record
from utils.ticket_close import close_ticket_channel, is_closing
from utils.ui import RED, YELLOW, notice
from web.serialize import guild_of


class ActionError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


async def _ticket(bot, ticket_id: int):
    ticket = await bot.db.ticket(ticket_id)
    if ticket is None:
        raise ActionError(404, "not_found", f"Ticket #{ticket_id} doesn't exist.")
    if ticket["closed_at"]:
        raise ActionError(409, "closed", f"Ticket #{ticket_id} is already closed.")
    return ticket


async def _member(bot, user_id: int) -> discord.Member:
    guild = guild_of(bot)
    member = guild.get_member(user_id) if guild else None
    if member is None and guild is not None:
        try:
            member = await guild.fetch_member(user_id)
        except discord.HTTPException:
            member = None
    if member is None:
        raise ActionError(404, "not_found", "That user isn't on the server.")
    return member


async def _announce(bot, ticket, text: str, color: int, **mentions) -> None:
    channel = bot.get_channel(ticket["channel_id"])
    if channel is not None:
        try:
            await channel.send(view=notice(text, color), allowed_mentions=discord.AllowedMentions(**mentions))
        except discord.HTTPException:
            pass


async def assign(bot, ticket_id: int, helper_id: int, actor: discord.abc.User, claim_only: bool = False, via: str = "dashboard"):
    ticket = await _ticket(bot, ticket_id)
    if claim_only and ticket["status"] != "OPEN":
        raise ActionError(409, "conflict", "This ticket has already been claimed.")
    helper = await _member(bot, helper_id)
    if helper.bot or helper.id == ticket["requester_id"]:
        raise ActionError(400, "invalid_helper", "The customer or a bot can't carry this ticket.")
    if not is_game_helper(helper, ticket["game"]):
        raise ActionError(400, "invalid_helper", f"{helper.display_name} isn't a helper for {ts.game_name(ticket['game'])}.")
    if helper.id == ticket["helper_id"]:
        raise ActionError(409, "conflict", f"{helper.display_name} already has this ticket.")
    from utils import loa
    if loa.on_loa(helper.id):
        raise ActionError(409, "on_loa", f"{helper.display_name} is on LOA right now.")
    db = bot.db
    if ts._at_limit(await db.active_ticket_count(helper.id)):
        raise ActionError(409, "limit", f"{helper.display_name} already has {config.MAX_ACTIVE_TICKETS} active tickets.")

    previous = ticket["helper_id"]
    async with ts._locks[ticket["game"]]:
        if ticket["status"] == "OPEN":
            ok = await db.claim_ticket(ticket_id, helper.id, config.MAX_ACTIVE_TICKETS)
        elif ticket["status"] == "IN_PROGRESS":
            ok = await db.transfer_ticket(ticket_id, helper.id, config.MAX_ACTIVE_TICKETS)
        else:
            raise ActionError(409, "conflict", "Only open or in-progress tickets can be assigned.")
        if not ok:
            from utils import priority
            if ticket["status"] == "OPEN" and await priority.waiting_ahead(db, ticket, helper.id):
                raise ActionError(409, "priority_waiting", "Assign the waiting Priority Carry for this game first.")
            raise ActionError(409, "conflict", "The ticket changed in the meantime. Refresh and try again.")
        await db.touch_ticket(ticket_id)
        updated = await db.ticket(ticket_id)
        await ts.edit_card(bot, updated)
    bot.dispatch("ticket_queue_changed", updated["game"])

    if helper.id == actor.id and not previous:
        await record(bot, updated, "claimed", helper, via=via)
        text = f"{E('helper')} {helper.mention} claimed this ticket and will carry you, <@{ticket['requester_id']}>!"
    elif previous:
        await record(bot, updated, "transferred", actor, **{"from": previous, "to": helper.id, "via": via})
        text = f"{E('transfer')} {actor.mention} transferred this ticket to {helper.mention}. {helper.mention} is your new helper, <@{ticket['requester_id']}>!"
    else:
        await record(bot, updated, "claimed", helper, assigned_by=str(actor.id), via=via)
        text = f"{E('helper')} {actor.mention} assigned {helper.mention} to this ticket. They will carry you, <@{ticket['requester_id']}>!"
    await _announce(bot, updated, text, YELLOW, users=True)
    return updated


async def unclaim(bot, ticket_id: int, actor: discord.abc.User, own_only: bool = False):
    ticket = await _ticket(bot, ticket_id)
    if own_only and ticket["helper_id"] != actor.id:
        raise ActionError(403, "forbidden", "You can only unclaim your own tickets.")
    async with ts._locks[ticket["game"]]:
        if not await bot.db.unclaim_ticket(ticket_id, actor.id if own_only else None):
            raise ActionError(409, "conflict", "This ticket isn't claimed right now.")
        await bot.db.touch_ticket(ticket_id)
        updated = await bot.db.ticket(ticket_id)
        await ts.edit_card(bot, updated)
    bot.dispatch("ticket_queue_changed", updated["game"])
    await record(bot, updated, "unclaimed", actor, previous_helper=ticket["helper_id"], via="dashboard")
    guild = guild_of(bot)
    role = ts.ping_role(guild, ticket["game"]) if guild else None
    await _announce(bot, updated, f"{E('unclaim')} {actor.mention} unclaimed this ticket. It's back in the queue"
                    f"{f' · {role.mention} a carry is waiting' if role else ''}.", YELLOW, roles=True)
    return updated


async def close(bot, ticket_id: int, actor: discord.abc.User, reason: str):
    ticket = await _ticket(bot, ticket_id)
    reason = f"{reason} (by {actor.display_name})"
    channel = bot.get_channel(ticket["channel_id"])
    if channel is None:
        try:
            channel = await bot.fetch_channel(ticket["channel_id"])
        except discord.HTTPException:
            channel = None
    if channel is None:
        await bot.db.close_ticket(ticket_id, actor.id, reason)
        bot.dispatch("ticket_queue_changed", ticket["game"])
        await record(bot, ticket, "closed", actor, reason=reason)
        return await bot.db.ticket(ticket_id)
    if is_closing(channel.id):
        raise ActionError(409, "conflict", "This ticket is already closing.")

    await _announce(bot, ticket, f"{E('close')} **Closed from the dashboard** by {actor.mention} · {reason}. "
                    f"Saving the transcript, this channel will be deleted shortly.", RED)
    task = asyncio.create_task(close_ticket_channel(bot, channel, ticket, actor, reason))
    for _ in range(240):
        row = await bot.db.ticket(ticket_id)
        if row["closed_at"]:
            return row
        if task.done():
            break
        await asyncio.sleep(0.25)
    if task.done() and not task.result():
        raise ActionError(500, "transcript_failed", "The transcript couldn't be saved, so the channel was kept.")
    return await bot.db.ticket(ticket_id)


async def bulk_close(bot, ids: list[int], actor: discord.abc.User, reason: str) -> dict:
    semaphore = asyncio.Semaphore(3)
    closed, failed = [], []

    async def one(ticket_id: int):
        async with semaphore:
            try:
                await close(bot, ticket_id, actor, reason)
                closed.append(ticket_id)
            except ActionError as exc:
                failed.append({"id": ticket_id, "error": exc.message})
            except Exception as exc:
                failed.append({"id": ticket_id, "error": str(exc) or "unexpected error"})

    await asyncio.gather(*(one(i) for i in ids))
    return {"closed": sorted(closed), "failed": failed}


async def add_note(bot, ticket_id: int, actor: discord.abc.User, text: str):
    ticket = await bot.db.ticket(ticket_id)
    if ticket is None:
        raise ActionError(404, "not_found", f"Ticket #{ticket_id} doesn't exist.")
    await record(bot, ticket, "note", actor, text=text)
    return (await bot.db.fetch_all("SELECT * FROM ticket_events WHERE ticket_id = ? AND type = 'note' ORDER BY id DESC LIMIT 1",
                                   ticket_id))[0]
