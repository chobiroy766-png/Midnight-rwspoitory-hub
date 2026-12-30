import logging

import discord
from discord import ui

from database import now
from emoji_map import get as E
from utils.ui import Card, GREY, YELLOW, divider

log = logging.getLogger(__name__)


async def refresh(bot, award) -> None:
    rows = await bot.db.fetch_all("SELECT DISTINCT game FROM tickets WHERE guild_id = ? AND requester_id = ? "
                                  "AND status = 'OPEN' AND closed_at IS NULL", award["guild_id"], award["user_id"])
    for row in rows:
        bot.dispatch("ticket_queue_changed", row["game"])


async def notify(bot, award) -> None:
    db, stamp = bot.db, now()
    expired = award["expires_at"] <= stamp
    column = "expiry_dm" if expired else "grant_dm"
    reserved = await db.fetch_one(f"UPDATE carry_priority SET retry_at = ? WHERE id = ? AND {column} = 'pending' "
                                  "AND retry_at <= ? RETURNING id", stamp + 120, award["id"], stamp)
    if not reserved:
        return
    await refresh(bot, award)
    guild = bot.get_guild(award["guild_id"])
    if guild is None:
        return
    end = award["expires_at"]
    title = "Priority Carry expired" if expired else "You received Priority Carry!"
    text = (f"Your priority on **{guild.name}** ended <t:{end}:R>. Your open requests keep their original waiting time."
            if expired else f"Your carry requests on **{guild.name}** go ahead of regular requests until <t:{end}:F> (<t:{end}:R>).")
    card = Card(ui.TextDisplay(f"## {E('clock' if expired else 'trophy')} {title}"),
                divider(), ui.TextDisplay(text), color=GREY if expired else YELLOW)
    try:
        user = bot.get_user(award["user_id"]) or await bot.fetch_user(award["user_id"])
        await user.send(view=card, allowed_mentions=discord.AllowedMentions.none())
        status = "sent"
    except (discord.Forbidden, discord.NotFound):
        status = "blocked"
    except discord.HTTPException:
        log.warning("Retrying Priority Carry DM for award %s", award["id"])
        return
    await db.execute(f"UPDATE carry_priority SET {column} = ?, retry_at = 0 WHERE id = ?", status, award["id"])


async def sweep(bot) -> None:
    stamp = now()
    rows = await bot.db.fetch_all(
        "SELECT * FROM carry_priority WHERE guild_id = ANY(?::bigint[]) AND retry_at <= ? AND "
        "((expires_at <= ? AND expiry_dm = 'pending') OR (expires_at > ? AND grant_dm = 'pending')) "
        "ORDER BY expires_at LIMIT 50", [g.id for g in bot.guilds], stamp, stamp, stamp)
    for row in rows:
        try:
            await notify(bot, row)
        except Exception:
            log.exception("Priority Carry notification failed for award %s", row["id"])


async def waiting_ahead(db, ticket, helper_id: int) -> bool:
    queue = await db.open_queue(ticket["game"])
    current = next((row for row in queue if row["id"] == ticket["id"]), None)
    if not current or current["is_booster"] or current["priority_until"]:
        return False
    return any(row["guild_id"] == current["guild_id"] and row["priority_until"] and row["requester_id"] != helper_id
               for row in queue)
