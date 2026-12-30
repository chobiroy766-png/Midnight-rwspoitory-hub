import hashlib
import secrets
import time
from urllib.parse import urlencode

import aiohttp
import discord
from aiohttp import web

import config
from utils.checks import claimable_games, is_admin, is_helper, is_management, is_member
from web.serialize import guild_of, remember

SESSION_COOKIE = "midnight_session"
STATE_COOKIE = "midnight_oauth_state"
OLD_SESSION_COOKIE = "lucent_session"
OLD_STATE_COOKIE = "lucent_oauth_state"
SESSION_TTL = 30 * 86_400
DISCORD_API = "https://discord.com/api/v10"

_access_cache: dict[int, tuple[float, str | None, list[str]]] = {}


def _redirect(location: str) -> web.Response:
    return web.Response(status=302, headers={"Location": location})


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _origin(request: web.Request) -> str:
    if config.DASHBOARD_URL:
        return config.DASHBOARD_URL
    proto = request.headers.get("X-Forwarded-Proto", request.scheme)
    host = request.headers.get("X-Forwarded-Host", request.host)
    return f"{proto}://{host}"


def _secure(request: web.Request) -> bool:
    return _origin(request).startswith("https://")


async def session_user_id(request: web.Request) -> int | None:
    token = request.cookies.get(SESSION_COOKIE)
    legacy = not token and bool(request.cookies.get(OLD_SESSION_COOKIE))
    token = token or request.cookies.get(OLD_SESSION_COOKIE)
    if not token:
        return None
    db = request.app["bot"].db
    user_id = await db.session_user(_hash(token))
    if user_id and (await db.renew_session(_hash(token), SESSION_TTL) or legacy):
        request["renew_session"] = token
        request["legacy_cookie"] = legacy
    return user_id


def renew_cookie(request: web.Request, response: web.StreamResponse) -> None:
    if (token := request.get("renew_session")) and not response.prepared:
        response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_TTL, httponly=True, secure=_secure(request),
                            samesite="Lax", path="/")
        if request.get("legacy_cookie"):
            response.del_cookie(OLD_SESSION_COOKIE, path="/")


async def access(bot, user_id: int) -> tuple[str | None, list[str]]:
    cached = _access_cache.get(user_id)
    if cached and time.monotonic() - cached[0] < 60:
        return cached[1], cached[2]
    guild = guild_of(bot)
    member = guild.get_member(user_id) if guild else None
    if member is None and guild is not None:
        try:
            member = await guild.fetch_member(user_id)
        except discord.NotFound:
            member = None
        except discord.HTTPException:
            return None, []
    if member is None or member.bot:
        level, games = None, []
    elif is_admin(member):
        level, games = "admin", list(config.GAMES)
    elif is_helper(member):
        level, games = "helper", claimable_games(member)
    elif is_member(member) or is_management(member):
        level, games = "member", []
    else:
        level, games = None, []
    _access_cache[user_id] = (time.monotonic(), level, games)
    return level, games


def forget(user_id: int) -> None:
    _access_cache.pop(user_id, None)


async def check_admin(bot, user_id: int) -> bool:
    return (await access(bot, user_id))[0] == "admin"


async def can_manage_code_hunt(bot, user_id: int) -> bool:
    guild = guild_of(bot)
    if guild is None:
        return False
    try:
        member = await guild.fetch_member(user_id)
    except discord.HTTPException:
        return False
    return not member.bot and (is_admin(member) or is_management(member))


async def login(request: web.Request) -> web.Response:
    bot = request.app["bot"]
    if not config.DISCORD_CLIENT_SECRET:
        raise web.HTTPServiceUnavailable(text="DISCORD_CLIENT_SECRET is not configured in the bot's .env")
    state = secrets.token_urlsafe(24)
    query = urlencode({
        "client_id": bot.application_id,
        "response_type": "code",
        "scope": "identify",
        "redirect_uri": f"{_origin(request)}/auth/callback",
        "state": state,
        "prompt": "none",
    })
    response = _redirect(f"https://discord.com/oauth2/authorize?{query}")
    response.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, secure=_secure(request), samesite="Lax", path="/auth")
    return response


async def callback(request: web.Request) -> web.Response:
    bot = request.app["bot"]
    code, state = request.query.get("code"), request.query.get("state")
    if not code or not state or not secrets.compare_digest(state, request.cookies.get(STATE_COOKIE) or request.cookies.get(OLD_STATE_COOKIE, "")):
        return _redirect("/?login=failed")

    async with aiohttp.ClientSession() as http:
        async with http.post(f"{DISCORD_API}/oauth2/token", data={
            "client_id": str(bot.application_id),
            "client_secret": config.DISCORD_CLIENT_SECRET,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": f"{_origin(request)}/auth/callback",
        }) as resp:
            if resp.status != 200:
                return _redirect("/?login=failed")
            access_token = (await resp.json())["access_token"]
        async with http.get(f"{DISCORD_API}/users/@me", headers={"Authorization": f"Bearer {access_token}"}) as resp:
            if resp.status != 200:
                return _redirect("/?login=failed")
            user_id = int((await resp.json())["id"])

    token = secrets.token_urlsafe(32)
    await bot.db.create_session(_hash(token), user_id, SESSION_TTL)
    forget(user_id)
    try:
        await remember(bot, [bot.get_user(user_id) or await bot.fetch_user(user_id)])
    except discord.HTTPException:
        pass
    await bot.db.audit(user_id, "dashboard.login", "Dashboard", {})

    response = _redirect("/")
    response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_TTL, httponly=True, secure=_secure(request), samesite="Lax", path="/")
    response.del_cookie(STATE_COOKIE, path="/auth")
    return response


async def logout(request: web.Request) -> web.Response:
    token = request.cookies.get(SESSION_COOKIE) or request.cookies.get(OLD_SESSION_COOKIE)
    if token:
        await request.app["bot"].db.delete_session(_hash(token))
    response = _redirect("/")
    response.del_cookie(SESSION_COOKIE, path="/")
    response.del_cookie(OLD_SESSION_COOKIE, path="/")
    return response


def routes() -> list[web.RouteDef]:
    return [web.get("/auth/login", login), web.get("/auth/callback", callback), web.get("/auth/logout", logout)]
