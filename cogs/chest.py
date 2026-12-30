import asyncio
import io
import logging

import discord
from discord import app_commands, ui
from discord.ext import commands

import config
from emoji_map import get as E
from utils import chest as K
from utils import heavy
from utils import sets as ST
from utils import trade as T
from utils.checks import is_admin, is_chest_owner
from utils.ui import Card, divider, footer, notice, progress_bar, reply_error, reply_success, reply_view

log = logging.getLogger(__name__)


MIN_LENGTH = 3
GAP = 5.0


def in_test(interaction: discord.Interaction) -> bool:
    return bool(config.CHEST_TEST_CHANNEL_ID) and interaction.channel_id == config.CHEST_TEST_CHANNEL_ID


def chest_channel():
    async def predicate(interaction: discord.Interaction) -> bool:
        home = config.CHEST_CHANNEL_ID or config.COMMANDS_CHANNEL_ID
        if in_test(interaction) or not home or interaction.channel_id == home or is_admin(interaction.user):
            return True
        raise app_commands.CheckFailure(f"Chests are opened in <#{home}>.")

    return app_commands.check(predicate)


def earn_hint() -> str:
    where = f" in <#{config.CHEST_EARN_CHANNEL_ID}>" if config.CHEST_EARN_CHANNEL_ID else ""
    return f"every **{config.CHEST_EVERY}** messages{where}"


def gallery(name: str) -> ui.MediaGallery:
    return ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{name}"))


def chest_file(state: str) -> discord.File | None:
    path = K.ROOT / f"chest_{state}.png"
    return discord.File(path, filename=f"chest_{state}.png") if path.exists() else None


def item_file(item_id: str) -> discord.File | None:
    path = K.image(item_id)
    return discord.File(path, filename=f"{item_id}.png") if path else None


def label(rarity: str) -> str:
    return K.RARITIES[rarity][0].upper()


def icon(item_id: str) -> str:
    return E(f"ci_{item_id}")


def opening_file(tier: str) -> discord.File | None:
    path = K.ROOT / f"open_{tier}.gif"
    return discord.File(path, filename="opening.gif") if path.exists() else None


def opening_card(user: discord.abc.User, file: discord.File | None, count: int = 1) -> Card:
    what = "a chest" if count == 1 else f"**{count}** chests"
    items: list[ui.Item] = [ui.TextDisplay(f"### {E('star')} {user.display_name} is opening {what}…\n-# what's inside?")]
    if file:
        items.append(gallery(file.filename))
    return Card(*items, color=config.BRAND_COLOR)


def pity_line(p: dict) -> str:
    return (f"Legendary or better within **{p['legendary']}** chest{'s' if p['legendary'] != 1 else ''} · "
            f"Mythic within **{p['mythic']}**")


def reveal_card(user: discord.abc.User, result: dict, unique: int, left: int, file: discord.File | None, p: dict | None = None) -> Card:
    total = len(K.catalog())
    if result["kind"] == "item":
        item = K.catalog()[result["key"]]
        rarity = item["rarity"]
        tag = f"{E('star')} **NEW!**" if result["new"] else f"you have **{result['count']}** now"
        game = f" · {config.GAMES.get(item['game'], item['game'])}" if item.get("game") else ""
        head = f"-# {user.display_name} pulled\n# {icon(item['id'])} {item['name']}\n### {label(rarity)}{game} · {tag}"
        color = K.RARITIES[rarity][1]
    else:
        name, text, _ = K.PERKS[result["key"]]
        head = f"-# {user.display_name} pulled\n# {name}\n### PERK · {text}"
        color = K.PERK_COLOR
    items: list[ui.Item] = [ui.TextDisplay(head)]
    if file:
        items.append(gallery(file.filename))
    items += [
        ui.TextDisplay(f"{progress_bar(unique, total, 12)}  **{unique}** / {total} collected"),
        ui.TextDisplay(f"-# {left} chest{'s' if left != 1 else ''} left" + (f" · {pity_line(p)}" if p else "")),
    ]
    return Card(*items, color=color)


MYTHIC_ODDS = "about 1 in 37 chests"
MAX_OPEN = 10


def tier_of(result: dict) -> str:
    return K.catalog()[result["key"]]["rarity"] if result["kind"] == "item" else "perk"


def rank(result: dict) -> float:
    tier = tier_of(result)
    return K.ORDER.index(tier) if tier != "perk" else -1


def multi_card(user: discord.abc.User, results: list[dict], unique: int, left: int, file: discord.File | None, p: dict) -> Card:
    best = results[0]
    lines = []
    for r in results:
        if r["kind"] == "item":
            item = K.catalog()[r["key"]]
            lines.append(f"{icon(item['id'])} **{item['name']}** · {label(item['rarity'])}" + (f" · {E('star')} NEW" if r["new"] else ""))
        else:
            lines.append(f"🎁 **{K.PERKS[r['key']][0]}** · PERK")
    if best["kind"] == "item":
        item = K.catalog()[best["key"]]
        mark = f"{E('mx_mythic')} " if item["rarity"] == "mythic" else ""
        head = f"-# {user.display_name} opened {len(results)} chests\n## {mark}Best pull: {icon(item['id'])} {item['name']}\n### {label(item['rarity'])}"
        color = K.RARITIES[item["rarity"]][1]
    else:
        head = f"-# {user.display_name} opened {len(results)} chests\n## Best pull: {K.PERKS[best['key']][0]}"
        color = K.PERK_COLOR
    new = sum(1 for r in results if r.get("new"))
    items: list[ui.Item] = [ui.TextDisplay(head)]
    if file:
        items.append(gallery(file.filename))
    items += [
        divider(),
        ui.TextDisplay("\n".join(lines)),
        divider(),
        ui.TextDisplay(f"{progress_bar(unique, len(K.catalog()), 12)}  **{unique}** / {len(K.catalog())} collected"
                       + (f" · **{new}** new" if new else "")),
        ui.TextDisplay(f"-# {left} chest{'s' if left != 1 else ''} left · {pity_line(p)}"),
    ]
    return Card(*items, color=color)


