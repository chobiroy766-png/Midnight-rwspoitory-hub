import asyncio
import re
import time

import discord
from aiohttp import web

import config
from cogs import ticket_system as ts
from database import DAY, now
from utils import community as C, extras, fun as FN, loa, service
from web import actions, serialize as S
from web.api import _body, _days, _day, _day_start, _game_online_helpers, _icon_urls, _int, _online, _round, error, ok

_CARD = re.compile(r"/api/vouches/\d+/card\.png")
_cache: dict[str, tuple[float, object]] = {}

TICKET_KEYS = ("id", "status", "game", "runs", "is_booster", "priority_until", "customer", "helper", "discord_url", "created_at",
               "claimed_at", "completed_at", "closed_at", "queue_position", "vouch", "roblox")
PUBLIC_HELPER_KEYS = ("user", "games", "vouches", "average_rating", "carries_completed", "rank", "on_duty", "milestones", "loa_until",
                      "helper_of_month")


def allowed(path: str) -> bool:
    return path.startswith("/api/portal/") or bool(_CARD.fullmatch(path))


async def _cached(key: str, ttl: float, factory):
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < ttl:
        return hit[1]
    value = await factory()
    _cache[key] = (time.monotonic(), value)
    return value


def _bot(request: web.Request):
    return request.app["bot"]


def _helper_only(request: web.Request) -> web.Response | None:
    if request["level"] not in ("helper", "admin"):
        return error(403, "forbidden", "Only helpers can do this.")
    return None


def _public_helper(summary: dict) -> dict:
    return {k: summary[k] for k in PUBLIC_HELPER_KEYS}


async def _tickets(bot, rows, with_notes: bool = False) -> list[dict]:
    keys = TICKET_KEYS + (("notes",) if with_notes else ())
    return [{**{k: t[k] for k in keys}, "has_transcript": bool(r["transcript_pages"])} for r, t in zip(rows, await S.tickets(bot, rows))]


async def _board(bot, period: str) -> list[dict]:
    since = {"day": now() - DAY, "week": now() - 7 * DAY, "month": now() - 30 * DAY}.get(period, 0)
    rows = await bot.db.leaderboard(since, 50)
    summaries = {s["user"]["id"]: s for s in await S.helper_summaries(bot, [r["helper_id"] for r in rows])}
    out = []
    for position, row in enumerate(rows, start=1):
        if (s := summaries.get(str(row["helper_id"]))) is not None:
            out.append({**_public_helper(s), "position": position, "period_vouches": row["vouches"],
                        "period_rating": round(row["average"], 2) if row["average"] else None})
    return out


async def games(request: web.Request) -> web.Response:
    icons = _icon_urls()
    return ok([{"code": code, "name": name, "icon_url": icons.get(code), "color": config.GAME_COLORS.get(code, "#ED4245"),
                "helper_role_id": None, "enabled": code not in config.DISABLED_GAMES} for code, name in config.GAMES.items()])


async def leaderboard(request: web.Request) -> web.Response:
    period = request.query.get("period", "week")
    if period not in ("day", "week", "month", "all"):
        period = "week"
    return ok(await _cached(f"board:{period}", 30, lambda: _board(_bot(request), period)))


