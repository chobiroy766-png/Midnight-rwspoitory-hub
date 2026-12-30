import asyncio
import io
import logging
import time

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

import config
from database import now
from emoji_map import get as E
from utils import boss as B
from utils import chest as K
from utils import heavy
from utils import sets as ST
from utils.checks import is_admin
from utils.ui import Card, divider, reply_error, reply_success

log = logging.getLogger(__name__)

REFRESH_EVERY = 75
RANK = {1: "rank_1", 2: "rank_2", 3: "rank_3"}
SOURCE_LABEL = {"carry": "carry", "vouch": "vouch", "chest": "chest", "trade": "trade"}


class BossError(Exception):
    pass


def boss_channel_id() -> int:
    return config.BOSS_CHANNEL_ID or config.CHEST_CHANNEL_ID or 0


def item_line(item_id: str | None) -> str:
    if not item_id or item_id not in K.catalog():
        return "a Mythic chest pull"
    item = K.catalog()[item_id]
    return f"{E('ci_' + item_id)} **{item['name']}**"


class MyDamage(ui.DynamicItem[ui.Button], template=r"boss:me:(?P<id>\d+)"):
    def __init__(self, fight_id: int):
        super().__init__(ui.Button(label="My damage", style=discord.ButtonStyle.secondary, emoji=E("bs_sword"),
                                   custom_id=f"boss:me:{fight_id}"))
        self.fight_id = fight_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: ui.Button, match):
        return cls(int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        db = interaction.client.db
        f = await B.fight(db, self.fight_id)
        if f is None:
            return await reply_error(interaction, "This boss fight doesn't exist anymore.")
        me = await B.mine(db, f["id"], interaction.user.id)
        total = await B.fighters(db, f["id"])
        name = B.ROSTER.get(f["boss"], {}).get("name", "the boss")
        if not me["damage"]:
            text = (f"### {E('bs_sword')} No hits on {name} yet\n"
                    f"Finish a carry, leave a vouch, open a chest or trade to deal damage.")
        else:
            share = 100 * me["damage"] / max(1, f["hp"])
            text = (f"### {E('bs_sword')} Your damage on {name}\n"
                    f"{E('bs_hit')} **{me['damage']:,}** damage in **{me['hits']}** hit{'s' if me['hits'] != 1 else ''} "
                    f"({share:.1f}% of its HP)\n"
                    f"{E(RANK.get(me['rank'], 'trophy'))} Rank **#{me['rank']}** of {total}")
        await interaction.response.send_message(view=Card(ui.TextDisplay(text), color=B.ROSTER.get(f["boss"], {}).get("color", 0xFF5A36)),
                                                ephemeral=True)


class AttackButton(ui.DynamicItem[ui.Button], template=r"boss:atk:(?P<id>\d+)"):
    def __init__(self, fight_id: int):
        super().__init__(ui.Button(label="Attack", style=discord.ButtonStyle.danger, emoji=E("bs_hit"), custom_id=f"boss:atk:{fight_id}"))
        self.fight_id = fight_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: ui.Button, match):
        return cls(int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = interaction.client.get_cog("Boss")
        if cog is None:
            return await reply_error(interaction, "The boss is offline right now.")
        await cog.attack_for(interaction)


class Boss(commands.Cog):
    boss = app_commands.Group(name="boss", description="The community boss fight", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.dirty: set[int] = set()
        self.last_edit: dict[int, float] = {}
        self.lock = asyncio.Lock()
        self.names: dict[int, str] = {}
        self.shown: dict[int, int] = {}
        self.avatars: dict[int, bytes] = {}
        self.attacking: set[int] = set()
        self.repair_tries: dict[int, float] = {}

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(MyDamage, AttackButton)
        if getattr(self.bot.db, "pool", None) is not None:
            await self._setup()
        else:
            asyncio.get_running_loop().create_task(self._setup_later())
        self.ticker.start()

    async def cog_unload(self) -> None:
        self.ticker.cancel()

    async def _setup(self) -> None:
        await B.setup(self.bot.db)
        await ST.setup(self.bot.db)

    async def _setup_later(self) -> None:
        await self.bot.wait_until_ready()
        await self._setup()


    async def _name(self, user_id: int) -> str:
        guild = self.bot.get_guild(config.GUILD_ID) if config.GUILD_ID else None
        member = guild.get_member(user_id) if guild else None
        if member:
            return member.display_name
        if user_id not in self.names:
            try:
                self.names[user_id] = (await self.bot.fetch_user(user_id)).display_name
            except discord.HTTPException:
                self.names[user_id] = "Player"
        return self.names[user_id]

    async def _avatar(self, user_id: int) -> bytes | None:
        if user_id in self.avatars:
            return self.avatars[user_id]
        guild = self.bot.get_guild(config.GUILD_ID) if config.GUILD_ID else None
        user = (guild.get_member(user_id) if guild else None) or self.bot.get_user(user_id)
        if user is None:
            return None
        try:
            data = await user.display_avatar.replace(size=64, format="png").read()
        except (discord.HTTPException, ValueError):
            return None
        if len(self.avatars) > 200:
            self.avatars.clear()
        self.avatars[user_id] = data
        return data

    async def _scene(self, f) -> tuple[dict, list, int, dict]:
        db = self.bot.db
        ranking = await B.top(db, f["id"], 5)
        names = {r["user_id"]: await self._name(r["user_id"]) for r in ranking}
        avatars = {r["user_id"]: a for r in ranking if (a := await self._avatar(r["user_id"]))}
        kw: dict = {"avatars": avatars}
        if f["status"] == "active":
            last = await B.recent(db, f["id"], 1)
            if last:
                kw["last_hit"] = {"name": await self._name(last[0]["user_id"]), "damage": last[0]["damage"], "source": last[0]["source"]}
        if f.get("final_by"):
            kw["final_name"] = await self._name(f["final_by"])
        return names, ranking, await B.fighters(db, f["id"]), kw

    async def _file(self, f, trail: bool = False) -> discord.File:
        names, ranking, count, kw = await self._scene(f)
        if trail and f["status"] == "active" and f["id"] in self.shown:
            kw["trail_from"] = self.shown[f["id"]]
        png = await heavy.run(lambda: B.banner(f, names, ranking, count, **kw))
        return discord.File(io.BytesIO(png), filename="boss.png")

    async def _anim(self, kind: str, f, pct: int | None = None) -> discord.File | None:
        names, ranking, count, kw = await self._scene(f)
        kw.pop("last_hit", None)
        final = kw.pop("final_name", None)
        try:
            if kind == "spawn":
                data = await heavy.run(lambda: B.spawn_gif(f, names, ranking, count, **kw))
            elif kind == "milestone":
                data = await heavy.run(lambda: B.milestone_gif(f, pct, names, ranking, count, **kw))
            else:
                data = await heavy.run(lambda: B.defeat_gif(f, names, ranking, count, final_name=final, **kw))
        except Exception:
            log.exception("Rendering the %s animation failed", kind)
            return None
        return discord.File(io.BytesIO(data), filename=f"boss_{kind}.gif")

    async def _view(self, f, above: str | None = None, image: str | None = "boss.png") -> Card:
        db = self.bot.db
        info = B.ROSTER.get(f["boss"], {"name": f["boss"], "game": "", "color": 0xFF5A36, "item": None})
        game = config.GAMES.get(info["game"], info["game"])
        hp_left = max(0, f["hp"] - f["damage"])
        count = await B.fighters(db, f["id"])
        status = f["status"]
        if status == "active":
            enraged = B.hp_left_pct(f) <= B.ENRAGED_AT
            head = (f"## {E('bs_fire' if enraged else 'bs_boss')} {'An enraged' if enraged else 'A wild'} **{info['name']}** "
                    f"{'is fighting back' if enraged else 'appeared'}!\n-# {game} · weekly boss · ends <t:{f['ends_at']}:R>")
        elif status == "defeated":
            head = f"## {E('bs_skull')} **{info['name']}** was defeated!\n-# {game} · the community won in {self._took(f)}"
        else:
            head = f"## {E('bs_clock')} **{info['name']}** escaped…\n-# {game} · it got away with {hp_left:,} HP left"
        items: list[ui.Item] = [ui.TextDisplay(head)]
        if image:
            items.append(ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{image}")))
        items.append(ui.TextDisplay(f"{E('bs_heart')} **{hp_left:,}** / {f['hp']:,} HP  ·  {E('bs_sword')} **{count}** "
                                    f"fighter{'s' if count != 1 else ''}  ·  {E('bs_hit')} **{f['damage']:,}** damage dealt"))
        if status == "active":
            items += [
                divider(),
                ui.TextDisplay(
                    f"**How to hit**\n"
                    f"{E('bs_sword')} Finish a carry as a helper · **{B.CARRY_BASE}** + **{B.CARRY_PER_RUN}** per run\n"
                    f"{E('vouch')} Leave a vouch · **{B.VOUCH_CUSTOMER}** (+{B.FIVE_STAR_BONUS} for 5 stars), your helper gets **{B.VOUCH_HELPER}**\n"
                    f"{E('cv_gift')} Open a chest · **{B.CHEST_DAMAGE}** each  ·  {E('cv_trade')} Finish a trade · **{B.TRADE_DAMAGE}** each\n"
                    f"{E('bs_hit')} Press **Attack** every {B.ATTACK_HOURS:g}h · **{B.ATTACK_MIN}-{B.ATTACK_MAX}**, "
                    f"{B.CRIT_CHANCE:g}% chance to CRIT for x{B.CRIT_MULT:g}"),
                ui.TextDisplay(
                    f"**If it falls in time**\n"
                    f"{E('bs_crown')} Top 3 · {item_line(info.get('item'))} + **{B.REWARD_TOP}** chests\n"
                    f"{E('set_medal')} {B.BIG_SHARE:g}% of its HP or more · **{B.REWARD_BIG}** chests\n"
                    f"{E('cv_gift')} Everyone who hit it · **{B.REWARD_ALL}** chest{'s' if B.REWARD_ALL != 1 else ''}\n"
                    f"{E('bs_skull')} Final blow · **+{B.FINAL_BLOW}** chests"),
            ]
            hits = await B.recent(db, f["id"], 4)
            if hits:
                lines = [f"{E('bs_hit')} <@{h['user_id']}> **-{h['damage']:,}** · {SOURCE_LABEL.get(h['source'], h['source'])} "
                         f"<t:{h['created_at']}:R>" for h in hits]
                items += [divider(), ui.TextDisplay("**Latest hits**\n" + "\n".join(lines))]
        items.append(ui.ActionRow(AttackButton(f["id"]), MyDamage(f["id"])) if status == "active" else ui.ActionRow(MyDamage(f["id"])))
        items.append(ui.TextDisplay(f"-# Boss #{f['id']} · this card updates every few minutes"))
        return Card(*items, color=info["color"], above=above)

    @staticmethod
    def _took(f) -> str:
        seconds = (f["ended_at"] or now()) - f["started_at"]
        d, rem = divmod(seconds, 86400)
        h = rem // 3600
        return f"{d}d {h}h" if d else f"{h}h {rem % 3600 // 60}m"

    async def _post(self, f, channel: discord.abc.Messageable, ping: bool = False) -> discord.Message:
        role = channel.guild.get_role(config.BOSS_PING_ROLE_ID) if ping and config.BOSS_PING_ROLE_ID and channel.guild else None
        mentions = discord.AllowedMentions(roles=[role] if role else False, users=False)
        above = role.mention if role else None
        for make in (lambda: self._anim("spawn", f), lambda: self._still(f)):
            try:
                file = await make()
            except Exception:
                log.exception("Rendering the boss card for fight #%s failed", f["id"])
                file = None
            if file is None:
                continue
            try:
                return await channel.send(view=await self._view(f, above=above, image=file.filename), file=file, allowed_mentions=mentions)
            except discord.HTTPException as exc:
                log.warning("Posting the boss card with %s failed (%s), trying a lighter one", file.filename, exc.status)
        return await channel.send(view=await self._view(f, above=above, image=None), allowed_mentions=mentions)

    async def _still(self, f) -> discord.File | None:
        try:
            return await self._file(f)
        except Exception:
            log.exception("Rendering the boss image for fight #%s failed", f["id"])
            return None

    async def _settle(self, fight_id: int, delay: float) -> None:
        await asyncio.sleep(delay)
        if f := await B.fight(self.bot.db, fight_id):
            await self.refresh(f, force=True)

    async def refresh(self, f, force: bool = False) -> None:
        if not f["channel_id"] or not f["message_id"]:
            return
        if not force and time.monotonic() - self.last_edit.get(f["id"], 0) < REFRESH_EVERY:
            self.dirty.add(f["id"])
            return
        channel = self.bot.get_channel(f["channel_id"])
        if channel is None:
            return
        self.last_edit[f["id"]] = time.monotonic()
        self.dirty.discard(f["id"])
        try:
            file = await self._file(f, trail=True)
            self.shown[f["id"]] = f["damage"]
            await channel.get_partial_message(f["message_id"]).edit(view=await self._view(f), attachments=[file],
                                                                    allowed_mentions=discord.AllowedMentions.none())
        except discord.NotFound:
            log.warning("Boss message for fight #%s is gone", f["id"])
        except Exception:
            log.warning("Could not update the boss message for fight #%s", f["id"], exc_info=True)


    async def deal(self, user_id: int, amount: int, source: str) -> None:
        if not user_id or amount <= 0:
            return
        try:
            result = await B.hit(self.bot.db, user_id, amount, source)
        except Exception:
            log.exception("Boss hit failed")
            return
        if result is None:
            return
        f = result["fight"]
        try:
            if result["defeated"]:
                await self.finish(f)
            elif result["milestone"]:
                await self.announce_milestone(f, result["milestone"])
                await self.refresh(f, force=True)
            else:
                await self.refresh(f)
        except Exception:
            log.exception("Boss update after a hit failed")

    @commands.Cog.listener()
    async def on_ticket_event(self, event: dict) -> None:
        kind = event.get("type")
        if kind not in ("finished", "vouched"):
            return
        ticket = await self.bot.db.ticket(event["ticket_id"])
        if ticket is None:
            return
        if kind == "finished" and ticket["helper_id"]:
            await self.deal(ticket["helper_id"], B.carry_damage(ticket["runs"]), "carry")
        elif kind == "vouched":
            bonus = B.FIVE_STAR_BONUS if (event.get("data") or {}).get("rating") == 5 else 0
            await self.deal(ticket["requester_id"], B.VOUCH_CUSTOMER + bonus, "vouch")
            if ticket["helper_id"]:
                await self.deal(ticket["helper_id"], B.VOUCH_HELPER + bonus, "vouch")

    @commands.Cog.listener()
    async def on_chest_opened(self, user_id: int, count: int) -> None:
        await self.deal(user_id, B.CHEST_DAMAGE * count, "chest")

    @commands.Cog.listener()
    async def on_trade_done(self, a_id: int, b_id: int) -> None:
        await self.deal(a_id, B.TRADE_DAMAGE, "trade")
        await self.deal(b_id, B.TRADE_DAMAGE, "trade")


    async def announce_milestone(self, f, pct: int) -> None:
        channel = self.bot.get_channel(f["channel_id"]) if f["channel_id"] else None
        if channel is None:
            return
        info = B.ROSTER.get(f["boss"], {"name": f["boss"], "color": 0xFF5A36})
        if pct == B.ENRAGED_AT:
            text = f"### {E('bs_fire')} {info['name']} is ENRAGED!\nOnly **{pct}%** HP left. Keep hitting, it's halfway down."
        elif pct <= 10:
            text = f"### {E('bs_blood')} {info['name']} is almost down!\nJust **{pct}%** HP left. One more push!"
        else:
            text = f"### {E('bs_hit')} {info['name']} is at {pct}% HP\nGreat hits everyone, keep it up."
        jump = f"https://discord.com/channels/{channel.guild.id}/{channel.id}/{f['message_id']}" if f["message_id"] else None
        items: list[ui.Item] = [ui.TextDisplay(text)]
        anim = await self._anim("milestone", f, pct)
        if anim:
            items.append(ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{anim.filename}")))
        if jump:
            items.append(ui.ActionRow(ui.Button(label="See the boss", style=discord.ButtonStyle.link, url=jump)))
        try:
            await channel.send(view=Card(*items, color=info["color"]), files=[anim] if anim else [],
                               allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            log.warning("Could not announce boss milestone with the animation, sending it without", exc_info=True)
            try:
                await channel.send(view=Card(*[i for i in items if not isinstance(i, ui.MediaGallery)], color=info["color"]),
                                   allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                log.warning("Could not announce boss milestone", exc_info=True)

    async def _paid(self, fight_id: int) -> set[int]:
        rows = await self.bot.db.fetch_all("SELECT user_id FROM boss_log WHERE fight_id = ? AND source = 'paid'", fight_id)
        return {r["user_id"] for r in rows}

    async def finish(self, f) -> None:
        db = self.bot.db
        async with self.lock:
            ranking = await B.everyone(db, f["id"])
            plan = B.reward_plan(f, ranking)
            legacy = await db.fetch_one("SELECT 1 FROM boss_log WHERE fight_id = ? AND source = 'payout'", f["id"])
            paid = await self._paid(f["id"])
            if legacy and not paid:
                todo = []
            else:
                todo = [p for p in plan if p["user_id"] not in paid]
            for p in todo:
                await B.pay(db, [p])
                await db.execute("INSERT INTO boss_log (fight_id, user_id, source, damage, created_at) VALUES (?, ?, 'paid', ?, ?)",
                                 f["id"], p["user_id"], p["chests"], now())
            if not legacy:
                await db.execute("INSERT INTO boss_log (fight_id, user_id, source, damage, created_at) VALUES (?, 0, 'payout', 0, ?)",
                                 f["id"], now())
            if await db.fetch_one("SELECT 1 FROM boss_log WHERE fight_id = ? AND source = 'announced'", f["id"]):
                return
        for p in todo:
            if p["item"]:
                try:
                    await ST.check(db, p["user_id"])
                except Exception:
                    log.exception("Set check after boss reward failed")
        await self.refresh(f, force=True)
        channel = self.bot.get_channel(f["channel_id"]) if f["channel_id"] else None
        if channel is None or (not plan and not f["message_id"]):
            await self._mark_announced(f["id"])
            return
        info = B.ROSTER.get(f["boss"], {"name": f["boss"], "color": 0xFF5A36})
        if f["status"] == "defeated":
            head = f"## {E('bs_skull')} {info['name']} has fallen!\nGG everyone. Here's the loot:"
        else:
            head = f"## {E('bs_clock')} {info['name']} got away\nThe top 3 still get a chest for trying:"
        lines = []
        for p in plan[:10]:
            medal = E(RANK.get(p["place"], "set_medal"))
            loot = f"{item_line(p['item'])} + " if p["item"] else ""
            final = f" · {E('bs_skull')} final blow" if p.get("final") else ""
            lines.append(f"{medal} <@{p['user_id']}> · {p['damage']:,} dmg · {loot}**{p['chests']}** chest{'s' if p['chests'] != 1 else ''}{final}")
        rest = len(plan) - 10
        if rest > 0:
            lines.append(f"{E('cv_gift')} and **{rest}** more fighter{'s' if rest != 1 else ''} got their chests too")
        if not lines:
            lines.append("Nobody hit it this time.")
        anim = await self._anim("defeat", f) if f["status"] == "defeated" else None
        text = [divider(), ui.TextDisplay("\n".join(lines)), ui.TextDisplay("-# Open your chests with `/chest open`")]
        attempts = ([anim] if anim else []) + [None]
        for gif in attempts:
            body: list[ui.Item] = [ui.TextDisplay(head)]
            if gif:
                body.append(ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{gif.filename}")))
            try:
                await channel.send(view=Card(*body, *text, color=info["color"]), files=[gif] if gif else [],
                                   allowed_mentions=discord.AllowedMentions(users=False))
                await self._mark_announced(f["id"])
                return
            except discord.HTTPException:
                log.warning("Could not post the boss result for fight #%s%s", f["id"], " with the animation" if gif else "", exc_info=True)

    async def _mark_announced(self, fight_id: int) -> None:
        await self.bot.db.execute("INSERT INTO boss_log (fight_id, user_id, source, damage, created_at) VALUES (?, 0, 'announced', 0, ?)",
                                  fight_id, now())

    async def repair(self) -> None:
        db = self.bot.db
        t = time.monotonic()
        current = await B.active(db)
        if current and not current["message_id"] and t - self.repair_tries.get(current["id"], float("-inf")) > 300:
            self.repair_tries[current["id"]] = t
            channel = self.bot.get_channel(current["channel_id"] or 0) or self.bot.get_channel(boss_channel_id())
            if channel is not None:
                message = await self._post(current, channel, ping=True)
                await B.set_message(db, current["id"], channel.id, message.id)
                self.last_edit[current["id"]] = time.monotonic()
                log.info("Posted the missing card for boss fight #%s", current["id"])
        rows = await db.fetch_all(
            "SELECT * FROM boss_fights f WHERE status <> 'active' AND ended_at > ? AND NOT EXISTS "
            "(SELECT 1 FROM boss_log l WHERE l.fight_id = f.id AND l.source = 'announced') ORDER BY id", now() - 10 * 86400)
        for f in rows:
            if t - self.repair_tries.get(f["id"], float("-inf")) <= 300:
                continue
            self.repair_tries[f["id"]] = t
            if not f["message_id"] and not await B.fighters(db, f["id"]):
                await self._mark_announced(f["id"])
                continue
            legacy = await db.fetch_one("SELECT 1 FROM boss_log WHERE fight_id = ? AND source = 'payout'", f["id"])
            if legacy and f["status"] != "defeated":
                await self._mark_announced(f["id"])
                continue
            log.info("Finishing boss fight #%s that was left half done", f["id"])
            await self.finish(f)

    @tasks.loop(seconds=30)
    async def ticker(self) -> None:
        try:
            for f in await B.expire(self.bot.db):
                await self.finish(f)
        except Exception:
            log.exception("Ending expired boss fights failed")
        try:
            await self.repair()
        except Exception:
            log.exception("Boss repair failed")
        try:
            for fight_id in list(self.dirty):
                if time.monotonic() - self.last_edit.get(fight_id, 0) >= REFRESH_EVERY:
                    if f := await B.fight(self.bot.db, fight_id):
                        await self.refresh(f, force=True)
        except Exception:
            log.exception("Boss ticker failed")

    @ticker.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()


    async def boss_choices(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        current = current.lower()
        return [app_commands.Choice(name=f"{b['name']} · {config.GAMES.get(b['game'], b['game'])}", value=key)
                for key, b in B.ROSTER.items() if current in b["name"].lower() or current in key][:25]

    async def attack_for(self, interaction: discord.Interaction) -> None:
        uid = interaction.user.id
        if uid in self.attacking:
            return await reply_error(interaction, "Easy, your last attack is still landing.")
        self.attacking.add(uid)
        try:
            result = await B.attack(self.bot.db, uid)
        except Exception:
            log.exception("Boss attack failed")
            return await reply_error(interaction, "Your attack missed because of an error. Try again in a moment.")
        finally:
            self.attacking.discard(uid)
        if result["status"] == "none":
            return await reply_error(interaction, "There's no boss up right now.")
        f = result["fight"]
        info = B.ROSTER.get(f["boss"], {"name": f["boss"], "color": 0xFF5A36})
        if result["status"] == "cooldown":
            return await reply_error(interaction, f"You're catching your breath. Your next attack is ready <t:{result['ready_at']}:R>.")
        dealt = result["dealt"]
        left = max(0, f["hp"] - f["damage"])
        if result["crit"]:
            text = f"## {E('bs_fire')} CRITICAL HIT!\nYou hit **{info['name']}** for **{dealt:,}** damage."
        else:
            text = f"### {E('bs_hit')} You hit {info['name']} for **{dealt:,}** damage"
        text += f"\n-# {left:,} HP left · next attack <t:{result['ready_at']}:R>"
        await interaction.response.send_message(view=Card(ui.TextDisplay(text), color=0xFFC43C if result["crit"] else info["color"]),
                                                ephemeral=True)
        if result["crit"] and not result["defeated"]:
            channel = self.bot.get_channel(f["channel_id"]) if f["channel_id"] else None
            if channel is not None:
                try:
                    await channel.send(f"{E('bs_fire')} **CRIT!** {interaction.user.mention} hit **{info['name']}** for **{dealt:,}**!",
                                       allowed_mentions=discord.AllowedMentions.none())
                except discord.HTTPException:
                    pass
        try:
            if result["defeated"]:
                await self.finish(f)
            elif result["milestone"]:
                await self.announce_milestone(f, result["milestone"])
                await self.refresh(f, force=True)
            else:
                await self.refresh(f)
        except Exception:
            log.exception("Boss update after an attack failed")

    @boss.command(name="attack", description="Attack the boss yourself, once every few hours")
    async def attack(self, interaction: discord.Interaction) -> None:
        await self.attack_for(interaction)

    @boss.command(name="view", description="See the current boss and how to hit it")
    async def view(self, interaction: discord.Interaction) -> None:
        f = await B.active(self.bot.db) or await B.latest(self.bot.db)
        if f is None:
            return await reply_error(interaction, "There's no boss right now. Admins can start one with `/boss start`.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        await interaction.followup.send(view=await self._view(f), file=await self._file(f), ephemeral=True)

    @boss.command(name="top", description="Who dealt the most damage to the boss")
    async def top(self, interaction: discord.Interaction) -> None:
        f = await B.active(self.bot.db) or await B.latest(self.bot.db)
        if f is None:
            return await reply_error(interaction, "There's no boss right now.")
        ranking = await B.top(self.bot.db, f["id"], 10)
        info = B.ROSTER.get(f["boss"], {"name": f["boss"], "color": 0xFF5A36})
        lines = [f"{E(RANK.get(n, 'bs_sword'))} <@{r['user_id']}> · **{r['damage']:,}** dmg · {r['hits']} hits"
                 for n, r in enumerate(ranking, 1)] or ["No hits yet."]
        await interaction.response.send_message(
            view=Card(ui.TextDisplay(f"### {E('bs_crown')} Top slayers · {info['name']}"), divider(), ui.TextDisplay("\n".join(lines)),
                      color=info["color"]),
            ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    async def launch(self, boss: str, hp: int | None, days: float | None, channel_id: int | None, ping: bool, actor: int | None,
                     fallback: discord.abc.Messageable | None = None) -> tuple[dict, discord.abc.Messageable]:
        if boss not in B.ROSTER:
            raise BossError("Pick a boss from the list.")
        hp = int(hp or B.DEFAULT_HP)
        days = float(days or B.DEFAULT_DAYS)
        if not 1000 <= hp <= 10_000_000:
            raise BossError("HP must be between 1,000 and 10,000,000.")
        if not 0.1 <= days <= 30:
            raise BossError("The fight can last between 0.1 and 30 days.")
        async with self.lock:
            if await B.active(self.bot.db):
                raise BossError("A boss is already up. End it first.")
            target = (self.bot.get_channel(channel_id) if channel_id else None) or self.bot.get_channel(boss_channel_id()) or fallback
            if target is None:
                raise BossError("Pick a channel for the boss card first.")
            f = await B.start(self.bot.db, boss, hp, days, target.id, actor)
            try:
                message = await self._post(f, target, ping=ping)
            except Exception as exc:
                log.exception("Posting the new boss card failed")
                await B.stop(self.bot.db, f["id"])
                await self._mark_announced(f["id"])
                status = getattr(exc, "status", None)
                raise BossError(f"I couldn't post the boss in #{getattr(target, 'name', 'that channel')}"
                                f"{f' ({status}). Check my permissions there.' if status else '. Try again in a minute.'}")
            await B.set_message(self.bot.db, f["id"], target.id, message.id)
        self.last_edit[f["id"]] = time.monotonic()
        self.shown[f["id"]] = 0
        asyncio.get_running_loop().create_task(self._settle(f["id"], 15))
        await self.bot.db.audit(actor, "boss.started", f"Boss #{f['id']}", {"boss": boss, "hp": hp, "days": days})
        return f, target

    async def end(self, actor: int | None) -> dict:
        current = await B.active(self.bot.db)
        if current is None:
            raise BossError("There's no boss up right now.")
        f = await B.stop(self.bot.db, current["id"])
        if f:
            await self.finish(f)
        await self.bot.db.audit(actor, "boss.stopped", f"Boss #{current['id']}", {})
        return f or current

    @boss.command(name="start", description="Admins: start a boss fight")
    @app_commands.describe(boss="Which boss", hp="Its health (default from the dashboard)", days="How long the community has (default from the dashboard)",
                           channel="Where the boss card goes (default: the boss or chest channel)", ping="Ping the boss role")
    @app_commands.autocomplete(boss=boss_choices)
    async def start(self, interaction: discord.Interaction, boss: str, hp: app_commands.Range[int, 1000, 10_000_000] | None = None,
                    days: app_commands.Range[float, 0.1, 30.0] | None = None, channel: discord.TextChannel | None = None,
                    ping: bool = True) -> None:
        if not is_admin(interaction.user):
            return await reply_error(interaction, "Only admins can start a boss.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            f, target = await self.launch(boss, hp, days, channel.id if channel else None, ping, interaction.user.id, interaction.channel)
        except BossError as exc:
            return await reply_error(interaction, str(exc))
        await reply_success(interaction, f"**{B.ROSTER[boss]['name']}** is up in {target.mention} with {f['hp']:,} HP, ends <t:{f['ends_at']}:R>.")

    @boss.command(name="stop", description="Admins: end the current boss early (it escapes)")
    async def stop(self, interaction: discord.Interaction) -> None:
        if not is_admin(interaction.user):
            return await reply_error(interaction, "Only admins can end a boss.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            await self.end(interaction.user.id)
        except BossError as exc:
            return await reply_error(interaction, str(exc))
        await reply_success(interaction, f"The boss escaped. The top 3 got {B.REWARD_ESCAPE} chest{'s' if B.REWARD_ESCAPE != 1 else ''} each.")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Boss(bot))
