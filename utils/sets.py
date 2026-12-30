import io
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import config
from database import now
from utils import chest as K

SCHEMA = """
CREATE TABLE IF NOT EXISTS chest_sets (
    user_id BIGINT NOT NULL,
    set_id TEXT NOT NULL,
    completed_at BIGINT NOT NULL,
    PRIMARY KEY (user_id, set_id)
);
"""

CURATED = [
    ("aether_guardians", "Vault Guardians", "Midnight", ["Solara", "Vesper", "Nivalis"]),
    ("bf_starter_fruits", "Starter Fruits", "BF", ["Rocket Fruit", "Spin Fruit", "Blade Fruit", "Spring Fruit", "Bomb Fruit",
                                                   "Smoke Fruit", "Spike Fruit", "Chop Fruit", "Kilo Fruit"]),
    ("bf_elements", "Elemental Fruits", "BF", ["Flame Fruit", "Ice Fruit", "Sand Fruit", "Dark Fruit", "Light Fruit",
                                                "Magma Fruit", "Lightning Fruit", "Blizzard Fruit"]),
    ("bf_beasts", "Beast Fruits", "BF", ["Eagle Fruit", "Falcon Fruit", "Phoenix Fruit", "Leopard Fruit", "T-Rex Fruit",
                                          "Mammoth Fruit", "Tiger Fruit"]),
    ("bf_sea_swords", "Sea Swords", "BF", ["Rengoku", "Saber", "Yama", "Tushita", "Shizu", "Midnight Blade"]),
    ("bf_cursed_blades", "Cursed Blades", "BF", ["Cursed Dual Katana", "True Triple Katana", "Hallow Scythe", "Dragonheart",
                                                 "Dark Blade", "Triple Dark Blade"]),
    ("bf_mythicals", "Mythical Fruits", "BF", ["Kitsune Fruit", "Dragon Fruit", "Yeti Fruit", "Soul Fruit"]),
    ("aotr_families", "The Families", "AOTR", ["Braus Family", "Arlert Family", "Zoe Family", "Finger Family",
                                               "Leonhart Family", "Braun Family", "Galliard Family", "Reiss Family"]),
    ("aotr_serums", "Titan Serums", "AOTR", ["Attack Serum", "Armored Serum", "Female Serum", "Colossal Serum"]),
    ("aotr_shifters", "The Shifters", "AOTR", ["Attack Titan", "Colossal Titan", "Warhammer Titan", "Beast Titan",
                                               "Armored Titan", "Female Titan"]),
    ("ps2_breathing", "Breathing Katanas", "PS2", ["Water Katana", "Wind Katana", "Flame Katana", "Lightning Katana",
                                                   "Mist Katana", "Snow Katana"]),
    ("ps2_hashira_blades", "Hashira Blades", "PS2", ["Insect Katana", "Sound Katanas", "Love Katana", "Beast Katanas",
                                                     "Giyu's Water Katana"]),
    ("ps2_hashira_demons", "Hashira & Demons", "PS2", ["Sanemi", "Giyu", "Rengoku", "Akeza", "Enme"]),
]
BANDS = [("starter", "Starter", ("common", "uncommon")), ("elite", "Elite", ("rare", "epic")),
         ("legends", "Legends", ("legendary",)), ("mythics", "Mythics", ("mythic",))]
BAND_SIZE = 6
TIERS = {
    "common": ("Bronze", 0xCD7F32, 1), "uncommon": ("Bronze", 0xCD7F32, 1),
    "rare": ("Silver", 0xC0C7D6, 2), "epic": ("Silver", 0xC0C7D6, 2),
    "legendary": ("Gold", 0xFFD60A, 3), "mythic": ("Diamond", 0x64D2FF, 5),
}


async def setup(db) -> None:
    await db.execute(SCHEMA)