async def _community(bot) -> dict:
    db, t = bot.db, now()
    tk, vo, queues, recent = await asyncio.gather(
        db.fetch_one(
            "SELECT COUNT(*) FILTER (WHERE status = 'COMPLETED') AS carries, "
            "COUNT(*) FILTER (WHERE completed_at >= ?) AS carries_today, "
            "COUNT(*) FILTER (WHERE status = 'IN_PROGRESS' AND closed_at IS NULL) AS in_progress, "
            "AVG(CASE WHEN claimed_at >= ? THEN claimed_at - created_at END)::float8 AS claim_7d FROM tickets",
            t - DAY, t - 7 * DAY),
        db.fetch_one(
            "SELECT COUNT(*) + (SELECT COALESCE(SUM(amount), 0) FROM imported_vouches) AS total, "
            "COUNT(*) FILTER (WHERE created_at >= ?) AS week, "
            "(COALESCE(SUM(rating), 0) + (SELECT COALESCE(SUM(amount * rating), 0) FROM imported_vouches))::float8 "
            "/ NULLIF(COUNT(*) + (SELECT COALESCE(SUM(amount), 0) FROM imported_vouches), 0) AS average FROM vouches", t - 7 * DAY),
        db.open_queues(),
        db.fetch_all(f"{S.VOUCH_SELECT} ORDER BY v.id DESC LIMIT 8"),
    )
    guild = S.guild_of(bot)
    helpers = S.helper_ids(bot)
    return {
        "members": guild.member_count if guild else None,
        "helpers": len(helpers),
        "helpers_online": sum(_online(guild.get_member(i)) and C.on_duty(i) for i in helpers) if guild else 0,
        "tickets_paused": config.TICKETS_PAUSED,
        "pause_reason": config.PAUSE_REASON,
        "carries_completed": tk["carries"],
        "carries_today": tk["carries_today"],
        "in_progress": tk["in_progress"],
        "avg_claim_seconds_7d": _round(tk["claim_7d"]),
        "vouches": vo["total"],
        "vouches_week": vo["week"],
        "average_rating": round(vo["average"], 2) if vo["average"] else None,
        "games": [{"code": code, "name": name, "waiting": len(queues.get(code, [])),
                   "online_helpers": _game_online_helpers(bot, code),
                   "eta_seconds": await extras.estimate_wait(db, code, len(queues.get(code, [])) + 1)}
                  for code, name in config.enabled_games().items()],
        "helper_of_month": await _hotm(bot),
        "claim_hours": await service.claim_hours(db),
        "recent_vouches": await S.vouches(bot, recent),
        "latest_update": _latest_update(),
    }


async def _hotm(bot) -> dict | None:
    row = await bot.db.fetch_one("SELECT * FROM helper_of_month ORDER BY month DESC LIMIT 1")
    if row is None:
        return None
    return {"month": row["month"], "helper": await S.user_ref(bot, row["helper_id"]), "vouches": row["vouches"]}


def _latest_update() -> dict | None:
    import changelog
    if not changelog.ENTRIES:
        return None
    entry = changelog.latest()
    return {"version": entry["version"], "date": entry["date"], "title": entry["title"], "intro": entry["intro"],
            "sections": [{"title": s["title"], "points": s["points"]} for s in entry["sections"]]}


async def community(request: web.Request) -> web.Response:
    return ok(await _cached("community", 20, lambda: _community(_bot(request))))


async def vouch_feed(request: web.Request) -> web.Response:
    bot = _bot(request)
    limit = min(max(_int(request.query.get("limit"), 24), 1), 48)
    before = _int(request.query.get("before_id"))
    helper = _int(request.query.get("helper_id"))
    where, params = [], []
    if before:
        where.append("v.id < ?")
        params.append(before)
    if helper:
        where.append("v.helper_id = ?")
        params.append(helper)
    sql = f"{S.VOUCH_SELECT}{' WHERE ' + ' AND '.join(where) if where else ''} ORDER BY v.id DESC LIMIT ?"
    rows = await bot.db.fetch_all(sql, *params, limit + 1)
    return ok({"items": await S.vouches(bot, rows[:limit]), "has_more": len(rows) > limit})


