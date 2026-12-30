import asyncio
import logging

import discord
from discord import ui

import config
from utils.ui import Card

log = logging.getLogger(__name__)

NAMES = ("Rookie", "Skilled", "Veteran", "Elite", "Master")
COLORS = {"Rookie": "#7BD88F", "Skilled": "#4FC3F7", "Veteran": "#B388FF", "Elite": "#FF8A65", "Master": "#FFD54F"}
NONE = {"name": "Carrier", "color": "#9396A6"}


def tier_for(carries: int) -> dict:
    steps = [(config.CARRIER_STEPS[n], n) for n in NAMES]
    current, index = None, -1
    for i, (minimum, name) in enumerate(steps):
        if carries >= minimum:
            current, index = name, i
    nxt = steps[index + 1] if index + 1 < len(steps) else None
    base = {"name": current, "color": COLORS[current]} if current else dict(NONE)
    return {**base, "carries": carries, "next": nxt[1] if nxt else None, "next_at": nxt[0] if nxt else None,
            "ranked": current is not None}


async def carries_of(db, user_id: int) -> int:
    row = await db.fetch_one("SELECT COUNT(*) AS n FROM tickets WHERE helper_id = ? AND status = 'COMPLETED'", user_id)
    return row["n"]


async def all_carries(db) -> dict[int, int]:
    rows = await db.fetch_all("SELECT helper_id, COUNT(*) AS n FROM tickets WHERE status = 'COMPLETED' AND helper_id IS NOT NULL GROUP BY helper_id")
    return {r["helper_id"]: r["n"] for r in rows}


def role_ids() -> dict[str, int]:
    return {name: rid for name, rid in config.CARRIER_ROLES.items() if rid}


async def sync_role(bot, member: discord.Member, name: str | None) -> bool:
    roles = role_ids()
    if not roles or member is None or member.bot:
        return False
    want = roles.get(name) if name else None
    current = {r.id for r in member.roles}
    remove = [r for r in (member.guild.get_role(rid) for rid in roles.values() if rid in current and rid != want) if r is not None]
    add = member.guild.get_role(want) if want and want not in current else None
    if not remove and add is None:
        return False
    try:
        if remove:
            await member.remove_roles(*remove, reason="Carrier level changed")
        if add is not None:
            await member.add_roles(add, reason=f"Reached {name} carrier")
    except discord.HTTPException as exc:
        log.warning("Could not update carrier role of %s: %s", member.id, exc)
        return False
    return True


async def sync_all(bot, guild: discord.Guild) -> int:
    carries = await all_carries(bot.db)
    ids = set(role_ids().values())
    targets = {m.id for m in guild.members if any(r.id in ids for r in m.roles)} | set(carries)
    changed = 0
    for user_id in targets:
        member = guild.get_member(user_id)
        if member is None:
            continue
        tier = tier_for(carries.get(user_id, 0))
        if await sync_role(bot, member, tier["name"] if tier["ranked"] else None):
            changed += 1
            await asyncio.sleep(0.6)
    return changed


async def stats(db) -> dict:
    carries = await all_carries(db)
    tiers: dict[str, int] = {}
    for n in carries.values():
        tier = tier_for(n)
        if tier["ranked"]:
            tiers[tier["name"]] = tiers.get(tier["name"], 0) + 1
    return {"tiers": tiers, "carriers": len(carries)}


def levelup_card(user_id: int, tier: dict) -> Card:
    nxt = f" Next up: **{tier['next']}** at {tier['next_at']} carries." if tier["next"] else " That's the top carrier level!"
    return Card(ui.TextDisplay(f"## ⬆️ Carrier level up!\n<@{user_id}> is now a **{tier['name']}** carrier with "
                               f"{tier['carries']} finished carries.{nxt}"),
                color=int(tier["color"].lstrip("#"), 16))


async def on_finished(bot, helper_id: int) -> None:
    if not config.CARRIER_LEVELS_ENABLED or not helper_id:
        return
    carries = await carries_of(bot.db, helper_id)
    tier, before = tier_for(carries), tier_for(max(0, carries - 1))
    guild = bot.get_guild(config.GUILD_ID) if config.GUILD_ID else None
    member = guild.get_member(helper_id) if guild else None
    if member is not None:
        await sync_role(bot, member, tier["name"] if tier["ranked"] else None)
    if not tier["ranked"] or tier["name"] == before["name"]:
        return
    card = levelup_card(helper_id, tier)
    channel = bot.get_channel(config.LEVELUP_CHANNEL_ID) if config.LEVELUP_ENABLED and config.LEVELUP_CHANNEL_ID else None
    try:
        if channel is not None:
            await channel.send(view=card, allowed_mentions=discord.AllowedMentions(users=[discord.Object(helper_id)]))
        if member is not None:
            await member.send(view=card)
    except discord.HTTPException as exc:
        log.warning("Carrier level up for %s failed: %s", helper_id, exc)