def _make(set_id: str, name: str, game: str, ids: list[str]) -> dict | None:
    if len(ids) < 3:
        return None
    catalog = K.catalog()
    top = max((catalog[i]["rarity"] for i in ids), key=K.ORDER.index)
    tier, color, chests = TIERS[top]
    if len(ids) >= 8:
        chests += 1
    ids = sorted(ids, key=lambda i: (K.ORDER.index(catalog[i]["rarity"]), catalog[i]["name"]))
    return {"id": set_id, "name": name, "game": game, "items": ids, "rarity": top, "tier": tier, "color": color, "reward": chests}


@lru_cache(maxsize=1)
def all_sets() -> tuple[dict, ...]:
    catalog = K.catalog()
    by_name = {(i["game"], i["name"].lower()): i["id"] for i in catalog.values()}
    out, curated_games = [], set()
    for set_id, name, game, names in CURATED:
        ids = [by_name[(game, n.lower())] for n in names if (game, n.lower()) in by_name]
        if made := _make(set_id, name, game, ids):
            out.append(made)
            curated_games.add(game)
    crews = {}
    for item in catalog.values():
        if item["game"] == "Starbound":
            crews.setdefault(item["crew"], []).append(item["id"])
    for crew, ids in crews.items():
        if made := _make("sb_" + crew.lower().replace(" ", "_"), crew, "Starbound", ids):
            out.append(made)
    curated_games.add("Starbound")
    games = list(dict.fromkeys(i["game"] for i in catalog.values()))
    for game in games:
        if game in curated_games:
            continue
        for band_id, label, rarities in BANDS:
            pool = [i for i in catalog.values() if i["game"] == game and i["rarity"] in rarities]
            pool.sort(key=lambda i: -K.ORDER.index(i["rarity"]))
            if made := _make(f"{game.lower()}_{band_id}", label, game, [i["id"] for i in pool[:BAND_SIZE]]):
                out.append(made)
    order = {code: n for n, code in enumerate(config.GAMES)}
    out.sort(key=lambda s: (order.get(s["game"], 99), K.ORDER.index(s["rarity"]), s["name"]))
    return tuple(out)


def by_id(set_id: str) -> dict | None:
    return next((s for s in all_sets() if s["id"] == set_id), None)


def full_name(s: dict) -> str:
    return f"{config.GAMES.get(s['game'], s['game'])} · {s['name']}"


async def owned_ids(db, user_id: int) -> set[str]:
    return {r["item_id"] for r in await db.fetch_all("SELECT item_id FROM chest_items WHERE user_id = ? AND count > 0", user_id)}


async def done(db, user_id: int) -> dict[str, int]:
    rows = await db.fetch_all("SELECT set_id, completed_at FROM chest_sets WHERE user_id = ?", user_id)
    return {r["set_id"]: r["completed_at"] for r in rows}


async def progress(db, user_id: int) -> list[dict]:
    have, finished = await owned_ids(db, user_id), await done(db, user_id)
    return [{**s, "have": sum(1 for i in s["items"] if i in have), "owned": [i in have for i in s["items"]],
             "completed_at": finished.get(s["id"])} for s in all_sets()]


async def check(db, user_id: int) -> list[dict]:
    have, finished = await owned_ids(db, user_id), await done(db, user_id)
    fresh = []
    for s in all_sets():
        if s["id"] in finished or not all(i in have for i in s["items"]):
            continue
        row = await db.fetch_one("INSERT INTO chest_sets (user_id, set_id, completed_at) VALUES (?, ?, ?) "
                                 "ON CONFLICT (user_id, set_id) DO NOTHING RETURNING set_id", user_id, s["id"], now())
        if row is None:
            continue
        await db.execute("INSERT INTO chest_state (user_id, bonus) VALUES (?, ?) "
                         "ON CONFLICT (user_id) DO UPDATE SET bonus = chest_state.bonus + EXCLUDED.bonus", user_id, s["reward"])
        await db.execute("INSERT INTO chest_log (user_id, reward, rarity, created_at) VALUES (?, ?, 'set', ?)",
                         user_id, f"set:{s['id']}", now())
        fresh.append(s)
    return fresh


