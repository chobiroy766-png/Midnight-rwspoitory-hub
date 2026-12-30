import asyncio
import json
import re
import logging
from collections.abc import Iterable

import discord

import config
from database import DAY, now

log = logging.getLogger(__name__)

_fetching: set[int] = set()


def sid(value) -> str | None:
    return str(value) if value else None


def guild_of(bot) -> discord.Guild | None:
    return bot.get_guild(config.GUILD_ID) if config.GUILD_ID else next(iter(bot.guilds), None)


def _ref_from_user(user: discord.abc.User) -> dict:
    return {
        "id": str(user.id),
        "name": user.name,
        "display_name": user.display_name,
        "avatar_url": user.display_avatar.replace(size=128).url,
    }


async def remember(bot, users: Iterable[discord.abc.User]) -> None:
    rows = [(u.id, u.name, u.display_name, u.display_avatar.replace(size=128).url) for u in users if u and not u.bot]
    if rows:
        await bot.db.remember_users(rows)


async def _fetch_later(bot, user_id: int) -> None:
    try:
        user = await bot.fetch_user(user_id)
        await remember(bot, [user])
    except discord.HTTPException:
        pass
    finally:
        _fetching.discard(user_id)


async def user_refs(bot, ids: Iterable[int | None]) -> dict[int, dict]:
    wanted = {int(i) for i in ids if i}
    guild = guild_of(bot)
    refs, missing = {}, []
    for user_id in wanted:
        user = (guild.get_member(user_id) if guild else None) or bot.get_user(user_id)
        if user is not None:
            refs[user_id] = _ref_from_user(user)
        else:
            missing.append(user_id)
    if missing:
        placeholders = ",".join("?" * len(missing))
        for row in await bot.db.fetch_all(f"SELECT * FROM users WHERE id IN ({placeholders})", *missing):
            refs[row["id"]] = {"id": str(row["id"]), "name": row["name"], "display_name": row["display_name"],
                               "avatar_url": row["avatar_url"]}
    for user_id in wanted - refs.keys():
        refs[user_id] = {"id": str(user_id), "name": "unknown", "display_name": f"User {str(user_id)[-4:]}", "avatar_url": None}
        if user_id not in _fetching and len(_fetching) < 20:
            _fetching.add(user_id)
            asyncio.get_running_loop().create_task(_fetch_later(bot, user_id))
    return refs


async def user_ref(bot, user_id: int | None) -> dict | None:
    if not user_id:
        return None
    return (await user_refs(bot, [user_id]))[int(user_id)]



async def queue_positions(bot, games: Iterable[str]) -> dict[int, tuple[int, int | None]]:
    if not set(games):
        return {}
    queues = await bot.db.open_queues()
    return {row["id"]: (index, row["priority_until"]) for rows in queues.values() for index, row in enumerate(rows, start=1)}


async def tickets(bot, rows: list) -> list[dict]:
    if not rows:
        return []
    db = bot.db
    ids = [r["id"] for r in rows]
    marks = ",".join("?" * len(ids))
    from utils import service
    refs, vouch_rows, call_rows, positions, roblox = await asyncio.gather(
        user_refs(bot, [i for r in rows for i in (r["requester_id"], r["helper_id"], r["closed_by"])]),
        db.fetch_all(f"SELECT id, ticket_id, rating FROM vouches WHERE ticket_id IN ({marks})", *ids),
        db.fetch_all(f"SELECT ticket_id FROM alerts WHERE type = 'admin_call' AND status = 'open' AND ticket_id IN ({marks})", *ids),
        queue_positions(bot, [r["game"] for r in rows if r["status"] == "OPEN" and not r["closed_at"]]),
        service.roblox_many(db, [r["requester_id"] for r in rows]),
    )
    vouches = {v["ticket_id"]: v for v in vouch_rows}
    calls = {a["ticket_id"] for a in call_rows}
    guild = guild_of(bot)
    out = []
    for r in rows:
        vouch = vouches.get(r["id"])
        open_ = not r["closed_at"]
        out.append({
            "id": r["id"],
            "status": r["status"],
            "game": r["game"],
            "runs": r["runs"],
            "notes": r["notes"],
            "is_booster": bool(r["is_booster"]),
            "customer": refs[r["requester_id"]],
            "helper": refs.get(r["helper_id"]),
            "channel_id": str(r["channel_id"]),
            "discord_url": f"https://discord.com/channels/{guild.id}/{r['channel_id']}" if open_ and guild else None,
            "created_at": r["created_at"],
            "claimed_at": r["claimed_at"],
            "completed_at": r["completed_at"],
            "closed_at": r["closed_at"],
            "closed_by": refs.get(r["closed_by"]),
            "close_reason": r["close_reason"],
            "last_activity_at": r["last_activity_at"] or r["created_at"],
            "queue_position": positions.get(r["id"], (None, None))[0],
            "priority_until": positions.get(r["id"], (None, None))[1],
            "admin_call_open": r["id"] in calls,
            "vouch": {"id": vouch["id"], "rating": vouch["rating"]} if vouch else None,
            "roblox": roblox.get(r["requester_id"]),
        })
    return out


