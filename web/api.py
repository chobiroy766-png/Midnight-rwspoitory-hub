import asyncio
import base64
import json
import re
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import discord
from aiohttp import web

import config
import emoji_map
import settings
from cogs import ticket_system as ts
from database import DAY, now
from utils import ai, community, files, heavy, priority, service, vouch_template
from utils import chest as K
from web import actions, serialize as S
from web.actions import ActionError
from web.auth import access, can_manage_code_hunt

def error(status: int, code: str, message: str) -> web.Response:
    return web.json_response({"error": {"code": code, "message": message}}, status=status)


def ok(data) -> web.Response:
    return web.json_response(data)


def no_content() -> web.Response:
    return web.Response(status=204)


def _int(value, default=None):
    try:
        return int(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _csv(value: str | None) -> list[str]:
    return [v for v in (value or "").split(",") if v]


async def _body(request: web.Request) -> dict:
    if not request.can_read_body:
        return {}
    try:
        data = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ActionError(400, "invalid_json", "The request body isn't valid JSON.")
    return data if isinstance(data, dict) else {}


def _bot(request: web.Request):
    return request.app["bot"]


def _actor(request: web.Request) -> discord.abc.User:
    return request["actor"]


def _pct(current, previous) -> float | None:
    if current is None or not previous:
        return None
    return round((current - previous) * 100 / previous, 1)


def _round(value):
    return round(value) if value is not None else None


def _day(ts_: int) -> str:
    return datetime.fromtimestamp(ts_, tz=timezone.utc).strftime("%Y-%m-%d")


def _days(start: int, end: int) -> list[str]:
    first = datetime.fromtimestamp(start, tz=timezone.utc).date()
    last = datetime.fromtimestamp(end, tz=timezone.utc).date()
    return [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]


def _online(member: discord.Member | None) -> bool:
    return bool(member and member.status != discord.Status.offline)


async def me(request: web.Request) -> web.Response:
    bot = _bot(request)
    user_id = request.get("user_id")
    if not user_id:
        return error(401, "unauthenticated", "Please log in.")
    level, games = await access(bot, user_id)
    return ok({"user": await S.user_ref(bot, user_id), "is_admin": level == "admin", "level": level, "games": games,
               "can_manage_code_hunt": await can_manage_code_hunt(bot, user_id)})


async def health(request: web.Request) -> web.Response:
    bot = _bot(request)
    return ok({"ok": True, "bot_ready": bot.is_ready(), "time": now(),
               "code_hunt_ready": bot.get_cog("CodeHunt") is not None})


_public_cache: tuple[float, dict] | None = None


async def public_summary(request: web.Request) -> web.Response:
    global _public_cache
    if _public_cache and time.monotonic() - _public_cache[0] < 60:
        return ok(_public_cache[1])
    bot = _bot(request)
    guild = S.guild_of(bot)
    day = now() - now() % DAY
    row = await bot.db.fetch_one(
        "SELECT COUNT(*) FILTER (WHERE status = 'COMPLETED') AS carries, "
        "COUNT(*) FILTER (WHERE status = 'COMPLETED' AND completed_at >= ?) AS today, "
        "COUNT(*) FILTER (WHERE status = 'OPEN' AND closed_at IS NULL) AS waiting FROM tickets", day)
    vouch = await bot.db.fetch_one("SELECT COUNT(*) AS n, AVG(rating)::float8 AS avg FROM vouches")
    helpers = S.helper_ids(bot)
    data = {
        "name": guild.name if guild else config.BRAND_NAME,
        "icon_url": str(guild.icon.replace(size=128).url) if guild and guild.icon else None,
        "members": guild.member_count if guild else None,
        "helpers": len(helpers),
        "helpers_online": sum(_online(guild.get_member(i)) and community.on_duty(i) for i in helpers) if guild else 0,
        "carries": row["carries"],
        "carries_today": row["today"],
        "waiting": row["waiting"],
        "vouches": vouch["n"],
        "rating": round(vouch["avg"], 2) if vouch["avg"] else None,
    }
    _public_cache = (time.monotonic(), data)
    return ok(data)


async def kpis(bot) -> dict:
    db, t = bot.db, now()
    tk, vo = await asyncio.gather(db.fetch_one(
        "SELECT COUNT(*) FILTER (WHERE status = 'OPEN' AND closed_at IS NULL) AS open, "
        "COUNT(*) FILTER (WHERE status = 'IN_PROGRESS' AND closed_at IS NULL) AS in_progress, "
        "COUNT(*) FILTER (WHERE completed_at >= ?) AS completed, "
        "COUNT(*) FILTER (WHERE completed_at >= ? AND completed_at < ?) AS completed_prev, "
        "AVG(CASE WHEN claimed_at >= ? THEN claimed_at - created_at END)::float8 AS claim, "
        "AVG(CASE WHEN claimed_at >= ? AND claimed_at < ? THEN claimed_at - created_at END)::float8 AS claim_prev, "
        "AVG(CASE WHEN completed_at >= ? THEN completed_at - claimed_at END)::float8 AS carry, "
        "AVG(CASE WHEN completed_at >= ? AND completed_at < ? THEN completed_at - claimed_at END)::float8 AS carry_prev "
        "FROM tickets",
        t - DAY, t - 2 * DAY, t - DAY, t - DAY, t - 2 * DAY, t - DAY, t - DAY, t - 2 * DAY, t - DAY,
    ), db.fetch_one(
        "SELECT COUNT(*) FILTER (WHERE created_at >= ?) AS today, COUNT(*) FILTER (WHERE created_at >= ? AND created_at < ?) AS prev, "
        "AVG(CASE WHEN created_at >= ? THEN rating END)::float8 AS r7, "
        "AVG(CASE WHEN created_at >= ? AND created_at < ? THEN rating END)::float8 AS r7_prev FROM vouches",
        t - DAY, t - 2 * DAY, t - DAY, t - 7 * DAY, t - 14 * DAY, t - 7 * DAY,
    ))
    guild = S.guild_of(bot)
    active = sum(_online(guild.get_member(i)) and community.on_duty(i) for i in S.helper_ids(bot)) if guild else 0
    r7 = round(vo["r7"], 2) if vo["r7"] else None
    return {
        "open": tk["open"], "in_progress": tk["in_progress"], "completed_today": tk["completed"],
        "avg_claim_seconds_today": _round(tk["claim"]), "avg_carry_seconds_today": _round(tk["carry"]),
        "vouches_today": vo["today"], "avg_rating_7d": r7, "helpers_active_now": active,
        "trends": {
            "open": None, "in_progress": None, "helpers_active_now": None,
            "completed_today": _pct(tk["completed"], tk["completed_prev"]),
            "avg_claim_seconds_today": _pct(tk["claim"], tk["claim_prev"]),
            "avg_carry_seconds_today": _pct(tk["carry"], tk["carry_prev"]),
            "vouches_today": _pct(vo["today"], vo["prev"]),
            "avg_rating_7d": _pct(vo["r7"], vo["r7_prev"]),
        },
    }


async def queue_summary(bot) -> list[dict]:
    t, out = now(), []
    queues = await bot.db.open_queues()
    for code in config.GAMES:
        rows = queues.get(code, [])
        out.append({
            "game": code,
            "waiting": len(rows),
            "boosters": sum(1 for r in rows if r["is_booster"]),
            "longest_wait_seconds": t - min(r["created_at"] for r in rows) if rows else None,
        })
    return out


async def overview(request: web.Request) -> web.Response:
    bot, t = _bot(request), now()
    db = bot.db
    start = t - 13 * DAY
    alerts, activity, created, rating_rows, leaders, kpi, queue_info = await asyncio.gather(
        db.fetch_all("SELECT * FROM alerts WHERE status = 'open' ORDER BY created_at DESC"),
        db.fetch_all("SELECT * FROM ticket_events WHERE type != 'note' ORDER BY id DESC LIMIT 30"),
        db.fetch_all("SELECT created_at, status FROM tickets WHERE created_at >= ?", _day_start(start)),
        db.fetch_all("SELECT rating, COUNT(*) AS n FROM vouches WHERE created_at >= ? GROUP BY rating", t - 30 * DAY),
        db.leaderboard(t - 7 * DAY, 5),
        kpis(bot),
        queue_summary(bot),
    )
    days = {d: {"date": d, "OPEN": 0, "IN_PROGRESS": 0, "COMPLETED": 0, "CLOSED": 0} for d in _days(start, t)}
    for row in created:
        if (d := _day(row["created_at"])) in days:
            days[d][row["status"]] += 1
    ratings = {r["rating"]: r["n"] for r in rating_rows}
    top = [r["helper_id"] for r in leaders]
    summary_list, alert_json, activity_json = await asyncio.gather(
        S.helper_summaries(bot, top), S.alerts(bot, alerts), S.events(bot, activity))
    summaries = {s["user"]["id"]: s for s in summary_list}
    return ok({
        "kpis": kpi,
        "queue": queue_info,
        "alerts": alert_json,
        "activity": activity_json,
        "tickets_14d": list(days.values()),
        "ratings_30d": [{"rating": r, "count": ratings.get(r, 0)} for r in range(1, 6)],
        "top_helpers_week": [summaries[str(i)] for i in top if str(i) in summaries],
        "tickets_paused": config.TICKETS_PAUSED,
        "pause_reason": config.PAUSE_REASON,
        "open_reports": (await db.fetch_one("SELECT COUNT(*) AS n FROM reports WHERE status = 'open'"))["n"],
    })


def _day_start(ts_: int) -> int:
    d = datetime.fromtimestamp(ts_, tz=timezone.utc)
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


WAIT_SQL = ("CASE WHEN t.status = 'OPEN' THEN :now - t.created_at "
            "WHEN t.completed_at IS NOT NULL AND t.claimed_at IS NOT NULL THEN t.completed_at - t.claimed_at "
            "WHEN t.claimed_at IS NOT NULL THEN COALESCE(t.closed_at, :now) - t.claimed_at "
            "ELSE COALESCE(t.closed_at, :now) - t.created_at END")
SORTS = {
    "id": "t.id", "created_at": "t.created_at", "game": "t.game", "status": "t.status", "runs": "t.runs",
    "last_activity_at": "COALESCE(t.last_activity_at, t.created_at)", "wait": WAIT_SQL,
    "customer": "LOWER(COALESCE(cu.name, ''))", "helper": "LOWER(COALESCE(hu.name, ''))", "vouch": "COALESCE(v.rating, 0)",
}


def _matching_user_ids(bot, text: str, limit: int = 500) -> list[int]:
    text = text.casefold()
    guild = S.guild_of(bot)
    ids = []
    if guild:
        for member in guild.members:
            if text in member.name.casefold() or text in member.display_name.casefold():
                ids.append(member.id)
                if len(ids) >= limit:
                    break
    return ids


async def list_tickets(request: web.Request) -> web.Response:
    bot, q = _bot(request), request.query
    where, params = ["1 = 1"], {"now": now()}

    def add(sql: str, **values):
        where.append(sql)
        params.update(values)

    if statuses := [s for s in _csv(q.get("status")) if s in ts.STATUS]:
        add("t.status IN (" + ",".join(f":st{i}" for i in range(len(statuses))) + ")", **{f"st{i}": s for i, s in enumerate(statuses)})
    if games := _csv(q.get("game")):
        add("t.game IN (" + ",".join(f":g{i}" for i in range(len(games))) + ")", **{f"g{i}": g for i, g in enumerate(games)})
    if helper := _int(q.get("helper_id")):
        add("t.helper_id = :helper", helper=helper)
    if q.get("booster") == "true":
        add("t.is_booster = 1")
    if (start := _int(q.get("from"))) is not None:
        add("t.created_at >= :from_", from_=start)
    if (end := _int(q.get("to"))) is not None:
        add("t.created_at <= :to_", to_=end)
    if q.get("attention") == "true":
        add("(t.closed_at IS NULL AND ((t.status = 'OPEN' AND t.created_at < :wait_limit) OR t.warned_at IS NOT NULL "
            "OR t.id IN (SELECT ticket_id FROM alerts WHERE status = 'open' AND ticket_id IS NOT NULL)))",
            wait_limit=now() - config.LONG_WAIT_MINUTES * 60)
    if text := (q.get("q") or "").strip():
        conds = ["LOWER(COALESCE(t.notes, '')) LIKE :like",
                 "t.id IN (SELECT ticket_id FROM ticket_events WHERE type = 'note' AND LOWER(data) LIKE :like)",
                 "LOWER(COALESCE(cu.name, '')) LIKE :like", "LOWER(COALESCE(cu.display_name, '')) LIKE :like",
                 "LOWER(COALESCE(hu.name, '')) LIKE :like", "LOWER(COALESCE(hu.display_name, '')) LIKE :like"]
        params["like"] = f"%{text.lower()}%"
        if text.lstrip("#").isdigit():
            conds.append("t.id = :tid OR t.requester_id = :tid OR t.helper_id = :tid")
            params["tid"] = int(text.lstrip("#"))
        if ids := _matching_user_ids(bot, text):
            marks = ",".join(str(i) for i in ids)
            conds.append(f"t.requester_id IN ({marks}) OR t.helper_id IN ({marks})")
        where.append("(" + " OR ".join(f"({c})" for c in conds) + ")")

    sort = q.get("sort") or "-created_at"
    column = SORTS.get(sort.lstrip("-"), "t.created_at")
    direction = "DESC" if sort.startswith("-") else "ASC"
    page = max(1, _int(q.get("page"), 1))
    size = min(100, max(1, _int(q.get("page_size"), 25)))
    joins = ("FROM tickets t LEFT JOIN users cu ON cu.id = t.requester_id LEFT JOIN users hu ON hu.id = t.helper_id "
             "LEFT JOIN vouches v ON v.ticket_id = t.id")
    clause = " AND ".join(where)
    total = (await _named_one(bot, f"SELECT COUNT(*) AS n {joins} WHERE {clause}", params))["n"]
    rows = await _named_all(bot, f"SELECT t.* {joins} WHERE {clause} ORDER BY {column} {direction}, t.id {direction} "
                                 f"LIMIT {size} OFFSET {(page - 1) * size}", params)
    return ok({"items": await S.tickets(bot, rows), "total": total, "page": page, "page_size": size})


async def _named_all(bot, sql: str, params: dict):
    return await bot.db.fetch_named(sql, params)


async def _named_one(bot, sql: str, params: dict):
    rows = await _named_all(bot, sql, params)
    return rows[0] if rows else None


async def ticket_detail(request: web.Request) -> web.Response:
    bot = _bot(request)
    ticket_id = _int(request.match_info["id"])
    row = await bot.db.ticket(ticket_id) if ticket_id else None
    if row is None:
        return error(404, "not_found", "Ticket not found.")
    events = await S.events(bot, await bot.db.fetch_all("SELECT * FROM ticket_events WHERE ticket_id = ? ORDER BY id", ticket_id))
    transcript = None
    if row["transcript_pages"]:
        transcript = {"pages": [f"/api/transcripts/{ticket_id}/page-{n}.png" for n in range(1, row["transcript_pages"] + 1)],
                      "txt_url": f"/api/transcripts/{ticket_id}/transcript.txt"}
    vouch = await bot.db.fetch_one(f"{S.VOUCH_SELECT} WHERE v.ticket_id = ?", ticket_id)
    return ok({
        "customer_notes": await _user_notes(bot, row["requester_id"]),
        "ticket": await S.ticket(bot, row),
        "events": [e for e in events if e["type"] != "note"],
        "transcript": transcript,
        "vouch": (await S.vouches(bot, [vouch]))[0] if vouch else None,
        "notes": [e for e in events if e["type"] == "note"],
    })


async def assign_ticket(request: web.Request) -> web.Response:
    data = await _body(request)
    helper_id = _int(data.get("helper_id"))
    if not helper_id:
        return error(400, "invalid_helper", "helper_id is required.")
    row = await actions.assign(_bot(request), _int(request.match_info["id"]), helper_id, _actor(request))
    return ok(await S.ticket(_bot(request), row))


async def unclaim_ticket(request: web.Request) -> web.Response:
    row = await actions.unclaim(_bot(request), _int(request.match_info["id"]), _actor(request))
    return ok(await S.ticket(_bot(request), row))


async def close_ticket(request: web.Request) -> web.Response:
    reason = str((await _body(request)).get("reason") or "").strip()
    if not reason:
        return error(400, "reason_required", "A reason is required.")
    row = await actions.close(_bot(request), _int(request.match_info["id"]), _actor(request), reason[:300])
    return ok(await S.ticket(_bot(request), row))


async def bulk_close(request: web.Request) -> web.Response:
    data = await _body(request)
    reason = str(data.get("reason") or "").strip()
    ids = [i for i in (_int(x) for x in data.get("ids") or []) if i]
    if not reason or not ids:
        return error(400, "invalid_request", "ids and reason are required.")
    return ok(await actions.bulk_close(_bot(request), ids[:100], _actor(request), reason[:300]))


async def add_note(request: web.Request) -> web.Response:
    text = str((await _body(request)).get("text") or "").strip()
    if not text:
        return error(400, "text_required", "The note can't be empty.")
    row = await actions.add_note(_bot(request), _int(request.match_info["id"]), _actor(request), text[:2000])
    return ok((await S.events(_bot(request), [row]))[0])


def _game_online_helpers(bot, game: str) -> int:
    guild = S.guild_of(bot)
    if guild is None:
        return 0
    return len(community.available_helpers(guild, game))


async def queue_columns(bot) -> list[dict]:
    queues = await bot.db.open_queues()
    games = list(config.enabled_games())
    serialized = await S.tickets(bot, [row for code in games for row in queues.get(code, [])])
    by_id = {t["id"]: t for t in serialized}
    return [{"game": code, "online_helpers": _game_online_helpers(bot, code),
             "tickets": [by_id[row["id"]] for row in queues.get(code, [])]} for code in games]


async def priority_history(request: web.Request) -> web.Response:
    bot = _bot(request)
    guild = S.guild_of(bot)
    if not guild:
        return error(503, "not_ready", "The server is unavailable.")
    stamp = now()
    before = _int(request.query.get("before"))
    if before is not None and not 0 < before < 2 ** 63:
        return error(400, "invalid_cursor", "Invalid history page.")
    rows = await bot.db.fetch_all(
        "SELECT * FROM carry_priority WHERE guild_id = ? AND expires_at > ? ORDER BY expires_at",
        guild.id, stamp)
    past = await bot.db.fetch_all(
        "SELECT * FROM carry_priority WHERE guild_id = ? AND expires_at <= ? AND id < ? ORDER BY id DESC LIMIT 26",
        guild.id, stamp, before or 2 ** 63 - 1)
    entries = [*rows, *past[:25]]
    refs = await S.user_refs(bot, [uid for r in entries for uid in (r["user_id"], r["granted_by"])])
    return ok({"entries": [{"id": r["id"], "user": refs[r["user_id"]], "admin": refs[r["granted_by"]],
                             "reason": r["reason"], "granted_at": r["granted_at"], "expires_at": r["expires_at"],
                             "grant_dm": r["grant_dm"], "expiry_dm": r["expiry_dm"]} for r in entries],
               "next": past[24]["id"] if len(past) > 25 else None})


async def grant_priority(request: web.Request) -> web.Response:
    bot, body = _bot(request), await _body(request)
    user_id = body.get("user_id")
    hours, reason = body.get("hours"), body.get("reason", "")
    if not isinstance(user_id, str) or not re.fullmatch(r"[0-9]{15,19}", user_id) or not 0 < int(user_id) < 2 ** 63:
        return error(400, "invalid_user", "Choose a server member.")
    if type(hours) is not int or not 1 <= hours <= 8760:
        return error(400, "invalid_duration", "Choose a duration between one hour and 365 days.")
    if not isinstance(reason, str) or len(reason) > 200:
        return error(400, "invalid_reason", "Use up to 200 characters for the award note.")
    member = await actions._member(bot, int(user_id))
    if member.bot:
        return error(400, "invalid_user", "Choose a member who is not a bot.")
    actor = _actor(request)
    award = await bot.db.grant_priority(member.guild.id, member.id, actor.id, hours * 3600, reason.strip())
    if not award:
        return error(409, "already_active", "This member already has Priority Carry. Check the active list.")
    await bot.db.audit(actor.id, "carry.priority_granted", str(member.id),
                       {"award": award["id"], "hours": hours, "expires_at": award["expires_at"]})
    await priority.notify(bot, award)
    return ok({"expires_at": award["expires_at"]})


async def queue(request: web.Request) -> web.Response:
    return ok(await queue_columns(_bot(request)))


def _sort_value(summary: dict, path: list[str]):
    if path[0] == "user":
        return str(summary["user"].get(path[1] if len(path) > 1 else "name") or "").lower()
    value = summary
    for key in path:
        value = value.get(key) if isinstance(value, dict) else None
    return value if isinstance(value, (int, float)) else -1


async def all_helper_ids(bot) -> set[int]:
    ids = S.helper_ids(bot)
    ids.update(r["user_id"] for r in await bot.db.fetch_all("SELECT user_id FROM helpers WHERE status = 'APPROVED'"))
    guild = S.guild_of(bot)
    if guild and guild.chunked:
        ids = {i for i in ids if guild.get_member(i) is not None}
    return ids


async def helpers(request: web.Request) -> web.Response:
    bot, q = _bot(request), request.query
    summaries = await S.helper_summaries(bot, await all_helper_ids(bot))
    if game := q.get("game"):
        summaries = [s for s in summaries if game in s["games"]]
    sort = q.get("sort") or "-vouches.week"
    path = sort.lstrip("-").split(".")
    summaries.sort(key=lambda s: (_sort_value(s, path) is None, _sort_value(s, path)), reverse=sort.startswith("-"))
    return ok(summaries)


async def helper_detail(request: web.Request) -> web.Response:
    bot = _bot(request)
    user_id = _int(request.match_info["id"])
    if not user_id:
        return error(404, "not_found", "Helper not found.")
    db, t = bot.db, now()
    summary = (await S.helper_summaries(bot, [user_id]))[0]
    dist = {r["rating"]: r["n"] for r in await db.fetch_all(
        "SELECT rating, COUNT(*) AS n FROM vouches WHERE helper_id = ? GROUP BY rating", user_id)}
    for rating, n in (await db.imported_distribution(user_id)).items():
        dist[rating] = dist.get(rating, 0) + n
    per_day = {d: 0 for d in _days(t - 29 * DAY, t)}
    for r in await db.fetch_all("SELECT created_at FROM vouches WHERE helper_id = ? AND created_at >= ?", user_id, _day_start(t - 29 * DAY)):
        if (d := _day(r["created_at"])) in per_day:
            per_day[d] += 1
    times = await db.fetch_one(
        "SELECT AVG(CASE WHEN claimed_at IS NOT NULL THEN claimed_at - created_at END)::float8 AS claim, "
        "AVG(CASE WHEN completed_at IS NOT NULL AND claimed_at IS NOT NULL THEN completed_at - claimed_at END)::float8 AS carry, "
        "COUNT(*) FILTER (WHERE status = 'COMPLETED') AS completed FROM tickets WHERE helper_id = ?", user_id)
    dropped = (await db.fetch_one(
        "SELECT COUNT(*) AS n FROM ticket_events WHERE type = 'unclaimed' AND (data::jsonb ->> 'previous_helper')::bigint = ?",
        user_id))["n"]
    ended = times["completed"] + dropped
    vouch_rows = await db.fetch_all(f"{S.VOUCH_SELECT} WHERE v.helper_id = ? ORDER BY v.id DESC LIMIT 12", user_id)
    active = await db.fetch_all("SELECT * FROM tickets WHERE helper_id = ? AND status = 'IN_PROGRESS' AND closed_at IS NULL", user_id)
    history = await db.fetch_all("SELECT * FROM tickets WHERE helper_id = ? AND status != 'IN_PROGRESS' ORDER BY created_at DESC LIMIT 40", user_id)
    application = await db.fetch_one("SELECT * FROM helpers WHERE user_id = ? AND favorite_games IS NOT NULL", user_id)
    return ok({
        "summary": summary,
        "rating_distribution": [{"rating": r, "count": dist.get(r, 0)} for r in range(1, 6)],
        "vouches_over_time": [{"date": d, "count": n} for d, n in per_day.items()],
        "avg_claim_seconds": _round(times["claim"]),
        "avg_carry_seconds": _round(times["carry"]),
        "completion_rate": round(times["completed"] / ended, 3) if ended else None,
        "recent_vouches": await S.vouches(bot, vouch_rows),
        "active_tickets": await S.tickets(bot, active),
        "history": await S.tickets(bot, history),
        "application": (await S.applications(bot, [application]))[0] if application else None,
    })


async def leaderboard(request: web.Request) -> web.Response:
    bot = _bot(request)
    period = request.query.get("period", "week")
    since = {"day": now() - DAY, "week": now() - 7 * DAY, "month": now() - 30 * DAY}.get(period, 0)
    order = [r["helper_id"] for r in await bot.db.leaderboard(since, 50)]
    summaries = {s["user"]["id"]: s for s in await S.helper_summaries(bot, order)}
    result = []
    for position, helper_id in enumerate(order, start=1):
        if (s := summaries.get(str(helper_id))) is not None:
            result.append({**s, "rank": position})
    return ok(result)


async def set_helper_games(request: web.Request) -> web.Response:
    bot = _bot(request)
    user_id = _int(request.match_info["id"])
    wanted = set((await _body(request)).get("games") or [])
    if missing := [g for g in wanted if not config.GAME_HELPER_ROLES.get(g)]:
        return error(400, "no_role", f"No helper role is configured for {', '.join(sorted(missing))} (Settings → Games).")
    member = await actions._member(bot, user_id)
    guild = member.guild
    add = [guild.get_role(config.GAME_HELPER_ROLES[g]) for g in wanted]
    remove = [guild.get_role(r) for g, r in config.GAME_HELPER_ROLES.items() if r and g not in wanted]
    try:
        if add := [r for r in add if r and r not in member.roles]:
            await member.add_roles(*add, reason=f"Game roles set by {_actor(request)} in the dashboard")
        if remove := [r for r in remove if r and r in member.roles]:
            await member.remove_roles(*remove, reason=f"Game roles set by {_actor(request)} in the dashboard")
    except discord.Forbidden:
        return error(403, "forbidden", "The bot can't manage these roles. Move its role above them.")
    await bot.db.audit(_actor(request).id, "helper.games", f"<@{user_id}>", {"games": sorted(wanted)})
    return ok((await S.helper_summaries(bot, [user_id]))[0])


async def remove_helper(request: web.Request) -> web.Response:
    bot = _bot(request)
    user_id = _int(request.match_info["id"])
    reason = str((await _body(request)).get("reason") or "").strip()
    if not reason:
        return error(400, "reason_required", "A reason is required.")
    member = await actions._member(bot, user_id)
    role_ids = {config.HELPER_ROLE_ID, *config.GAME_HELPER_ROLES.values()} - {0}
    roles = [r for r in member.roles if r.id in role_ids]
    try:
        if roles:
            await member.remove_roles(*roles, reason=f"Removed as helper by {_actor(request)}: {reason}")
    except discord.Forbidden:
        return error(403, "forbidden", "The bot can't remove these roles. Move its role above them.")
    await bot.db.audit(_actor(request).id, "helper.removed", f"<@{user_id}>", {"reason": reason})
    return no_content()


async def list_imports(request: web.Request) -> web.Response:
    bot = _bot(request)
    rows = await bot.db.imported_vouches(_int(request.match_info["id"]))
    refs = await S.user_refs(bot, [r["added_by"] for r in rows])
    return ok([{"id": r["id"], "amount": r["amount"], "rating": r["rating"], "game": r["game"], "note": r["note"],
                "added_by": refs.get(r["added_by"]), "created_at": r["created_at"]} for r in rows])


async def add_import(request: web.Request) -> web.Response:
    from cogs.admin_tools import import_vouches
    bot = _bot(request)
    user_id = _int(request.match_info["id"])
    body = await _body(request)
    amount, rating = _int(body.get("amount")), _int(body.get("rating"), 5)
    game = body.get("game") or None
    note = str(body.get("note") or "").strip()[:200] or None
    if not amount or not 1 <= amount <= 100:
        return error(400, "invalid_amount", "Amount must be between 1 and 100.")
    if not rating or not 1 <= rating <= 5:
        return error(400, "invalid_rating", "Rating must be between 1 and 5.")
    if game is not None and game not in config.GAMES:
        return error(400, "invalid_game", "Unknown game.")
    user = await S.user_ref(bot, user_id)
    target = SimpleNamespace(id=user_id, mention=f"<@{user_id}>", display_name=user["display_name"] if user else str(user_id))
    stats = await import_vouches(bot, target, amount, rating, game, note, _actor(request))
    return ok({"import_id": stats["id"], "summary": (await S.helper_summaries(bot, [user_id]))[0]})


async def delete_import(request: web.Request) -> web.Response:
    bot = _bot(request)
    row = await bot.db.delete_imported_vouches(_int(request.match_info["id"]))
    if row is None:
        return error(404, "not_found", "Import not found.")
    await bot.db.audit(_actor(request).id, "vouch.import_removed", f"<@{row['helper_id']}>",
                       {"import_id": row["id"], "amount": row["amount"]})
    return no_content()


async def set_duty(request: web.Request) -> web.Response:
    bot = _bot(request)
    user_id = _int(request.match_info["id"])
    await community.set_duty(bot, user_id, bool((await _body(request)).get("on_duty")))
    return ok((await S.helper_summaries(bot, [user_id]))[0])


async def list_reports(request: web.Request) -> web.Response:
    bot = _bot(request)
    status = request.query.get("status")
    rows = await bot.db.fetch_all(
        "SELECT * FROM reports" + (" WHERE status = ?" if status in ("open", "resolved") else "") + " ORDER BY id DESC LIMIT 200",
        *([status] if status in ("open", "resolved") else []))
    refs = await S.user_refs(bot, [i for r in rows for i in (r["reporter_id"], r["helper_id"], r["resolved_by"])])
    return ok([{"id": r["id"], "reporter": refs.get(r["reporter_id"]), "helper": refs.get(r["helper_id"]),
                "ticket_id": r["ticket_id"], "reason": r["reason"], "status": r["status"], "note": r["note"],
                "created_at": r["created_at"], "resolved_by": refs.get(r["resolved_by"]), "resolved_at": r["resolved_at"]}
               for r in rows])


async def resolve_report(request: web.Request) -> web.Response:
    bot = _bot(request)
    note = str((await _body(request)).get("note") or "").strip()[:500] or None
    if not await community.resolve_report(bot, _int(request.match_info["id"]), _actor(request).id, note):
        return error(409, "conflict", "This report is already resolved or doesn't exist.")
    return no_content()


async def list_announcements(request: web.Request) -> web.Response:
    bot = _bot(request)
    rows = await bot.db.fetch_all("SELECT * FROM announcements ORDER BY id DESC LIMIT 50")
    refs = await S.user_refs(bot, [r["author_id"] for r in rows])
    guild = S.guild_of(bot)
    out = []
    for r in rows:
        channel = guild.get_channel(r["channel_id"]) if guild else None
        out.append({"id": r["id"], "channel_id": str(r["channel_id"]), "channel_name": channel.name if channel else None,
                    "title": r["title"], "body": r["body"], "color": r["color"], "ping_role_id": S.sid(r["ping_role_id"]),
                    "author": refs.get(r["author_id"]), "created_at": r["created_at"],
                    "url": f"https://discord.com/channels/{guild.id}/{r['channel_id']}/{r['message_id']}" if guild and r["message_id"] else None})
    return ok(out)


async def send_announcement(request: web.Request) -> web.Response:
    bot = _bot(request)
    body = await _body(request)
    title = str(body.get("title") or "").strip()[:120]
    text = str(body.get("body") or "").strip()[:3000]
    color = str(body.get("color") or "").strip()[:7] or None
    if not title or not text:
        return error(400, "missing", "Title and message are required.")
    guild = S.guild_of(bot)
    channel = guild.get_channel(_int(body.get("channel_id"), 0)) if guild else None
    if not isinstance(channel, discord.TextChannel):
        return error(400, "invalid_channel", "Pick a text channel.")
    try:
        roles = [_int(r) for r in body.get("ping_role_ids") or [] if _int(r)] or _int(body.get("ping_role_id"))
        announcement_id = await community.send_announcement(bot, channel, title, text, color, roles, _actor(request))
    except discord.HTTPException as exc:
        return error(502, "discord", f"Discord refused the message ({exc.status}). Check the bot's permissions in #{channel.name}.")
    return ok({"id": announcement_id})


async def weekly_preview(request: web.Request) -> web.Response:
    bot = _bot(request)
    start, end = community.week_bounds()
    if request.query.get("week") == "current":
        start, end = end, end + 7 * DAY
    stats = await community.weekly_stats(bot, start, end)
    refs = await S.user_refs(bot, [h["helper_id"] for h in stats["top_helpers"]])
    stats["top_helpers"] = [{**h, "helper": refs.get(h["helper_id"]), "helper_id": str(h["helper_id"])} for h in stats["top_helpers"]]
    stats["last_posted"] = await bot.db.get_value("weekly_report_last")
    stats["channel_id"] = S.sid(config.REPORT_CHANNEL_ID)
    return ok(stats)


async def post_weekly(request: web.Request) -> web.Response:
    bot = _bot(request)
    channel = bot.get_channel(config.REPORT_CHANNEL_ID) if config.REPORT_CHANNEL_ID else None
    if channel is None:
        return error(400, "no_channel", "Set a report channel in Settings first.")
    try:
        await community.post_weekly(bot, channel)
    except discord.HTTPException as exc:
        return error(502, "discord", f"Discord refused the message ({exc.status}).")
    await bot.db.audit(_actor(request).id, "report.weekly_posted", f"#{channel.name}", {})
    return no_content()


def _update_json(entry: dict, history: dict) -> dict:
    sent = history.get(entry["version"])
    guild_id = config.GUILD_ID
    return {**entry, "posted_at": sent["at"] if sent else None,
            "url": f"https://discord.com/channels/{guild_id}/{sent['channel_id']}/{sent['message_id']}" if sent and guild_id else None}


async def list_updates(request: web.Request) -> web.Response:
    import changelog
    from utils import updates
    history = await updates.posted(_bot(request).db)
    return ok({"channel_id": S.sid(config.UPDATES_CHANNEL_ID), "role_id": S.sid(config.UPDATES_ROLE_ID),
               "updates": [_update_json(e, history) for e in reversed(changelog.ENTRIES)]})


async def post_update(request: web.Request) -> web.Response:
    import changelog
    from utils import updates
    entry = changelog.find(request.match_info["version"])
    if entry is None:
        return error(404, "not_found", "Update not found.")
    try:
        await updates.post(_bot(request), entry, _actor(request).id)
    except RuntimeError as exc:
        return error(400, "no_channel", str(exc))
    except discord.HTTPException as exc:
        return error(502, "discord", f"Discord refused the message ({exc.status}).")
    return no_content()


async def edit_update(request: web.Request) -> web.Response:
    import changelog
    from utils import updates
    entry = changelog.find(request.match_info["version"])
    if entry is None:
        return error(404, "not_found", "Update not found.")
    try:
        await updates.edit(_bot(request), entry, _actor(request).id)
    except RuntimeError as exc:
        return error(400, "not_posted", str(exc))
    except discord.HTTPException as exc:
        return error(502, "discord", f"Discord refused the edit ({exc.status}).")
    return no_content()


async def update_banner(request: web.Request) -> web.Response:
    import changelog
    from utils import updates
    entry = changelog.find(request.match_info["version"])
    if entry is None:
        return error(404, "not_found", "Update not found.")
    png = await heavy.run(updates.render_banner, entry, await emoji_map.image("logo"))
    return web.Response(body=png, content_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


_LOA_FILTERS = {
    "pending": "status = 'pending'",
    "active": "status = 'approved' AND start_at <= {t} AND end_at > {t}",
    "upcoming": "status = 'approved' AND start_at > {t}",
    "history": "(status IN ('denied', 'cancelled', 'ended') OR (status = 'approved' AND end_at <= {t}))",
}


async def list_loa(request: web.Request) -> web.Response:
    bot = _bot(request)
    state = request.query.get("state", "pending")
    where = _LOA_FILTERS.get(state, _LOA_FILTERS["pending"]).format(t=now())
    params = []
    if user_id := _int(request.query.get("user_id")):
        where += " AND user_id = ?"
        params.append(user_id)
    rows = await bot.db.fetch_all(f"SELECT * FROM loa WHERE {where} ORDER BY start_at DESC LIMIT 200", *params)
    return ok(await S.loas(bot, rows))


async def create_loa(request: web.Request) -> web.Response:
    from utils import loa
    bot = _bot(request)
    body = await _body(request)
    try:
        row = await loa.request(bot, _int(body.get("user_id"), 0), _int(body.get("days"), 0), str(body.get("reason") or ""),
                                _int(body.get("starts_in"), 0), actor_id=_actor(request).id, approve=True)
    except loa.LoaError as exc:
        return error(400, "invalid", str(exc))
    return ok((await S.loas(bot, [row]))[0])


async def review_loa(request: web.Request) -> web.Response:
    from utils import loa
    bot = _bot(request)
    note = str((await _body(request)).get("note") or "").strip() or None
    try:
        row = await loa.review(bot, _int(request.match_info["id"]), _actor(request).id, request.match_info["action"] == "approve", note)
    except loa.LoaError as exc:
        return error(409, "conflict", str(exc))
    return ok((await S.loas(bot, [row]))[0])


async def end_loa(request: web.Request) -> web.Response:
    from utils import loa
    bot = _bot(request)
    try:
        row = await loa.end(bot, _int(request.match_info["id"]), _actor(request).id)
    except loa.LoaError as exc:
        return error(409, "conflict", str(exc))
    return ok((await S.loas(bot, [row]))[0])


async def raffle_state(request: web.Request) -> web.Response:
    from utils import extras
    bot = _bot(request)
    round_row = await extras.current_round(bot.db)
    entries = await extras.raffle_entries(bot.db, round_row)
    past = await bot.db.fetch_all("SELECT * FROM raffle_rounds WHERE ended_at IS NOT NULL ORDER BY id DESC LIMIT 12")
    refs = await S.user_refs(bot, [r["user_id"] for r in entries[:50]] + [r["winner_id"] for r in past])
    total = sum(r["entries"] for r in entries)
    return ok({
        "round": {"id": round_row["id"], "prize": round_row["prize"] or config.RAFFLE_PRIZE or None, "started_at": round_row["started_at"],
                  "total_entries": total, "people": len(entries)},
        "entries": [{"user": refs.get(r["user_id"]), "entries": r["entries"], "chance": round(r["entries"] / total, 4) if total else 0}
                    for r in entries[:50]],
        "history": [{"id": r["id"], "prize": r["prize"], "winner": refs.get(r["winner_id"]), "entries": r["entries"],
                     "started_at": r["started_at"], "ended_at": r["ended_at"]} for r in past],
        "channel_id": S.sid(config.REPORT_CHANNEL_ID),
    })


async def raffle_draw(request: web.Request) -> web.Response:
    from utils import extras
    bot = _bot(request)
    try:
        result = await extras.draw_raffle(bot, _actor(request).id)
    except ValueError as exc:
        return error(409, "empty", str(exc))
    channel = bot.get_channel(config.REPORT_CHANNEL_ID) if config.REPORT_CHANNEL_ID else None
    if channel is not None and (await _body(request)).get("announce", True):
        try:
            await channel.send(view=extras.raffle_winner_card(result), allowed_mentions=discord.AllowedMentions(users=True))
        except discord.HTTPException:
            pass
    return ok({**result, "winner": await S.user_ref(bot, result["winner_id"]), "winner_id": str(result["winner_id"])})


async def raffle_prize(request: web.Request) -> web.Response:
    from utils import extras
    bot = _bot(request)
    prize = str((await _body(request)).get("prize") or "").strip()[:120] or None
    round_row = await extras.current_round(bot.db)
    await bot.db.execute("UPDATE raffle_rounds SET prize = ? WHERE id = ?", prize, round_row["id"])
    await bot.db.audit(_actor(request).id, "raffle.prize", "Raffle", {"prize": prize})
    return no_content()


async def hotm_list(request: web.Request) -> web.Response:
    from utils import extras
    bot = _bot(request)
    rows = await bot.db.fetch_all("SELECT * FROM helper_of_month ORDER BY month DESC LIMIT 12")
    refs = await S.user_refs(bot, [r["helper_id"] for r in rows])
    month, start, end = extras.last_month()
    top = await extras.helper_of_month(bot, month, start, end)
    return ok({
        "history": [{"month": r["month"], "helper": refs.get(r["helper_id"]), "vouches": r["vouches"], "average": r["average"],
                     "posted_at": r["posted_at"]} for r in rows],
        "candidate": {"month": month, "helper": await S.user_ref(bot, top["helper_id"]), "vouches": top["n"],
                      "average": round(top["avg"], 2) if top["avg"] else None} if top else None,
        "channel_id": S.sid(config.REPORT_CHANNEL_ID),
    })


async def hotm_post(request: web.Request) -> web.Response:
    from utils import extras
    bot = _bot(request)
    channel = bot.get_channel(config.REPORT_CHANNEL_ID) if config.REPORT_CHANNEL_ID else None
    if channel is None:
        return error(400, "no_channel", "Set a report channel in Settings first.")
    try:
        result = await extras.post_helper_of_month(bot, channel, force=True)
    except discord.HTTPException as exc:
        return error(502, "discord", f"Discord refused the message ({exc.status}).")
    if result is None:
        return error(409, "empty", "Nobody got a vouch last month.")
    await bot.db.audit(_actor(request).id, "hotm.posted", f"<@{result['helper_id']}>", result)
    return no_content()


async def list_applications(request: web.Request) -> web.Response:
    bot = _bot(request)
    status = request.query.get("status", "PENDING")
    order = "applied_at ASC" if status == "PENDING" else "reviewed_at DESC"
    rows = await bot.db.fetch_all(f"SELECT * FROM helpers WHERE status = ? AND favorite_games IS NOT NULL ORDER BY {order}", status)
    return ok(await S.applications(bot, rows))


async def _review(request: web.Request, approve: bool) -> web.Response:
    from cogs.helper_management import review_application
    bot = _bot(request)
    user_id = _int(request.match_info["user_id"])
    reason = None if approve else (str((await _body(request)).get("reason") or "").strip() or None)
    row = await bot.db.helper(user_id) if user_id else None
    if row is None or row["favorite_games"] is None:
        return error(404, "not_found", "Application not found.")
    if failure := await review_application(bot, S.guild_of(bot), user_id, approve, _actor(request), reason):
        return error(409, "conflict", failure)
    return ok((await S.applications(bot, [await bot.db.helper(user_id)]))[0])


async def approve_application(request: web.Request) -> web.Response:
    return await _review(request, True)


async def deny_application(request: web.Request) -> web.Response:
    return await _review(request, False)


async def list_vouches(request: web.Request) -> web.Response:
    bot, q = _bot(request), request.query
    where, params = ["1 = 1"], []
    for key, sql in (("helper_id", "v.helper_id = ?"), ("rating", "v.rating = ?"), ("max_rating", "v.rating <= ?"),
                     ("from", "v.created_at >= ?"), ("to", "v.created_at <= ?")):
        if (value := _int(q.get(key))) is not None:
            where.append(sql)
            params.append(value)
    if game := q.get("game"):
        where.append("t.game = ?")
        params.append(game)
    page = max(1, _int(q.get("page"), 1))
    size = min(100, max(1, _int(q.get("page_size"), 24)))
    clause = " AND ".join(where)
    total = (await bot.db.fetch_one(f"SELECT COUNT(*) AS n FROM vouches v JOIN tickets t ON t.id = v.ticket_id WHERE {clause}", *params))["n"]
    rows = await bot.db.fetch_all(f"{S.VOUCH_SELECT} WHERE {clause} ORDER BY v.created_at DESC, v.id DESC "
                                  f"LIMIT {size} OFFSET {(page - 1) * size}", *params)
    return ok({"items": await S.vouches(bot, rows), "total": total, "page": page, "page_size": size})


async def _serve(path: str, content_type: str, download: str | None = None) -> web.Response | None:
    if files.remote():
        url = await files.signed_url(path, 3600, download)
        return web.Response(status=302, headers={"Location": url, "Cache-Control": "private, max-age=1800"}) if url else None
    local = files.local_path(path)
    if local is None:
        return None
    disposition = f'attachment; filename="{download}"' if download else "inline"
    return web.FileResponse(local, headers={"Content-Type": content_type, "Content-Disposition": disposition,
                                            "Cache-Control": "private, max-age=3600"})


async def vouch_card(request: web.Request) -> web.Response:
    from cogs.vouch_system import cache_card, render_vouch
    bot = _bot(request)
    vouch_id = _int(request.match_info["id"])
    vouch = await bot.db.vouch(vouch_id) if vouch_id else None
    if vouch is None:
        return error(404, "not_found", "Vouch not found.")
    path = files.card_path(vouch_id)
    if vouch["card_cached_at"] and (response := await _serve(path, "image/webp")):
        return response
    async with heavy.card_lock(vouch_id):
        vouch = await bot.db.vouch(vouch_id)
        if not vouch["card_cached_at"]:
            file = await render_vouch(SimpleNamespace(guild=S.guild_of(bot), client=bot), vouch)
            await cache_card(bot, vouch_id, file.fp.getvalue())
    return await _serve(path, "image/webp") or error(500, "storage", "The card couldn't be stored.")


async def delete_vouch(request: web.Request) -> web.Response:
    bot = _bot(request)
    vouch_id = _int(request.match_info["id"])
    reason = str((await _body(request)).get("reason") or "").strip()
    if not reason:
        return error(400, "reason_required", "A reason is required.")
    vouch = await bot.db.vouch(vouch_id) if vouch_id else None
    if vouch is None:
        return error(404, "not_found", "Vouch not found.")
    await bot.db.execute("DELETE FROM vouches WHERE id = ?", vouch_id)
    await files.delete([files.card_path(vouch_id)])
    await bot.db.audit(_actor(request).id, "vouch.deleted", f"Vouch #{vouch_id:04d}",
                       {"reason": reason, "helper_id": str(vouch["helper_id"]), "rating": vouch["rating"], "ticket_id": vouch["ticket_id"]})
    return no_content()


async def search_users(request: web.Request) -> web.Response:
    bot = _bot(request)
    text = (request.query.get("q") or "").strip()
    if not text:
        return ok([])
    ids = []
    if text.isdigit():
        ids.append(int(text))
    ids += _matching_user_ids(bot, text, 20)
    rows = await bot.db.fetch_all("SELECT id FROM users WHERE LOWER(name) LIKE ? OR LOWER(display_name) LIKE ? LIMIT 20",
                                  f"%{text.lower()}%", f"%{text.lower()}%")
    ids += [r["id"] for r in rows]
    unique = list(dict.fromkeys(ids))[:20]
    if text.isdigit() and S.guild_of(bot) and not S.guild_of(bot).get_member(int(text)):
        try:
            await S.remember(bot, [await bot.fetch_user(int(text))])
        except discord.HTTPException:
            unique = unique[1:]
    refs = await S.user_refs(bot, unique)
    return ok([refs[i] for i in unique if i in refs])


async def user_profile(request: web.Request) -> web.Response:
    bot = _bot(request)
    user_id = _int(request.match_info["id"])
    if not user_id:
        return error(404, "not_found", "User not found.")
    db = bot.db
    guild = S.guild_of(bot)
    member = guild.get_member(user_id) if guild else None
    tickets = await db.fetch_all("SELECT * FROM tickets WHERE requester_id = ? ORDER BY created_at DESC LIMIT 50", user_id)
    total = (await db.fetch_one("SELECT COUNT(*) AS n, MAX(created_at) AS last FROM tickets WHERE requester_id = ?", user_id))
    given = await db.fetch_all(f"{S.VOUCH_SELECT} WHERE v.requester_id = ? ORDER BY v.id DESC LIMIT 30", user_id)
    row = await db.fetch_one("SELECT count FROM message_counts WHERE user_id = ?", user_id)
    messages = (row["count"] if row else 0) + ts._pending_messages[user_id]
    needed = await ts.messages_needed(db, user_id)
    entry = await db.blacklist_entry(user_id)
    return ok({
        "user": await S.user_ref(bot, user_id),
        "account_created_at": int(discord.utils.snowflake_time(user_id).timestamp()),
        "joined_at": int(member.joined_at.timestamp()) if member and member.joined_at else None,
        "tickets_total": total["n"],
        "last_ticket_at": total["last"],
        "cooldown": {"messages": min(messages, config.MESSAGE_COOLDOWN), "required": config.MESSAGE_COOLDOWN, "ready": needed == 0},
        "blacklist": (await S.blacklist(bot, [entry]))[0] if entry else None,
        "tickets": await S.tickets(bot, tickets),
        "vouches_given": await S.vouches(bot, given),
        "roblox": await service.roblox_of(db, user_id),
        "notes": await _user_notes(bot, user_id),
    })


async def _user_notes(bot, user_id: int) -> list[dict]:
    rows = await service.notes_for(bot.db, user_id)
    refs = await S.user_refs(bot, [r["author_id"] for r in rows])
    return [{"id": r["id"], "body": r["body"], "author": refs.get(r["author_id"]), "created_at": r["created_at"]} for r in rows]


async def add_user_note(request: web.Request) -> web.Response:
    bot = _bot(request)
    user_id = _int(request.match_info["id"])
    try:
        note_id = await service.add_note(bot.db, user_id, _actor(request).id, str((await _body(request)).get("body") or ""))
    except service.ServiceError as exc:
        return error(400, "invalid", str(exc))
    await bot.db.audit(_actor(request).id, "user.note_added", f"<@{user_id}>", {"note_id": note_id})
    return ok(await _user_notes(bot, user_id))


async def delete_user_note(request: web.Request) -> web.Response:
    bot = _bot(request)
    user_id = _int(request.match_info["id"])
    note_id = _int(request.match_info["note"])
    if not await service.delete_note(bot.db, note_id, user_id):
        return error(404, "not_found", "Note not found.")
    await bot.db.audit(_actor(request).id, "user.note_removed", f"<@{user_id}>", {"note_id": note_id})
    return ok(await _user_notes(bot, user_id))


async def get_quick_replies(request: web.Request) -> web.Response:
    return ok(await service.replies(_bot(request).db))


async def save_quick_reply(request: web.Request) -> web.Response:
    bot = _bot(request)
    body = await _body(request)
    reply_id = _int(request.match_info.get("id")) if "id" in request.match_info else None
    try:
        saved = await service.save_reply(bot.db, reply_id, str(body.get("name") or ""), str(body.get("body") or ""), _actor(request).id)
    except service.ServiceError as exc:
        return error(400, "invalid", str(exc))
    await bot.db.audit(_actor(request).id, "quick_reply.saved", saved["name"], {"id": saved["id"]})
    return ok(saved)


async def delete_quick_reply(request: web.Request) -> web.Response:
    bot = _bot(request)
    reply_id = _int(request.match_info["id"])
    if not await service.delete_reply(bot.db, reply_id):
        return error(404, "not_found", "Quick reply not found.")
    await bot.db.audit(_actor(request).id, "quick_reply.deleted", f"#{reply_id}", {})
    return no_content()


async def sync_level_roles(request: web.Request) -> web.Response:
    bot = _bot(request)
    guild = S.guild_of(bot)
    if guild is None:
        return error(503, "unavailable", "The bot isn't connected to the server.")
    from utils import carrier_levels
    if not service.level_role_ids() and not carrier_levels.role_ids():
        return error(400, "invalid", "Pick at least one level role first.")
    changed = await service.sync_all_level_roles(bot, guild) if service.level_role_ids() else 0
    carriers = await carrier_levels.sync_all(bot, guild) if carrier_levels.role_ids() else 0
    await bot.db.audit(_actor(request).id, "levels.roles_synced", "Level roles", {"changed": changed, "carriers": carriers})
    return ok({"changed": changed + carriers, "customers": changed, "carriers": carriers})


async def ai_status(request: web.Request) -> web.Response:
    bot = _bot(request)
    usage = await ai.usage_today(bot.db)
    stats = await bot.db.fetch_one("SELECT COUNT(*) AS tickets, COALESCE(SUM(replies), 0) AS replies FROM ai_tickets WHERE replies > 0")
    return ok({"configured": ai.configured(), "enabled": config.AI_ENABLED, "model": config.AI_MODEL, "models": list(ai.MODELS),
               "today": usage, "daily_limit": config.AI_DAILY_LIMIT, "tickets_helped": stats["tickets"], "replies_total": stats["replies"]})


async def ai_test(request: web.Request) -> web.Response:
    bot = _bot(request)
    body = await _body(request)
    question = str(body.get("question") or "").strip()[:1000]
    game = str(body.get("game") or next(iter(config.GAMES)))
    if not question:
        return error(400, "invalid", "Type a question first.")
    if game not in config.GAMES:
        return error(400, "invalid", "Unknown game.")
    if not ai.configured():
        return error(409, "conflict", "No Gemini API key is set on the bot yet.")
    try:
        text, seconds = await ai.playground(bot, game, question)
    except ai.AiError as exc:
        return error(502, "ai_error", str(exc))
    return ok({"answer": text, "seconds": round(seconds, 2), "model": config.AI_MODEL})


async def get_suggestions(request: web.Request) -> web.Response:
    from web.portal import _suggestion_list
    bot = _bot(request)
    status = request.query.get("status")
    if status in ("open", "accepted", "declined", "done"):
        rows = await bot.db.fetch_all("SELECT * FROM suggestions WHERE status = ? ORDER BY id DESC LIMIT 100", status)
    else:
        rows = await bot.db.fetch_all("SELECT * FROM suggestions ORDER BY id DESC LIMIT 100")
    return ok(await _suggestion_list(bot, rows))


async def decide_suggestion(request: web.Request) -> web.Response:
    from cogs.fun import decide_and_notify
    from utils import fun as FN
    bot = _bot(request)
    suggestion_id = _int(request.match_info["id"])
    body = await _body(request)
    if await FN.suggestion(bot.db, suggestion_id) is None:
        return error(404, "not_found", "Suggestion not found.")
    try:
        await decide_and_notify(bot, suggestion_id, str(body.get("status") or ""), body.get("note"), _actor(request).id)
    except FN.FunError as exc:
        return error(400, "invalid", str(exc))
    return no_content()


async def get_giveaways(request: web.Request) -> web.Response:
    from cogs import engage
    bot = _bot(request)
    items = await engage.list_giveaways(bot.db)
    refs = await S.user_refs(bot, [int(w) for g in items for w in g["winner_ids"]])
    for g in items:
        g["winners_list"] = [refs.get(int(w)) for w in g["winner_ids"]]
        ch = bot.get_channel(int(g["channel_id"]))
        g["channel_name"] = getattr(ch, "name", None)
    return ok(items)


async def create_giveaway(request: web.Request) -> web.Response:
    from cogs import engage
    body = await _body(request)
    try:
        r = await engage.start_giveaway(_bot(request), str(body.get("prize") or ""), _int(body.get("minutes"), 0), _int(body.get("winners"), 1),
                                        _int(body.get("channel_id"), 0), _actor(request).id)
    except engage.EngageError as exc:
        return error(400, "invalid", str(exc))
    await _bot(request).db.audit(_actor(request).id, "giveaway.started", f"Giveaway #{r['id']}", {})
    return ok(r)


async def end_giveaway(request: web.Request) -> web.Response:
    from cogs import engage
    try:
        won = await engage.finish_giveaway(_bot(request), _int(request.match_info["id"]), reroll=request.match_info["action"] == "reroll")
    except engage.EngageError as exc:
        return error(400, "invalid", str(exc))
    return ok({"winners": [str(w) for w in won]})


def _boss_cog(request: web.Request):
    cog = _bot(request).get_cog("Boss")
    if cog is None:
        raise ActionError(503, "offline", "The boss module isn't loaded on the bot.")
    return cog


async def boss_state(request: web.Request) -> web.Response:
    from utils import boss as B
    bot = _bot(request)
    roster = [{"key": k, "name": b["name"], "title": b["title"], "game": b["game"], "game_name": config.GAMES.get(b["game"], b["game"]),
               "color": f"#{b['color']:06X}", "item": (K.catalog().get(b["item"]) or {}).get("name")} for k, b in B.ROSTER.items()]
    f = await B.active(bot.db) or await B.latest(bot.db)
    fight = None
    if f:
        ranking = await B.top(bot.db, f["id"], 10)
        refs = await S.user_refs(bot, [r["user_id"] for r in ranking])
        ch = bot.get_channel(f["channel_id"]) if f["channel_id"] else None
        fight = {"id": f["id"], "boss": f["boss"], "name": B.ROSTER.get(f["boss"], {}).get("name", f["boss"]), "status": f["status"],
                 "hp": f["hp"], "damage": f["damage"], "hp_left_pct": round(B.hp_left_pct(f), 1), "started_at": f["started_at"],
                 "ends_at": f["ends_at"], "ended_at": f["ended_at"], "channel_name": getattr(ch, "name", None),
                 "fighters": await B.fighters(bot.db, f["id"]), "enraged": f["status"] == "active" and B.hp_left_pct(f) <= B.ENRAGED_AT,
                 "top": [{"user": refs.get(r["user_id"]), "damage": r["damage"], "hits": r["hits"]} for r in ranking]}
    return ok({"roster": roster, "fight": fight})


def _xmas_cog(request: web.Request):
    cog = _bot(request).get_cog("Christmas")
    if cog is None:
        raise ActionError(503, "offline", "The Christmas module isn't loaded on the bot.")
    return cog


async def xmas_state(request: web.Request) -> web.Response:
    from utils import xmas as X
    bot = _bot(request)
    board = await X.standings(bot.db, 10)
    rows = await X.recent_log(bot.db, 15)
    refs = await S.user_refs(bot, [r["user_id"] for r in board["top"]] + [r["user_id"] for r in rows if r["user_id"]])
    st = X.STATE
    channel = bot.get_channel(config.XMAS_CHANNEL_ID) if config.XMAS_CHANNEL_ID else None
    guild = S.guild_of(bot)
    return ok({
        "status": st["status"], "started_at": st["started_at"], "ends_at": st["ends_at"], "winner": st["winner"],
        "perk_until": st["perk_until"] or None, "frenzy_until": st["frenzy_until"] or None, "multiplier": X.multiplier(),
        "advent_day": X.advent_day(), "channel_name": getattr(channel, "name", None), "next_drop": st.get("next_drop") or None,
        "has_card": bool(st.get("board")), "perk_members": len(X.PERK) if X.STATE.get("perk_until", 0) > now() else 0,
        "roles": sum(1 for r in (config.XMAS_ELF_ROLE_ID, config.XMAS_DEER_ROLE_ID) if r and guild and guild.get_role(r)),
        "teams": [{k: t[k] for k in ("key", "name", "icon", "hex", "members", "presents", "bonus", "total")} for t in board["teams"].values()],
        "top": [{"user": refs.get(r["user_id"]), "team": r["team"], "presents": r["presents"], "msgs": r["msgs"]} for r in board["top"]],
        "log": [{"user": refs.get(r["user_id"]) if r["user_id"] else None, "team": r["team"], "amount": r["amount"], "reason": r["reason"],
                 "created_at": r["created_at"]} for r in rows],
    })


async def xmas_start(request: web.Request) -> web.Response:
    from cogs.xmas import XmasError
    body = await _body(request)
    try:
        days = float(body.get("days") or 0)
        if not 0.1 <= days <= 60:
            raise ValueError("Pick between 0.1 and 60 days.")
        ends = await _xmas_cog(request).start(days, _actor(request).id)
    except (XmasError, ValueError, TypeError) as exc:
        return error(400, "invalid", str(exc) or "Check the values.")
    return ok({"ends_at": ends})


async def xmas_end(request: web.Request) -> web.Response:
    from cogs.xmas import XmasError
    try:
        result = await _xmas_cog(request).end(_actor(request).id)
    except XmasError as exc:
        return error(400, "invalid", str(exc))
    return ok({"winner": result["winner"]})


async def xmas_frenzy(request: web.Request) -> web.Response:
    from cogs.xmas import XmasError
    body = await _body(request)
    minutes = _int(body.get("minutes")) or 30
    if not 1 <= minutes <= 1440:
        return error(400, "invalid", "Pick between 1 and 1440 minutes.")
    try:
        until = await _xmas_cog(request).frenzy(minutes, _actor(request).id)
    except XmasError as exc:
        return error(400, "invalid", str(exc))
    return ok({"frenzy_until": until})


async def xmas_give(request: web.Request) -> web.Response:
    from utils import xmas as X
    bot = _bot(request)
    cog = _xmas_cog(request)
    body = await _body(request)
    amount = _int(body.get("amount"))
    reason = str(body.get("reason") or "bonus").strip()[:100] or "bonus"
    if amount is None or amount == 0 or abs(amount) > 1_000_000:
        return error(400, "invalid", "Enter an amount between -1,000,000 and 1,000,000 (not 0).")
    actor = _actor(request).id
    team = body.get("team")
    if team:
        if team not in X.TEAMS:
            return error(400, "invalid", "Unknown team.")
        await X.team_bonus(bot.db, team, amount, reason, actor)
        await bot.db.audit(actor, "xmas.team", team, {"amount": amount, "reason": reason})
        await cog.refresh_board()
        return ok({"team": team})
    user_id = _int(re.sub(r"\D", "", str(body.get("user_id") or "")))
    guild = S.guild_of(bot)
    member = guild.get_member(user_id) if guild and user_id else None
    if member is None:
        return error(400, "invalid", "That member isn't on the server.")
    if member.id not in cog.members:
        await cog.join_member(member)
    total = await X.add(bot.db, member.id, amount, f"{reason} (dashboard)")
    await bot.db.audit(actor, "xmas.give", f"<@{member.id}>", {"amount": amount, "reason": reason})
    return ok({"total": total, "user": await S.user_ref(bot, member.id)})


async def xmas_drop(request: web.Request) -> web.Response:
    from utils import xmas as X
    if X.STATE["status"] != "live":
        return error(400, "invalid", "The event isn't running.")
    body = await _body(request)
    amount = _int(body.get("amount")) or None
    if not await _xmas_cog(request).drop(None, amount):
        return error(400, "invalid", "Pick a drop or event channel the bot can write in.")
    return no_content()


async def xmas_board(request: web.Request) -> web.Response:
    from utils import xmas as X
    if X.STATE["status"] == "off":
        return error(400, "invalid", "Start the event first.")
    await _xmas_cog(request).refresh_board(force_new=True)
    return no_content()


async def xmas_cleanup(request: web.Request) -> web.Response:
    from cogs.xmas import XmasError
    body = await _body(request)
    try:
        done = await _xmas_cog(request).cleanup(bool(body.get("roles")), bool(body.get("card")), _actor(request).id)
    except XmasError as exc:
        return error(400, "invalid", str(exc))
    return ok(done)


async def xmas_reset(request: web.Request) -> web.Response:
    from utils import xmas as X
    if X.STATE["status"] == "live":
        return error(400, "invalid", "End the event before resetting it.")
    bot = _bot(request)
    await X.reset(bot.db)
    _xmas_cog(request).members.clear()
    await bot.db.audit(_actor(request).id, "xmas.reset", "Christmas event", {})
    return no_content()


def _claim_out(r: dict) -> dict:
    return {"name": r["name"], "chests": r["chests"], "presents": r["presents"], "role_id": str(r["role_id"]) if r["role_id"] else None,
            "repeat_hours": r["repeat_hours"], "max_uses": r["max_uses"], "ends_at": r["ends_at"], "message": r["message"],
            "enabled": r["enabled"], "needs_tag": r["needs_tag"], "auto_tag": r["auto_tag"], "uses": int(r.get("uses") or 0), "people": int(r.get("people") or 0)}


async def get_claims(request: web.Request) -> web.Response:
    from utils import claims as C
    return ok({"prefix": C.PREFIX, "commands": [_claim_out(r) for r in await C.listing(_bot(request).db)]})


async def save_claim(request: web.Request) -> web.Response:
    from utils import claims as C
    bot = _bot(request)
    body = await _body(request)
    name = str(body.get("name") or "").strip().lstrip(C.PREFIX).lower()
    original = str(body.get("original") or "").strip().lower() or None
    if not C.NAME.fullmatch(name):
        return error(400, "invalid", "Use 2 to 32 letters, numbers, - or _ for the name, no spaces.")
    if name != original and name in C.CACHE:
        return error(409, "exists", f"There already is a {C.PREFIX}{name}.")
    if original and original not in C.CACHE:
        return error(404, "not_found", "That command doesn't exist anymore.")
    if bot.get_cog("CodeHunt") and await bot.db.fetch_one(
            "SELECT id FROM code_hunts WHERE code = ? AND status IN ('preparing', 'active') LIMIT 1", name):
        return error(409, "exists", "That code belongs to a running Code Hunt. Pick a different command name.")
    clamp = lambda key, low, high: max(low, min(high, _int(body.get(key), 0) or 0))
    ends = _int(body.get("ends_at"))
    message = str(body.get("message") or "").strip()[:300] or None
    data = {"chests": clamp("chests", 0, 50), "presents": clamp("presents", 0, 10000), "role_id": _int(body.get("role_id")) or None,
            "repeat_hours": clamp("repeat_hours", 0, 24 * 365), "max_uses": clamp("max_uses", 0, 1_000_000),
            "ends_at": ends if ends and ends > 0 else None, "message": message, "enabled": bool(body.get("enabled", True)),
            "needs_tag": bool(body.get("needs_tag")), "auto_tag": bool(body.get("auto_tag"))}
    row = await C.save(bot.db, name, data, original)
    await bot.db.audit(_actor(request).id, "claims.save", f"{C.PREFIX}{name}", {k: str(v) if k == "role_id" and v else v for k, v in data.items()})
    return ok(_claim_out(row))


async def delete_claim(request: web.Request) -> web.Response:
    from utils import claims as C
    bot = _bot(request)
    name = request.match_info["name"].lower()
    if not await C.delete(bot.db, name):
        return error(404, "not_found", "That command doesn't exist anymore.")
    await bot.db.audit(_actor(request).id, "claims.delete", f"{C.PREFIX}{name}", {})
    return no_content()


async def reset_claim(request: web.Request) -> web.Response:
    from utils import claims as C
    bot = _bot(request)
    name = request.match_info["name"].lower()
    if name not in C.CACHE:
        return error(404, "not_found", "That command doesn't exist anymore.")
    await C.reset_uses(bot.db, name)
    await bot.db.audit(_actor(request).id, "claims.reset", f"{C.PREFIX}{name}", {})
    return no_content()


async def boss_start(request: web.Request) -> web.Response:
    from cogs.boss import BossError
    body = await _body(request)
    try:
        f, target = await _boss_cog(request).launch(str(body.get("boss") or ""), _int(body.get("hp")),
                                                    float(body["days"]) if body.get("days") not in (None, "") else None,
                                                    _int(body.get("channel_id")), bool(body.get("ping", True)), _actor(request).id)
    except (BossError, ValueError, TypeError) as exc:
        return error(400, "invalid", str(exc) or "Check the values.")
    return ok({"id": f["id"], "channel_name": getattr(target, "name", None)})


async def boss_stop(request: web.Request) -> web.Response:
    from cogs.boss import BossError
    try:
        await _boss_cog(request).end(_actor(request).id)
    except BossError as exc:
        return error(400, "invalid", str(exc))
    return no_content()


async def boss_card(request: web.Request) -> web.Response:
    from utils import boss as B
    bot = _bot(request)
    f = await B.active(bot.db) or await B.latest(bot.db)
    if f is None:
        return error(404, "not_found", "No boss yet.")
    file = await _boss_cog(request)._file(f)
    return web.Response(body=file.fp.read(), content_type="image/png", headers={"Cache-Control": "no-store"})


async def boss_art(request: web.Request) -> web.Response:
    from utils import boss as B
    key = request.match_info["key"]
    if key not in B.ROSTER:
        return error(404, "not_found", "Unknown boss.")
    for ext, kind in (("webp", "image/webp"), ("png", "image/png")):
        path = B.ART / f"{key}.{ext}"
        if path.exists():
            return web.Response(body=path.read_bytes(), content_type=kind, headers={"Cache-Control": "private, max-age=86400"})
    return error(404, "not_found", "No art for this boss.")


async def post_ping_panel(request: web.Request) -> web.Response:
    from cogs import engage
    bot = _bot(request)
    channel = bot.get_channel(_int((await _body(request)).get("channel_id"), 0))
    if channel is None:
        return error(400, "invalid", "Pick a channel.")
    if not config.PING_ROLES_ENABLED:
        return error(409, "conflict", "Game ping roles are turned off.")
    view = engage.ping_role_panel(channel.guild)
    if view is None:
        return error(409, "conflict", "Pick at least one ping role first and save.")
    try:
        await channel.send(view=view)
    except discord.HTTPException:
        return error(502, "discord_error", "I can't post in that channel.")
    return no_content()


async def level_stats(request: web.Request) -> web.Response:
    from utils import extras
    bot = _bot(request)
    rows = await bot.db.fetch_all("SELECT requester_id, COUNT(*) AS n FROM tickets WHERE status = 'COMPLETED' GROUP BY requester_id")
    tiers: dict[str, int] = {}
    for row in rows:
        name = extras.tier_for(row["n"])["name"]
        tiers[name] = tiers.get(name, 0) + 1
    reached = await bot.db.fetch_all("SELECT milestone, COUNT(*) AS n FROM milestones GROUP BY milestone")
    from utils import carrier_levels
    return ok({"tiers": tiers, "customers": len(rows), "milestones": {str(r["milestone"]): r["n"] for r in reached},
               "carrier": await carrier_levels.stats(bot.db)})


async def preview_stats(request: web.Request) -> web.Response:
    return ok(await service.stats_values(_bot(request)))


async def reset_cooldown(request: web.Request) -> web.Response:
    bot = _bot(request)
    user_id = _int(request.match_info["id"])
    await bot.db.execute("INSERT INTO message_counts (user_id, count) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET count = excluded.count",
                         user_id, config.MESSAGE_COOLDOWN)
    ts._pending_messages.pop(user_id, None)
    await bot.db.audit(_actor(request).id, "user.cooldown_reset", f"<@{user_id}>", {})
    return no_content()


async def get_blacklist(request: web.Request) -> web.Response:
    bot = _bot(request)
    return ok(await S.blacklist(bot, await bot.db.blacklist_all()))


async def add_blacklist(request: web.Request) -> web.Response:
    bot = _bot(request)
    data = await _body(request)
    user_id = _int(data.get("user_id"))
    reason = str(data.get("reason") or "").strip()
    expires_at = _int(data.get("expires_at"))
    if not user_id or not reason:
        return error(400, "invalid_request", "user_id and reason are required.")
    if expires_at is not None and expires_at <= now():
        return error(400, "invalid_expiry", "The expiry date must be in the future.")
    if user_id == _actor(request).id:
        return error(400, "invalid_request", "You can't blacklist yourself.")
    await bot.db.blacklist_add(user_id, reason[:200], _actor(request).id, expires_at)
    await bot.db.audit(_actor(request).id, "blacklist.added", f"<@{user_id}>", {"reason": reason, "expires_at": expires_at})
    return ok((await S.blacklist(bot, [await bot.db.blacklist_entry(user_id)]))[0])


async def remove_blacklist(request: web.Request) -> web.Response:
    bot = _bot(request)
    user_id = _int(request.match_info["user_id"])
    if not await bot.db.blacklist_remove(user_id):
        return error(404, "not_found", "That user isn't blacklisted.")
    await bot.db.audit(_actor(request).id, "blacklist.removed", f"<@{user_id}>", {})
    return no_content()


async def analytics(request: web.Request) -> web.Response:
    bot, t = _bot(request), now()
    start = _int(request.query.get("from"), t - 30 * DAY)
    end = _int(request.query.get("to"), t)
    if end < start or end - start > 400 * DAY:
        return error(400, "invalid_range", "Pick a range of up to 400 days.")
    db = bot.db
    days = _days(start, end)
    rows = await db.fetch_all("SELECT * FROM tickets WHERE created_at BETWEEN ? AND ?", start, end)

    per_day = {d: {"date": d, **{g: 0 for g in config.GAMES}} for d in days}
    created, completed = {d: 0 for d in days}, {d: 0 for d in days}
    claims, carries = {d: [] for d in days}, {d: [] for d in days}
    heat = {}
    for r in rows:
        d = _day(r["created_at"])
        if d not in per_day:
            continue
        per_day[d][r["game"]] = per_day[d].get(r["game"], 0) + 1
        created[d] += 1
        completed[d] += r["status"] == "COMPLETED"
        if r["claimed_at"]:
            claims[d].append(r["claimed_at"] - r["created_at"])
        if r["completed_at"] and r["claimed_at"]:
            carries[d].append(r["completed_at"] - r["claimed_at"])
        when = datetime.fromtimestamp(r["created_at"], tz=timezone.utc)
        heat[(when.weekday(), when.hour)] = heat.get((when.weekday(), when.hour), 0) + 1

    def avg(values):
        return round(sum(values) / len(values)) if values else None

    ratings = {r["rating"]: r["n"] for r in await db.fetch_all(
        "SELECT rating, COUNT(*) AS n FROM vouches WHERE created_at BETWEEN ? AND ? GROUP BY rating", start, end)}
    workload = await db.fetch_all(
        "SELECT helper_id, COUNT(*) AS n FROM tickets WHERE status = 'COMPLETED' AND completed_at BETWEEN ? AND ? "
        "GROUP BY helper_id ORDER BY n DESC LIMIT 20", start, end)
    refs = await S.user_refs(bot, [w["helper_id"] for w in workload])
    unclaimed = (await db.fetch_one("SELECT COUNT(*) AS n FROM ticket_events WHERE type = 'unclaimed' AND created_at BETWEEN ? AND ?",
                                    start, end))["n"]
    auto_closed = (await db.fetch_one("SELECT COUNT(*) AS n FROM ticket_events WHERE type = 'auto_closed' AND created_at BETWEEN ? AND ?",
                                      start, end))["n"]
    by_game = {}
    for r in rows:
        by_game[r["game"]] = by_game.get(r["game"], 0) + 1
    return ok({
        "tickets_per_day": list(per_day.values()),
        "completion_rate": [{"date": d, "rate": round(completed[d] / created[d], 3) if created[d] else 0} for d in days],
        "durations": [{"date": d, "avg_claim_seconds": avg(claims[d]), "avg_carry_seconds": avg(carries[d])} for d in days],
        "heatmap": [{"weekday": w, "hour": h, "count": heat.get((w, h), 0)} for w in range(7) for h in range(24)],
        "ratings": [{"rating": r, "count": ratings.get(r, 0)} for r in range(1, 6)],
        "by_game": sorted(({"game": g, "count": n} for g, n in by_game.items()), key=lambda x: -x["count"]),
        "booster": {"booster": sum(1 for r in rows if r["is_booster"]), "regular": sum(1 for r in rows if not r["is_booster"])},
        "helper_workload": [{"helper": refs[w["helper_id"]], "carries": w["n"]} for w in workload if w["helper_id"]],
        "unclaimed": unclaimed,
        "auto_closed": auto_closed,
    })


async def list_alerts(request: web.Request) -> web.Response:
    bot, q = _bot(request), request.query
    where, params = ["1 = 1"], []
    if status := q.get("status"):
        where.append("status = ?")
        params.append(status)
    if type_ := q.get("type"):
        where.append("type = ?")
        params.append(type_)
    rows = await bot.db.fetch_all(f"SELECT * FROM alerts WHERE {' AND '.join(where)} ORDER BY created_at DESC LIMIT 500", *params)
    return ok(await S.alerts(bot, rows))


async def resolve_alert(request: web.Request) -> web.Response:
    bot = _bot(request)
    alert_id = _int(request.match_info["id"])
    note = str((await _body(request)).get("note") or "").strip() or None
    alert = await bot.db.fetch_one("SELECT * FROM alerts WHERE id = ?", alert_id)
    if alert is None:
        return error(404, "not_found", "Alert not found.")
    if alert["status"] == "open":
        await bot.db.execute("UPDATE alerts SET status = 'resolved', resolved_by = ?, resolved_at = ?, note = ? WHERE id = ?",
                             _actor(request).id, now(), note, alert_id)
        await bot.db.audit(_actor(request).id, "alert.resolved", f"Alert #{alert_id}", {"type": alert["type"], "note": note})
        if alert["type"] == "admin_call" and alert["ticket_id"]:
            from utils.events import record
            if ticket := await bot.db.ticket(alert["ticket_id"]):
                await record(bot, ticket, "admin_call_resolved", _actor(request), note=note)
        bot.dispatch("alerts_changed", [alert_id])
    row = await bot.db.fetch_one("SELECT * FROM alerts WHERE id = ?", alert_id)
    return ok((await S.alerts(bot, [row]))[0])


async def audit(request: web.Request) -> web.Response:
    bot, q = _bot(request), request.query
    where, params = ["1 = 1"], []
    for key, sql in (("actor_id", "actor_id = ?"), ("from", "created_at >= ?"), ("to", "created_at <= ?"), ("before_id", "id < ?")):
        if (value := _int(q.get(key))) is not None:
            where.append(sql)
            params.append(value)
    if action := q.get("action"):
        where.append("(action = ? OR action LIKE ?)")
        params += [action, f"{action}.%"]
    rows = await bot.db.fetch_all(f"SELECT * FROM audit WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT 51", *params)
    more = len(rows) > 50
    rows = rows[:50]
    refs = await S.user_refs(bot, [r["actor_id"] for r in rows])
    items = [{"id": r["id"], "actor": refs.get(r["actor_id"]), "action": r["action"], "target": r["target"],
              "details": json.loads(r["details"] or "{}"), "created_at": r["created_at"]} for r in rows]
    return ok({"items": items, "next_before_id": rows[-1]["id"] if more else None})


def _icon_urls() -> dict[str, str | None]:
    urls = {}
    for code in config.GAMES:
        emoji = emoji_map._resolve(emoji_map.EMOJIS.get(config.game_emoji_key(code), ("", ""))[0])
        urls[code] = emoji.url if emoji else None
    return urls


async def get_settings(request: web.Request) -> web.Response:
    return ok(settings.snapshot(_icon_urls()))


async def patch_settings(request: web.Request) -> web.Response:
    bot = _bot(request)
    patch = await _body(request)
    try:
        await settings.save(bot.db, patch)
    except (ValueError, TypeError) as exc:
        return error(400, "invalid_settings", str(exc))
    await bot.db.audit(_actor(request).id, "settings.updated", "Settings", patch)
    if "bot_profile" in patch:
        bot.dispatch("bot_profile_changed")
    return ok(settings.snapshot(_icon_urls()))


async def emojis(request: web.Request) -> web.Response:
    out = []
    for key, (custom, fallback) in emoji_map.EMOJIS.items():
        emoji = emoji_map._resolve(custom)
        out.append({"key": key, "label": key.replace("_", " ").title(), "custom_url": emoji.url if emoji else None, "fallback": fallback})
    return ok(out)


async def discord_channels(request: web.Request) -> web.Response:
    guild = S.guild_of(_bot(request))
    if guild is None:
        return ok([])
    kinds = ((discord.CategoryChannel, "category"), (discord.TextChannel, "text"), (discord.VoiceChannel, "voice"), (discord.StageChannel, "voice"))
    channels = [c for c in guild.channels if isinstance(c, tuple(k for k, _ in kinds))]
    channels.sort(key=lambda c: (c.category.position if c.category else c.position, not isinstance(c, discord.CategoryChannel), c.position))
    return ok([{"id": str(c.id), "name": c.name, "type": next(name for kind, name in kinds if isinstance(c, kind)),
                "parent_id": None if isinstance(c, discord.CategoryChannel) else S.sid(c.category_id)} for c in channels])


async def discord_roles(request: web.Request) -> web.Response:
    guild = S.guild_of(_bot(request))
    if guild is None:
        return ok([])
    roles = sorted((r for r in guild.roles if not r.is_default() and not r.managed), key=lambda r: -r.position)
    return ok([{"id": str(r.id), "name": r.name, "color": f"#{r.color.value:06X}" if r.color.value else "#99AAB5",
                "position": r.position} for r in roles])


async def post_panel(request: web.Request) -> web.Response:
    from cogs.carry_panel import BANNER, panel_view
    bot = _bot(request)
    channel = bot.get_channel(_int((await _body(request)).get("channel_id"), 0))
    if not isinstance(channel, discord.TextChannel):
        return error(400, "invalid_channel", "Pick a text channel.")
    cog = bot.get_cog("CarryPanel")
    files = [discord.File(BANNER, filename="banner.png")] if BANNER.exists() else []
    try:
        await channel.send(view=panel_view(cog.selections), files=files)
    except discord.Forbidden:
        return error(403, "forbidden", f"The bot can't post in #{channel.name}.")
    await bot.db.audit(_actor(request).id, "panel.posted", f"#{channel.name}", {"channel_id": str(channel.id)})
    return no_content()


async def bot_status(request: web.Request) -> web.Response:
    bot = _bot(request)
    guild = S.guild_of(bot)
    latency = bot.latency * 1000 if bot.latency == bot.latency else 0
    return ok({
        "online": bot.is_ready(),
        "latency_ms": round(latency),
        "uptime_seconds": now() - bot.started_at,
        "version": f"{config.BRAND_SHORT} · discord.py {discord.__version__}",
        "guild": {"id": str(guild.id), "name": guild.name, "icon_url": guild.icon.url if guild.icon else None,
                  "member_count": guild.member_count or len(guild.members)} if guild else
                 {"id": "0", "name": "Not connected", "icon_url": None, "member_count": 0},
    })


async def transcript_file(request: web.Request) -> web.Response:
    ticket_id = _int(request.match_info["id"])
    name = request.match_info["name"]
    if not ticket_id or not re.fullmatch(r"page-\d{1,3}\.png|transcript\.txt", name):
        return error(404, "not_found", "File not found.")
    is_text = name.endswith(".txt")
    response = await _serve(files.transcript_path(ticket_id, name), "text/plain; charset=utf-8" if is_text else "image/png",
                            f"ticket-{ticket_id:04d}-transcript.txt" if is_text else None)
    return response or error(404, "not_found", "File not found.")


async def events(request: web.Request) -> web.Response:
    hub = request.app["hub"]
    after = _int(request.query.get("after"))
    if after is None or after > hub.last_id:
        return ok({"events": [], "last_id": hub.last_id})
    items = await hub.wait(after, timeout=25)
    return ok({"events": items, "last_id": items[-1]["id"] if items else after})


async def _template_vouch(request: web.Request, vouch_id: int | None):
    bot = _bot(request)
    vouch = await bot.db.vouch(vouch_id) if vouch_id else await bot.db.newest_vouch()
    if vouch is not None:
        return dict(vouch)
    actor = _actor(request)
    return {"id": 42, "ticket_id": 0, "rating": 5, "game": next(iter(config.GAMES)), "runs": 3,
            "helper_id": actor.id, "requester_id": actor.id, "created_at": now(),
            "comment": "Super fast and friendly, finished all my runs in no time. Would book again!"}


def _template_state(data: dict) -> dict:
    return {**data, "variables": list(vouch_template.VARIABLES), "slots": list(vouch_template.SLOTS)}


async def get_vouch_template(request: web.Request) -> web.Response:
    return ok(_template_state(await vouch_template.state(_bot(request).db)))


async def _template_body(request: web.Request) -> dict:
    template = (await _body(request)).get("template")
    try:
        return vouch_template.normalize(template)
    except ValueError as exc:
        raise ActionError(400, "invalid_template", str(exc))


async def save_vouch_template(request: web.Request) -> web.Response:
    bot, template = _bot(request), await _template_body(request)
    data = await vouch_template.save_draft(bot.db, template, str(_actor(request).id), now())
    return ok(_template_state(data))


async def publish_vouch_template(request: web.Request) -> web.Response:
    bot, template = _bot(request), await _template_body(request)
    data = await vouch_template.publish(bot.db, template, str(_actor(request).id), now())
    await bot.db.audit(_actor(request).id, "vouch_template.published", "Vouch template", {"layers": len(template["layers"])})
    return ok(_template_state(data))


async def toggle_vouch_template(request: web.Request) -> web.Response:
    bot = _bot(request)
    enabled = bool((await _body(request)).get("enabled"))
    try:
        data = await vouch_template.set_enabled(bot.db, enabled, str(_actor(request).id), now())
    except ValueError as exc:
        return error(400, "no_template", str(exc))
    await bot.db.audit(_actor(request).id, "vouch_template.enabled" if enabled else "vouch_template.disabled", "Vouch template", {})
    return ok(_template_state(data))


async def upload_template_asset(request: web.Request) -> web.Response:
    raw = str((await _body(request)).get("data") or "")
    match = re.match(r"^data:image/(png|jpeg|webp|gif);base64,(.+)$", raw, re.S)
    if not match:
        return error(400, "invalid_image", "Send the image as a PNG, JPG, WEBP or GIF.")
    try:
        data = base64.b64decode(match.group(2), validate=True)
        asset_id = await vouch_template.add_asset(_bot(request).db, data)
    except (ValueError, base64.binascii.Error) as exc:
        return error(400, "invalid_image", str(exc) or "That image couldn't be read.")
    return ok({"id": asset_id})


async def template_asset(request: web.Request) -> web.Response:
    data = await vouch_template.asset(_bot(request).db, request.match_info["id"])
    if data is None:
        return error(404, "not_found", "Image not found.")
    signatures = ((bytes([0x89]) + b"PNG", "png"), (bytes([0xFF, 0xD8]), "jpeg"), (b"GIF8", "gif"), (b"RIFF", "webp"))
    kind = next((k for sig, k in signatures if data.startswith(sig)), "png")
    return web.Response(body=data, content_type=f"image/{kind}", headers={"Cache-Control": "private, max-age=86400"})


async def template_sample(request: web.Request) -> web.Response:
    from cogs.vouch_system import card_inputs, template_values
    bot = _bot(request)
    vouch = await _template_vouch(request, _int(request.query.get("vouch_id")))
    inputs = await card_inputs(SimpleNamespace(guild=S.guild_of(bot), client=bot), vouch)
    images = {k: f"data:image/png;base64,{base64.b64encode(_as_png(v)).decode()}" if v else None
              for k, v in inputs["images"].items()}
    return ok({"vouch_id": vouch["id"], "values": template_values(inputs), "images": images})


def _as_png(data: bytes) -> bytes:
    from io import BytesIO

    from PIL import Image
    try:
        image = Image.open(BytesIO(data))
        image.seek(0)
        out = BytesIO()
        image.convert("RGBA").save(out, "PNG")
        return out.getvalue()
    except (OSError, EOFError):
        return data


async def template_preview(request: web.Request) -> web.Response:
    from cogs.vouch_system import render_vouch
    bot, body = _bot(request), await _body(request)
    try:
        template = vouch_template.normalize(body.get("template"))
    except ValueError as exc:
        return error(400, "invalid_template", str(exc))
    vouch = await _template_vouch(request, _int(body.get("vouch_id")))
    file = await render_vouch(SimpleNamespace(guild=S.guild_of(bot), client=bot), vouch, template=template, fmt="webp")
    return web.Response(body=file.fp.getvalue(), content_type="image/webp", headers={"Cache-Control": "no-store"})


async def list_template_designs(request: web.Request) -> web.Response:
    return ok({"designs": await vouch_template.designs(_bot(request).db)})


async def get_template_design(request: web.Request) -> web.Response:
    found = await vouch_template.design(_bot(request).db, request.match_info["id"])
    return ok(found) if found else error(404, "not_found", "That design is gone.")


async def save_template_design(request: web.Request) -> web.Response:
    body = await _body(request)
    try:
        entry = await vouch_template.save_design(_bot(request).db, str(body.get("name") or ""), body.get("template"),
                                                 str(_actor(request).id), now(), design_id=body.get("id") or None)
    except ValueError as exc:
        return error(400, "invalid_template", str(exc))
    return ok({"designs": await vouch_template.designs(_bot(request).db), "id": entry["id"]})


async def delete_template_design(request: web.Request) -> web.Response:
    bot = _bot(request)
    await vouch_template.delete_design(bot.db, request.match_info["id"])
    return ok({"designs": await vouch_template.designs(bot.db)})


def routes() -> list[web.RouteDef]:
    return [
        web.get("/api/health", health),
        web.get("/api/me", me),
        web.get("/api/overview", overview),
        web.get("/api/tickets", list_tickets),
        web.post("/api/tickets/bulk-close", bulk_close),
        web.get(r"/api/tickets/{id:\d+}", ticket_detail),
        web.post(r"/api/tickets/{id:\d+}/assign", assign_ticket),
        web.post(r"/api/tickets/{id:\d+}/unclaim", unclaim_ticket),
        web.post(r"/api/tickets/{id:\d+}/close", close_ticket),
        web.post(r"/api/tickets/{id:\d+}/notes", add_note),
        web.get("/api/queue", queue),
        web.get("/api/queue/priority", priority_history),
        web.post("/api/queue/priority", grant_priority),
        web.get("/api/helpers", helpers),
        web.get(r"/api/helpers/{id:\d+}", helper_detail),
        web.put(r"/api/helpers/{id:\d+}/games", set_helper_games),
        web.post(r"/api/helpers/{id:\d+}/remove", remove_helper),
        web.get("/api/leaderboard", leaderboard),
        web.get(r"/api/helpers/{id:\d+}/imports", list_imports),
        web.post(r"/api/helpers/{id:\d+}/imports", add_import),
        web.delete(r"/api/imports/{id:\d+}", delete_import),
        web.put(r"/api/helpers/{id:\d+}/duty", set_duty),
        web.get("/api/reports", list_reports),
        web.get("/api/loa", list_loa),
        web.get("/api/raffle", raffle_state),
        web.post("/api/raffle/draw", raffle_draw),
        web.post("/api/raffle/prize", raffle_prize),
        web.get("/api/hotm", hotm_list),
        web.post("/api/hotm/post", hotm_post),
        web.post("/api/loa", create_loa),
        web.post(r"/api/loa/{id:\d+}/{action:approve|deny}", review_loa),
        web.post(r"/api/loa/{id:\d+}/end", end_loa),
        web.post(r"/api/reports/{id:\d+}/resolve", resolve_report),
        web.get("/api/announcements", list_announcements),
        web.post("/api/announcements", send_announcement),
        web.get("/api/weekly-report", weekly_preview),
        web.get("/api/updates", list_updates),
        web.post(r"/api/updates/{version}/post", post_update),
        web.post(r"/api/updates/{version}/edit", edit_update),
        web.get(r"/api/updates/{version}/banner.png", update_banner),
        web.post("/api/weekly-report/post", post_weekly),
        web.get("/api/applications", list_applications),
        web.post(r"/api/applications/{user_id:\d+}/approve", approve_application),
        web.post(r"/api/applications/{user_id:\d+}/deny", deny_application),
        web.get("/api/vouches", list_vouches),
        web.get(r"/api/vouches/{id:\d+}/card.png", vouch_card),
        web.delete(r"/api/vouches/{id:\d+}", delete_vouch),
        web.get("/api/users/search", search_users),
        web.get(r"/api/users/{id:\d+}", user_profile),
        web.post(r"/api/users/{id:\d+}/reset-cooldown", reset_cooldown),
        web.post(r"/api/users/{id:\d+}/notes", add_user_note),
        web.delete(r"/api/users/{id:\d+}/notes/{note:\d+}", delete_user_note),
        web.get("/api/quick-replies", get_quick_replies),
        web.post("/api/quick-replies", save_quick_reply),
        web.patch(r"/api/quick-replies/{id:\d+}", save_quick_reply),
        web.delete(r"/api/quick-replies/{id:\d+}", delete_quick_reply),
        web.post("/api/levels/sync-roles", sync_level_roles),
        web.get("/api/stats-channels/preview", preview_stats),
        web.get("/api/levels/stats", level_stats),
        web.get("/api/giveaways", get_giveaways),
        web.post("/api/giveaways", create_giveaway),
        web.post(r"/api/giveaways/{id:\d+}/{action:end|reroll}", end_giveaway),
        web.post("/api/ping-panel", post_ping_panel),
        web.get("/api/xmas", xmas_state),
        web.post("/api/xmas/start", xmas_start),
        web.post("/api/xmas/end", xmas_end),
        web.post("/api/xmas/frenzy", xmas_frenzy),
        web.post("/api/xmas/give", xmas_give),
        web.post("/api/xmas/drop", xmas_drop),
        web.post("/api/xmas/board", xmas_board),
        web.post("/api/xmas/reset", xmas_reset),
        web.post("/api/xmas/cleanup", xmas_cleanup),
        web.get("/api/claims", get_claims),
        web.post("/api/claims", save_claim),
        web.delete(r"/api/claims/{name:[a-z0-9_-]+}", delete_claim),
        web.post(r"/api/claims/{name:[a-z0-9_-]+}/reset", reset_claim),
        web.get("/api/boss", boss_state),
        web.post("/api/boss", boss_start),
        web.post("/api/boss/stop", boss_stop),
        web.get("/api/boss/card.png", boss_card),
        web.get(r"/api/boss/art/{key:[a-z_]+}", boss_art),
        web.get("/api/suggestions", get_suggestions),
        web.post(r"/api/suggestions/{id:\d+}/decide", decide_suggestion),
        web.get("/api/ai/status", ai_status),
        web.get("/api/public/summary", public_summary),
        web.post("/api/ai/test", ai_test),
        web.get("/api/blacklist", get_blacklist),
        web.post("/api/blacklist", add_blacklist),
        web.delete(r"/api/blacklist/{user_id:\d+}", remove_blacklist),
        web.get("/api/analytics", analytics),
        web.get("/api/alerts", list_alerts),
        web.post(r"/api/alerts/{id:\d+}/resolve", resolve_alert),
        web.get("/api/audit", audit),
        web.get("/api/settings", get_settings),
        web.patch("/api/settings", patch_settings),
        web.get("/api/emojis", emojis),
        web.get("/api/discord/channels", discord_channels),
        web.get("/api/discord/roles", discord_roles),
        web.post("/api/panel", post_panel),
        web.get("/api/bot", bot_status),
        web.get(r"/api/transcripts/{id:\d+}/{name}", transcript_file),
        web.get("/api/events", events),
        web.get("/api/vouch-template", get_vouch_template),
        web.put("/api/vouch-template/draft", save_vouch_template),
        web.post("/api/vouch-template/publish", publish_vouch_template),
        web.post("/api/vouch-template/enabled", toggle_vouch_template),
        web.post("/api/vouch-template/assets", upload_template_asset),
        web.get(r"/api/vouch-template/assets/{id:[0-9a-f]{16}}", template_asset),
        web.get("/api/vouch-template/sample", template_sample),
        web.post("/api/vouch-template/preview", template_preview),
        web.get("/api/vouch-template/designs", list_template_designs),
        web.post("/api/vouch-template/designs", save_template_design),
        web.get(r"/api/vouch-template/designs/{id:[0-9a-f]{12}}", get_template_design),
        web.delete(r"/api/vouch-template/designs/{id:[0-9a-f]{12}}", delete_template_design),
    ]