def mythic_warning(user: discord.abc.User) -> Card:
    return Card(ui.TextDisplay(f"# {E('mx_warning')} WAIT…\n### The chest is shaking. Something is wrong.\n"
                               f"-# {user.display_name}, don't close Discord"), color=K.RARITIES["mythic"][1])


def mythic_card(user: discord.abc.User, result: dict, unique: int, left: int, file: discord.File | None, owners: int) -> Card:
    item = K.catalog()[result["key"]]
    game = f" · {config.GAMES.get(item['game'], item['game'])}" if item.get("game") else ""
    tag = f"{E('star')} **NEW!**" if result["new"] else f"you have **{result['count']}** now"
    first = "First on the server to find this!" if owners == 1 else f"Only {owners} people own this."
    items: list[ui.Item] = [ui.TextDisplay(f"## {E('mx_mythic')} M Y T H I C {E('mx_mythic')}\n-# {user.display_name} pulled\n"
                                           f"# {icon(item['id'])} {item['name']}\n### MYTHIC{game} · {tag}")]
    if file:
        items.append(gallery(file.filename))
    items += [
        ui.TextDisplay(f"{E('mx_crown')} **{first}**\n-# {MYTHIC_ODDS}"),
        divider(),
        ui.TextDisplay(f"{progress_bar(unique, len(K.catalog()), 12)}  **{unique}** / {len(K.catalog())} collected\n"
                       f"-# {left} chest{'s' if left != 1 else ''} left"),
    ]
    return Card(*items, color=K.RARITIES["mythic"][1])


async def celebrate_sets(channel: discord.abc.Messageable | None, user: discord.abc.User, fresh: list[dict]) -> None:
    if channel is None:
        return
    for s in fresh:
        try:
            png = await heavy.run(ST.complete_card, s, user.display_name)
            file = discord.File(io.BytesIO(png), filename=f"set_{s['id']}.png")
            chests = f"**+{s['reward']}** bonus chest{'s' if s['reward'] != 1 else ''}"
            body: list[ui.Item] = [
                ui.TextDisplay(f"## {E('set_medal')} {s['tier']} set complete!\n{user.mention} collected every item of "
                               f"{E(collection_emoji(s['game']))} **{s['name']}**."),
                gallery(file.filename),
                ui.TextDisplay(f"{E('cv_gift')} {chests} · open them with `/chest open`\n-# See all sets with `/chest sets`"),
            ]
            await channel.send(view=Card(*body, color=s["color"]), file=file, allowed_mentions=discord.AllowedMentions(users=[user]))
        except Exception:
            log.exception("Set celebration for %s failed", s["id"])


async def check_sets(bot, channel, user: discord.abc.User) -> None:
    try:
        fresh = await ST.check(bot.db, user.id)
    except Exception:
        log.exception("Set check failed")
        return
    await celebrate_sets(channel, user, fresh)


def add_secret(card: Card, files: list[discord.File]) -> None:
    file = discord.File(K.ROOT / "astra.gif")
    files.append(file)
    card.children[0].add_item(divider())
    card.children[0].add_item(ui.TextDisplay(f"## {E('mx_sparkles')} SECRET · Astra, Keeper of the Vault\n"
                                             "You pulled a permanent companion! View Astra with `/chest secret`."))
    card.children[0].add_item(gallery(file.filename))


def collection_emoji(game: str) -> str:
    if game == "Starbound":
        return "ci_sb_noctelle"
    return "logo" if game == "Midnight" else config.game_emoji_key(game)


def set_line(p: dict) -> str:
    mark = E("set_done") if p["completed_at"] else E("set_piece")
    icons = "".join(icon(i) if own else E("set_lock") for i, own in zip(p["items"], p["owned"]))
    state = "done" if p["completed_at"] else f"+{p['reward']} chests"
    return f"{mark} **{p['name']}** · {p['tier']} · {p['have']}/{len(p['items'])} · {state}\n{icons}"


def sets_overview(member: discord.abc.User, progress: list[dict], game: str | None = None) -> Card:
    done = sum(1 for p in progress if p["completed_at"])
    head = (f"### {E('set_book')} {member.display_name}'s sets\n"
            f"{progress_bar(done, len(progress), 10)}  **{done}** / {len(progress)} complete")
    items: list[ui.Item] = [ui.TextDisplay(head)]
    if game:
        rows = [p for p in progress if p["game"] == game]
        title = f"{E(collection_emoji(game))} **{config.GAMES.get(game, game)}**"
        items += [divider(), ui.TextDisplay(title + "\n\n" + "\n\n".join(set_line(p) for p in rows))]
    else:
        lines = []
        for code in dict.fromkeys(p["game"] for p in progress):
            rows = [p for p in progress if p["game"] == code]
            finished = sum(1 for p in rows if p["completed_at"])
            lines.append(f"{E(collection_emoji(code))} **{config.GAMES.get(code, code)}** · {finished}/{len(rows)} sets")
        items += [divider(), ui.TextDisplay("\n".join(lines))]
        close = sorted((p for p in progress if not p["completed_at"] and p["have"]),
                       key=lambda p: p["have"] / len(p["items"]), reverse=True)[:3]
        if close:
            near = [f"{E('set_piece')} {ST.full_name(p)} {progress_bar(p['have'], len(p['items']), 6)} {p['have']}/{len(p['items'])}"
                    for p in close]
            items += [divider(), ui.TextDisplay("**Closest to done**\n" + "\n".join(near))]
    items.append(ui.TextDisplay("-# Own every item of a set to complete it once. Bronze +1, Silver +2, Gold +3, "
                                "Diamond +5 chests, +1 for sets with 8 or more items."))
    return Card(*items, color=0xFFD60A)


