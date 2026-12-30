import asyncio
import json
import logging
import random
import re
import time
from datetime import datetime, timezone

import asyncpg
import discord
from discord.ext import commands, tasks

import config
from database import now
from emoji_map import get as E
from utils import claims, code_hunt as H
from utils.checks import is_admin, is_management

log = logging.getLogger(__name__)


class HuntError(Exception):
    pass


class CodeHunt(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.lock = asyncio.Lock()
        self.last: dict[int, float] = {}
        self.clear_task: asyncio.Task | None = None

    async def cog_load(self) -> None:
        await H.setup(self.bot.db)
        job = json.loads(await self.bot.db.get_value(H.CLEAR_KEY) or "null")
        if job and job["status"] == "running":
            job.update(status="interrupted", error="The bot restarted. Confirm Clear channel again to continue removing messages.")
            await self.bot.db.set_value(H.CLEAR_KEY, json.dumps(job))
        self.sweep.start()

    async def cog_unload(self) -> None:
        self.sweep.cancel()
        if self.clear_task:
            self.clear_task.cancel()
            await asyncio.gather(self.clear_task, return_exceptions=True)

    def clearing(self) -> bool:
        return self.clear_task is not None and not self.clear_task.done()

    async def channel_state(self) -> dict:
        target = self.target()
        permissions = target.permissions_for(target.guild.me)
        snapshot = json.loads(await self.bot.db.get_value(H.LOCK_KEY) or "null")
        audience = target.guild.get_role(config.MEMBER_ROLE_ID) or target.guild.default_role
        return {"locked": bool(snapshot) or not target.permissions_for(audience).send_messages,
                "can_lock": permissions.manage_roles, "can_clear": permissions.manage_messages and permissions.read_message_history,
                "clear": json.loads(await self.bot.db.get_value(H.CLEAR_KEY) or "null")}

    async def set_locked(self, locked: bool, actor_id: int) -> None:
        async with self.lock:
            target = self.target()
            target = await target.guild.fetch_channel(target.id)
            if not target.permissions_for(target.guild.me).manage_roles:
                raise HuntError("The bot needs Manage Roles in the Code Hunt channel to change its permissions.")
            db, guild = self.bot.db, target.guild
            snapshot = json.loads(await db.get_value(H.LOCK_KEY) or "null")
            fields = ("send_messages", "send_messages_in_threads", "create_public_threads", "create_private_threads")
            overwrites = target.overwrites
            if locked:
                if snapshot:
                    raise HuntError("A channel lock is already saved. Unlock it before locking again.")
                audience = guild.get_role(config.MEMBER_ROLE_ID) or guild.default_role
                management = guild.get_role(config.MANAGEMENT_ROLE_ID)
                targets = set(overwrites) | {guild.default_role, audience, guild.me}
                if management:
                    targets.add(management)
                previous = []
                for member in targets:
                    overwrite = overwrites.get(member, discord.PermissionOverwrite())
                    staff = (member == management or member == guild.me or
                             (isinstance(member, discord.Role) and (member.permissions.administrator or member.id == config.ADMIN_ROLE_ID)) or
                             (isinstance(member, discord.Member) and (is_admin(member) or is_management(member))))
                    changed = fields[:2] if staff else fields
                    previous.append({"id": str(member.id), "kind": "role" if isinstance(member, discord.Role) else "member",
                                     "values": {key: getattr(overwrite, key) for key in changed}})
                    for key in changed:
                        setattr(overwrite, key, bool(staff))
                    overwrites[member] = overwrite
                if len(overwrites) > 100:
                    raise HuntError("This channel already has too many permission overwrites to add a safe lock.")
                snapshot = {"channel_id": str(target.id), "guild_id": str(guild.id), "previous": previous}
                await db.set_value(H.LOCK_KEY, json.dumps(snapshot))
            elif snapshot:
                if snapshot["channel_id"] != str(target.id) or snapshot["guild_id"] != str(guild.id):
                    raise HuntError("The saved lock belongs to a different channel.")
                for entry in snapshot["previous"]:
                    member = guild.get_role(int(entry["id"])) if entry["kind"] == "role" else guild.get_member(int(entry["id"]))
                    if member is None and entry["kind"] == "member":
                        try:
                            member = await guild.fetch_member(int(entry["id"]))
                        except discord.NotFound:
                            continue
                    if member is None:
                        continue
                    overwrite = overwrites.get(member, discord.PermissionOverwrite())
                    for key, value in entry["values"].items():
                        setattr(overwrite, key, value)
                    if overwrite.is_empty():
                        overwrites.pop(member, None)
                    else:
                        overwrites[member] = overwrite
            else:
                audience = guild.get_role(config.MEMBER_ROLE_ID) or guild.default_role
                overwrite = overwrites.get(audience, discord.PermissionOverwrite())
                overwrite.send_messages = True
                overwrites[audience] = overwrite
            try:
                await target.edit(overwrites=overwrites, reason=f"Code Hunt {'lock' if locked else 'unlock'} by {actor_id}")
            except discord.HTTPException as exc:
                raise HuntError("Could not change channel permissions. Check the bot's permissions; a saved lock can be restored with Unlock.") from exc
            if not locked:
                await db.delete_value(H.LOCK_KEY)
            await db.audit(actor_id, "code_hunt.channel_locked" if locked else "code_hunt.channel_unlocked", str(target.id), {})

    async def clear_channel(self, actor_id: int) -> None:
        async with self.lock:
            target = self.target()
            permissions = target.permissions_for(target.guild.me)
            if self.clearing():
                raise HuntError("Channel clearing is already running.")
            if not permissions.manage_messages or not permissions.read_message_history:
                raise HuntError("The bot needs Manage Messages and Read Message History to clear this channel.")
            if await H.active(self.bot.db, target.guild.id):
                raise HuntError("Stop the current hunt before clearing the channel.")
            cutoff = discord.utils.time_snowflake(datetime.now(timezone.utc), high=True)
            job = {"status": "running", "deleted": 0, "started_at": now(), "finished_at": None,
                   "cutoff": str(cutoff), "error": None}
            await self.bot.db.set_value(H.CLEAR_KEY, json.dumps(job))
            await self.bot.db.execute("UPDATE code_hunts SET messages_cleared = TRUE WHERE guild_id = ? "
                                      "AND status NOT IN ('preparing', 'active') AND COALESCE(settings::jsonb->>'test_mode', 'false') = 'false'", target.guild.id)
            await self.bot.db.audit(actor_id, "code_hunt.channel_clear_started", str(target.id), {"before": str(cutoff)})
            self.clear_task = asyncio.create_task(self._clear_channel(target, actor_id, job))

    async def _clear_channel(self, target, actor_id: int, job: dict) -> None:
        try:
            batch = []
            async def flush():
                if not batch:
                    return
                if len(batch) == 1:
                    try:
                        await batch[0].delete()
                    except discord.NotFound:
                        pass
                else:
                    await target.delete_messages(batch, reason=f"Code Hunt channel clear by {actor_id}")
                job["deleted"] += len(batch)
                batch.clear()
                await self.bot.db.set_value(H.CLEAR_KEY, json.dumps(job))
            async for message in target.history(limit=None, before=discord.Object(id=int(job["cutoff"])), oldest_first=True):
                if message.created_at.timestamp() < time.time() - 13 * 86_400:
                    try:
                        await message.delete()
                    except discord.NotFound:
                        pass
                    job["deleted"] += 1
                    if job["deleted"] % 10 == 0:
                        await self.bot.db.set_value(H.CLEAR_KEY, json.dumps(job))
                else:
                    batch.append(message)
                    if len(batch) == 100:
                        await flush()
            await flush()
            job.update(status="completed", finished_at=now())
            await self.bot.db.audit(actor_id, "code_hunt.channel_cleared", str(target.id), {"deleted": job["deleted"]})
        except asyncio.CancelledError:
            job.update(status="interrupted", finished_at=now(), error="Clearing was interrupted by a bot restart. Confirm Clear channel again to continue.")
            raise
        except Exception:
            log.exception("Clearing Code Hunt channel failed")
            job.update(status="failed", finished_at=now(), error="Clearing stopped. Check the bot's permissions and try again; remaining messages were not deleted.")
        finally:
            await self.bot.db.set_value(H.CLEAR_KEY, json.dumps(job))

    def target(self, channel_id: int = H.CHANNEL_ID) -> discord.TextChannel:
        channel = self.bot.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel) or (config.GUILD_ID and channel.guild.id != config.GUILD_ID):
            raise HuntError(f"The bot cannot access the Code Hunt channel ({channel_id}) on this server.")
        return channel

    def channels(self, guild: discord.Guild, settings: dict) -> list[discord.TextChannel]:
        if settings.get("test_mode"):
            return []
        excluded = set(settings["excluded_channel_ids"])
        out = []
        audience = guild.get_role(config.MEMBER_ROLE_ID) or guild.default_role
        for channel in guild.text_channels:
            mine = channel.permissions_for(guild.me)
            if (channel.id not in (H.CHANNEL_ID, H.TEST_CHANNEL_ID) and str(channel.id) not in excluded
                    and not channel.is_nsfw() and not channel.is_news()
                    and channel.permissions_for(audience).view_channel
                    and mine.view_channel and mine.send_messages and mine.read_message_history):
                out.append(channel)
        return out

    def validate(self, settings: dict, launching: bool = False) -> list[discord.TextChannel]:
        target = self.target(H.channel_id(settings))
        guild = target.guild
        mine = target.permissions_for(guild.me)
        if not (mine.view_channel and mine.send_messages and mine.embed_links and mine.read_message_history):
            raise HuntError("The bot needs View Channel, Send Messages, Embed Links and Read Message History in Code Hunt.")
        if not settings["test_mode"] and settings["ping_everyone"] and not mine.mention_everyone:
            raise HuntError("The bot cannot mention @everyone in Code Hunt. Turn the ping off or grant permission.")
        for key in ("role_id", "temporary_role_id"):
            if settings[key]:
                role = guild.get_role(int(settings[key]))
                if role is None or role.is_default() or role.managed or role >= guild.me.top_role or not guild.me.guild_permissions.manage_roles:
                    raise HuntError("Reward roles must exist below the bot's highest role, with Manage Roles enabled.")
                if role.permissions.administrator or role.permissions.manage_roles or role.permissions.manage_guild:
                    raise HuntError("Use a reward role without administrator, manage server or manage roles permissions.")
        channels = self.channels(guild, settings)
        if launching:
            if not self.bot.intents.message_content:
                raise HuntError("Enable Message Content Intent in the Discord Developer Portal and restart the bot first.")
            if not settings["riddle"] or not settings["code"]:
                raise HuntError("Write a riddle and its redeemable answer code first.")
            if not settings["role_id"] and not settings["temporary_role_id"]:
                raise HuntError("Pick at least one reward role first.")
            if settings["code"] in claims.CACHE:
                raise HuntError("This code is already a reward command. Pick a different code.")
            if not settings["test_mode"] and len(channels) < settings["copies"]:
                raise HuntError(f"Only {len(channels)} public channels are eligible. Reduce hidden copies or change exclusions.")
        return channels

    def embed(self, hunt) -> discord.Embed:
        s = json.loads(hunt["settings"])
        embed = discord.Embed(title=f"{E('hunt_lens')} Code Hunt: Solve the Riddle!", color=0x0A84FF,
                              description=f"**Difficulty:** {s['difficulty']}" + (f" · **Theme:** {s['theme']}" if s["theme"] else ""))
        embed.add_field(name="Solve the riddle", value=s["riddle"], inline=False)
        instructions = ("Solve the riddle to find the answer." if s.get("test_mode") else
                        "Find the hidden code in another server channel.")
        embed.add_field(name=f"{E('hunt_key')} How it works", value=f"{instructions}\n"
                        f"Type `?codename` in <#{H.channel_id(s)}>.\n"
                        "Use one question mark followed immediately by the full code. Capitalization is ignored.\n"
                        "First to redeem the correct answer wins!", inline=False)
        rewards = []
        if s["role_id"]:
            rewards.append("Mystery winner role")
        if s["temporary_role_id"]:
            rewards.append(f"Mystery limited role for **{s['role_days']} days**")
        embed.add_field(name=f"{E('hunt_prize')} Rewards", value=" + ".join(rewards), inline=False)
        status = hunt["status"]
        text = f"The hunt is on! Ends <t:{hunt['ends_at']}:R>." if status in ("preparing", "active") else {
            "won": f"{E('hunt_prize')} Solved by <@{hunt['winner_id']}>! This code can no longer be redeemed.",
            "expired": "Time is up. This hunt has ended.", "cancelled": "This hunt was stopped by an admin.",
            "failed": "This hunt could not start. No code can be redeemed.",
        }[status]
        embed.add_field(name="Status", value=text, inline=False)
        embed.set_footer(text=f"Code Hunt #{hunt['id']} · Want more hunts? Tap the check mark below.")
        return embed

    async def launch(self, actor_id: int):
        async with self.lock:
            if self.clearing():
                raise HuntError("Wait until channel clearing has finished before starting a hunt.")
            db = self.bot.db
            s = await H.settings(db)
            target = self.target(H.channel_id(s))
            if not s["test_mode"] and (await self.channel_state())["locked"]:
                raise HuntError("Unlock the Code Hunt channel before starting a hunt so members can redeem answers.")
            channels = self.validate(s, launching=True)
            if await H.active(db, target.guild.id):
                raise HuntError("A hunt is already running. End it before starting another.")
            try:
                hunt = await db.fetch_one("INSERT INTO code_hunts (guild_id, settings, code, created_by, created_at, ends_at) "
                                          "VALUES (?, ?, ?, ?, ?, ?) RETURNING *", target.guild.id, json.dumps(s), s["code"],
                                          actor_id, now(), now() + s["hours"] * 3600)
            except asyncpg.UniqueViolationError:
                raise HuntError("Another admin just started a hunt. Refresh the page.")
            sent = []
            try:
                for channel in random.sample(channels, 0 if s["test_mode"] else s["copies"]):
                    code = f"?{s['code']}"
                    hidden = f"||{code}||"
                    msg = await channel.send(f"{E('hunt_lens')} A small discovery… {hidden}\n-# Redeem in <#{H.channel_id(s)}> · Code Hunt #{hunt['id']}",
                                             allowed_mentions=discord.AllowedMentions.none())
                    sent.append(msg)
                    await db.execute("INSERT INTO code_hunt_messages (hunt_id, channel_id, message_id) VALUES (?, ?, ?)",
                                     hunt["id"], channel.id, msg.id)
                ping = s["ping_everyone"] and not s["test_mode"]
                post = await target.send(content="@everyone" if ping else None, embed=self.embed(hunt),
                                         allowed_mentions=discord.AllowedMentions(everyone=ping, roles=False, users=False))
                sent.append(post)
                await db.execute("UPDATE code_hunts SET announcement_id = ? WHERE id = ?", post.id, hunt["id"])
                await db.execute("UPDATE code_hunts SET status = 'active' WHERE id = ? AND status = 'preparing'", hunt["id"])
            except Exception as exc:
                try:
                    await H.finish(db, hunt["id"], "failed")
                except Exception:
                    log.exception("Code Hunt rollback will retry during maintenance")
                for msg in sent:
                    try:
                        await msg.delete()
                    except discord.HTTPException:
                        pass
                log.exception("Starting Code Hunt failed")
                raise HuntError("The hunt could not start. Check the bot's channel permissions and try again.") from exc
            try:
                await post.add_reaction(E("check"))
            except discord.HTTPException:
                pass
            await db.audit(actor_id, "code_hunt.started", str(hunt["id"]), {"difficulty": s["difficulty"], "copies": s["copies"]})
            return hunt["id"]

    async def end(self, actor_id: int) -> None:
        async with self.lock:
            db = self.bot.db
            hunt = await H.active(db, config.GUILD_ID or self.target().guild.id)
            if hunt is None:
                raise HuntError("No hunt is running.")
            ended = await H.finish(db, hunt["id"], "cancelled")
            if ended:
                await self.finalize(ended)
                await db.audit(actor_id, "code_hunt.cancelled", str(hunt["id"]), {})

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None or message.channel.id not in (H.CHANNEL_ID, H.TEST_CHANNEL_ID):
            return
        if config.GUILD_ID and message.guild.id != config.GUILD_ID:
            return
        match = re.fullmatch(r"\?([a-zA-Z0-9_-]{2,64})", message.content)
        if not match:
            return
        t = time.monotonic()
        if t - self.last.get(message.author.id, 0) < 2:
            return
        self.last[message.author.id] = t
        async with self.lock:
            hunt = await H.active(self.bot.db, message.guild.id)
            if hunt is None or hunt["status"] != "active":
                return
            answer = match[1].lower()
            if message.channel.id != H.channel_id(json.loads(hunt["settings"])) or answer != hunt["code"]:
                return
            won = await H.claim(self.bot.db, hunt["id"], message.author.id, message.content)
            if won is None:
                return
            try:
                await self.finalize(won)
                await self.bot.db.audit(message.author.id, "code_hunt.won", str(won["id"]), {"channel_id": str(message.channel.id), "message_id": str(message.id)})
            except Exception:
                log.exception("Code Hunt winner delivery will retry")
            try:
                await message.delete()
            except discord.HTTPException:
                pass

    async def remove_hidden(self, hunt) -> bool:
        db, done = self.bot.db, True
        rows = await db.fetch_all("SELECT * FROM code_hunt_messages WHERE hunt_id = ? AND NOT removed", hunt["id"])
        for row in rows:
            try:
                channel = self.bot.get_channel(row["channel_id"]) or await self.bot.fetch_channel(row["channel_id"])
                await channel.get_partial_message(row["message_id"]).delete()
            except discord.NotFound:
                pass
            except discord.HTTPException:
                done = False
                continue
            await db.execute("UPDATE code_hunt_messages SET removed = TRUE WHERE hunt_id = ? AND message_id = ?", hunt["id"], row["message_id"])
        return done

    async def rewards(self, hunt) -> bool:
        db = self.bot.db
        guild = self.bot.get_guild(hunt["guild_id"])
        if guild is None:
            return False
        s = json.loads(hunt["settings"])
        try:
            member = guild.get_member(hunt["winner_id"]) or await guild.fetch_member(hunt["winner_id"])
        except discord.HTTPException:
            return False
        done = True
        for key in ("role_id", "temporary_role_id"):
            if not s[key]:
                continue
            role = guild.get_role(int(s[key]))
            if role is None:
                done = False
                continue
            expiry = hunt["ended_at"] + s["role_days"] * 86_400 if key == "temporary_role_id" else None
            managed = await db.fetch_one(
                "SELECT r.hunt_id FROM code_hunt_roles r JOIN code_hunts h ON h.id = r.hunt_id "
                "WHERE h.guild_id = ? AND r.user_id = ? AND r.role_id = ? AND r.hunt_id != ? "
                "AND r.granted AND NOT r.removed AND NOT r.keep_existing AND r.expires_at IS NOT NULL LIMIT 1",
                guild.id, member.id, role.id, hunt["id"])
            row = await db.fetch_one("INSERT INTO code_hunt_roles (hunt_id, user_id, role_id, expires_at, keep_existing) "
                                     "VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING RETURNING *", hunt["id"], member.id,
                                     role.id, expiry, role in member.roles and not bool(managed))
            row = row or await db.fetch_one("SELECT * FROM code_hunt_roles WHERE hunt_id = ? AND role_id = ?", hunt["id"], role.id)
            if row["granted"] or row["removed"]:
                continue
            try:
                if expiry is None or expiry > now():
                    await member.add_roles(role, reason=f"Code Hunt #{hunt['id']} winner")
                await db.execute("UPDATE code_hunt_roles SET granted = TRUE WHERE hunt_id = ? AND role_id = ?", hunt["id"], role.id)
            except discord.HTTPException:
                done = False
        return done

    def winner_embed(self, hunt, rewarded: bool = False) -> discord.Embed:
        s = json.loads(hunt["settings"])
        embed = discord.Embed(title=f"{E('hunt_prize')} CODE HUNT · SOLVED", color=0xF1C45A,
                              description=f"### <@{hunt['winner_id']}> cracked the code!\n"
                              + s.get("winner_message", H.DEFAULTS["winner_message"]),
                              timestamp=datetime.fromtimestamp(hunt["ended_at"], tz=timezone.utc))
        guild = self.bot.get_guild(hunt["guild_id"])
        member = guild.get_member(hunt["winner_id"]) if guild else None
        if member:
            embed.set_thumbnail(url=member.display_avatar.url)
        rewards = []
        if s["role_id"]:
            rewards.append(f"{E('hunt_prize')} **Winner role**\n<@&{s['role_id']}>")
        if s["temporary_role_id"]:
            ends = hunt["ended_at"] + s["role_days"] * 86_400
            rewards.append(f"{E('mx_sparkles')} **Limited role · {s['role_days']} days**\n<@&{s['temporary_role_id']}> · until <t:{ends}:D>")
        embed.add_field(name="YOUR REWARDS", value="\n\n".join(rewards) or "No role rewards.", inline=False)
        embed.add_field(name=f"{E('check')} Rewards delivered" if rewarded else f"{E('clock')} Delivering rewards",
                        value="Your roles are ready. Enjoy your reward!" if rewarded else "The bot is assigning your roles. Any failed delivery retries automatically.", inline=False)
        embed.add_field(name=f"{E('close')} Hunt closed", value="One winner. The code can no longer be redeemed.", inline=False)
        if s.get("winner_media_url"):
            embed.set_image(url=H.winner_image_url(s["winner_media_url"]))
        embed.set_footer(text=f"Code Hunt #{hunt['id']} · {s['difficulty'].title()}" + (f" · {s['theme']}" if s["theme"] else ""))
        return embed

    async def finalize(self, hunt) -> None:
        db, winner_message_id = self.bot.db, hunt["winner_message_id"]
        channel_id = H.channel_id(json.loads(hunt["settings"]))
        cleared = hunt.get("messages_cleared", False)
        posted = True
        if hunt["status"] == "won" and not winner_message_id and not cleared:
            try:
                post = await self.target(channel_id).send(
                    content=f"{E('hunt_prize')} <@{hunt['winner_id']}> solved Code Hunt #{hunt['id']}!",
                    embed=self.winner_embed(hunt),
                    allowed_mentions=discord.AllowedMentions(users=[discord.Object(id=hunt["winner_id"])], roles=False, everyone=False))
                winner_message_id = post.id
                await db.execute("UPDATE code_hunts SET winner_message_id = ? WHERE id = ?", post.id, hunt["id"])
            except (discord.HTTPException, HuntError):
                posted = False
        clean = await self.remove_hidden(hunt)
        rewarded = await self.rewards(hunt) if hunt["status"] == "won" else True
        if hunt["announcement_id"] and not cleared:
            try:
                channel = self.target(channel_id)
                embed = self.embed(hunt)
                if hunt["status"] == "won":
                    embed.add_field(name="Role delivery", value="Rewards delivered!" if rewarded else "Reward delivery is pending. The bot will retry automatically.", inline=False)
                await channel.get_partial_message(hunt["announcement_id"]).edit(content=None, embed=embed,
                                                                               allowed_mentions=discord.AllowedMentions.none())
            except discord.NotFound:
                pass
            except (discord.HTTPException, HuntError):
                posted = False
        if winner_message_id and not cleared:
            try:
                await self.target(channel_id).get_partial_message(winner_message_id).edit(
                    embed=self.winner_embed(hunt, rewarded),
                    allowed_mentions=discord.AllowedMentions.none())
            except discord.NotFound:
                pass
            except (discord.HTTPException, HuntError):
                posted = False
        await self.bot.db.execute("UPDATE code_hunts SET finalized = ?, error = ? WHERE id = ?", clean and rewarded and posted,
                                  None if clean and rewarded and posted else "Cleanup, reward delivery or announcement update pending; retrying automatically.", hunt["id"])

    async def expire_roles(self) -> None:
        db = self.bot.db
        rows = await db.fetch_all("SELECT r.*, h.guild_id FROM code_hunt_roles r JOIN code_hunts h ON h.id = r.hunt_id "
                                  "WHERE r.expires_at <= ? AND NOT r.removed", now())
        for row in rows:
            try:
                guild = self.bot.get_guild(row["guild_id"])
                if guild is None:
                    continue
                protected = row["keep_existing"] or await db.fetch_one(
                    "SELECT r.hunt_id FROM code_hunt_roles r JOIN code_hunts h ON h.id = r.hunt_id "
                    "WHERE h.guild_id = ? AND r.user_id = ? AND r.role_id = ? AND r.hunt_id != ? "
                    "AND NOT r.removed AND (r.expires_at IS NULL OR r.expires_at > ?) LIMIT 1",
                    guild.id, row["user_id"], row["role_id"], row["hunt_id"], now())
                role = guild.get_role(row["role_id"])
                if not protected and role:
                    member = guild.get_member(row["user_id"]) or await guild.fetch_member(row["user_id"])
                    await member.remove_roles(role, reason=f"Code Hunt #{row['hunt_id']} temporary reward expired")
                await db.execute("UPDATE code_hunt_roles SET removed = TRUE WHERE hunt_id = ? AND role_id = ?", row["hunt_id"], row["role_id"])
            except discord.NotFound:
                await db.execute("UPDATE code_hunt_roles SET removed = TRUE WHERE hunt_id = ? AND role_id = ?", row["hunt_id"], row["role_id"])
            except discord.HTTPException:
                log.warning("Code Hunt temporary role removal will retry for %s", row["user_id"])

    @tasks.loop(minutes=1)
    async def sweep(self) -> None:
        try:
            async with self.lock:
                db = self.bot.db
                rows = await db.fetch_all("SELECT * FROM code_hunts WHERE (status = 'preparing' AND created_at <= ?) "
                                          "OR (status = 'active' AND ends_at <= ?)", now() - 600, now())
                for row in rows:
                    await H.finish(db, row["id"], "failed" if row["status"] == "preparing" else "expired")
                for row in await db.fetch_all("SELECT * FROM code_hunts WHERE status NOT IN ('preparing', 'active') AND NOT finalized"):
                    try:
                        await self.finalize(row)
                    except Exception:
                        log.exception("Finalizing Code Hunt #%s failed", row["id"])
                await self.expire_roles()
                self.last = {k: v for k, v in self.last.items() if time.monotonic() - v < 60}
        except Exception:
            log.exception("Code Hunt maintenance failed")

    @sweep.before_loop
    async def _ready(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(CodeHunt(bot))