async def _helper_profile(bot, user_id: int) -> dict | None:
    db, t = bot.db, now()
    if user_id not in S.helper_ids(bot) and not await db.fetch_one(
            "SELECT 1 FROM vouches WHERE helper_id = ? UNION ALL SELECT 1 FROM imported_vouches WHERE helper_id = ? LIMIT 1", user_id, user_id):
        return None
    summary, dist_rows, day_rows, times, recent, extra = await asyncio.gather(
        S.helper_summaries(bot, [user_id]),
        db.fetch_all("SELECT rating, COUNT(*) AS n FROM vouches WHERE helper_id = ? GROUP BY rating", user_id),
        db.fetch_all("SELECT created_at FROM vouches WHERE helper_id = ? AND created_at >= ?", user_id, _day_start(t - 29 * DAY)),
        db.fetch_one(
            "SELECT AVG(CASE WHEN claimed_at IS NOT NULL THEN claimed_at - created_at END)::float8 AS claim, "
            "AVG(CASE WHEN completed_at IS NOT NULL AND claimed_at IS NOT NULL THEN completed_at - claimed_at END)::float8 AS carry "
            "FROM tickets WHERE helper_id = ?", user_id),
        db.fetch_all(f"{S.VOUCH_SELECT} WHERE v.helper_id = ? ORDER BY v.id DESC LIMIT 12", user_id),
        db.imported_distribution(user_id),
    )
    dist = {r["rating"]: r["n"] + extra.get(r["rating"], 0) for r in dist_rows}
    dist.update({k: v for k, v in extra.items() if k not in dist})
    per_day = {d: 0 for d in _days(t - 29 * DAY, t)}
    for r in day_rows:
        if (d := _day(r["created_at"])) in per_day:
            per_day[d] += 1
    return {
        "summary": _public_helper(summary[0]),
        "is_helper": user_id in S.helper_ids(bot),
        "rating_distribution": [{"rating": r, "count": dist.get(r, 0)} for r in range(1, 6)],
        "vouches_over_time": [{"date": d, "count": n} for d, n in per_day.items()],
        "avg_claim_seconds": _round(times["claim"]),
        "avg_carry_seconds": _round(times["carry"]),
        "recent_vouches": await S.vouches(bot, recent),
    }


async def helper_profile(request: web.Request) -> web.Response:
    user_id = _int(request.match_info["id"])
    data = await _cached(f"helper:{user_id}", 30, lambda: _helper_profile(_bot(request), user_id)) if user_id else None
    return ok(data) if data else error(404, "not_found", "Helper not found.")


async def my(request: web.Request) -> web.Response:
    bot = _bot(request)
    db, user_id, level = bot.db, request["user_id"], request["level"]
    member = request["actor"] if isinstance(request["actor"], discord.Member) else None
    from utils.checks import message_requirement, skips_messages, wears_tag
    booster = skips_messages(member)
    required = message_requirement(member) if member else config.MESSAGE_COOLDOWN
    tagged = wears_tag(member)
    ticket_rows, given_rows, entry, needed = await asyncio.gather(
        db.fetch_all("SELECT * FROM tickets WHERE requester_id = ? ORDER BY created_at DESC LIMIT 20", user_id),
        db.fetch_all(f"{S.VOUCH_SELECT} WHERE v.requester_id = ? ORDER BY v.id DESC LIMIT 10", user_id),
        db.blacklist_entry(user_id),
        ts.messages_needed(db, user_id, required) if not booster else asyncio.sleep(0, 0),
    )
    tier, favorite, subs, round_row = await asyncio.gather(
        extras.loyalty(db, user_id), extras.favorite_of(db, user_id), extras.subscriptions(db, user_id), extras.current_round(db))
    raffle_rows = await extras.raffle_entries(db, round_row)
    mine = next((r["entries"] for r in raffle_rows if r["user_id"] == user_id), 0)
    total = sum(r["entries"] for r in raffle_rows)
    result = {
        "loyalty": tier,
        "favorite": await S.user_ref(bot, favorite) if favorite else None,
        "notify_games": subs,
        "features": {"favorite": config.FAVORITE_ENABLED, "notify": config.NOTIFY_ENABLED,
                     "loyalty": config.LOYALTY_ENABLED, "raffle": config.RAFFLE_ENABLED,
                     "roblox": config.ROBLOX_ENABLED, "private_servers": config.PS_ENABLED},
        "roblox": await service.roblox_of(db, user_id),
        "fun": {
            "daily": await FN.daily_stats(db, user_id), "next_reset": FN.next_reset(),
            "birthday": await FN.birthday_of(db, user_id), "word": await FN.word_stats(db, user_id),
            "achievements": await FN.achievements(db, user_id),
            "enabled": {"daily": config.DAILY_ENABLED, "achievements": config.ACHIEVEMENTS_ENABLED, "birthdays": config.BIRTHDAY_ENABLED, "word_game": config.WORD_GAME and bool(config.WORD_CHANNEL_ID),
                        "suggestions": config.SUGGEST_ENABLED and bool(config.SUGGEST_CHANNEL_ID)},
        },
        "raffle": {"entries": mine, "total": total, "prize": round_row["prize"] or config.RAFFLE_PRIZE or None,
                   "started_at": round_row["started_at"]},
        "user": await S.user_ref(bot, user_id),
        "level": level,
        "tickets": await _tickets(bot, ticket_rows, with_notes=True),
        "vouches_given": await S.vouches(bot, given_rows),
        "progress": {"booster": booster, "tag": tagged, "required": required, "sent": required - (needed or 0), "ready": not needed},
        "blocked": {"reason": entry["reason"], "expires_at": entry["expires_at"]} if entry else None,
        "helper": None,
    }
    if level in ("helper", "admin"):
        summary, active_rows, received, dist_rows, extra = await asyncio.gather(
            S.helper_summaries(bot, [user_id]),
            db.fetch_all("SELECT * FROM tickets WHERE helper_id = ? AND status = 'IN_PROGRESS' AND closed_at IS NULL "
                         "ORDER BY claimed_at", user_id),
            db.fetch_all(f"{S.VOUCH_SELECT} WHERE v.helper_id = ? ORDER BY v.id DESC LIMIT 10", user_id),
            db.fetch_all("SELECT rating, COUNT(*) AS n FROM vouches WHERE helper_id = ? GROUP BY rating", user_id),
            db.imported_distribution(user_id),
        )
        dist = {r["rating"]: r["n"] for r in dist_rows}
        for rating, n in extra.items():
            dist[rating] = dist.get(rating, 0) + n
        result["helper"] = {
            "summary": _public_helper(summary[0]),
            "games": request["games"],
            "on_duty": C.on_duty(user_id),
            "loa": (await S.loas(bot, [current]))[0] if (current := await loa.current(db, user_id)) else None,
            "loa_history": await S.loas(bot, await db.fetch_all("SELECT * FROM loa WHERE user_id = ? ORDER BY id DESC LIMIT 5", user_id)),
            "limit": config.MAX_ACTIVE_TICKETS,
            "private_servers": await service.ps_links(db, user_id),
            "active_tickets": await _tickets(bot, active_rows, with_notes=True),
            "recent_vouches": await S.vouches(bot, received),
            "rating_distribution": [{"rating": r, "count": dist.get(r, 0)} for r in range(1, 6)],
        }
    return ok(result)


