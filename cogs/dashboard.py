import asyncio
import hmac
import logging

import discord
from aiohttp import web
from discord.ext import commands, tasks

import config
from database import now
from utils import alert_dm, storage
from web import api, auth, card_studio, code_hunt, mcp, portal, rush, serialize as S
from web.actions import ActionError
from web.hub import Hub
from web.tunnel import Tunnel, publish

log = logging.getLogger(__name__)

PUBLIC_PATHS = {"/api/health", "/api/me", "/api/public/summary"}
FORWARD_HEADERS = ("Cf-Ray", "Cf-Connecting-Ip", "X-Forwarded-For", "X-Real-Ip", "Forwarded")


def _direct(request: web.Request) -> bool:
    return request.remote in ("127.0.0.1", "::1") and not any(h in request.headers for h in FORWARD_HEADERS)


class Dashboard(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.hub = Hub()
        self.runner: web.AppRunner | None = None
        self.tunnel: Tunnel | None = None
        self._pending: dict[str, asyncio.TimerHandle] = {}

    @web.middleware
    async def middleware(self, request: web.Request, handler):
        if not _direct(request):
            given = request.headers.get("X-Aether-Proxy") or request.headers.get("X-Lucent-Proxy", "")
            if not config.PROXY_SECRET or not hmac.compare_digest(given, config.PROXY_SECRET):
                return api.error(403, "forbidden", "Direct access to the bot is not allowed.")
        try:
            if request.path.startswith(("/api/mcp/", "/api/rush/")):
                pass
            elif request.path.startswith("/api/") and request.path not in PUBLIC_PATHS:
                user_id = await auth.session_user_id(request)
                if not user_id:
                    return api.error(401, "unauthenticated", "Please log in.")
                level, games = await auth.access(self.bot, user_id)
                if level is None:
                    return api.error(403, "not_member", "Join the server to use the dashboard.")
                if request.path in code_hunt.PATHS:
                    if not await auth.can_manage_code_hunt(self.bot, user_id):
                        return api.error(403, "code_hunt_staff_only", "Only admins and the Management Team can manage Code Hunt.")
                elif level != "admin" and not portal.allowed(request.path):
                    return api.error(403, "admin_only", "Only admins can open this.")
                request["user_id"], request["level"], request["games"] = user_id, level, games
                guild = S.guild_of(self.bot)
                request["actor"] = (guild.get_member(user_id) if guild else None) or await self.bot.fetch_user(user_id)
            elif request.path == "/api/me":
                request["user_id"] = await auth.session_user_id(request)
            response = await handler(request)
            auth.renew_cookie(request, response)
            return response
        except ActionError as exc:
            return api.error(exc.status, exc.code, exc.message)
        except web.HTTPException:
            raise
        except Exception:
            log.exception("Dashboard API error on %s %s", request.method, request.path)
            return api.error(500, "internal", "Something went wrong on the bot. Check its console.")

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(alert_dm.AckButton)
        try:
            await card_studio.setup(self.bot.db)
        except Exception:
            log.exception("Card studio table setup failed")
        try:
            from utils import rush as rush_game
            await rush_game.setup(self.bot.db)
        except Exception:
            log.exception("Item Rush table setup failed")
        app = web.Application(middlewares=[self.middleware], client_max_size=4 * 1024 ** 2)
        app["bot"] = self.bot
        app["hub"] = self.hub
        app.add_routes(auth.routes() + api.routes() + mcp.routes() + card_studio.routes() + portal.routes() + rush.routes() + code_hunt.routes())
        self.runner = web.AppRunner(app, access_log=None)
        await self.runner.setup()
        try:
            await web.TCPSite(self.runner, config.WEB_HOST, config.WEB_PORT).start()
            log.info("Dashboard API on http://%s:%s", config.WEB_HOST, config.WEB_PORT)
        except OSError as exc:
            log.error("Dashboard API couldn't start on port %s: %s", config.WEB_PORT, exc)
            return
        if config.BACKEND_URL:
            self.keep_published.start()
        elif config.TUNNEL_ENABLED:
            self.tunnel = Tunnel(config.WEB_PORT)
            self.tunnel.start()
        self.sweeper.start()
        self.housekeeping.start()

    async def cog_unload(self) -> None:
        self.sweeper.cancel()
        self.housekeeping.cancel()
        self.keep_published.cancel()
        if self.tunnel:
            await self.tunnel.stop()
        if self.runner:
            await self.runner.cleanup()

    def _debounce(self, key: str, delay: float, coro_factory) -> None:
        if key in self._pending:
            return
        loop = asyncio.get_running_loop()

        def fire():
            self._pending.pop(key, None)
            loop.create_task(self._safe(coro_factory()))

        self._pending[key] = loop.call_later(delay, fire)

    async def _safe(self, coro) -> None:
        try:
            await coro
        except Exception:
            log.exception("Publishing a dashboard event failed")

    async def _publish_stats(self) -> None:
        self.hub.publish("stats.updated", {"kpis": await api.kpis(self.bot)})

    async def _publish_queue(self) -> None:
        self.hub.publish("queue.updated", await api.queue_columns(self.bot))

    async def _publish_alerts(self, ids: list[int]) -> None:
        for alert_id in ids:
            row = await self.bot.db.fetch_one("SELECT * FROM alerts WHERE id = ?", alert_id)
            if not row:
                continue
            data = (await S.alerts(self.bot, [row]))[0]
            self.hub.publish("alert.created" if row["status"] == "open" else "alert.resolved", data)
            action = alert_dm.notify(self.bot, alert_id) if row["status"] == "open" else alert_dm.refresh(self.bot, alert_id)
            asyncio.get_running_loop().create_task(self._safe(action))

    @commands.Cog.listener()
    async def on_ticket_event(self, event: dict) -> None:
        try:
            await self._handle_ticket_event(event)
        except Exception:
            log.exception("Handling dashboard event failed")

    async def _handle_ticket_event(self, event: dict) -> None:
        db, type_, ticket_id = self.bot.db, event["type"], event["ticket_id"]
        row = await db.fetch_one("SELECT * FROM ticket_events WHERE id = ?", event["id"])
        if row:
            self.hub.publish("ticket.event", (await S.events(self.bot, [row]))[0])

        changed = []
        reason = (event["data"] or {}).get("reason")
        if type_ == "admin_called":
            changed.append(await db.open_alert("admin_call", ticket_id, event["actor_id"], reason or "Admin requested in the ticket"))
        elif type_ == "auto_warned":
            changed.append(await db.open_alert("auto_close_soon", ticket_id, None, f"Ticket #{ticket_id:04d} will auto-close soon"))
        elif type_ == "transcript_failed":
            changed.append(await db.open_alert("transcript_failed", ticket_id, event["actor_id"],
                                               f"Transcript for ticket #{ticket_id:04d} failed, the channel was kept"))
        elif type_ in ("claimed", "transferred", "finished"):
            changed += await db.resolve_alerts(ticket_id, ("long_wait",))
        elif type_ in ("closed", "auto_closed"):
            changed += await db.resolve_alerts(ticket_id, ("long_wait", "auto_close_soon", "admin_call", "transcript_failed"))
        await self._publish_alerts([c for c in changed if c])

        if ticket := await db.ticket(ticket_id):
            self.hub.publish("ticket.updated", await S.ticket(self.bot, ticket))
        if type_ == "vouched" and (vouch := await db.fetch_one(f"{S.VOUCH_SELECT} WHERE v.ticket_id = ?", ticket_id)):
            self.hub.publish("vouch.created", (await S.vouches(self.bot, [vouch]))[0])
        self._debounce("stats", 2, self._publish_stats)

    @commands.Cog.listener()
    async def on_ticket_queue_changed(self, game: str) -> None:
        self._debounce("queue", 0.7, self._publish_queue)
        self._debounce("stats", 2, self._publish_stats)

    @commands.Cog.listener()
    async def on_alerts_changed(self, ids: list[int]) -> None:
        await self._safe(self._publish_alerts(ids))

    @commands.Cog.listener()
    async def on_application_changed(self, user_id: int) -> None:
        row = await self.bot.db.helper(user_id)
        if row and row["favorite_games"]:
            data = (await S.applications(self.bot, [row]))[0]
            self.hub.publish("application.created" if row["status"] == "PENDING" else "application.updated", data)

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        guild = S.guild_of(self.bot)
        if guild:
            await S.remember(self.bot, guild.members)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        await S.remember(self.bot, [member])

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if before.display_name != after.display_name or before.display_avatar != after.display_avatar:
            await S.remember(self.bot, [after])

    @tasks.loop(minutes=1)
    async def sweeper(self) -> None:
        db, t, changed = self.bot.db, now(), []
        try:
            if config.LONG_WAIT_MINUTES > 0:
                limit = t - config.LONG_WAIT_MINUTES * 60
                for row in await db.fetch_all("SELECT id, created_at FROM tickets WHERE status = 'OPEN' AND closed_at IS NULL "
                                              "AND created_at < ?", limit):
                    minutes = (t - row["created_at"]) // 60
                    changed.append(await db.open_alert("long_wait", row["id"], None,
                                                       f"Ticket #{row['id']:04d} has been waiting {minutes} min without a helper"))
            stale = await db.fetch_all(
                "SELECT a.id FROM alerts a LEFT JOIN tickets t ON t.id = a.ticket_id WHERE a.status = 'open' AND ("
                "(a.type = 'long_wait' AND (t.status != 'OPEN' OR t.closed_at IS NOT NULL)) OR "
                "(a.type = 'auto_close_soon' AND (t.warned_at IS NULL OR t.closed_at IS NOT NULL)))")
            if stale:
                ids = [r["id"] for r in stale]
                await db.execute(f"UPDATE alerts SET status = 'resolved', resolved_at = ? WHERE id IN ({','.join('?' * len(ids))})",
                                 t, *ids)
                changed += ids
            await self._publish_alerts([c for c in changed if c])
            if config.ALERT_REMIND_MINUTES > 0:
                due = await db.fetch_all("SELECT id FROM alerts WHERE status = 'open' AND type = 'admin_call' "
                                         "AND reminded_at IS NULL AND created_at < ?", t - config.ALERT_REMIND_MINUTES * 60)
                for row in due:
                    await db.execute("UPDATE alerts SET reminded_at = ? WHERE id = ?", t, row["id"])
                    await alert_dm.notify(self.bot, row["id"], reminder=True)
        except Exception:
            log.exception("Alert sweeper failed")

    @tasks.loop(minutes=10)
    async def keep_published(self) -> None:
        await publish(config.BACKEND_URL)

    @tasks.loop(hours=6)
    async def housekeeping(self) -> None:
        try:
            removed = await storage.cleanup(self.bot.db)
            db, t = self.bot.db, now()
            await db.purge_expired()
            await db.execute("DELETE FROM alert_notifications WHERE alert_id IN "
                             "(SELECT id FROM alerts WHERE status = 'resolved' AND resolved_at < ?)", t - 30 * 86_400)
            if any(removed.values()):
                log.info("Housekeeping removed %s old cached cards and %s old transcripts", removed["cards"], removed["transcripts"])
        except Exception:
            log.exception("Housekeeping failed")

    @housekeeping.before_loop
    async def _housekeeping_ready(self) -> None:
        await self.bot.wait_until_ready()

    @sweeper.before_loop
    async def _wait_ready(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Dashboard(bot))
