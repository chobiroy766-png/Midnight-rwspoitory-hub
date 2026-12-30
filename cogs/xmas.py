import asyncio
import logging
import time
from collections import Counter

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

import config
from database import now
from emoji_map import get as E
from utils import xmas as X
from utils.checks import admin_only
from utils.ui import Card, divider, footer, notice, reply_error, reply_success

log = logging.getLogger(__name__)

TEAM_CHOICES = [app_commands.Choice(name=f"{t['icon']} {t['name']}", value=k) for k, t in X.TEAMS.items()]
GOLD = 0xF1C40F
RED = 0xC0392B


class XmasError(Exception):
    pass


def team_label(key: str | None) -> str:
    if not key:
        return "nobody"
    t = X.TEAMS[key]
    return f"{E(t['emoji'])} **{t['name']}**"


def bar(elves: int, deer: int, size: int = 16) -> str:
    total = elves + deer
    left = size // 2 if total <= 0 else round(size * elves / total)
    left = max(0, min(size, left))
    return "🟩" * left + "🟥" * (size - left)


class XmasButton(ui.DynamicItem[ui.Button], template=r"xm:(?P<a>join|me|advent)"):
    LABELS = {"join": ("Join the event", discord.ButtonStyle.success, "xm_gift"),
              "me": ("My presents", discord.ButtonStyle.secondary, "xm_star"),
              "advent": ("Advent calendar", discord.ButtonStyle.primary, "xm_cal")}

    def __init__(self, action: str):
        label, style, emoji = self.LABELS[action]
        super().__init__(ui.Button(label=label, style=style, emoji=E(emoji), custom_id=f"xm:{action}"))
        self.action = action

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["a"])

    async def callback(self, interaction: discord.Interaction) -> None:
        cog: "Christmas" = interaction.client.get_cog("Christmas")
        if cog is None:
            return await reply_error(interaction, "The Christmas event isn't running right now.")
        if self.action == "join":
            await cog.join_flow(interaction)
        elif self.action == "me":
            await interaction.response.send_message(view=await cog.me_card(interaction.user), ephemeral=True)
        else:
            await cog.advent_flow(interaction)


class GrabButton(ui.DynamicItem[ui.Button], template=r"xm:grab:(?P<id>\d+)"):
    def __init__(self, drop_id: int, gold: bool = False):
        super().__init__(ui.Button(label="Grab it!", style=discord.ButtonStyle.success, emoji=E("xm_gift"), custom_id=f"xm:grab:{drop_id}"))
        self.drop_id = drop_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        cog: "Christmas" = interaction.client.get_cog("Christmas")
        if cog is None:
            return await reply_error(interaction, "This present already melted.")
        await cog.grab(interaction, self.drop_id)


def buttons(ended: bool = False) -> ui.ActionRow:
    if ended:
        return ui.ActionRow(XmasButton("me"))
    return ui.ActionRow(XmasButton("join"), XmasButton("me"), XmasButton("advent"))