async def my_duty(request: web.Request) -> web.Response:
    if denied := _helper_only(request):
        return denied
    value = bool((await _body(request)).get("on_duty"))
    await C.set_duty(_bot(request), request["user_id"], value)
    return ok({"on_duty": value})


async def my_loa(request: web.Request) -> web.Response:
    if denied := _helper_only(request):
        return denied
    bot = _bot(request)
    body = await _body(request)
    try:
        row = await loa.request(bot, request["user_id"], _int(body.get("days"), 0), str(body.get("reason") or ""),
                                _int(body.get("starts_in"), 0))
    except loa.LoaError as exc:
        return error(400, "invalid", str(exc))
    return ok((await S.loas(bot, [row]))[0])


async def end_my_loa(request: web.Request) -> web.Response:
    if denied := _helper_only(request):
        return denied
    bot = _bot(request)
    row = await bot.db.fetch_one("SELECT * FROM loa WHERE id = ?", _int(request.match_info["id"]))
    if row is None or row["user_id"] != request["user_id"]:
        return error(404, "not_found", "LOA not found.")
    try:
        row = await loa.end(bot, row["id"], request["user_id"])
    except loa.LoaError as exc:
        return error(409, "conflict", str(exc))
    return ok((await S.loas(bot, [row]))[0])


async def my_favorite(request: web.Request) -> web.Response:
    bot = _bot(request)
    helper_id = _int((await _body(request)).get("helper_id"))
    if helper_id:
        if helper_id == request["user_id"]:
            return error(400, "invalid", "You can't pick yourself.")
        if helper_id not in S.helper_ids(bot):
            return error(400, "invalid", "That person isn't a helper.")
    await extras.set_favorite(bot.db, request["user_id"], helper_id or None)
    return ok({"favorite": await S.user_ref(bot, helper_id) if helper_id else None})