async def ticket(bot, row) -> dict:
    return (await tickets(bot, [row]))[0]



_USER_KEYS = ("from", "to", "previous_helper", "assigned_by")


async def events(bot, rows: list) -> list[dict]:
    parsed = [(r, json.loads(r["data"] or "{}")) for r in rows]
    ids = [r["actor_id"] for r, _ in parsed] + [d.get(k) for _, d in parsed for k in _USER_KEYS]
    refs = await user_refs(bot, ids)
    out = []
    for r, data in parsed:
        for key in _USER_KEYS:
            if data.get(key):
                data[key] = refs.get(int(data[key]))
        out.append({
            "id": r["id"],
            "ticket_id": r["ticket_id"],
            "type": r["type"],
            "actor": refs.get(r["actor_id"]),
            "data": data,
            "created_at": r["created_at"],
        })
    return out



VOUCH_SELECT = "SELECT v.*, t.game, t.runs FROM vouches v JOIN tickets t ON t.id = v.ticket_id"


async def vouches(bot, rows: list) -> list[dict]:
    refs = await user_refs(bot, [i for r in rows for i in (r["helper_id"], r["requester_id"])])
    return [{
        "id": r["id"],
        "ticket_id": r["ticket_id"],
        "game": r["game"],
        "rating": r["rating"],
        "comment": r["comment"],
        "helper": refs[r["helper_id"]],
        "customer": refs[r["requester_id"]],
        "card_url": f"/api/vouches/{r['id']}/card.png",
        "created_at": r["created_at"],
    } for r in rows]



_MENTION = re.compile(r"<@!?(\d+)>")


async def alerts(bot, rows: list) -> list[dict]:
    mentioned = [int(m) for r in rows for m in _MENTION.findall(r["message"] or "")]
    refs = await user_refs(bot, [i for r in rows for i in (r["raised_by"], r["resolved_by"])] + mentioned)
    return [{
        "id": r["id"],
        "type": r["type"],
        "ticket_id": r["ticket_id"],
        "raised_by": refs.get(r["raised_by"]),
        "message": _MENTION.sub(lambda m: "@" + refs.get(int(m.group(1)), {}).get("display_name", "unknown"), r["message"] or ""),
        "status": r["status"],
        "created_at": r["created_at"],
        "resolved_by": refs.get(r["resolved_by"]),
        "resolved_at": r["resolved_at"],
    } for r in rows]



def helper_ids(bot) -> set[int]:
    guild = guild_of(bot)
    ids = set()
    if guild:
        for role_id in (config.HELPER_ROLE_ID, *config.GAME_HELPER_ROLES.values()):
            role = guild.get_role(role_id) if role_id else None
            if role:
                ids.update(m.id for m in role.members if not m.bot)
    return ids


def member_games(bot, user_id: int) -> list[str]:
    guild = guild_of(bot)
    member = guild.get_member(user_id) if guild else None
    if member is None:
        return []
    role_ids = {r.id for r in member.roles}
    return [code for code, role_id in config.GAME_HELPER_ROLES.items() if role_id and role_id in role_ids]


