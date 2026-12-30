import asyncio
import io
import itertools
import logging
import re
import time
from collections import Counter

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

import config
from cogs.chest import chest_channel, gallery, icon, in_test, label
from emoji_map import get as E
from utils import chest as K
from utils import trade as T
from utils.checks import is_admin
from utils.ui import Card, divider, notice, reply_error, reply_view

log = logging.getLogger(__name__)

MAX_SIDE = T.SLOTS
IDLE = 300
REQUEST_TTL = 120
COUNTDOWN = 5
GROUP = 10
GROUPS = 4
_ids = itertools.count(int(time.time()) % 100000 * 1000)
_files = itertools.count(1)


def gem(n: int) -> str:
    return f"{E('cv_gem')} **{n:,}**"


class Trade:
    def __init__(self, a: discord.Member, b: discord.Member, channel: discord.abc.Messageable):
        self.id = next(_ids)
        self.a, self.b = a, b
        self.channel = channel
        self.offers: dict[int, Counter] = {a.id: Counter(), b.id: Counter()}
        self.ready: set[int] = set()
        self.state = "request"
        self.message: discord.Message | None = None
        self.touched = time.monotonic()
        self.lock = asyncio.Lock()
        self.note = ""

    def touch(self) -> None:
        self.touched = time.monotonic()

    def items(self, uid: int) -> dict[str, int]:
        return {k: v for k, v in self.offers[uid].items() if v > 0}