async def my_roblox(request: web.Request) -> web.Response:
    bot = _bot(request)
    username = str((await _body(request)).get("username") or "").strip()
    if not username:
        await service.unlink_roblox(bot.db, request["user_id"])
        return ok({"roblox": None})
    if not config.ROBLOX_ENABLED:
        return error(409, "conflict", "Roblox linking is turned off right now.")
    try:
        info = await service.lookup_roblox(username)
        if info is None:
            return error(404, "not_found", f"There's no Roblox user called {username}.")
        return ok({"roblox": await service.link_roblox(bot.db, request["user_id"], info)})
    except service.ServiceError as exc:
        return error(400, "invalid", str(exc))


async def my_private_server(request: web.Request) -> web.Response:
    if denied := _helper_only(request):
        return denied
    body = await _body(request)
    try:
        links = await service.set_ps(_bot(request).db, request["user_id"], str(body.get("game") or ""), str(body.get("link") or "").strip() or None)
    except service.ServiceError as exc:
        return error(400, "invalid", str(exc))
    return ok({"private_servers": links})


async def my_daily(request: web.Request) -> web.Response:
    if not config.DAILY_ENABLED:
        return error(409, "conflict", "Daily streaks are turned off right now.")
    db = _bot(request).db
    try:
        claimed = await FN.claim_daily(db, request["user_id"])
    except FN.FunError:
        return error(409, "conflict", "You already claimed today.")
    return ok({"daily": await FN.daily_stats(db, request["user_id"]), "lost": claimed["lost"], "next_reset": FN.next_reset()})


async def my_birthday(request: web.Request) -> web.Response:
    if not config.BIRTHDAY_ENABLED:
        return error(409, "conflict", "Birthdays are turned off right now.")
    body = await _body(request)
    month, day = _int(body.get("month")), _int(body.get("day"))
    try:
        saved = await FN.set_birthday(_bot(request).db, request["user_id"], month or None, day or None)
    except FN.FunError as exc:
        return error(400, "invalid", str(exc))
    return ok({"birthday": saved})


async def my_suggestion(request: web.Request) -> web.Response:
    from cogs.fun import post_suggestion
    try:
        result = await post_suggestion(_bot(request), request["user_id"], str((await _body(request)).get("text") or ""))
    except FN.FunError as exc:
        return error(400, "invalid", str(exc))
    return ok(result)


async def _suggestion_list(bot, rows) -> list[dict]:
    refs = await S.user_refs(bot, [r["user_id"] for r in rows])
    out = []
    for r in rows:
        up, down = await FN.votes(bot.db, r["id"])
        out.append({"id": r["id"], "text": r["text"], "status": r["status"], "note": r["note"], "user": refs.get(r["user_id"]),
                    "up": up, "down": down, "created_at": r["created_at"], "decided_at": r["decided_at"]})
    return out


async def fun_board(request: web.Request) -> web.Response:
    bot = _bot(request)

    async def build():
        rows = await FN.word_top(bot.db, 10)
        week = await FN.word_top(bot.db, 10, "week")
        longest = await FN.longest_words(bot.db, 5)
        refs = await S.user_refs(bot, [r["user_id"] for r in rows + week + longest])
        sugg = await bot.db.fetch_all("SELECT * FROM suggestions ORDER BY id DESC LIMIT 12")
        guild = S.guild_of(bot)
        birthdays = [b for b in await FN.upcoming_birthdays(bot.db, 30) if not guild or guild.get_member(b["user_id"])][:6]
        brefs = await S.user_refs(bot, [b["user_id"] for b in birthdays])
        return {
            "words": [{"user": refs.get(r["user_id"]), "points": r["points"], "wins": r["wins"], "rounds": r["words"], "best_word": r["best_word"]} for r in rows],
            "words_week": [{"user": refs.get(r["user_id"]), "points": r["points"], "wins": r["wins"], "rounds": r["words"], "best_word": r["best_word"]} for r in week],
            "longest": [{"user": refs.get(r["user_id"]), "word": r["word"], "played_at": r["played_at"]} for r in longest],
            "week_reset": FN.week_start() + 7 * 86400,
            "suggestions": await _suggestion_list(bot, sugg),
            "birthdays": [{"user": brefs.get(b["user_id"]), "month": b["month"], "day": b["day"], "in_days": b["in_days"]} for b in birthdays],
        }
    return ok(await _cached("fun", 30, build))