class SetPicker(ui.ActionRow):
    def __init__(self, owner_id: int, member: discord.abc.User):
        super().__init__()
        self.owner_id, self.member = owner_id, member
        games = list(dict.fromkeys(s["game"] for s in ST.all_sets()))
        self.pick.options = [discord.SelectOption(label=config.GAMES.get(g, g), value=g, emoji=E(collection_emoji(g)))
                             for g in games]

    @ui.select(placeholder="Open a game's sets", options=[discord.SelectOption(label="-")])
    async def pick(self, interaction: discord.Interaction, select: ui.Select) -> None:
        if interaction.user.id != self.owner_id:
            return await reply_error(interaction, "Use `/chest sets` to see your own sets.")
        progress = await ST.progress(interaction.client.db, self.member.id)
        card = sets_overview(self.member, progress, select.values[0])
        card.children[0].add_item(SetPicker(self.owner_id, self.member))
        await interaction.response.edit_message(view=card, allowed_mentions=discord.AllowedMentions.none())


class CrewPicker(ui.ActionRow):
    def __init__(self, crews: list[dict], selected: str):
        super().__init__()
        self.pick.options = [discord.SelectOption(label=s["name"], value=s["id"], default=s["id"] == selected,
                             description=f"{s['have']}/{len(s['items'])} owned", emoji=icon(s["items"][-1])) for s in crews]

    @ui.select(placeholder="Choose a crew", options=[discord.SelectOption(label="-")])
    async def pick(self, interaction: discord.Interaction, select: ui.Select) -> None:
        await interaction.response.defer()
        card, file = await album_card(interaction.client.db, interaction.user.id, select.values[0])
        await interaction.edit_original_response(view=card, attachments=[file])


async def album_card(db, user_id: int, selected: str | None = None):
    crews = [s for s in await ST.progress(db, user_id) if s["game"] == "Starbound"]
    crew = next((s for s in crews if s["id"] == selected), None)
    if not crew:
        crew = max(crews, key=lambda s: (not s["completed_at"], s["have"]))
    total = sum(len(s["items"]) for s in crews)
    owned = sum(s["have"] for s in crews)
    lines = []
    for key, have in zip(crew["items"], crew["owned"]):
        item = K.catalog()[key]
        mark = E("set_done" if have else "set_lock")
        lines.append(f"{mark} {icon(key)} **{item['name']}** · {K.RARITIES[item['rarity']][0]}")
    reward = "Reward claimed" if crew["completed_at"] else f"+{crew['reward']} chests on first completion"
    image = await asyncio.to_thread(ST.album_strip, crew["id"])
    file = discord.File(io.BytesIO(image), filename=crew["id"] + ".png")
    card = Card(ui.TextDisplay(f"## {E('set_book')} Starbound · {owned}/{total}\n{progress_bar(owned, total, 10)}"),
                gallery(file.filename), ui.TextDisplay(f"### {crew['name']} · {crew['have']}/5\n" + "\n".join(lines)),
                ui.TextDisplay(f"-# {reward} · Locked portraits are previews."),
                CrewPicker(crews, crew["id"]), color=crew["color"])
    card.timeout = 600
    return card, file


