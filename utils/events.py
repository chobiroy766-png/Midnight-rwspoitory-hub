import logging

import discord
from discord import ui

import config
from database import now
from emoji_map import get as E
from utils.ui import Card

log = logging.getLogger(__name__)

DESCRIPTIONS = {
    "opened": ("ticket", "{actor} opened {ticket} · {game}, {runs} runs"),
    "claimed": ("claim", "{actor} claimed {ticket}"),
    "unclaimed": ("unclaim", "{actor} unclaimed {ticket}"),
    "transferred": ("transfer", "{actor} transferred {ticket} from {from_} to {to}"),
    "finished": ("finish", "{actor} finished {ticket}"),
    "vouched": ("star", "{actor} vouched {rating}/5 for {ticket}"),
    "admin_called": ("admin", "{actor} called an admin in {ticket}"),
    "auto_warned": ("clock", "{ticket} is inactive, auto-close warning sent"),
    "closed": ("close", "{ticket} closed by {actor} · {reason}"),
    "auto_closed": ("close", "{ticket} auto-closed · {reason}"),
    "vouch_reminded": ("vouch", "Vouch reminder sent for {ticket}"),
    "transcript_failed": ("cross", "Transcript for {ticket} failed, the channel was kept"),
    "note": ("info", "{actor} added a note to {ticket}"),
    "admin_call_resolved": ("check", "{actor} resolved the admin call in {ticket}"),
    "link_set": ("tl_lock", "{actor} saved a private join link in {ticket}"),
    "link_viewed": ("tl_eye", "{actor} opened the join link of {ticket}"),
    "link_denied": ("cross", "{actor} tried to open the join link of {ticket}"),
    "link_blocked": ("cross", "{actor} posted a server link in {ticket}, it was removed"),
}


def _mention(user_id) -> str:
    return f"<@{user_id}>" if user_id else "System"


async def record(bot, ticket, type_: str, actor: discord.abc.User | int | None = None, **data) -> None:
    actor_id = actor if isinstance(actor, int) or actor is None else actor.id
    try:
        event_id = await bot.db.log_event(ticket["id"], type_, actor_id, data)
        await bot.db.audit(actor_id, f"ticket.{type_}", f"Ticket #{ticket['id']:04d}", {"ticket_id": ticket["id"], **data})
    except Exception:
        log.exception("Could not store %s event for ticket #%s", type_, ticket["id"])
        return
    bot.dispatch("ticket_event", {"id": event_id, "ticket_id": ticket["id"], "type": type_,
                                  "actor_id": actor_id, "data": data, "created_at": now()})

    channel = bot.get_channel(config.LOG_CHANNEL_ID) if config.LOG_CHANNEL_ID else None
    if channel is None:
        return
    emoji, template = DESCRIPTIONS.get(type_, ("info", "{ticket}: " + type_))
    values = {
        "actor": _mention(actor_id),
        "ticket": f"**Ticket #{ticket['id']:04d}** (<#{ticket['channel_id']}>)",
        "game": config.GAMES.get(ticket["game"], ticket["game"]),
        "runs": ticket["runs"],
        "from_": _mention(data.get("from")),
        "to": _mention(data.get("to")),
        "rating": data.get("rating", "?"),
        "reason": data.get("reason", "no reason"),
    }
    try:
        text = template.format(**values)
        await channel.send(view=Card(ui.TextDisplay(f"{E(emoji)} {text} · <t:{now()}:R>")),
                           allowed_mentions=discord.AllowedMentions.none())
    except Exception:
        log.warning("Could not post %s event to the log channel", type_, exc_info=True)