async def leaderboard(db, limit: int = 10) -> list:
    return await db.fetch_all("SELECT user_id, COUNT(*) AS n, MAX(completed_at) AS last FROM chest_sets "
                              "GROUP BY user_id ORDER BY n DESC, last ASC LIMIT ?", limit)



W, PAD, TILE, GAP = 1200, 56, 150, 18
INK, MUTED = (246, 245, 252), (170, 168, 192)


@lru_cache(maxsize=8)
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(config.ASSETS / "fonts" / name), size)


def _rgb(color: int) -> tuple[int, int, int]:
    return (color >> 16) & 255, (color >> 8) & 255, color & 255


@lru_cache(maxsize=16)
def album_strip(set_id: str) -> bytes:
    crew = by_id(set_id)
    canvas = Image.new("RGB", (1000, 240), (11, 12, 26))
    draw = ImageDraw.Draw(canvas)
    for index, key in enumerate(crew["items"]):
        item = K.catalog()[key]
        x = index * 200
        with Image.open(K.image(key)) as portrait:
            canvas.paste(portrait.resize((192, 192), Image.Resampling.NEAREST), (x + 4, 4))
        draw.rectangle((x + 4, 195, x + 195, 199), _rgb(K.RARITIES[item["rarity"]][1]))
        draw.text((x + 100, 220), item["name"], font=_font("Poppins-SemiBold.ttf", 22), fill=INK, anchor="mm")
    buf = io.BytesIO()
    canvas.save(buf, "PNG")
    return buf.getvalue()


@lru_cache(maxsize=256)
def _tile(item_id: str) -> Image.Image | None:
    path = K.image(item_id)
    return Image.open(path).convert("RGBA").resize((TILE, TILE), Image.LANCZOS) if path else None


def _clean(text: str) -> str:
    return "".join(c for c in text if ord(c) < 0x2000).strip() or "Player"


def complete_card(s: dict, player: str) -> bytes:
    per_row = min(len(s["items"]), 6)
    rows = -(-len(s["items"]) // per_row)
    h = 250 + rows * (TILE + GAP) + 70
    accent = _rgb(s["color"])
    canvas = Image.new("RGBA", (W, h), (11, 10, 20, 255))
    glow = Image.new("RGBA", (W, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((W // 2 - 520, -260, W // 2 + 520, 300), fill=accent + (70,))
    canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(90)))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((20, 20, W - 20, h - 20), radius=36, outline=accent + (150,), width=3)

    tier = f"{s['tier'].upper()} SET COMPLETE"
    tf = _font("Poppins-Bold.ttf", 22)
    tw = draw.textlength(tier, font=tf)
    draw.rounded_rectangle((W // 2 - tw / 2 - 22, 52, W // 2 + tw / 2 + 22, 94), radius=21, fill=accent)
    draw.text((W // 2, 73), tier, font=tf, fill=(14, 12, 22), anchor="mm")
    draw.text((W // 2, 140), s["name"], font=_font("Poppins-Bold.ttf", 54), fill=INK, anchor="mm")
    sub = f"{config.GAMES.get(s['game'], s['game'])}  ·  collected by {_clean(player)}"
    draw.text((W // 2, 194), sub, font=_font("Poppins-Medium.ttf", 22), fill=MUTED, anchor="mm")

    top = 236
    for r in range(rows):
        chunk = s["items"][r * per_row:(r + 1) * per_row]
        row_w = len(chunk) * TILE + (len(chunk) - 1) * GAP
        x = (W - row_w) // 2
        for item_id in chunk:
            if tile := _tile(item_id):
                canvas.alpha_composite(tile, (x, top + r * (TILE + GAP)))
            x += TILE + GAP
    reward = f"+{s['reward']} bonus chest{'s' if s['reward'] != 1 else ''}"
    draw.text((W // 2, h - 58), reward, font=_font("Poppins-SemiBold.ttf", 24), fill=accent, anchor="mm")
    buf = io.BytesIO()
    canvas.convert("RGB").save(buf, "PNG", optimize=True)
    return buf.getvalue()