async def collection_card(db, member: discord.abc.User) -> tuple[Card, list[discord.File]]:
    items = await K.owned(db, member.id)
    state = await K.status(db, member.id)
    catalog = K.catalog()
    total = len(catalog)
    have = {i["id"] for i in items}
    counts = await K.copies(db)
    worth = sum(K.value_of(i["id"], counts) * i["count"] for i in items)
    rows = []
    for rarity in reversed(K.ORDER):
        pool = [i for i in catalog.values() if i["rarity"] == rarity]
        got = sum(1 for i in pool if i["id"] in have)
        rows.append(f"{progress_bar(got, len(pool), 6)} **{K.RARITIES[rarity][0]}** {got}/{len(pool)}")
    body: list[ui.Item] = [
        ui.TextDisplay(f"### {E('trophy')} {member.display_name}'s collection\n"
                       f"{progress_bar(len(have), total, 12)}  **{len(have)}** / {total} items · worth {E('cv_gem')} **{worth:,}**"),
        divider(),
        ui.TextDisplay("\n".join(rows)),
    ]
    finished = len(await ST.done(db, member.id))
    body.append(ui.TextDisplay(f"{E('set_book')} **{finished}** / {len(ST.all_sets())} sets complete · `/chest sets`"))
    unlocked = await K.secret_unlocked(db, member.id)
    title = "Astra · Keeper of the Vault" if unlocked else "Secret character · Undiscovered"
    body.append(ui.TextDisplay(f"{E('mx_sparkles')} **{title}** · `/chest secret`"))
    files = []
    featured = next((i for i in items if i["id"] == state["favorite"]), None)
    if featured:
        body.insert(1, ui.TextDisplay(f"{E('star')} **Favorite** · {icon(featured['id'])} {featured['name']}"))
        if file := item_file(featured["id"]):
            files.append(file)
            body.insert(2, gallery(file.filename))
    body.append(ui.TextDisplay("-# Browse Starbound with `/chest album` · Pin an item with `/chest favorite`"))
    if items:
        best = items[:5]
        strip = ui.TextDisplay("")
        body += [divider(), strip, divider(), ui.TextDisplay("**Best pulls**\n" + "\n".join(
            f"{icon(i['id'])} **{i['name']}** · {K.RARITIES[i['rarity']][0]}"
            + (f" ×{i['count']}" if i["count"] > 1 else "") + f" · {E('cv_gem')} {K.value_of(i['id'], counts):,}" for i in best))]
        if not featured and (file := item_file(best[0]["id"])):
            files.append(file)
            body.append(gallery(file.filename))
    body.append(ui.TextDisplay(f"-# {state['opened']} opened · {state['available']} ready · "
                               f"next chest in {state['next_in']} message{'s' if state['next_in'] != 1 else ''}\n"
                               f"-# {pity_line(await K.pity(db, member.id))}"))
    color = K.RARITIES[items[0]["rarity"]][1] if items else config.BRAND_COLOR
    card = Card(*body, color=color)
    if items:
        remaining = 4000 - sum(len(part.content.encode("utf-16-le")) // 2 for part in body if isinstance(part, ui.TextDisplay))
        icons = []
        for item in items[:40]:
            emoji = icon(item["id"])
            size = len(emoji.encode("utf-16-le")) // 2 + bool(icons)
            if size > remaining:
                break
            icons.append(emoji)
            remaining -= size
        strip.content = " ".join(icons)
    return card, files


class GiftConfirm(ui.View):
    def __init__(self, cog: "Chest", me: discord.Member, user: discord.Member, item_id: str, amount: int):
        super().__init__(timeout=60)
        self.cog, self.me, self.user, self.item_id, self.amount = cog, me, user, item_id, amount
        self.used = False
        self.confirm.emoji = E("cv_gift")
        self.cancel.emoji = E("cv_decline")

    @ui.button(label="Give it", style=discord.ButtonStyle.success, emoji="🎁")
    async def confirm(self, interaction: discord.Interaction, button: ui.Button) -> None:
        if self.used:
            return await interaction.response.defer()
        self.used = True
        self.stop()
        await self.cog.send_gift(interaction, self.me, self.user, self.item_id, self.amount)

    @ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: ui.Button) -> None:
        self.stop()
        await interaction.response.edit_message(content="Cancelled.", view=None)


