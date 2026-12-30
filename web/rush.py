import asyncio
import json
import logging
import random
import re

import aiohttp
import discord
from aiohttp import web
from discord import ui

import config
from database import now
from emoji_map import get as E
from utils import growth as G
from utils import rush as R
from utils.ui import Card, divider, footer

log = logging.getLogger(__name__)

rooms: dict[str, R.Room] = {}
sessions = R.Sessions()
avatars: dict[int, tuple[bytes, str, float]] = {}
_rng = random.Random()
_ticker: asyncio.Task | None = None
INSTANCE = re.compile(r"[A-Za-z0-9_.:-]{1,120}")


def _json(data, status: int = 200) -> web.Response:
    return web.json_response(data, status=status, headers={"Cache-Control": "no-store"})


def _fail(status: int, message: str) -> web.Response:
    return _json({"error": message}, status)


def _user(request: web.Request) -> int | None:
    return sessions.user(request.headers.get("X-Rush-Session"))


def _member(bot, user_id: int):
    guild = bot.get_guild(config.GUILD_ID) if config.GUILD_ID else None
    return guild.get_member(user_id) if guild else None


def _room(request: web.Request) -> R.Room | None:
    instance = request.query.get("i") or ""
    return rooms.get(instance) if INSTANCE.fullmatch(instance) else None


async def token(request: web.Request) -> web.Response:
    bot = request.app["bot"]
    if not R.ENABLED:
        return _fail(403, "Item Rush is turned off right now.")
    body = await request.json()
    code = str(body.get("code") or "")
    if not code or not config.DISCORD_CLIENT_SECRET:
        return _fail(400, "Missing login code.")
    async with aiohttp.ClientSession() as http:
        async with http.post("https://discord.com/api/oauth2/token", data={
            "client_id": str(bot.application_id), "client_secret": config.DISCORD_CLIENT_SECRET,
            "grant_type": "authorization_code", "code": code,
        }) as resp:
            grant = await resp.json(content_type=None)
        access = grant.get("access_token") if isinstance(grant, dict) else None
        if not access:
            log.warning("Item Rush login failed: %s", str(grant)[:200])
            return _fail(401, "Discord login failed. Close the game and open it again.")
        async with http.get("https://discord.com/api/users/@me", headers={"Authorization": f"Bearer {access}"}) as resp:
            me = await resp.json(content_type=None)
    user_id = int(me["id"])
    member = _member(bot, user_id)
    if member is None:
        return _fail(403, "Join the server to play.")
    return _json({"access_token": access, "session": sessions.create(user_id),
                  "user": {"id": str(user_id), "name": member.display_name}})


async def join(request: web.Request) -> web.Response:
    bot = request.app["bot"]
    user_id = _user(request)
    if not user_id:
        return _fail(401, "Session expired.")
    body = await request.json()
    instance = str(body.get("instance") or "")
    if not INSTANCE.fullmatch(instance):
        return _fail(400, "Bad game id.")
    member = _member(bot, user_id)
    if member is None:
        return _fail(403, "Join the server to play.")
    room = rooms.get(instance)
    if room is None:
        channel = body.get("channel")
        room = rooms[instance] = R.Room(instance, int(channel) if str(channel or "").isdigit() else None, config.GUILD_ID)
    room.join(user_id, member.display_name)
    await _notify(room)
    _start_ticker(bot)
    return _json(room.state(user_id))


async def state(request: web.Request) -> web.Response:
    user_id = _user(request)
    if not user_id:
        return _fail(401, "Session expired.")
    room = _room(request)
    if room is None:
        return _fail(404, "Game not found.")
    room.touch(user_id)
    try:
        after = int(request.query.get("v") or 0)
    except ValueError:
        after = 0
    if room.version <= after:
        try:
            async with room.cond:
                await asyncio.wait_for(room.cond.wait_for(lambda: room.version > after), timeout=20)
        except asyncio.TimeoutError:
            pass
    room.touch(user_id)
    return _json(room.state(user_id))


async def start(request: web.Request) -> web.Response:
    user_id = _user(request)
    room = _room(request)
    if not user_id or room is None or user_id not in room.players:
        return _fail(403, "Join the game first.")
    if not room.start():
        return _fail(409, "A game is already running.")
    await _notify(room)
    return _json(room.state(user_id))


async def answer(request: web.Request) -> web.Response:
    user_id = _user(request)
    room = _room(request)
    if not user_id or room is None:
        return _fail(403, "Join the game first.")
    body = await request.json()
    try:
        result = room.submit(user_id, int(body.get("round")), int(body.get("choice")))
    except (TypeError, ValueError):
        result = None
    if result is None:
        return _fail(409, "Too late for this round.")
    room.advance(R.clock(), _rng)
    await _notify(room)
    return _json(room.state(user_id))