async def helper_summaries(bot, ids: Iterable[int]) -> list[dict]:
    ids = sorted({int(i) for i in ids})
    if not ids:
        return []
    db = bot.db
    marks = ",".join("?" * len(ids))
    t = now()
    from utils import community, extras, loa
    stat_rows, carry_rows, active_rows, last_rows, board, refs, imported, reached = await asyncio.gather(
        db.fetch_all(
            "SELECT helper_id, COUNT(*) FILTER (WHERE created_at >= ?) AS day, COUNT(*) FILTER (WHERE created_at >= ?) AS week, "
            "COUNT(*) FILTER (WHERE created_at >= ?) AS month, COUNT(*) AS total, AVG(rating)::float8 AS average "
            f"FROM vouches WHERE helper_id IN ({marks}) GROUP BY helper_id", t - DAY, t - 7 * DAY, t - 30 * DAY, *ids),
        db.fetch_all(f"SELECT helper_id, COUNT(*) AS n FROM tickets WHERE status = 'COMPLETED' AND helper_id IN ({marks}) "
                     "GROUP BY helper_id", *ids),
        db.fetch_all(f"SELECT helper_id, COUNT(*) AS n FROM tickets WHERE status = 'IN_PROGRESS' AND closed_at IS NULL "
                     f"AND helper_id IN ({marks}) GROUP BY helper_id", *ids),
        db.fetch_all(f"SELECT actor_id, MAX(created_at) AS at FROM ticket_events WHERE actor_id IN ({marks}) GROUP BY actor_id", *ids),
        db.leaderboard(0, limit=100_000),
        user_refs(bot, ids),
        db.imported_totals(ids),
        community.helper_milestones(db, ids),
    )
    months = await extras.hotm_months(db, ids)
    stats = {r["helper_id"]: r for r in stat_rows}
    carries = {r["helper_id"]: r["n"] for r in carry_rows}
    active = {r["helper_id"]: r["n"] for r in active_rows}
    last = {r["actor_id"]: r["at"] for r in last_rows}
    ranks = {row["helper_id"]: i for i, row in enumerate(board, start=1)}
    out = []
    for user_id in ids:
        s = stats.get(user_id)
        extra, extra_points = imported.get(user_id, (0, 0))
        total = (s["total"] if s else 0) + extra
        points = (s["average"] * s["total"] if s and s["average"] else 0) + extra_points
        out.append({
            "user": refs[user_id],
            "games": member_games(bot, user_id),
            "vouches": {**{k: (s[k] if s else 0) for k in ("day", "week", "month")}, "total": total},
            "imported_vouches": extra,
            "average_rating": round(points / total, 2) if total else None,
            "carries_completed": carries.get(user_id, 0),
            "active_tickets": active.get(user_id, 0),
            "last_active_at": last.get(user_id),
            "rank": ranks.get(user_id),
            "on_duty": community.on_duty(user_id),
            "loa_until": loa.until(user_id),
            "helper_of_month": months.get(user_id, []),
            "milestones": reached.get(user_id, []),
        })
    return out



async def loas(bot, rows: list) -> list[dict]:
    from utils import loa
    refs = await user_refs(bot, [i for r in rows for i in (r["user_id"], r["reviewed_by"], r["created_by"])])
    return [{
        "id": r["id"],
        "user": refs.get(r["user_id"]),
        "start_at": r["start_at"],
        "end_at": r["end_at"],
        "reason": r["reason"],
        "status": r["status"],
        "state": loa.state(r),
        "created_at": r["created_at"],
        "created_by": refs.get(r["created_by"]),
        "reviewed_by": refs.get(r["reviewed_by"]),
        "reviewed_at": r["reviewed_at"],
        "review_note": r["review_note"],
        "ended_at": r["ended_at"],
    } for r in rows]


async def applications(bot, rows: list) -> list[dict]:
    refs = await user_refs(bot, [i for r in rows for i in (r["user_id"], r["reviewed_by"])])
    guild = guild_of(bot)
    out = []
    for r in rows:
        member = guild.get_member(r["user_id"]) if guild else None
        out.append({
            "user": refs[r["user_id"]],
            "status": r["status"],
            "favorite_games": r["favorite_games"] or "",
            "experience": r["experience"] or "",
            "availability": r["availability"] or "",
            "account_created_at": int(discord.utils.snowflake_time(r["user_id"]).timestamp()),
            "joined_at": int(member.joined_at.timestamp()) if member and member.joined_at else None,
            "applied_at": r["applied_at"],
            "reviewed_by": refs.get(r["reviewed_by"]),
            "reviewed_at": r["reviewed_at"],
            "deny_reason": r["deny_reason"],
            "previous_applications": max(0, (r["application_count"] or 1) - 1),
        })
    return out


async def blacklist(bot, rows: list) -> list[dict]:
    refs = await user_refs(bot, [i for r in rows for i in (r["user_id"], r["added_by"])])
    return [{
        "user": refs[r["user_id"]],
        "reason": r["reason"],
        "added_by": refs[r["added_by"]],
        "added_at": r["added_at"],
        "expires_at": r["expires_at"],
    } for r in rows]