class Chest(commands.Cog):
    chest = app_commands.Group(name="chest", description="Chests you earn by chatting", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.opening: set[int] = set()
        self.armed: set[int] = set()
        self.last_counted: dict[int, float] = {}

    async def cog_load(self) -> None:
        if getattr(self.bot.db, "pool", None) is not None:
            await K.setup(self.bot.db)
            await ST.setup(self.bot.db)
        else:
            asyncio.get_running_loop().create_task(self._setup_later())

    async def _setup_later(self) -> None:
        await self.bot.wait_until_ready()
        await K.setup(self.bot.db)
        await ST.setup(self.bot.db)

    async def _blocked(self, interaction: discord.Interaction) -> bool:
        if config.CHEST_ENABLED or is_admin(interaction.user) or in_test(interaction):
            return False
        await reply_error(interaction, "Chests are turned off right now.")
        return True

    @chest.command(name="open", description="Open your chests")
    @app_commands.describe(amount="How many chests to open at once")
    @chest_channel()
    async def open(self, interaction: discord.Interaction, amount: app_commands.Range[int, 1, MAX_OPEN] = 1) -> None:
        if await self._blocked(interaction):
            return
        user = interaction.user
        if user.id in self.opening:
            return await reply_error(interaction, "You're already opening a chest.")
        self.opening.add(user.id)
        try:
            intro = discord.File(K.ROOT / "charging.gif")
            await interaction.response.send_message(view=opening_card(user, intro, amount), file=intro,
                                                    allowed_mentions=discord.AllowedMentions.none())
            await self._prepare_opening(interaction, amount)
        finally:
            self.opening.discard(user.id)

    async def _prepare_opening(self, interaction: discord.Interaction, amount: int) -> None:
        user = interaction.user
        db = self.bot.db
        armed = user.id in self.armed
        taken = 0
        while taken < amount and await K.take_chest(db, user.id):
            taken += 1
        astra = await K.roll_astra(db, user.id, taken)
        if armed and taken < amount:
            taken += 1
        if not taken:
            state = await K.status(db, user.id)
            try:
                await interaction.delete_original_response()
            except discord.HTTPException:
                pass
            return await reply_view(interaction, notice(
                f"### {E('clock')} No chest yet\nYou get one {earn_hint()}.\n"
                f"{progress_bar(state['msgs'], state['every'])}  **{state['msgs']}** / {state['every']} messages", config.BRAND_COLOR))
        if armed:
            self.armed.discard(user.id)
            await db.execute("INSERT INTO chest_state (user_id) VALUES (?) ON CONFLICT (user_id) DO NOTHING", user.id)
        rolls = [await K.roll_for(db, user.id, floor="mythic" if armed and i == 0 else None) for i in range(taken)]
        if taken == 1:
            return await self._open(interaction, *rolls[0], astra)
        await self._open_many(interaction, rolls, astra)

    async def _open_many(self, interaction: discord.Interaction, rolls: list[tuple[str, str]], astra: bool) -> None:
        user = interaction.user
        db = self.bot.db
        results = [await K.grant(db, user.id, kind, key) for kind, key in rolls]
        results.sort(key=rank, reverse=True)
        best = results[0]
        anim = opening_file(tier_of(best)) or chest_file("closed")
        await interaction.edit_original_response(view=opening_card(user, anim, len(results)), attachments=[anim] if anim else [])
        await asyncio.sleep(3.2)
        mythics = [r["key"] for r in results if tier_of(r) == "mythic"]
        if mythics:
            await interaction.edit_original_response(view=mythic_warning(user), attachments=[])
            await asyncio.sleep(2.2)
        unique = len(await K.owned(db, user.id))
        left = (await K.status(db, user.id))["available"]
        reward = item_file(best["key"] if best["kind"] == "item" else f"perk_{best['key']}")
        card = multi_card(user, results, unique, left, reward, await K.pity(db, user.id))
        files = [reward] if reward else []
        if astra:
            add_secret(card, files)
        await interaction.edit_original_response(view=card, attachments=files)
        for key in dict.fromkeys(mythics):
            await self._celebrate(interaction, key, await K.owners(db, key))
        self.bot.dispatch("chest_opened", user.id, len(rolls))
        await check_sets(self.bot, interaction.channel, user)

    @app_commands.command(name="mythic", description="Your next /chest open is a Mythic")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    async def mythic(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != config.CHEST_OWNER_ID:
            return await reply_error(interaction, "Only the server owner can use this.")
        self.armed.add(interaction.user.id)
        await self.bot.db.audit(interaction.user.id, "chest.mythic", f"<@{interaction.user.id}>", {})
        await interaction.response.send_message(f"{E('mx_mythic')} Ready. Your next `/chest open` is a Mythic.", ephemeral=True)

    async def _open(self, interaction: discord.Interaction, kind: str, key: str, astra: bool) -> None:
        user = interaction.user
        db = self.bot.db
        result = await K.grant(db, user.id, kind, key)
        tier = K.catalog()[key]["rarity"] if kind == "item" else "perk"
        anim = opening_file(tier) or chest_file("closed")
        await interaction.edit_original_response(view=opening_card(user, anim), attachments=[anim] if anim else [])
        await asyncio.sleep(3.2)
        unique = len(await K.owned(db, user.id))
        left = (await K.status(db, user.id))["available"]
        reward = item_file(key if kind == "item" else f"perk_{key}")
        if tier == "mythic":
            await interaction.edit_original_response(view=mythic_warning(user), attachments=[])
            await asyncio.sleep(2.2)
            owners = await K.owners(db, key)
            card = mythic_card(user, result, unique, left, reward, owners)
        else:
            card = reveal_card(user, result, unique, left, reward, await K.pity(db, user.id))
        files = [reward] if reward else []
        if astra:
            add_secret(card, files)
        await interaction.edit_original_response(view=card, attachments=files)
        if tier == "mythic":
            await self._celebrate(interaction, key, owners)
        self.bot.dispatch("chest_opened", user.id, 1)
        await check_sets(self.bot, interaction.channel, user)

    async def _celebrate(self, interaction: discord.Interaction, key: str, owners: int) -> None:
        try:
            message = await interaction.original_response()
            for emoji in ("mx_mythic", "mx_fire", "mx_crown", "mx_wow", "mx_scream"):
                await message.add_reaction(E(emoji))
        except discord.HTTPException:
            message = None
        if in_test(interaction) or not config.CHEST_EARN_CHANNEL_ID or config.CHEST_EARN_CHANNEL_ID == interaction.channel_id:
            return
        channel = self.bot.get_channel(config.CHEST_EARN_CHANNEL_ID)
        if channel is None:
            return
        item = K.catalog()[key]
        file = item_file(key)
        first = "the **first** on the server to find it" if owners == 1 else f"only **{owners}** people have it"
        body: list[ui.Item] = [ui.TextDisplay(f"## {E('mx_galaxy')} MYTHIC PULL {E('mx_galaxy')}\n{interaction.user.mention} just pulled "
                                              f"{icon(key)} **{item['name']}**, {first}.")]
        if file:
            body.append(gallery(file.filename))
        body.append(ui.TextDisplay(f"-# {MYTHIC_ODDS} · " + (f"[see the pull]({message.jump_url})" if message else
                                                                f"open yours in <#{interaction.channel_id}>")))
        try:
            await channel.send(view=Card(*body, color=K.RARITIES["mythic"][1]), files=[file] if file else [],
                               allowed_mentions=discord.AllowedMentions(users=[interaction.user]))
        except discord.HTTPException:
            log.exception("Mythic announcement failed")

    @chest.command(name="secret", description="View your secret companion and chest drop chance")
    @chest_channel()
    async def secret(self, interaction: discord.Interaction) -> None:
        if await self._blocked(interaction):
            return
        await interaction.response.defer()
        db, user = self.bot.db, interaction.user
        if await K.secret_unlocked(db, user.id):
            file = discord.File(K.ROOT / "astra.gif")
            card = Card(ui.TextDisplay(f"## {E('mx_sparkles')} Astra · Keeper of the Vault"),
                        gallery(file.filename),
                        ui.TextDisplay(f"**{user.display_name}** has Astra in their collection.\n"
                                       "-# Permanent companion · Bound to your collection · Cannot be traded"),
                        color=0x65FFE4)
            await interaction.edit_original_response(view=card, attachments=[file], allowed_mentions=discord.AllowedMentions.none())
            return
        card = Card(ui.TextDisplay(f"## {E('set_lock')} Secret companion\n"
                                   f"Each chest you open with `/chest open` has a **{K.ASTRA_CHANCE:.1%}** chance "
                                   "to drop Astra alongside your regular reward. Each chest in a batch counts separately. "
                                   "Once you find Astra, she stays in your collection."), color=0x7851DC)
        await interaction.edit_original_response(view=card, allowed_mentions=discord.AllowedMentions.none())

    @chest.command(name="collection", description="See the items you collected")
    @app_commands.describe(user="Whose collection to show")
    @chest_channel()
    async def collection(self, interaction: discord.Interaction, user: discord.Member | None = None) -> None:
        if await self._blocked(interaction):
            return
        await interaction.response.defer()
        card, files = await collection_card(self.bot.db, user or interaction.user)
        await interaction.edit_original_response(view=card, attachments=files, allowed_mentions=discord.AllowedMentions.none())

    @chest.command(name="album", description="Browse your Starbound crews and see who is missing")
    @chest_channel()
    async def album(self, interaction: discord.Interaction) -> None:
        if await self._blocked(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        card, file = await album_card(self.bot.db, interaction.user.id)
        await interaction.edit_original_response(view=card, attachments=[file])

    @chest.command(name="favorite", description="Pin an owned item to your collection or leave blank to unpin")
    @app_commands.describe(item="Choose an owned item. Leave blank to clear your favorite.")
    @chest_channel()
    async def favorite(self, interaction: discord.Interaction, item: str | None = None) -> None:
        if await self._blocked(interaction):
            return
        if not await K.favorite(self.bot.db, interaction.user.id, item):
            return await reply_error(interaction, "Pick an item you own from the suggestions.")
        if item is None:
            return await reply_success(interaction, "Favorite cleared.")
        await reply_success(interaction, f"{icon(item)} **{K.catalog()[item]['name']}** is now featured in your collection.")

    @chest.command(name="item", description="Show off one of your items")
    @app_commands.describe(item="One of your items")
    @chest_channel()
    async def item(self, interaction: discord.Interaction, item: str) -> None:
        if await self._blocked(interaction):
            return
        mine = {i["id"]: i for i in await K.owned(self.bot.db, interaction.user.id)}
        found = mine.get(item) or next((i for i in mine.values() if i["name"].lower() == item.lower()), None)
        if found is None:
            return await reply_error(interaction, "You don't have that item yet.")
        rarity = found["rarity"]
        file = item_file(found["id"])
        body: list[ui.Item] = [ui.TextDisplay(f"# {icon(found['id'])} {found['name']}\n### {label(rarity)}" + (f" · ×{found['count']}" if found["count"] > 1 else ""))]
        if file:
            body.append(gallery(file.filename))
        game = f" · {config.GAMES.get(found['game'], found['game'])}" if found.get("game") else ""
        counts = await K.copies(self.bot.db)
        body.append(ui.TextDisplay(f"{E('cv_gem')} Value **{K.value_of(found['id'], counts):,}** · "
                                   f"{counts.get(found['id'], 0)} on the server"))
        body.append(ui.TextDisplay(f"-# {interaction.user.display_name}'s item{game} · found <t:{found['first_at']}:D>"))
        await interaction.response.send_message(view=Card(*body, color=K.RARITIES[rarity][1]), files=[file] if file else [])

    @favorite.autocomplete("item")
    @item.autocomplete("item")
    async def item_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        mine = await K.owned(self.bot.db, interaction.user.id)
        current = current.lower()
        return [app_commands.Choice(name=f"{i['name']} · {K.RARITIES[i['rarity']][0]}", value=i["id"])
                for i in mine if current in i["name"].lower()][:25]

    @chest.command(name="value", description="What an item is worth right now")
    @app_commands.describe(item="Any item")
    async def value(self, interaction: discord.Interaction, item: str) -> None:
        catalog = K.catalog()
        found = catalog.get(item) or next((i for i in catalog.values() if i["name"].lower() == item.lower()), None)
        if found is None:
            return await reply_error(interaction, "I don't know that item.")
        db = self.bot.db
        counts = await K.copies(db, fresh=True)
        value = K.value_of(found["id"], counts)
        rarity = found["rarity"]
        copies = counts.get(found["id"], 0)
        base = K.BASE_VALUE[rarity]
        trend = "rarer than usual, worth more" if value > base * 1.15 else "very common, worth a bit less" if value < base * 0.95 else "about normal"
        file = item_file(found["id"])
        game = f" · {config.GAMES.get(found['game'], found['game'])}" if found.get("game") else ""
        body: list[ui.Item] = [ui.TextDisplay(f"# {icon(found['id'])} {found['name']}\n### {label(rarity)}{game}")]
        if file:
            body.append(gallery(file.filename))
        owners = await K.owners(db, found["id"]) if copies else 0
        body += [
            ui.TextDisplay(f"## {E('cv_gem')} {value:,}\n"
                           + (f"**{copies}** on the server, owned by **{owners}** member{'s' if owners != 1 else ''} · {trend}"
                              if copies else "Nobody has found this one yet.")),
            ui.TextDisplay(f"-# Value = rarity ({label(rarity).title()} starts at {base:,}) × how rare it is on the server. "
                           f"The fewer copies exist, the more it's worth."),
        ]
        await interaction.response.send_message(view=Card(*body, color=K.RARITIES[rarity][1]), files=[file] if file else [], ephemeral=True)

    @value.autocomplete("item")
    async def value_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        current = current.lower()
        hits = [i for i in K.catalog().values() if current in i["name"].lower()]
        hits.sort(key=lambda i: (-K.ORDER.index(i["rarity"]), i["name"]))
        return [app_commands.Choice(name=f"{i['name']} · {K.RARITIES[i['rarity']][0]}", value=i["id"]) for i in hits[:25]]

    @chest.command(name="dupes", description="Your duplicate items, ready to trade")
    @app_commands.describe(user="Whose duplicates to show")
    async def dupes(self, interaction: discord.Interaction, user: discord.Member | None = None) -> None:
        member = user or interaction.user
        rows = [i for i in await K.owned(self.bot.db, member.id) if i["count"] > 1]
        if not rows:
            return await reply_view(interaction, notice(f"{E('cv_trade')} {member.display_name} has no duplicates yet."))
        counts = await K.copies(self.bot.db)
        spare = sum(K.value_of(i["id"], counts) * (i["count"] - 1) for i in rows)
        lines = [f"{icon(i['id'])} **{i['name']}** ×{i['count']} · {label(i['rarity'])} · {E('cv_gem')} {K.value_of(i['id'], counts):,} each"
                 for i in rows[:30]]
        more = f"\n-# and {len(rows) - 30} more" if len(rows) > 30 else ""
        await reply_view(interaction, Card(
            ui.TextDisplay(f"### {E('cv_trade')} {member.display_name}'s duplicates\n"
                           f"{len(rows)} items · spare copies worth {E('cv_gem')} **{spare:,}**"),
            divider(), ui.TextDisplay("\n".join(lines) + more),
            ui.TextDisplay("-# trade them with `/trade start`"), color=K.RARITIES[rows[0]["rarity"]][1]))

    @chest.command(name="gift", description="Give one of your items to someone")
    @app_commands.describe(user="Who gets it", item="One of your items", amount="How many copies")
    @chest_channel()
    async def gift(self, interaction: discord.Interaction, user: discord.Member, item: str,
                   amount: app_commands.Range[int, 1, 10] = 1) -> None:
        if await self._blocked(interaction):
            return
        me = interaction.user
        if user.id == me.id or user.bot:
            return await reply_error(interaction, "Pick another member.")
        mine = {i["id"]: i for i in await K.owned(self.bot.db, me.id)}
        found = mine.get(item) or next((i for i in mine.values() if i["name"].lower() == item.lower()), None)
        if found is None:
            return await reply_error(interaction, "You don't have that item.")
        if found["count"] < amount:
            return await reply_error(interaction, f"You only have {found['count']} of those.")
        counts = await K.copies(self.bot.db)
        last = found["count"] == amount
        view = GiftConfirm(self, me, user, found["id"], amount)
        await interaction.response.send_message(
            f"Give {user.mention} {amount}× {icon(found['id'])} **{found['name']}** "
            f"({E('cv_gem')} {K.value_of(found['id'], counts) * amount:,})?" + (f"\n{E('mx_warning')} That's your last one." if last else ""),
            view=view, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @gift.autocomplete("item")
    async def gift_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        return await self.item_autocomplete(interaction, current)

    async def send_gift(self, interaction: discord.Interaction, me: discord.Member, user: discord.Member, item_id: str, amount: int) -> None:
        try:
            result = await T.execute(self.bot.db, me.id, user.id, {item_id: amount}, {}, kind="gift")
        except T.TradeError as exc:
            return await interaction.response.edit_message(content=f"{E('cross')} {exc}", view=None)
        await interaction.response.edit_message(content=f"{E('check')} Sent!", view=None)
        await self.bot.db.audit(me.id, "chest.gift", f"<@{user.id}>", {"item": item_id, "amount": amount})
        item = K.catalog()[item_id]
        file = item_file(item_id)
        new = item_id in result["new"].get(user.id, [])
        body: list[ui.Item] = [ui.TextDisplay(f"## {E('cv_gift')} Gift\n{me.mention} gave {user.mention} "
                                              f"{f'{amount}× ' if amount > 1 else ''}{icon(item_id)} **{item['name']}**"
                                              + (f" · {E('cv_new')} NEW for them" if new else ""))]
        if file:
            body.append(gallery(file.filename))
        body.append(ui.TextDisplay(f"-# {label(item['rarity'])} · {E('cv_gem')} {result['a_value']:,}"))
        try:
            await interaction.channel.send(view=Card(*body, color=K.RARITIES[item["rarity"]][1]), files=[file] if file else [],
                                           allowed_mentions=discord.AllowedMentions(users=[user]))
        except discord.HTTPException:
            log.exception("Posting gift failed")
        await check_sets(self.bot, interaction.channel, user)

    @chest.command(name="sets", description="Collection sets: finish one for bonus chests")
    @app_commands.describe(user="Whose sets to show", game="Jump straight to one game")
    @app_commands.choices(game=[app_commands.Choice(name=name, value=code) for code, name in
                                {**config.GAMES, "Midnight": "Midnight", "Starbound": "Starbound"}.items()])
    @chest_channel()
    async def sets(self, interaction: discord.Interaction, user: discord.Member | None = None,
                   game: app_commands.Choice[str] | None = None) -> None:
        if await self._blocked(interaction):
            return
        member = user or interaction.user
        progress = await ST.progress(self.bot.db, member.id)
        code = game.value if game and any(p["game"] == game.value for p in progress) else None
        card = sets_overview(member, progress, code)
        card.children[0].add_item(SetPicker(interaction.user.id, member))
        await interaction.response.send_message(view=card, allowed_mentions=discord.AllowedMentions.none())

    @chest.command(name="set", description="One set in detail: what you have and what's missing")
    @app_commands.describe(name="The set", user="Whose progress to show")
    @chest_channel()
    async def set_detail(self, interaction: discord.Interaction, name: str, user: discord.Member | None = None) -> None:
        if await self._blocked(interaction):
            return
        s = ST.by_id(name) or next((x for x in ST.all_sets() if x["name"].lower() == name.lower()), None)
        if s is None:
            return await reply_error(interaction, "That set doesn't exist. Pick one from the list.")
        member = user or interaction.user
        have = await ST.owned_ids(self.bot.db, member.id)
        finished = (await ST.done(self.bot.db, member.id)).get(s["id"])
        counts = await K.copies(self.bot.db)
        lines = []
        for item_id in s["items"]:
            item = K.catalog()[item_id]
            mark = E("set_done") if item_id in have else E("set_lock")
            lines.append(f"{mark} {icon(item_id)} **{item['name']}** · {K.RARITIES[item['rarity']][0]} · "
                         f"{E('cv_gem')} {K.value_of(item_id, counts):,}")
        got = sum(1 for i in s["items"] if i in have)
        if finished:
            status = f"{E('set_medal')} Completed <t:{finished}:D>"
        else:
            status = f"{progress_bar(got, len(s['items']), 10)}  **{got}** / {len(s['items'])} · reward **+{s['reward']}** chests"
        game = config.GAMES.get(s["game"], s["game"])
        body = [ui.TextDisplay(f"### {E(collection_emoji(s['game']))} {s['name']}\n-# {s['tier']} set · {game}"),
                ui.TextDisplay(status), divider(), ui.TextDisplay("\n".join(lines)),
                ui.TextDisplay(f"-# {member.display_name}'s progress · missing items can be traded with `/trade`")]
        await interaction.response.send_message(view=Card(*body, color=s["color"]), allowed_mentions=discord.AllowedMentions.none())

    @set_detail.autocomplete("name")
    async def set_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        current = current.lower()
        return [app_commands.Choice(name=f"{ST.full_name(s)} · {s['tier']}"[:100], value=s["id"])
                for s in ST.all_sets() if current in ST.full_name(s).lower()][:25]

    @chest.command(name="top", description="Who collected the most items")
    @chest_channel()
    async def top(self, interaction: discord.Interaction) -> None:
        if await self._blocked(interaction):
            return
        rows = await K.top(self.bot.db, 10)
        total = len(K.catalog())
        if not rows:
            return await reply_view(interaction, notice(f"{E('trophy')} Nobody opened a chest yet."))
        marks = [E("wg_crown"), E("wg_second"), E("wg_third")]
        lines = [f"{marks[i] if i < 3 else f'`{i + 1}.`'} <@{r['user_id']}> · **{r['unique_items']}** / {total}"
                 for i, r in enumerate(rows)]
        await interaction.response.send_message(view=Card(ui.TextDisplay(f"### {E('trophy')} Top collectors"), divider(),
                                                          ui.TextDisplay("\n".join(lines)), footer()),
                                                allowed_mentions=discord.AllowedMentions.none())

    @chest.command(name="give", description="Give someone bonus chests")
    @app_commands.describe(user="Who gets them", amount="How many chests")
    async def give(self, interaction: discord.Interaction, user: discord.Member, amount: app_commands.Range[int, 1, 50] = 1) -> None:
        if not is_chest_owner(interaction.user):
            return await reply_error(interaction, "Only the community owners can give chests.")
        db = self.bot.db
        await db.execute("INSERT INTO chest_state (user_id, bonus) VALUES (?, ?) "
                         "ON CONFLICT (user_id) DO UPDATE SET bonus = chest_state.bonus + EXCLUDED.bonus", user.id, amount)
        await db.audit(interaction.user.id, "chest.give", f"<@{user.id}>", {"amount": amount})
        await reply_success(interaction, f"Gave {user.mention} {amount} chest{'s' if amount != 1 else ''}.")

    @chest.command(name="everyone", description="Give every member of the server chests")
    @app_commands.describe(amount="Chests per member")
    async def everyone(self, interaction: discord.Interaction, amount: app_commands.Range[int, 1, 10] = 1) -> None:
        if not is_chest_owner(interaction.user):
            return await reply_error(interaction, "Only the community owners can give chests.")
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        if not guild.chunked:
            await guild.chunk()
        ids = [m.id for m in guild.members if not m.bot]
        db = self.bot.db
        await db.execute("INSERT INTO chest_state (user_id, bonus) SELECT u, ? FROM unnest(?::bigint[]) AS u "
                         "ON CONFLICT (user_id) DO UPDATE SET bonus = chest_state.bonus + EXCLUDED.bonus", amount, ids)
        await db.audit(interaction.user.id, "chest.everyone", guild.name, {"amount": amount, "members": len(ids)})
        await reply_success(interaction, f"Gave **{len(ids)}** members {amount} chest{'s' if amount != 1 else ''} each.")

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if not config.CHEST_ENABLED or not config.CHEST_EARN_CHANNEL_ID or message.channel.id != config.CHEST_EARN_CHANNEL_ID:
            return
        if message.author.bot or message.guild is None or len(message.content.strip()) < MIN_LENGTH:
            return
        t = asyncio.get_running_loop().time()
        if t - self.last_counted.get(message.author.id, 0) < GAP:
            return
        self.last_counted[message.author.id] = t
        try:
            if await K.count_message(self.bot.db, message.author.id):
                await message.add_reaction("🎁")
        except discord.HTTPException:
            pass
        except Exception:
            log.exception("Counting chest message failed")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Chest(bot))