async def image(request: web.Request) -> web.Response:
    if not (_user(request) or sessions.user(request.query.get("s"))):
        return _fail(401, "Session expired.")
    room = _room(request)
    if room is None:
        return _fail(404, "Game not found.")
    try:
        data = await R.picture(room, int(request.query.get("r") or -1), int(request.query.get("l") or -1))
    except ValueError:
        data = None
    if data is None:
        return _fail(404, "Not yet.")
    return web.Response(body=data, content_type="image/jpeg", headers={"Cache-Control": "private, max-age=60"})


async def avatar(request: web.Request) -> web.Response:
    bot = request.app["bot"]
    try:
        user_id = int(request.match_info["id"])
    except ValueError:
        return _fail(400, "Bad id.")
    hit = avatars.get(user_id)
    if hit is None or hit[2] < R.clock():
        member = _member(bot, user_id)
        if member is None:
            return _fail(404, "Unknown user.")
        try:
            data = await member.display_avatar.with_size(128).with_format("png").read()
        except discord.HTTPException:
            return _fail(404, "No avatar.")
        hit = avatars[user_id] = (data, "image/png", R.clock() + 3600)
    return web.Response(body=hit[0], content_type=hit[1], headers={"Cache-Control": "public, max-age=3600"})


async def _notify(room: R.Room) -> None:
    async with room.cond:
        room.cond.notify_all()


def _start_ticker(bot) -> None:
    global _ticker
    if _ticker is None or _ticker.done():
        _ticker = asyncio.get_running_loop().create_task(_tick(bot))


async def _tick(bot) -> None:
    while rooms:
        await asyncio.sleep(0.25)
        t = R.clock()
        for instance, room in list(rooms.items()):
            before, phase = room.version, room.phase
            try:
                room.advance(t, _rng)
                if phase != "done" and room.phase == "done":
                    await _finish(bot, room)
            except Exception:
                log.exception("Item Rush tick failed")
            if room.version != before:
                await _notify(room)
            if room.empty_since and t - room.empty_since > 300:
                rooms.pop(instance, None)
        sessions.sweep()


async def _finish(bot, room: R.Room) -> None:
    db = bot.db
    results = room.results
    if len(room.players) >= R.MIN_PLAYERS and results and results[0]["score"] > 0:
        since = now() - 86400
        for place, amount in ((0, R.CHESTS_FIRST), (1, R.CHESTS_SECOND)):
            if place >= len(results) or amount <= 0 or results[place]["score"] <= 0:
                continue
            user_id = int(results[place]["id"])
            if await R.rewards_today(db, user_id, since) >= R.DAILY_REWARDS:
                continue
            await G.give_chests(db, user_id, amount)
            await db.execute("INSERT INTO rush_rewards (user_id, chests, created_at) VALUES (?, ?, ?)", user_id, amount, now())
            room.rewards[user_id] = amount
    room.bump()
    await db.execute("INSERT INTO rush_games (instance, channel_id, players, winner, results, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                     room.id, room.channel_id, len(room.players), int(results[0]["id"]) if results else None, json.dumps(results), now())
    await _announce(bot, room)


async def _announce(bot, room: R.Room) -> None:
    channel = bot.get_channel(room.channel_id) if room.channel_id else None
    if channel is None or not room.results:
        return
    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for i, r in enumerate(room.results[:8]):
        prize = f" · +{room.rewards[int(r['id'])]} chest{'s' if room.rewards[int(r['id'])] != 1 else ''}" if int(r["id"]) in room.rewards else ""
        lines.append(f"{medals[i] if i < 3 else f'`#{i + 1}`'} <@{r['id']}> · **{r['score']}** points · {r['correct']}/{room.total} right{prize}")
    note = "" if len(room.players) >= R.MIN_PLAYERS else f"\n-# Chests need at least {R.MIN_PLAYERS} players."
    try:
        await channel.send(view=Card(
            ui.TextDisplay(f"## {E('star')} Item Rush results\n" + "\n".join(lines) + note),
            divider(),
            ui.TextDisplay("-# Play it yourself: join a voice channel and start **Item Rush** from the activities (🚀)."),
            footer(),
        ), allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException as exc:
        log.warning("Item Rush results post failed: %s", exc)


def routes() -> list[web.RouteDef]:
    return [
        web.post("/api/rush/token", token),
        web.post("/api/rush/join", join),
        web.get("/api/rush/state", state),
        web.post("/api/rush/start", start),
        web.post("/api/rush/answer", answer),
        web.get("/api/rush/img", image),
        web.get(r"/api/rush/avatar/{id:\d+}", avatar),
    ]