async def my_notify(request: web.Request) -> web.Response:
    bot = _bot(request)
    body = await _body(request)
    game = str(body.get("game") or "")
    if game not in config.GAMES:
        return error(400, "invalid", "Unknown game.")
    await extras.set_subscription(bot.db, request["user_id"], game, bool(body.get("on")))
    return ok({"notify_games": await extras.subscriptions(bot.db, request["user_id"])})


async def my_transcript(request: web.Request) -> web.Response:
    from utils import files
    from web.api import _serve
    bot = _bot(request)
    ticket = await bot.db.ticket(_int(request.match_info["id"]))
    if ticket is None or request["user_id"] not in (ticket["requester_id"], ticket["helper_id"]) or not ticket["transcript_pages"]:
        return error(404, "not_found", "No chat log for this ticket.")
    response = await _serve(files.transcript_path(ticket["id"], "transcript.txt"), "text/plain; charset=utf-8",
                            f"ticket-{ticket['id']:04d}.txt")
    return response or error(404, "not_found", "No chat log for this ticket.")


async def my_queue(request: web.Request) -> web.Response:
    if denied := _helper_only(request):
        return denied
    bot = _bot(request)
    games = [g for g in request["games"] if g in config.enabled_games()]
    queues, active = await asyncio.gather(bot.db.open_queues(), bot.db.active_ticket_count(request["user_id"]))
    serialized = await _tickets(bot, [row for code in games for row in queues.get(code, [])], with_notes=True)
    by_id = {t["id"]: t for t in serialized}
    return ok({
        "active": active,
        "limit": config.MAX_ACTIVE_TICKETS,
        "columns": [{"game": code, "online_helpers": _game_online_helpers(bot, code),
                     "tickets": [by_id[row["id"]] for row in queues.get(code, []) if row["requester_id"] != request["user_id"]]}
                    for code in games],
    })


def _check_game(request: web.Request, ticket) -> web.Response | None:
    if ticket is None:
        return error(404, "not_found", "Ticket not found.")
    if ticket["game"] not in request["games"]:
        return error(403, "forbidden", "You're not a helper for this game.")
    return None


async def claim(request: web.Request) -> web.Response:
    if denied := _helper_only(request):
        return denied
    bot = _bot(request)
    ticket_id = _int(request.match_info["id"])
    if denied := _check_game(request, await bot.db.ticket(ticket_id)):
        return denied
    row = await actions.assign(bot, ticket_id, request["user_id"], request["actor"], claim_only=True)
    _cache.pop("community", None)
    return ok((await _tickets(bot, [row], with_notes=True))[0])


async def unclaim(request: web.Request) -> web.Response:
    if denied := _helper_only(request):
        return denied
    bot = _bot(request)
    ticket_id = _int(request.match_info["id"])
    if await bot.db.ticket(ticket_id) is None:
        return error(404, "not_found", "Ticket not found.")
    row = await actions.unclaim(bot, ticket_id, request["actor"], own_only=True)
    _cache.pop("community", None)
    return ok((await _tickets(bot, [row], with_notes=True))[0])


def routes() -> list[web.RouteDef]:
    return [
        web.get("/api/portal/community", community),
        web.get("/api/portal/games", games),
        web.get("/api/portal/leaderboard", leaderboard),
        web.get("/api/portal/vouches", vouch_feed),
        web.get(r"/api/portal/helpers/{id:\d+}", helper_profile),
        web.get("/api/portal/me", my),
        web.get("/api/portal/queue", my_queue),
        web.post("/api/portal/duty", my_duty),
        web.post("/api/portal/loa", my_loa),
        web.post("/api/portal/favorite", my_favorite),
        web.post("/api/portal/roblox", my_roblox),
        web.post("/api/portal/daily", my_daily),
        web.post("/api/portal/birthday", my_birthday),
        web.post("/api/portal/suggestions", my_suggestion),
        web.get("/api/portal/fun", fun_board),
        web.post("/api/portal/private-servers", my_private_server),
        web.post("/api/portal/notify", my_notify),
        web.get(r"/api/portal/tickets/{id:\d+}/transcript.txt", my_transcript),
        web.post(r"/api/portal/loa/{id:\d+}/end", end_my_loa),
        web.post(r"/api/portal/tickets/{id:\d+}/claim", claim),
        web.post(r"/api/portal/tickets/{id:\d+}/unclaim", unclaim),
    ]