class Christmas(commands.Cog):
    xmas = app_commands.Group(name="xmas", description="The Midnight Christmas event: Elves vs Reindeer", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.members: set[int] = set()
        self.pending: Counter[int] = Counter()
        self.last: dict[int, float] = {}
        self.active: dict[int, float] = {}
        self.drops: dict[int, dict] = {}
        self.drop_lock = asyncio.Lock()
        self.ticks = 0
        self.ending = False

    async def cog_load(self) -> None:
        await X.setup(self.bot.db)
        rows = await self.bot.db.fetch_all("SELECT user_id FROM xmas_members")
        self.members = {r["user_id"] for r in rows}
        self.bot.add_dynamic_items(XmasButton, GrabButton)
        self.flush.start()
        self.tick.start()

    async def cog_unload(self) -> None:
        self.flush.cancel()
        self.tick.cancel()
        self.bot.remove_dynamic_items(XmasButton, GrabButton)
        await self._flush()

    def guild(self) -> discord.Guild | None:
        return self.bot.get_guild(config.GUILD_ID) if config.GUILD_ID else (self.bot.guilds[0] if self.bot.guilds else None)

    def event_channel(self):
        return self.bot.get_channel(config.XMAS_CHANNEL_ID) if config.XMAS_CHANNEL_ID else None

    def drop_channel(self):
        cid = config.XMAS_DROP_CHANNEL_ID or config.CHEST_EARN_CHANNEL_ID or config.XMAS_CHANNEL_ID
        return self.bot.get_channel(cid) if cid else None

    async def team_role(self, guild: discord.Guild, team: str) -> discord.Role | None:
        attr = "XMAS_ELF_ROLE_ID" if team == "elves" else "XMAS_DEER_ROLE_ID"
        role = guild.get_role(getattr(config, attr) or 0)
        if role is not None:
            return role
        t = X.TEAMS[team]
        try:
            role = await guild.create_role(name=f"{t['icon']} {t['name']}", colour=discord.Colour(t["color"]), mentionable=False,
                                           reason="Christmas event team")
        except discord.HTTPException as exc:
            log.warning("Couldn't create the %s role: %s", team, exc)
            return None
        setattr(config, attr, role.id)
        import settings
        await settings.save(self.bot.db, {"xmas": {"elf_role_id" if team == "elves" else "deer_role_id": str(role.id)}})
        return role

    async def join_member(self, member: discord.Member) -> tuple[str, bool]:
        team, new = await X.join(self.bot.db, member.id)
        self.members.add(member.id)
        role = await self.team_role(member.guild, team)
        if role is not None and role not in member.roles:
            try:
                await member.add_roles(role, reason="Joined the Christmas event")
            except discord.HTTPException as exc:
                log.warning("Couldn't give the team role to %s: %s", member.id, exc)
        return team, new

    async def join_flow(self, interaction: discord.Interaction) -> None:
        if X.STATE["status"] != "live":
            return await reply_error(interaction, "The Christmas event isn't running right now.")
        if interaction.user.bot:
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        team, new = await self.join_member(interaction.user)
        t = X.TEAMS[team]
        text = (f"### {E(t['emoji'])} Welcome to the {t['name']}!\nEvery message you send in the server is a present for your team. "
                f"Grab the presents that fall into the chat, open the advent calendar every day and help the {t['name']} win!"
                if new else f"### {E(t['emoji'])} You're already on the {t['name']}\nKeep chatting, every message counts.")
        await interaction.followup.send(view=Card(ui.TextDisplay(text), color=t["color"]), ephemeral=True)

    async def me_card(self, user: discord.abc.User) -> Card:
        row = await X.member(self.bot.db, user.id)
        if row is None:
            return notice(f"{E('xm_gift')} You haven't joined yet. Press **Join the event** on the event card or use `/xmas join`.", RED)
        board = await X.standings(self.bot.db, 0)
        rank = await X.rank_of(self.bot.db, user.id)
        t = X.TEAMS[row["team"]]
        mine = board["teams"][row["team"]]["total"]
        other = board["teams"]["reindeer" if row["team"] == "elves" else "elves"]["total"]
        lead = "leading" if mine > other else "tied" if mine == other else "behind"
        day = X.advent_day()
        advent = ("opened today" if row["advent"] == time.strftime("%Y-%m-%d", time.gmtime()) else "a door is waiting for you, `/xmas advent`") if day else "closed"
        return Card(
            ui.TextDisplay(f"### {E(t['emoji'])} {t['name']} · your presents"),
            ui.TextDisplay(f"{E('xm_gift')} **{row['presents']:,}** presents · rank **#{rank}**\n"
                           f"{E('xm_tree')} Your team has **{mine:,}** and is **{lead}**\n"
                           f"{E('xm_cal')} Advent calendar: {advent}"
                           + (f"\n{E('xm_fire')} **Present frenzy!** Messages count {X.FRENZY_MULT}x right now" if X.multiplier() > 1 else "")),
            color=t["color"],
        )

    async def advent_flow(self, interaction: discord.Interaction) -> None:
        if X.STATE["status"] != "live":
            return await reply_error(interaction, "The Christmas event isn't running right now.")
        result = await X.open_advent(self.bot.db, interaction.user.id)
        if result.get("error") == "join":
            return await reply_error(interaction, "Join the event first, then open your door.")
        if result.get("error") == "done":
            return await reply_error(interaction, f"You already opened door **{result['day']}** today. Come back tomorrow!")
        if result.get("error"):
            return await reply_error(interaction, result["error"])
        extra = f" and **{result['chests']} chest{'s' if result['chests'] != 1 else ''}**" if result["chests"] else ""
        await interaction.response.send_message(view=Card(
            ui.TextDisplay(f"### {E('xm_cal')} Door {result['day']}\nYou found **{result['presents']} presents**{extra}! "
                           f"You have **{result['total']:,}** now."),
            color=GOLD,
        ), ephemeral=True)

    def board_card(self, board: dict) -> Card:
        st = X.STATE
        e, r = board["teams"]["elves"], board["teams"]["reindeer"]
        ended = st["status"] == "ended"
        if ended:
            head = (f"## {E('xm_star')} The {X.TEAMS[st['winner']]['name']} won Christmas!" if st["winner"] else f"## {E('xm_star')} It's a tie!")
            when = f"-# The event ended. " + (f"The {X.TEAMS[st['winner']]['name']} open tickets without the message requirement until <t:{st['perk_until']}:D>." if st["winner"] and st["perk_until"] else "")
        else:
            head = f"## {E('xm_tree')} Midnight Christmas · Elves vs Reindeer"
            when = f"-# Ends <t:{st['ends_at']}:R>" if st["ends_at"] else ""
            if X.multiplier() > 1:
                when += f"\n{E('xm_fire')} **Present frenzy!** Every message counts {X.FRENZY_MULT}x until <t:{st['frenzy_until']}:t>"
        lines = []
        for i, p in enumerate(board["top"][:5]):
            medal = ["🥇", "🥈", "🥉"][i] if i < 3 else f"`#{i + 1}`"
            lines.append(f"{medal} {X.TEAMS[p['team']]['icon']} <@{p['user_id']}> · **{p['presents']:,}**")
        items: list[ui.Item] = [
            ui.TextDisplay(f"{head}\n{when}".strip()),
            divider(),
            ui.TextDisplay(f"{E('xm_tree')} **Elves** · {e['total']:,} presents · {e['members']} members\n"
                           f"{bar(e['total'], r['total'])}\n"
                           f"{E('xm_deer')} **Reindeer** · {r['total']:,} presents · {r['members']} members"),
            divider(),
            ui.TextDisplay("**Top elves and reindeer**\n" + ("\n".join(lines) or "Nobody has presents yet. Start chatting!")),
        ]
        if not ended:
            items += [divider(), ui.TextDisplay(
                f"{E('xm_gift')} Every message is a present for your team · grab presents that fall into the chat · "
                f"open a door in the advent calendar every day\n"
                f"{E('xm_star')} Prizes: the winning team opens tickets **without the message requirement for {X.PRIZE_DAYS} days**, "
                f"the top 3 get a special role and **{X.TOP_CHESTS} chests**")]
        items += [buttons(ended), footer()]
        color = X.TEAMS[st["winner"]]["color"] if ended and st["winner"] else 0x1F8B4C
        return Card(*items, color=color)

    async def refresh_board(self, force_new: bool = False) -> None:
        channel = self.event_channel()
        if channel is None or X.STATE["status"] == "off":
            return
        card = self.board_card(await X.standings(self.bot.db, 5))
        ref = X.STATE.get("board") or {}
        if not force_new and ref.get("channel") == channel.id and ref.get("message"):
            try:
                msg = channel.get_partial_message(int(ref["message"]))
                await msg.edit(view=card, allowed_mentions=discord.AllowedMentions.none())
                return
            except discord.NotFound:
                pass
            except discord.HTTPException as exc:
                log.warning("Updating the Christmas board failed: %s", exc)
                return
        try:
            msg = await channel.send(view=card, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException as exc:
            log.warning("Posting the Christmas board failed: %s", exc)
            return
        X.STATE["board"] = {"channel": channel.id, "message": str(msg.id)}
        await X.save(self.bot.db)

    async def start(self, days: float, actor: int | None) -> int:
        if X.STATE["status"] == "live":
            raise XmasError("The event is already running.")
        if self.event_channel() is None:
            raise XmasError("Pick the event channel first (dashboard: Rewards → Christmas event).")
        ends = now() + int(days * 86400)
        await X.start(self.bot.db, ends)
        await self.bot.db.audit(actor, "xmas.started", "Christmas event", {"ends_at": ends})
        await self.refresh_board(force_new=True)
        channel = self.event_channel()
        try:
            await channel.send(view=Card(ui.TextDisplay(
                f"## {E('xm_sled')} The Christmas event has started!\n"
                f"Press **Join the event** above. The bot puts you on the **Elves** or the **Reindeer**, so both teams stay even. "
                f"Every message you send is a present for your team. Ends <t:{ends}:F>."), color=0x1F8B4C))
        except discord.HTTPException:
            pass
        return ends

    async def end(self, actor: int | None = None) -> dict:
        if X.STATE["status"] != "live" or self.ending:
            raise XmasError("The event isn't running.")
        self.ending = True
        try:
            await self._flush()
            result = await X.finish(self.bot.db)
            await self.bot.db.audit(actor, "xmas.ended", "Christmas event", {"winner": result["winner"]})
            await self._reward(result)
            await self.refresh_board()
            await self._announce(result)
            return result
        finally:
            self.ending = False

    async def _reward(self, result: dict) -> None:
        from utils import growth as G
        db = self.bot.db
        guild = self.guild()
        top_role = guild.get_role(config.XMAS_TOP_ROLE_ID) if guild and config.XMAS_TOP_ROLE_ID else None
        for p in result["top"][:3]:
            if X.TOP_CHESTS:
                await G.give_chests(db, p["user_id"], X.TOP_CHESTS)
            member = guild.get_member(p["user_id"]) if guild else None
            if top_role and member:
                try:
                    await member.add_roles(top_role, reason="Top 3 in the Christmas event")
                except discord.HTTPException as exc:
                    log.warning("Couldn't give the top role: %s", exc)
        if result["winner"] and X.TEAM_CHESTS:
            rows = await db.fetch_all("SELECT user_id FROM xmas_members WHERE team = ? AND presents >= ?", result["winner"], X.TEAM_MIN)
            for r in rows:
                await G.give_chests(db, r["user_id"], X.TEAM_CHESTS)

    async def _announce(self, result: dict) -> None:
        channel = self.event_channel()
        if channel is None:
            return
        w = result["winner"]
        teams = result["teams"]
        podium = "\n".join(f"{['🥇', '🥈', '🥉'][i]} <@{p['user_id']}> · {p['presents']:,} presents" for i, p in enumerate(result["top"][:3]))
        prize = []
        if w and X.PRIZE_DAYS:
            prize.append(f"The **{X.TEAMS[w]['name']}** open tickets **without the message requirement** until <t:{X.STATE['perk_until']}:D>.")
        if w and X.TEAM_CHESTS:
            prize.append(f"Every {'elf' if w == 'elves' else 'reindeer'} with {X.TEAM_MIN}+ presents gets **{X.TEAM_CHESTS} chest{'s' if X.TEAM_CHESTS != 1 else ''}**.")
        if X.TOP_CHESTS:
            prize.append(f"The top 3 get **{X.TOP_CHESTS} chests** each" + (" and the special role." if config.XMAS_TOP_ROLE_ID else "."))
        title = f"## {E('xm_star')} The {X.TEAMS[w]['name']} won Christmas!" if w else f"## {E('xm_star')} Christmas ended in a tie!"
        try:
            await channel.send(view=Card(
                ui.TextDisplay(f"{title}\n{E('xm_tree')} Elves **{teams['elves']['total']:,}** · {E('xm_deer')} Reindeer **{teams['reindeer']['total']:,}**"),
                divider(),
                ui.TextDisplay(f"**Top 3**\n{podium or 'Nobody'}"),
                ui.TextDisplay("\n".join(prize)) if prize else ui.TextDisplay("Thanks for playing!"),
                footer(),
                color=X.TEAMS[w]["color"] if w else GOLD,
            ), allowed_mentions=discord.AllowedMentions(users=[discord.Object(p["user_id"]) for p in result["top"][:3]]))
        except discord.HTTPException as exc:
            log.warning("Christmas results post failed: %s", exc)

    async def drop(self, channel=None, amount: int | None = None) -> bool:
        channel = channel or self.drop_channel()
        if channel is None:
            return False
        value, gold = X.drop_amount()
        if amount:
            value, gold = amount, amount >= X.GOLD_AMOUNT
        drop_id = int(time.time() * 1000) % 10 ** 12
        title = f"{E('xm_star')} A GOLDEN present fell from the sleigh!" if gold else f"{E('xm_sled')} A present fell from the sleigh!"
        card = Card(ui.TextDisplay(f"### {title}\nFirst one to grab it gets **{value} presents** for their team."),
                    ui.ActionRow(GrabButton(drop_id, gold)), color=GOLD if gold else 0x1F8B4C)
        try:
            msg = await channel.send(view=card)
        except discord.HTTPException as exc:
            log.warning("Christmas drop failed: %s", exc)
            return False
        self.drops[drop_id] = {"amount": value, "gold": gold, "taken": None, "message": msg, "at": time.time()}
        return True

    async def grab(self, interaction: discord.Interaction, drop_id: int) -> None:
        drop = self.drops.get(drop_id)
        if drop is None:
            return await reply_error(interaction, "This present already melted.")
        if interaction.user.id not in self.members:
            return await interaction.response.send_message(view=Card(
                ui.TextDisplay(f"{E('xm_gift')} Join the event first, then you can grab presents."),
                buttons(), color=RED), ephemeral=True)
        async with self.drop_lock:
            if drop["taken"]:
                return await reply_error(interaction, f"Too slow! <@{drop['taken']}> grabbed it.")
            drop["taken"] = interaction.user.id
        total = await X.add(self.bot.db, interaction.user.id, drop["amount"], "golden drop" if drop["gold"] else "drop")
        row = await X.member(self.bot.db, interaction.user.id)
        t = X.TEAMS[row["team"]] if row else X.TEAMS["elves"]
        await interaction.response.edit_message(view=Card(
            ui.TextDisplay(f"### {E('xm_gift')} {interaction.user.mention} grabbed **{drop['amount']} presents** for the {t['name']}!\n"
                           f"-# They have {total:,} now."),
            color=t["color"]), allowed_mentions=discord.AllowedMentions.none())

    async def _expire_drops(self) -> None:
        t = time.time()
        for drop_id, drop in list(self.drops.items()):
            if drop["taken"] and t - drop["at"] > 60:
                self.drops.pop(drop_id, None)
            elif not drop["taken"] and t - drop["at"] > 240:
                self.drops.pop(drop_id, None)
                try:
                    await drop["message"].edit(view=Card(ui.TextDisplay(f"{E('xm_snow')} Nobody grabbed it, the present melted."), color=0x95A5A6))
                except discord.HTTPException:
                    pass

    async def cleanup(self, roles: bool, card: bool, actor: int | None = None) -> dict:
        if X.STATE["status"] == "live":
            raise XmasError("End the event first.")
        done = {"roles": 0, "card": False}
        guild = self.guild()
        if roles and guild:
            import settings
            for attr, key in (("XMAS_ELF_ROLE_ID", "elf_role_id"), ("XMAS_DEER_ROLE_ID", "deer_role_id")):
                role = guild.get_role(getattr(config, attr) or 0)
                if role is None:
                    continue
                try:
                    await role.delete(reason="Christmas is over")
                    done["roles"] += 1
                except discord.HTTPException as exc:
                    log.warning("Couldn't delete the %s role: %s", key, exc)
                    continue
                setattr(config, attr, 0)
                await settings.save(self.bot.db, {"xmas": {key: None}})
        if card:
            ref = X.STATE.get("board") or {}
            channel = self.bot.get_channel(ref.get("channel") or 0)
            if channel is not None and ref.get("message"):
                try:
                    await channel.get_partial_message(int(ref["message"])).delete()
                    done["card"] = True
                except discord.HTTPException:
                    pass
            X.STATE["board"] = None
            await X.save(self.bot.db)
        await self.bot.db.audit(actor, "xmas.cleanup", "Christmas event", done)
        return done

    async def frenzy(self, minutes: int, actor: int | None) -> int:
        if X.STATE["status"] != "live":
            raise XmasError("The event isn't running.")
        X.STATE["frenzy_until"] = now() + minutes * 60
        await X.save(self.bot.db)
        await self.bot.db.audit(actor, "xmas.frenzy", "Christmas event", {"minutes": minutes})
        channel = self.drop_channel() or self.event_channel()
        if channel:
            try:
                await channel.send(view=Card(ui.TextDisplay(
                    f"## {E('xm_fire')} PRESENT FRENZY!\nFor the next **{minutes} minutes** every message counts **{X.FRENZY_MULT}x**. Go go go!"), color=0xE67E22))
            except discord.HTTPException:
                pass
        await self.refresh_board()
        return X.STATE["frenzy_until"]

    async def _flush(self) -> None:
        batch, self.pending = dict(self.pending), Counter()
        if not batch:
            return
        try:
            await X.add_messages(self.bot.db, batch)
        except Exception:
            self.pending.update(batch)
            log.exception("Saving Christmas presents failed")

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None or X.STATE["status"] != "live":
            return
        if config.GUILD_ID and message.guild.id != config.GUILD_ID:
            return
        self.active[message.channel.id] = time.time()
        if message.author.id not in self.members or len(message.content.strip()) < X.MIN_LENGTH:
            return
        from cogs import ticket_system as ts
        if message.channel.id in ts._open_channels:
            return
        t = time.monotonic()
        if t - self.last.get(message.author.id, 0) < X.MESSAGE_GAP:
            return
        self.last[message.author.id] = t
        self.pending[message.author.id] += 1

    @tasks.loop(seconds=30)
    async def flush(self) -> None:
        await self._flush()

    @tasks.loop(seconds=60)
    async def tick(self) -> None:
        if X.STATE["status"] != "live":
            if X.STATE["status"] == "ended" and not X.STATE.get("cleaned") and X.STATE.get("perk_until", 0) <= now():
                try:
                    await self.cleanup(roles=True, card=True)
                    X.STATE["cleaned"] = True
                    await X.save(self.bot.db)
                except Exception:
                    log.exception("Christmas auto cleanup failed")
            return
        t = now()
        try:
            if X.STATE["ends_at"] and t >= X.STATE["ends_at"]:
                await self.end()
                return
            await self._expire_drops()
            channel = self.drop_channel()
            if channel and t >= (X.STATE.get("next_drop") or 0) and time.time() - self.active.get(channel.id, 0) < 600:
                if await self.drop(channel):
                    X.STATE["next_drop"] = t + X.next_drop_in()
                    await X.save(self.bot.db)
            self.ticks += 1
            if self.ticks % 2 == 0:
                await self.refresh_board()
        except Exception:
            log.exception("Christmas tick failed")

    @flush.before_loop
    @tick.before_loop
    async def _ready(self) -> None:
        await self.bot.wait_until_ready()

    @xmas.command(name="join", description="Join the Christmas event, the bot picks your team")
    async def join_cmd(self, interaction: discord.Interaction) -> None:
        await self.join_flow(interaction)

    @xmas.command(name="me", description="Your presents, rank and team")
    async def me_cmd(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(view=await self.me_card(interaction.user), ephemeral=True)

    @xmas.command(name="advent", description="Open today's door in the advent calendar")
    async def advent_cmd(self, interaction: discord.Interaction) -> None:
        await self.advent_flow(interaction)

    @xmas.command(name="top", description="Elves vs Reindeer standings")
    async def top_cmd(self, interaction: discord.Interaction) -> None:
        if X.STATE["status"] == "off":
            return await reply_error(interaction, "The Christmas event hasn't started yet.")
        await interaction.response.send_message(view=self.board_card(await X.standings(self.bot.db, 5)), ephemeral=True,
                                                allowed_mentions=discord.AllowedMentions.none())

    @xmas.command(name="give", description="Admins: give or take presents from a member (e.g. a tournament win)")
    @app_commands.describe(member="Who gets them", amount="Presents (negative to take away)", reason="Shown in the log")
    @admin_only()
    async def give_cmd(self, interaction: discord.Interaction, member: discord.Member, amount: app_commands.Range[int, -100000, 100000],
                       reason: app_commands.Range[str, 1, 100] = "bonus") -> None:
        if member.id not in self.members:
            await self.join_member(member)
        total = await X.add(self.bot.db, member.id, amount, f"{reason} (by {interaction.user.id})")
        await self.bot.db.audit(interaction.user.id, "xmas.give", f"<@{member.id}>", {"amount": amount, "reason": reason})
        await reply_success(interaction, f"{member.mention} now has **{total:,}** presents.")

    @xmas.command(name="team", description="Admins: give or take team presents (mini events)")
    @app_commands.choices(team=TEAM_CHOICES)
    @admin_only()
    async def team_cmd(self, interaction: discord.Interaction, team: app_commands.Choice[str], amount: app_commands.Range[int, -1000000, 1000000],
                       reason: app_commands.Range[str, 1, 100] = "mini event") -> None:
        await X.team_bonus(self.bot.db, team.value, amount, reason, interaction.user.id)
        await self.bot.db.audit(interaction.user.id, "xmas.team", team.value, {"amount": amount, "reason": reason})
        await self.refresh_board()
        await reply_success(interaction, f"The {team.name} got **{amount:+,}** presents for *{reason}*.")

    @xmas.command(name="frenzy", description="Admins: double presents for a while")
    @admin_only()
    async def frenzy_cmd(self, interaction: discord.Interaction, minutes: app_commands.Range[int, 1, 1440] = 30) -> None:
        try:
            until = await self.frenzy(minutes, interaction.user.id)
        except XmasError as exc:
            return await reply_error(interaction, str(exc))
        await reply_success(interaction, f"Frenzy is on until <t:{until}:t>.")

    @xmas.command(name="start", description="Admins: start the Christmas event")
    @app_commands.describe(days="How many days it runs")
    @admin_only()
    async def start_cmd(self, interaction: discord.Interaction, days: app_commands.Range[float, 0.1, 60.0] = 21.0) -> None:
        try:
            ends = await self.start(days, interaction.user.id)
        except XmasError as exc:
            return await reply_error(interaction, str(exc))
        await reply_success(interaction, f"The event is live until <t:{ends}:F>.")

    @xmas.command(name="end", description="Admins: end the Christmas event now and pay out the prizes")
    @admin_only()
    async def end_cmd(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            result = await self.end(interaction.user.id)
        except XmasError as exc:
            return await interaction.followup.send(str(exc), ephemeral=True)
        await interaction.followup.send(f"Done. Winner: {X.TEAMS[result['winner']]['name'] if result['winner'] else 'tie'}.", ephemeral=True)

    @xmas.command(name="drop", description="Admins: drop a present into this channel now")
    @admin_only()
    async def drop_cmd(self, interaction: discord.Interaction, amount: app_commands.Range[int, 1, 10000] | None = None) -> None:
        if X.STATE["status"] != "live":
            return await reply_error(interaction, "The event isn't running.")
        await interaction.response.defer(ephemeral=True)
        ok = await self.drop(interaction.channel, amount)
        await interaction.followup.send("Dropped!" if ok else "Couldn't drop here.", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Christmas(bot))