class TradeButton(ui.DynamicItem[ui.Button], template=r"tr:(?P<action>[a-z]+):(?P<id>\d+)"):
    def __init__(self, action: str, trade_id: int, text: str | None = None,
                 style: discord.ButtonStyle = discord.ButtonStyle.secondary, emoji: str | None = None):
        super().__init__(ui.Button(label=text, style=style, emoji=emoji, custom_id=f"tr:{action}:{trade_id}"))
        self.action = action
        self.trade_id = trade_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: ui.Button, match):
        return cls(match["action"], int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = interaction.client.get_cog("Trading")
        if cog is None:
            return await reply_error(interaction, "Trading is offline right now.")
        await cog.press(interaction, self.action, self.trade_id)


def item_line(item_id: str, qty: int, counts: dict[str, int], new: bool = False) -> str:
    item = K.catalog()[item_id]
    amount = f" ×{qty}" if qty > 1 else ""
    mark = f" · {E('cv_new')} NEW" if new else ""
    return f"{icon(item_id)} **{item['name']}**{amount} · {label(item['rarity'])} · {E('cv_gem')} {K.value_of(item_id, counts) * qty:,}{mark}"


def best_color(*sides: dict[str, int]) -> int:
    ids = [i for side in sides for i in side]
    if not ids:
        return config.BRAND_COLOR
    return K.RARITIES[K.catalog()[max(ids, key=K.rarity_rank)]["rarity"]][1]


def request_card(trade: Trade, items: int, worth: int) -> Card:
    text = (f"## {E('cv_trade')} Trade request\n{trade.a.mention} wants to trade chest items with {trade.b.mention}.\n"
            f"-# {trade.a.display_name} has {items} item{'s' if items != 1 else ''} worth {E('cv_gem')} {worth:,} · "
            f"answer <t:{int(time.time()) + REQUEST_TTL}:R>")
    return Card(
        ui.Section(ui.TextDisplay(text), accessory=ui.Thumbnail(trade.a.display_avatar.url)),
        ui.ActionRow(TradeButton("accept", trade.id, "Accept", discord.ButtonStyle.success, E("cv_accept")),
                     TradeButton("decline", trade.id, "Decline", discord.ButtonStyle.danger, E("cv_decline"))),
        color=config.BRAND_COLOR)


def window(trade: Trade, counts: dict[str, int], filename: str) -> Card:
    a_items, b_items = trade.items(trade.a.id), trade.items(trade.b.id)
    a_value, b_value = T.total(a_items, counts), T.total(b_items, counts)
    fair = T.balance(trade.a.display_name, trade.b.display_name, a_value, b_value)
    body: list[ui.Item] = [
        ui.TextDisplay(f"## {E('cv_trade')} Trade · {trade.a.mention} {E('cv_swap')} {trade.b.mention}"),
        gallery(filename),
        ui.TextDisplay(f"{gem(a_value)}  {E('cv_swap')}  {gem(b_value)}  ·  {E('cv_fair')} {fair}"
                       + (f"\n{E('cross')} {trade.note}" if trade.note else "")),
    ]
    if trade.state == "countdown":
        body += [ui.TextDisplay(f"### {E('cv_wait')} Trading in {COUNTDOWN} seconds…\n-# press Stop if something is wrong"),
                 ui.ActionRow(TradeButton("stop", trade.id, "Stop", discord.ButtonStyle.secondary, E("cv_stop")),
                              TradeButton("cancel", trade.id, "Cancel", discord.ButtonStyle.danger, E("cv_decline")))]
    else:
        left = max(0, int(IDLE - (time.monotonic() - trade.touched)))
        body += [ui.TextDisplay(f"-# {E('cv_bag')} choose up to {MAX_SIDE} items, then both press Ready · changing anything resets Ready · "
                                f"closes <t:{int(time.time()) + left}:R>"),
                 ui.ActionRow(TradeButton("items", trade.id, "Choose items", discord.ButtonStyle.primary, E("cv_bag")),
                              TradeButton("ready", trade.id, f"Ready {len(trade.ready)}/2", discord.ButtonStyle.success, E("cv_accept")),
                              TradeButton("cancel", trade.id, "Cancel", discord.ButtonStyle.danger, E("cv_decline")))]
    return Card(*body, color=best_color(a_items, b_items))


def done_card(trade: Trade, a_items: dict, b_items: dict, result: dict, counts: dict, filename: str | None) -> Card:
    body: list[ui.Item] = [ui.TextDisplay(f"## {E('cv_trade')} Trade complete\n{trade.a.mention} {E('cv_swap')} {trade.b.mention}")]
    if filename:
        body.append(gallery(filename))
    for member, got in ((trade.a, b_items), (trade.b, a_items)):
        new = set(result["new"].get(member.id, []))
        lines = [item_line(i, q, counts, new=i in new) for i, q in sorted(got.items(), key=lambda kv: -K.rarity_rank(kv[0]))] or ["-# nothing"]
        body += [divider(), ui.TextDisplay(f"**{member.display_name} got**\n" + "\n".join(lines))]
    body.append(ui.TextDisplay(f"-# Trade #{result['id']} · see yours with /trade history"))
    return Card(*body, color=best_color(a_items, b_items))


def find_owned(owned: dict[str, dict], text: str) -> dict | None:
    text = text.lower().strip()
    exact = [i for i in owned.values() if i["name"].lower() == text]
    if exact:
        return exact[0]
    hits = [i for i in owned.values() if text in i["name"].lower()]
    return hits[0] if len(hits) == 1 else None


class ItemsModal(ui.Modal):
    def __init__(self, cog: "Trading", trade: Trade, uid: int, owned: list[dict], counts: dict[str, int]):
        super().__init__(title="Choose your items", timeout=600)
        self.cog, self.trade, self.uid = cog, trade, uid
        self.owned = {i["id"]: i for i in owned}
        current = trade.offers[uid]
        chunks: list[tuple[str, list[dict]]] = []
        for rarity in reversed(K.ORDER):
            pool = sorted((i for i in owned if i["rarity"] == rarity),
                          key=lambda i: (i["id"] not in current, -K.value_of(i["id"], counts), i["name"]))
            parts = [pool[n:n + GROUP] for n in range(0, len(pool), GROUP)]
            for n, part in enumerate(parts):
                title = K.RARITIES[rarity][0] + (f" ({n + 1}/{len(parts)})" if len(parts) > 1 else "")
                chunks.append((title, part))
        picked = [c for c in chunks if any(i["id"] in current for i in c[1])]
        for c in chunks:
            if len(picked) >= GROUPS:
                break
            if c not in picked:
                picked.append(c)
        picked.sort(key=lambda c: chunks.index(c))
        self.shown: set[str] = set()
        self.groups: list[ui.CheckboxGroup] = []
        for title, part in picked:
            group = ui.CheckboxGroup(required=False, min_values=0, max_values=len(part), options=[
                discord.CheckboxGroupOption(
                    label=i["name"][:100], value=i["id"], default=i["id"] in current,
                    description=(f"value {K.value_of(i['id'], counts):,} · you have {i['count']}"
                                 + (f" · offering {current[i['id']]}" if current.get(i["id"], 0) > 1 else ""))[:100])
                for i in part])
            self.shown.update(i["id"] for i in part)
            self.groups.append(group)
            self.add_item(ui.Label(text=title[:45], component=group))
        hidden = len(owned) - len(self.shown)
        self.search = ui.TextInput(style=discord.TextStyle.short, required=False, max_length=300,
                                   placeholder="e.g. Dragon Fruit, Kitsune Fruit x2")
        self.add_item(ui.Label(text="Other items or more copies",
                               description=(f"{hidden} more items aren't listed. " if hidden else "") + "Type names, add x2 for two copies.",
                               component=self.search))

    async def on_submit(self, interaction: discord.Interaction) -> None:
        current = self.trade.offers[self.uid]
        offer: Counter = Counter()
        for group in self.groups:
            for item_id in group.values:
                offer[item_id] = max(1, current.get(item_id, 0))
        for item_id, qty in current.items():
            if item_id not in self.shown and qty > 0:
                offer[item_id] = qty
        problems = []
        for part in filter(None, (p.strip() for p in (self.search.value or "").split(","))):
            match = re.match(r"^(.*?)\s*[x×]\s*(\d+)$", part, re.I)
            name, qty = (match.group(1), int(match.group(2))) if match else (part, 1)
            item = find_owned(self.owned, name)
            if item is None:
                problems.append(f"couldn't find **{part}** in your items")
                continue
            offer[item["id"]] = max(1, qty)
        for item_id, qty in list(offer.items()):
            have = self.owned.get(item_id, {}).get("count", 0)
            if qty > have:
                offer[item_id] = have
                problems.append(f"you only have {have}× {K.catalog()[item_id]['name']}")
        offer = Counter({k: v for k, v in offer.items() if v > 0})
        if sum(offer.values()) > MAX_SIDE:
            return await reply_error(interaction, f"That's {sum(offer.values())} items. You can offer up to {MAX_SIDE}, nothing was changed.")
        changed = await self.cog.set_offer(self.trade, self.uid, offer)
        if not changed:
            return await reply_error(interaction, "This trade can't be changed right now.")
        view, files = await self.cog.build(self.trade)
        await interaction.response.edit_message(view=view, attachments=files, allowed_mentions=discord.AllowedMentions.none())
        if problems:
            await interaction.followup.send(f"{E('cross')} " + "\n".join(problems), ephemeral=True)


class Trading(commands.Cog):
    trade = app_commands.Group(name="trade", description="Trade chest items with other members", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.by_id: dict[int, Trade] = {}
        self.by_user: dict[int, Trade] = {}

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(TradeButton)
        if getattr(self.bot.db, "pool", None) is not None:
            await T.setup(self.bot.db)
        else:
            asyncio.get_running_loop().create_task(self._setup_later())
        self.expire.start()

    async def cog_unload(self) -> None:
        self.expire.cancel()

    async def _setup_later(self) -> None:
        await self.bot.wait_until_ready()
        await T.setup(self.bot.db)

    def blocked(self, interaction: discord.Interaction) -> bool:
        return not (config.CHEST_ENABLED or is_admin(interaction.user) or in_test(interaction))

    async def build(self, trade: Trade) -> tuple[Card, list[discord.File]]:
        counts = await K.copies(self.bot.db)
        status = f"Trading in {COUNTDOWN} seconds…" if trade.state == "countdown" else ""
        data = await asyncio.to_thread(T.board, trade.a.display_name, trade.b.display_name, trade.items(trade.a.id),
                                       trade.items(trade.b.id), counts, (trade.a.id in trade.ready, trade.b.id in trade.ready), status)
        name = f"trade_{next(_files)}.png"
        return window(trade, counts, name), [discord.File(io.BytesIO(data), filename=name)]

    async def render(self, trade: Trade) -> None:
        if trade.message is None:
            return
        try:
            view, files = await self.build(trade)
            await trade.message.edit(view=view, attachments=files, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException as exc:
            log.warning("Updating trade %s failed: %s", trade.id, exc)

    async def respond(self, interaction: discord.Interaction, trade: Trade) -> None:
        view, files = await self.build(trade)
        await interaction.response.edit_message(view=view, attachments=files, allowed_mentions=discord.AllowedMentions.none())

    def forget(self, trade: Trade) -> None:
        self.by_id.pop(trade.id, None)
        for uid in (trade.a.id, trade.b.id):
            if self.by_user.get(uid) is trade:
                self.by_user.pop(uid, None)

    async def close(self, trade: Trade, text: str) -> None:
        trade.state = "closed"
        self.forget(trade)
        if trade.message:
            try:
                await trade.message.edit(view=notice(f"{E('cv_trade')} {text}"), attachments=[],
                                         allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                pass

    @trade.command(name="start", description="Start a trade with someone")
    @app_commands.describe(user="Who you want to trade with")
    @chest_channel()
    async def start(self, interaction: discord.Interaction, user: discord.Member) -> None:
        if self.blocked(interaction):
            return await reply_error(interaction, "Chests are turned off right now.")
        me = interaction.user
        if user.id == me.id or user.bot:
            return await reply_error(interaction, "Pick another member to trade with.")
        if me.id in self.by_user:
            return await reply_error(interaction, "You already have a trade open. Finish or cancel it first.")
        if user.id in self.by_user:
            return await reply_error(interaction, f"{user.display_name} is already in a trade.")
        owned = await K.owned(self.bot.db, me.id)
        if not owned:
            return await reply_error(interaction, "You don't have any items yet. Open a chest first!")
        counts = await K.copies(self.bot.db)
        worth = sum(K.value_of(i["id"], counts) * i["count"] for i in owned)
        trade = Trade(me, user, interaction.channel)
        self.by_id[trade.id] = trade
        self.by_user[me.id] = self.by_user[user.id] = trade
        await interaction.response.send_message(f"{E('cv_trade')} Trade request sent to {user.mention}.", ephemeral=True,
                                                allowed_mentions=discord.AllowedMentions.none())
        try:
            trade.message = await interaction.channel.send(view=request_card(trade, len(owned), worth),
                                                           allowed_mentions=discord.AllowedMentions(users=[user]))
        except discord.HTTPException:
            self.forget(trade)
            await reply_error(interaction, "I couldn't post the trade here.")

    @trade.command(name="history", description="Your last trades and gifts")
    @app_commands.describe(user="Whose trades to show")
    async def history(self, interaction: discord.Interaction, user: discord.Member | None = None) -> None:
        member = user or interaction.user
        rows = await T.history(self.bot.db, member.id, 10)
        if not rows:
            return await reply_view(interaction, notice(f"{E('cv_trade')} {member.display_name} hasn't traded yet."))
        lines = []
        for r in rows:
            mine, theirs = (r["a_items"], r["b_items"]) if r["a_id"] == member.id else (r["b_items"], r["a_items"])
            partner = r["b_id"] if r["a_id"] == member.id else r["a_id"]
            gave = " ".join(f"{icon(i)}{'×' + str(q) if q > 1 else ''}" for i, q in mine.items()) or "nothing"
            got = " ".join(f"{icon(i)}{'×' + str(q) if q > 1 else ''}" for i, q in theirs.items()) or "nothing"
            kind = E("cv_gift") if r["kind"] == "gift" else E("cv_trade")
            lines.append(f"{kind} <@{partner}> · gave {gave} · got {got} · <t:{r['created_at']}:R>")
        await reply_view(interaction, Card(ui.TextDisplay(f"### {E('cv_trade')} {member.display_name}'s trades"), divider(),
                                           ui.TextDisplay("\n".join(lines)), color=config.BRAND_COLOR))

    async def press(self, interaction: discord.Interaction, action: str, trade_id: int) -> None:
        trade = self.by_id.get(trade_id)
        if trade is None or trade.state == "closed":
            return await reply_error(interaction, "This trade is over.")
        uid = interaction.user.id
        if uid not in (trade.a.id, trade.b.id):
            return await reply_error(interaction, "This isn't your trade.")
        if action in ("decline", "cancel"):
            async with trade.lock:
                if trade.state in ("trading", "closed"):
                    return await reply_error(interaction, "Too late, the trade is already going through.")
                await interaction.response.defer()
                word = "declined" if trade.state == "request" and uid == trade.b.id else "cancelled"
                await self.close(trade, f"{interaction.user.display_name} {word} the trade.")
            return
        if action == "accept":
            if uid != trade.b.id:
                return await reply_error(interaction, f"Waiting for {trade.b.display_name} to accept.")
            async with trade.lock:
                if trade.state != "request":
                    return await reply_error(interaction, "This trade already started.")
                trade.state = "open"
                trade.touch()
                await self.respond(interaction, trade)
            return
        if action in ("items", "add", "remove"):
            if trade.state != "open":
                return await reply_error(interaction, "You can't change the trade right now.")
            owned = await K.owned(self.bot.db, uid)
            if not owned:
                return await reply_error(interaction, "You don't have any items yet. Open a chest first!")
            return await interaction.response.send_modal(ItemsModal(self, trade, uid, owned, await K.copies(self.bot.db)))
        if action == "ready":
            async with trade.lock:
                if trade.state != "open":
                    return await reply_error(interaction, "You can't do that right now.")
                if uid in trade.ready:
                    trade.ready.discard(uid)
                else:
                    if not trade.items(trade.a.id) and not trade.items(trade.b.id):
                        return await reply_error(interaction, "Choose at least one item first.")
                    trade.ready.add(uid)
                trade.note = ""
                trade.touch()
                if len(trade.ready) == 2:
                    trade.state = "countdown"
                    asyncio.create_task(self.countdown(trade))
                await self.respond(interaction, trade)
            return
        if action == "stop":
            async with trade.lock:
                if trade.state != "countdown":
                    return await reply_error(interaction, "Nothing to stop.")
                trade.state = "open"
                trade.ready.discard(uid)
                trade.touch()
                await self.respond(interaction, trade)

    async def set_offer(self, trade: Trade, uid: int, offer: Counter) -> bool:
        async with trade.lock:
            if trade.state != "open":
                return False
            if offer != trade.offers[uid]:
                trade.offers[uid] = offer
                trade.ready.clear()
            trade.note = ""
            trade.touch()
            return True

    async def countdown(self, trade: Trade) -> None:
        await asyncio.sleep(COUNTDOWN)
        async with trade.lock:
            if trade.state != "countdown" or len(trade.ready) < 2:
                return
            trade.state = "trading"
        a_items, b_items = trade.items(trade.a.id), trade.items(trade.b.id)
        try:
            result = await T.execute(self.bot.db, trade.a.id, trade.b.id, a_items, b_items)
        except Exception as exc:
            if not isinstance(exc, T.TradeError):
                log.exception("Trade %s failed", trade.id)
            async with trade.lock:
                trade.state = "open"
                trade.ready.clear()
                trade.note = str(exc) if isinstance(exc, T.TradeError) else "Something went wrong, nothing was traded. Try again."
            return await self.render(trade)
        trade.state = "closed"
        self.forget(trade)
        await self.bot.db.audit(trade.a.id, "chest.trade", f"<@{trade.b.id}>", {"id": result["id"], "gave": a_items, "got": b_items})
        counts = await K.copies(self.bot.db)
        file = None
        try:
            data = await asyncio.to_thread(T.board, trade.a.display_name, trade.b.display_name, a_items, b_items, counts,
                                           (True, True), "TRADE COMPLETE", True)
            file = discord.File(io.BytesIO(data), filename=f"trade_{next(_files)}.png")
        except Exception:
            log.exception("Rendering trade %s failed", trade.id)
        try:
            await trade.message.edit(view=done_card(trade, a_items, b_items, result, counts, file.filename if file else None),
                                     attachments=[file] if file else [], allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            log.exception("Showing trade %s failed", trade.id)
        self.bot.dispatch("trade_done", trade.a.id, trade.b.id)
        from cogs.chest import check_sets
        channel = trade.message.channel if trade.message else None
        for member in (trade.a, trade.b):
            await check_sets(self.bot, channel, member)

    @tasks.loop(seconds=20)
    async def expire(self) -> None:
        t = time.monotonic()
        for trade in list(self.by_id.values()):
            ttl = REQUEST_TTL if trade.state == "request" else IDLE
            if trade.state in ("request", "open") and t - trade.touched > ttl:
                async with trade.lock:
                    if trade.state in ("request", "open"):
                        await self.close(trade, "The trade expired because nobody did anything.")

    @expire.before_loop
    async def _ready(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Trading(bot))
