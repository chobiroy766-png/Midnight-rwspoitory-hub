import json

from aiohttp import web

from cogs.code_hunt import HuntError
from utils import code_hunt as H
from web import api, serialize as S
from web.actions import ActionError

PATHS = {"/api/code-hunt", "/api/code-hunt/settings", "/api/code-hunt/start", "/api/code-hunt/stop",
         "/api/code-hunt/roles", "/api/code-hunt/channels", "/api/code-hunt/channel/clear",
         "/api/code-hunt/channel/lock", "/api/code-hunt/channel/unlock"}


def _cog(request):
    cog = api._bot(request).get_cog("CodeHunt")
    if cog is None:
        raise ActionError(503, "unavailable", "Code Hunt is not loaded. Restart the bot.")
    return cog


async def _hunt(bot, row) -> dict:
    messages = await bot.db.fetch_all("SELECT channel_id, message_id, removed FROM code_hunt_messages WHERE hunt_id = ?", row["id"])
    channel_id = H.channel_id(json.loads(row["settings"]))
    cleared = row["messages_cleared"]
    return {"id": row["id"], "status": row["status"], "settings": H.normalize(json.loads(row["settings"])),
            "created_at": row["created_at"], "ends_at": row["ends_at"], "ended_at": row["ended_at"],
            "winning_entry": row["winning_entry"],
            "winner": await S.user_ref(bot, row["winner_id"]) if row["winner_id"] else None,
            "announcement_url": f"https://discord.com/channels/{row['guild_id']}/{channel_id}/{row['announcement_id']}" if row["announcement_id"] and not cleared else None,
            "winner_url": f"https://discord.com/channels/{row['guild_id']}/{channel_id}/{row['winner_message_id']}" if row["winner_message_id"] and not cleared else None,
            "error": row["error"], "finalized": row["finalized"],
            "hiding_places": [{"channel_id": str(m["channel_id"]), "removed": m["removed"],
                               "url": f"https://discord.com/channels/{row['guild_id']}/{m['channel_id']}" + ("" if m["removed"] else f"/{m['message_id']}")} for m in messages]}


async def state(request: web.Request) -> web.Response:
    bot, cog = api._bot(request), _cog(request)
    settings = await H.settings(bot.db)
    warning = None
    guild = S.guild_of(bot)
    eligible = []
    channel_state = None
    try:
        target = cog.target(H.channel_id(settings))
        eligible = cog.channels(target.guild, settings)
        cog.validate(settings)
    except HuntError as exc:
        warning = str(exc)
    try:
        channel_state = await cog.channel_state()
    except HuntError:
        pass
    if not bot.intents.message_content:
        warning = "Message Content Intent is disabled. Enable it in the Developer Portal, then restart the bot."
    rows = await bot.db.fetch_all("SELECT * FROM code_hunts WHERE guild_id = ? ORDER BY id DESC LIMIT 20", guild.id) if guild else []
    hunts = [await _hunt(bot, row) for row in rows]
    pending = await bot.db.fetch_one("SELECT COUNT(*) AS n FROM code_hunt_roles r JOIN code_hunts h ON h.id = r.hunt_id "
                                    "WHERE h.guild_id = ? AND r.expires_at IS NOT NULL AND NOT r.removed", guild.id) if guild else None
    return api.ok({"channel_id": str(H.CHANNEL_ID), "test_channel_id": str(H.TEST_CHANNEL_ID), "channel": channel_state, "settings": settings, "warning": warning,
                   "eligible_channels": [{"id": str(c.id), "name": c.name} for c in eligible],
                   "difficulties": H.DIFFICULTIES, "active": next((h for h in hunts if h["status"] in ("preparing", "active")), None),
                   "history": [h for h in hunts if h["status"] not in ("preparing", "active")],
                   "temporary_rewards": pending["n"] if pending else 0})


async def save(request: web.Request) -> web.Response:
    try:
        value = await H.save(api._bot(request).db, await api._body(request))
    except (ValueError, TypeError) as exc:
        return api.error(400, "invalid", str(exc))
    await api._bot(request).db.audit(api._actor(request).id, "code_hunt.settings", "Code Hunt", {"difficulty": value["difficulty"]})
    return api.ok(value)


async def start(request: web.Request) -> web.Response:
    try:
        hunt_id = await _cog(request).launch(api._actor(request).id)
    except HuntError as exc:
        return api.error(400, "invalid", str(exc))
    return api.ok({"id": hunt_id})


async def stop(request: web.Request) -> web.Response:
    try:
        await _cog(request).end(api._actor(request).id)
    except HuntError as exc:
        return api.error(400, "invalid", str(exc))
    return api.no_content()


async def channel_action(request: web.Request) -> web.Response:
    cog, actor_id = _cog(request), api._actor(request).id
    action = request.path.rsplit("/", 1)[-1]
    try:
        if action == "clear":
            if (await api._body(request)).get("confirmation") != "CLEAR":
                return api.error(400, "confirmation_required", "Type CLEAR to permanently delete the channel's existing messages.")
            await cog.clear_channel(actor_id)
        else:
            await cog.set_locked(action == "lock", actor_id)
    except HuntError as exc:
        return api.error(400, "invalid", str(exc))
    return api.ok(await cog.channel_state())


def routes() -> list[web.RouteDef]:
    return [web.get("/api/code-hunt", state), web.put("/api/code-hunt/settings", save),
            web.post("/api/code-hunt/start", start), web.post("/api/code-hunt/stop", stop),
            web.get("/api/code-hunt/roles", api.discord_roles), web.get("/api/code-hunt/channels", api.discord_channels),
            web.post("/api/code-hunt/channel/clear", channel_action), web.post("/api/code-hunt/channel/lock", channel_action),
            web.post("/api/code-hunt/channel/unlock", channel_action)]
