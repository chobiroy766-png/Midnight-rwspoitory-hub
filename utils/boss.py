import io
import math
import random
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

import config
from database import now
from utils import chest as K

SCHEMA = """
CREATE TABLE IF NOT EXISTS boss_fights (
    id BIGSERIAL PRIMARY KEY,
    boss TEXT NOT NULL,
    hp BIGINT NOT NULL,
    damage BIGINT NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active',
    started_at BIGINT NOT NULL,
    ends_at BIGINT NOT NULL,
    ended_at BIGINT,
    channel_id BIGINT,
    message_id BIGINT,
    milestone INTEGER NOT NULL DEFAULT 0,
    started_by BIGINT
);
CREATE TABLE IF NOT EXISTS boss_hits (
    fight_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    damage BIGINT NOT NULL DEFAULT 0,
    hits INTEGER NOT NULL DEFAULT 0,
    last_at BIGINT NOT NULL,
    PRIMARY KEY (fight_id, user_id)
);
CREATE TABLE IF NOT EXISTS boss_log (
    id BIGSERIAL PRIMARY KEY,
    fight_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    source TEXT NOT NULL,
    damage INTEGER NOT NULL,
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS boss_log_fight ON boss_log (fight_id, id DESC);
ALTER TABLE boss_fights ADD COLUMN IF NOT EXISTS final_by BIGINT;
CREATE INDEX IF NOT EXISTS boss_log_user ON boss_log (fight_id, user_id, source);
"""

ART = config.ASSETS / "boss"
ROSTER = {
    "colossal_titan": {"name": "Colossal Titan", "title": "The wall breaker", "game": "AOTR", "item": "aotr_colossal_titan", "color": 0xFF5A36},
    "beast_titan": {"name": "Beast Titan", "title": "Thrower of boulders", "game": "AOTR", "item": "aotr_beast_titan", "color": 0xC9883C},
    "ichiga": {"name": "Ichiga", "title": "True Release", "game": "AV", "item": "av_ichiga_true_release", "color": 0xFF7A2E},
    "gilgamesh": {"name": "Gilgamesh", "title": "King of Heroes", "game": "AV", "item": "av_gilgamesh", "color": 0xFFC83D},
    "perfect_insect": {"name": "Perfect Insect", "title": "The final form", "game": "ASTD", "item": "astd_perfect_insect", "color": 0x7DE05A},
    "metal_freezer": {"name": "Metal Freezer", "title": "Back from the dead", "game": "ASTD", "item": "astd_metal_freezer", "color": 0xB48CFF},
    "golden_king": {"name": "Golden King", "title": "Ruler of treasures", "game": "AA", "item": "aa_golden_king", "color": 0xFFD60A},
    "pirate_king": {"name": "Pirate King", "title": "Captain of the seas", "game": "AA", "item": "aa_pirate_king", "color": 0x3DA5FF},
}
DEFAULT_HP = 100_000
DEFAULT_DAYS = 7
MILESTONES = (75, 50, 25, 10)
ENRAGED_AT = 50
SOURCES = {"carry": "carry", "vouch": "vouch", "chest": "chest", "trade": "trade"}


CARRY_BASE, CARRY_PER_RUN, CARRY_MAX_RUNS = 400, 120, 15


def carry_damage(runs: int) -> int:
    return CARRY_BASE + CARRY_PER_RUN * max(1, min(int(runs or 1), CARRY_MAX_RUNS))


VOUCH_CUSTOMER, VOUCH_HELPER, FIVE_STAR_BONUS = 500, 250, 150
CHEST_DAMAGE, TRADE_DAMAGE = 60, 120
REWARD_TOP, REWARD_BIG, REWARD_ALL, REWARD_ESCAPE = 3, 2, 1, 1
BIG_SHARE = 2
ATTACK_MIN, ATTACK_MAX, ATTACK_HOURS = 80, 160, 4
CRIT_CHANCE, CRIT_MULT = 10, 3
FINAL_BLOW = 2
SETTINGS = {
    "hp": ("DEFAULT_HP", 1000, 10_000_000), "days": ("DEFAULT_DAYS", 0.1, 30),
    "chest": ("CHEST_DAMAGE", 0, 100_000), "trade": ("TRADE_DAMAGE", 0, 100_000),
    "vouch": ("VOUCH_CUSTOMER", 0, 100_000), "vouch_helper": ("VOUCH_HELPER", 0, 100_000), "five_star": ("FIVE_STAR_BONUS", 0, 100_000),
    "carry": ("CARRY_BASE", 0, 100_000), "carry_run": ("CARRY_PER_RUN", 0, 100_000),
    "reward_top": ("REWARD_TOP", 0, 50), "reward_big": ("REWARD_BIG", 0, 50), "reward_all": ("REWARD_ALL", 0, 50),
    "reward_escape": ("REWARD_ESCAPE", 0, 50), "big_share": ("BIG_SHARE", 0.1, 100),
    "attack_min": ("ATTACK_MIN", 0, 100_000), "attack_max": ("ATTACK_MAX", 0, 100_000), "attack_hours": ("ATTACK_HOURS", 0, 168),
    "crit_chance": ("CRIT_CHANCE", 0, 100), "crit_mult": ("CRIT_MULT", 1, 20), "final_blow": ("FINAL_BLOW", 0, 50),
}


async def setup(db) -> None:
    await db.execute(SCHEMA)


async def active(db):
    return await db.fetch_one("SELECT * FROM boss_fights WHERE status = 'active' ORDER BY id DESC LIMIT 1")


async def latest(db):
    return await db.fetch_one("SELECT * FROM boss_fights ORDER BY id DESC LIMIT 1")


async def fight(db, fight_id: int):
    return await db.fetch_one("SELECT * FROM boss_fights WHERE id = ?", fight_id)


async def start(db, boss: str, hp: int, days: float, channel_id: int | None, by: int | None):
    t = now()
    return await db.fetch_one(
        "INSERT INTO boss_fights (boss, hp, started_at, ends_at, channel_id, started_by) VALUES (?, ?, ?, ?, ?, ?) RETURNING *",
        boss, hp, t, t + int(days * 86400), channel_id, by)


async def set_message(db, fight_id: int, channel_id: int, message_id: int) -> None:
    await db.execute("UPDATE boss_fights SET channel_id = ?, message_id = ? WHERE id = ?", channel_id, message_id, fight_id)


async def hit(db, user_id: int, amount: int, source: str) -> dict | None:
    current = await active(db)
    if current is None or amount <= 0 or current["ends_at"] <= now():
        return None
    row = await db.fetch_one(
        "UPDATE boss_fights SET damage = LEAST(hp, damage + ?) WHERE id = ? AND status = 'active' RETURNING *", amount, current["id"])
    if row is None:
        return None
    t = now()
    await db.execute(
        "INSERT INTO boss_hits (fight_id, user_id, damage, hits, last_at) VALUES (?, ?, ?, 1, ?) ON CONFLICT (fight_id, user_id) "
        "DO UPDATE SET damage = boss_hits.damage + EXCLUDED.damage, hits = boss_hits.hits + 1, last_at = EXCLUDED.last_at",
        row["id"], user_id, amount, t)
    await db.execute("INSERT INTO boss_log (fight_id, user_id, source, damage, created_at) VALUES (?, ?, ?, ?, ?)",
                     row["id"], user_id, source, amount, t)
    defeated = None
    if row["damage"] >= row["hp"]:
        defeated = await db.fetch_one("UPDATE boss_fights SET status = 'defeated', ended_at = ?, final_by = ? WHERE id = ? "
                                      "AND status = 'active' RETURNING *", t, user_id, row["id"])
    left = hp_left_pct(row)
    reached = [m for m in MILESTONES if left <= m and m < (row["milestone"] or 101)]
    milestone = None
    if reached and not defeated:
        target = min(reached)
        claimed = await db.fetch_one("UPDATE boss_fights SET milestone = ? WHERE id = ? AND (milestone = 0 OR milestone > ?) RETURNING id",
                                     target, row["id"], target)
        milestone = target if claimed else None
    return {"fight": defeated or row, "dealt": amount, "defeated": defeated is not None, "milestone": milestone}


async def next_attack(db, fight_id: int, user_id: int) -> int:
    row = await db.fetch_one("SELECT MAX(created_at) AS t FROM boss_log WHERE fight_id = ? AND user_id = ? AND source IN ('attack', 'crit')",
                             fight_id, user_id)
    return (row["t"] + int(ATTACK_HOURS * 3600)) if row and row["t"] else 0


async def attack(db, user_id: int, rng: random.Random | None = None) -> dict:
    rng = rng or random
    current = await active(db)
    if current is None or current["ends_at"] <= now():
        return {"status": "none"}
    ready_at = await next_attack(db, current["id"], user_id)
    if ready_at > now():
        return {"status": "cooldown", "ready_at": ready_at, "fight": current}
    low, high = sorted((int(ATTACK_MIN), int(ATTACK_MAX)))
    amount = rng.randint(low, high)
    crit = rng.random() * 100 < CRIT_CHANCE
    if crit:
        amount = int(amount * CRIT_MULT)
    result = await hit(db, user_id, max(1, amount), "crit" if crit else "attack")
    if result is None:
        return {"status": "none"}
    return {**result, "status": "hit", "crit": crit, "ready_at": now() + int(ATTACK_HOURS * 3600)}


async def expire(db) -> list:
    return await db.fetch_all("UPDATE boss_fights SET status = 'escaped', ended_at = ? WHERE status = 'active' AND ends_at <= ? "
                              "RETURNING *", now(), now())


async def stop(db, fight_id: int):
    return await db.fetch_one("UPDATE boss_fights SET status = 'escaped', ended_at = ? WHERE id = ? AND status = 'active' RETURNING *",
                              now(), fight_id)


async def top(db, fight_id: int, limit: int = 5) -> list:
    return await db.fetch_all("SELECT user_id, damage, hits FROM boss_hits WHERE fight_id = ? ORDER BY damage DESC, last_at ASC LIMIT ?",
                              fight_id, limit)


async def fighters(db, fight_id: int) -> int:
    row = await db.fetch_one("SELECT COUNT(*) AS n FROM boss_hits WHERE fight_id = ?", fight_id)
    return row["n"] if row else 0


async def mine(db, fight_id: int, user_id: int) -> dict:
    row = await db.fetch_one("SELECT damage, hits FROM boss_hits WHERE fight_id = ? AND user_id = ?", fight_id, user_id)
    if not row:
        return {"damage": 0, "hits": 0, "rank": None}
    rank = await db.fetch_one("SELECT COUNT(*) + 1 AS r FROM boss_hits WHERE fight_id = ? AND damage > ?", fight_id, row["damage"])
    return {"damage": row["damage"], "hits": row["hits"], "rank": rank["r"]}


async def recent(db, fight_id: int, limit: int = 4) -> list:
    return await db.fetch_all("SELECT user_id, source, damage, created_at FROM boss_log WHERE fight_id = ? ORDER BY id DESC LIMIT ?",
                              fight_id, limit)


def hp_left_pct(f) -> float:
    return max(0.0, 100.0 * (f["hp"] - f["damage"]) / f["hp"]) if f["hp"] else 0.0


def reward_plan(f, ranking: list) -> list[dict]:
    item = ROSTER.get(f["boss"], {}).get("item")
    plan = []
    for place, r in enumerate(ranking, 1):
        if f["status"] == "defeated":
            share = r["damage"] / max(1, f["hp"])
            chests = REWARD_TOP if place <= 3 else REWARD_BIG if share * 100 >= BIG_SHARE else REWARD_ALL
            give_item = item if place <= 3 and item in K.catalog() else None
        else:
            if place > 3:
                break
            chests, give_item = REWARD_ESCAPE, None
        final = f["status"] == "defeated" and r["user_id"] == f.get("final_by")
        if final:
            chests += FINAL_BLOW
        plan.append({"user_id": r["user_id"], "damage": r["damage"], "place": place, "chests": chests, "item": give_item, "final": final})
    return plan


async def pay(db, plan: list[dict]) -> None:
    for p in plan:
        await db.execute("INSERT INTO chest_state (user_id, bonus) VALUES (?, ?) "
                         "ON CONFLICT (user_id) DO UPDATE SET bonus = chest_state.bonus + EXCLUDED.bonus", p["user_id"], p["chests"])
        if p["item"]:
            await K.grant(db, p["user_id"], "item", p["item"])


async def everyone(db, fight_id: int) -> list:
    return await db.fetch_all("SELECT user_id, damage FROM boss_hits WHERE fight_id = ? ORDER BY damage DESC", fight_id)


W, H = 1400, 660
GW, GH = 900, 424
INK, MUTED, DIM = (246, 245, 252), (176, 172, 196), (110, 106, 132)
HP_HIGH, HP_LOW = (255, 77, 94), (255, 150, 60)
GOLD, SILVER, BRONZE = (255, 214, 10), (200, 206, 220), (205, 127, 50)
BG = (10, 8, 16)
SOURCE_TEXT = {"carry": "carry", "vouch": "vouch", "chest": "chest", "trade": "trade", "attack": "attack", "crit": "CRIT"}


@lru_cache(maxsize=12)
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(config.ASSETS / "fonts" / name), size)


def _rgb(color: int) -> tuple[int, int, int]:
    return (color >> 16) & 255, (color >> 8) & 255, color & 255


def _clean(text: str) -> str:
    return "".join(c for c in str(text) if ord(c) < 0x2000).strip() or "Player"


def _fit(draw, text: str, font, width: float) -> str:
    if draw.textlength(text, font=font) <= width:
        return text
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return text.rstrip() + "…"


@lru_cache(maxsize=16)
def _art(boss: str, height: int) -> Image.Image | None:
    for ext in ("webp", "png"):
        path = ART / f"{boss}.{ext}"
        if path.exists():
            img = Image.open(path).convert("RGBA")
            scale = height / img.height
            return img.resize((max(1, round(img.width * scale)), height), Image.LANCZOS)
    return None


def _duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    return f"{d}d {h}h" if d else f"{h}h {m}m" if h else f"{m}m"


def phase_of(status: str, left_pct: float) -> str:
    if status != "active":
        return status
    if left_pct <= 25:
        return "desperate"
    return "enraged" if left_pct <= ENRAGED_AT else "calm"


def _cracks(size: tuple[int, int], seed: int, amount: int) -> Image.Image:
    rng = random.Random(seed)
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w, h = size
    for _ in range(amount):
        x, y = rng.uniform(w * 0.3, w * 0.85), rng.uniform(h * 0.15, h * 0.85)
        for _ in range(rng.randint(3, 5)):
            px, py = x, y
            angle = rng.uniform(0, math.tau)
            for _ in range(rng.randint(4, 8)):
                angle += rng.uniform(-0.7, 0.7)
                step = rng.uniform(14, 34)
                nx, ny = px + math.cos(angle) * step, py + math.sin(angle) * step
                d.line((px, py, nx, ny), fill=(255, 210, 160, 220), width=rng.choice((2, 2, 3)))
                px, py = nx, ny
    return Image.alpha_composite(layer.filter(ImageFilter.GaussianBlur(4)), layer)


@lru_cache(maxsize=24)
def _backdrop(boss: str, phase: str, seed: int) -> Image.Image:
    info = ROSTER.get(boss, {"color": 0xFF5A36})
    accent = _rgb(info["color"])
    hot = phase in ("enraged", "desperate")
    canvas = Image.new("RGBA", (W, H), BG + (255,))
    small = Image.new("RGBA", (W // 4, H // 4), (0, 0, 0, 0))
    gd = ImageDraw.Draw(small)
    tint = (255, 60, 40) if hot else accent
    gd.ellipse(((W - 760) // 4, -40, (W + 160) // 4, (H + 160) // 4), fill=tint + (150 if hot else 120,))
    gd.ellipse((-75, (H - 220) // 4, 125, (H + 260) // 4), fill=tint + (60 if hot else 40,))
    canvas.alpha_composite(small.filter(ImageFilter.GaussianBlur(30)).resize((W, H), Image.BILINEAR))
    if art := _art(boss, H):
        art = art.copy()
        if phase in ("defeated", "escaped"):
            art = Image.blend(art, art.convert("LA").convert("RGBA"), 0.75)
        elif hot:
            red = Image.new("RGBA", art.size, (255, 40, 30, 255))
            art = Image.blend(art, Image.composite(red, art, art.getchannel("A")), 0.22 if phase == "enraged" else 0.32)
        if phase == "desperate":
            art.alpha_composite(_cracks(art.size, seed, 3))
        fade = Image.linear_gradient("L").rotate(90, expand=True).resize((art.width, H)).point(lambda v: min(255, int(v * 2.4)))
        art.putalpha(ImageChops.multiply(art.getchannel("A"), fade))
        canvas.alpha_composite(art, (W - art.width + 40, 0))
    shade = Image.linear_gradient("L").rotate(90, expand=True).resize((W, H)).point(lambda v: max(0, 235 - int(v * 2.2)))
    canvas.alpha_composite(Image.composite(Image.new("RGBA", (W, H), BG + (255,)), Image.new("RGBA", (W, H), (0, 0, 0, 0)), shade))
    if hot:
        rng = random.Random(seed)
        embers = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ed = ImageDraw.Draw(embers)
        for _ in range(70 if phase == "desperate" else 40):
            x, y, r = rng.uniform(W * 0.5, W), rng.uniform(0, H), rng.uniform(1.5, 4.5)
            ed.ellipse((x - r, y - r, x + r, y + r), fill=(255, rng.randint(120, 200), 60, rng.randint(140, 230)))
        canvas.alpha_composite(embers.filter(ImageFilter.GaussianBlur(2)))
        canvas.alpha_composite(embers)
        vign = Image.new("L", (W // 4, H // 4), 0)
        ImageDraw.Draw(vign).rectangle((0, 0, W // 4, H // 4), outline=255, width=15)
        vign = vign.filter(ImageFilter.GaussianBlur(12)).resize((W, H), Image.BILINEAR)
        canvas.alpha_composite(Image.composite(Image.new("RGBA", (W, H), (255, 30, 20, 90)), Image.new("RGBA", (W, H), (0, 0, 0, 0)), vign))
    return canvas


@lru_cache(maxsize=64)
def _avatar(data: bytes, size: int) -> Image.Image | None:
    try:
        img = Image.open(io.BytesIO(data)).convert("RGBA").resize((size, size), Image.LANCZOS)
    except Exception:
        return None
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    img.putalpha(ImageChops.multiply(img.getchannel("A"), mask.resize((size, size), Image.LANCZOS)))
    return img


def _stamp(canvas: Image.Image, text: str, color, center: tuple[int, int], angle: float, scale: float = 1.0, alpha: float = 1.0) -> None:
    font = _font("Poppins-Bold.ttf", 92)
    tmp = Image.new("RGBA", (900, 220), (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    tw = d.textlength(text, font=font)
    a = int(255 * alpha)
    d.rounded_rectangle((450 - tw / 2 - 40, 30, 450 + tw / 2 + 40, 190), radius=26, outline=color + (a,), width=10)
    d.text((450, 110), text, font=font, fill=color + (a,), anchor="mm")
    tmp = tmp.rotate(angle, resample=Image.BICUBIC, expand=True)
    if scale != 1.0:
        tmp = tmp.resize((max(1, int(tmp.width * scale)), max(1, int(tmp.height * scale))), Image.BICUBIC)
    canvas.alpha_composite(tmp, (center[0] - tmp.width // 2, center[1] - tmp.height // 2))


def _pill(draw, x: float, y: float, text: str, font, fill, ink, right: bool = False) -> float:
    w = draw.textlength(text, font=font) + 36
    left = x - w if right else x
    draw.rounded_rectangle((left, y - 19, left + w, y + 19), radius=19, fill=fill)
    draw.text((left + 18, y), text, font=font, fill=ink, anchor="lm")
    return left + w


def card(f, names: dict[int, str], ranking: list, fighters_count: int, *, damage: int | None = None, trail_from: int | None = None,
         last_hit: dict | None = None, avatars: dict[int, bytes] | None = None, final_name: str | None = None,
         stamp_scale: float = 1.0, stamp_alpha: float = 1.0) -> Image.Image:
    info = ROSTER.get(f["boss"], {"name": f["boss"], "title": "", "game": "", "color": 0xFF5A36})
    accent = _rgb(info["color"])
    status = f["status"]
    hp = max(1, f["hp"])
    dmg = min(hp, f["damage"] if damage is None else damage)
    left_pct = max(0.0, 100.0 * (hp - dmg) / hp)
    phase = phase_of(status, left_pct)
    hot = phase in ("enraged", "desperate")
    canvas = _backdrop(f["boss"], phase, int(f["id"] or 0)).copy()
    draw = ImageDraw.Draw(canvas)
    x0 = 64

    tf = _font("Poppins-Bold.ttf", 18)
    end = _pill(draw, x0, 73, f"WEEKLY BOSS  ·  {config.GAMES.get(info['game'], info['game']).upper()}", tf, accent, (14, 10, 18))
    if phase == "enraged":
        _pill(draw, end + 14, 73, "ENRAGED", tf, (255, 59, 48), INK)
    elif phase == "desperate":
        _pill(draw, end + 14, 73, "LAST STAND", tf, (255, 40, 30), INK)

    name_font = _font("Poppins-Bold.ttf", 78)
    draw.text((x0 - 3, 108), _fit(draw, info["name"], name_font, 740), font=name_font, fill=INK)
    draw.text((x0, 208), info["title"], font=_font("Poppins-Medium.ttf", 26), fill=MUTED)

    bx, by, bw, bh = x0, 276, 740, 52
    draw.rounded_rectangle((bx, by, bx + bw, by + bh), radius=bh // 2, fill=(30, 26, 40), outline=(60, 54, 76), width=2)
    fill_w = int(bw * left_pct / 100)
    show_trail = trail_from is not None and trail_from < dmg and status == "active"
    if show_trail:
        trail_w = int(bw * max(0.0, 100.0 * (hp - trail_from) / hp) / 100)
        if trail_w > fill_w:
            draw.rounded_rectangle((bx, by, bx + max(bh, trail_w), by + bh - 1), radius=bh // 2, fill=(255, 236, 200))
    if fill_w > 0:
        grad = Image.linear_gradient("L").rotate(90, expand=True).resize((bw, bh))
        colors = Image.composite(Image.new("RGBA", (bw, bh), HP_LOW + (255,)), Image.new("RGBA", (bw, bh), HP_HIGH + (255,)), grad)
        mask = Image.new("L", (bw, bh), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, max(bh, fill_w), bh - 1), radius=bh // 2, fill=255)
        canvas.paste(colors, (bx, by), mask)
        shine = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        ImageDraw.Draw(shine).rounded_rectangle((10, 6, max(bh, fill_w) - 10, bh // 2 - 2), radius=10, fill=(255, 255, 255, 46))
        canvas.alpha_composite(shine, (bx, by))
        draw = ImageDraw.Draw(canvas)
    for tick in MILESTONES[:3]:
        tx = bx + bw * tick // 100
        draw.line((tx, by + 8, tx, by + bh - 8), fill=BG + (160,), width=2)
        r, cy = 9, by - 16
        if left_pct <= tick:
            draw.ellipse((tx - r, cy - r, tx + r, cy + r), fill=(255, 59, 48))
            draw.line((tx - 4, cy - 4, tx + 4, cy + 4), fill=INK, width=3)
            draw.line((tx - 4, cy + 4, tx + 4, cy - 4), fill=INK, width=3)
        else:
            draw.ellipse((tx - r, cy - r, tx + r, cy + r), outline=(90, 84, 110), width=3)
    draw.text((bx + 26, by + bh // 2), f"{hp - dmg:,} / {hp:,} HP", font=_font("Poppins-Bold.ttf", 24), fill=INK, anchor="lm")
    draw.text((bx + bw - 24, by + bh // 2), f"{left_pct:.0f}%", font=_font("Poppins-Bold.ttf", 24), fill=INK, anchor="rm")
    if show_trail:
        draw.text((bx + bw, by + bh + 16), f"-{dmg - trail_from:,} since the last update", font=_font("Poppins-SemiBold.ttf", 15),
                  fill=(255, 220, 170), anchor="rm")

    if status == "active":
        chips = [("ENDS IN", _duration(f["ends_at"] - now()))]
    else:
        chips = [("LASTED", _duration((f["ended_at"] or now()) - f["started_at"]))]
    chips += [("FIGHTERS", f"{fighters_count:,}"), ("DAMAGE", f"{dmg:,}")]
    glass = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gl = ImageDraw.Draw(glass)
    lf, vf = _font("Poppins-SemiBold.ttf", 15), _font("Poppins-Bold.ttf", 26)
    boxes, cx = [], x0
    for label, value in chips:
        w = max(draw.textlength(label, font=lf), draw.textlength(value, font=vf)) + 44
        gl.rounded_rectangle((cx, 356, cx + w, 432), radius=18, fill=(255, 255, 255, 16), outline=(255, 255, 255, 34), width=1)
        boxes.append((cx, label, value))
        cx += w + 14
    canvas.alpha_composite(glass)
    draw = ImageDraw.Draw(canvas)
    for cx, label, value in boxes:
        draw.text((cx + 22, 378), label, font=lf, fill=DIM, anchor="lm")
        draw.text((cx + 22, 410), value, font=vf, fill=INK, anchor="lm")

    draw.text((x0, 460), "TOP SLAYERS", font=_font("Poppins-Bold.ttf", 17), fill=DIM)
    if last_hit and status == "active":
        crit = last_hit.get("source") == "crit"
        lf2 = _font("Poppins-SemiBold.ttf", 15)
        text = f"{'CRIT ' if crit else 'LAST HIT '}-{last_hit['damage']:,}  ·  {_clean(last_hit['name'])}"
        _pill(draw, x0 + 740, 470, _fit(draw, text, lf2, 400), lf2, (255, 196, 60) if crit else (44, 40, 60), (20, 14, 6) if crit else INK, right=True)
    best = ranking[0]["damage"] if ranking else 1
    row_y = 500
    avatars = avatars or {}
    for place, r in enumerate(ranking[:5], 1):
        badge = {1: GOLD, 2: SILVER, 3: BRONZE}.get(place, (70, 64, 90))
        y = row_y + (place - 1) * 30
        av = _avatar(avatars[r["user_id"]], 26) if avatars.get(r["user_id"]) else None
        if av:
            draw.ellipse((x0 - 2, y - 15, x0 + 28, y + 15), fill=badge)
            canvas.alpha_composite(av, (x0, y - 13))
            draw = ImageDraw.Draw(canvas)
        else:
            draw.ellipse((x0, y - 13, x0 + 26, y + 13), fill=badge)
            draw.text((x0 + 13, y), str(place), font=_font("Poppins-Bold.ttf", 15), fill=(14, 10, 18) if place <= 3 else INK, anchor="mm")
        nf = _font("Poppins-SemiBold.ttf", 19)
        draw.text((x0 + 40, y), _fit(draw, _clean(names.get(r["user_id"], "Player")), nf, 230), font=nf, fill=INK, anchor="lm")
        track_x, track_w = x0 + 290, 330
        draw.rounded_rectangle((track_x, y - 5, track_x + track_w, y + 5), radius=5, fill=(40, 36, 52))
        draw.rounded_rectangle((track_x, y - 5, track_x + max(10, int(track_w * r["damage"] / max(1, best))), y + 5), radius=5, fill=accent)
        draw.text((x0 + 740, y), f"{r['damage']:,}", font=_font("Poppins-Bold.ttf", 18), fill=INK, anchor="rm")
    if not ranking:
        draw.text((x0, row_y), "No hits yet. Be the first!", font=_font("Poppins-Medium.ttf", 20), fill=MUTED, anchor="lm")

    if status == "defeated":
        _stamp(canvas, "DEFEATED", (87, 242, 135), (W - 330, H // 2 - 30), 12, stamp_scale, stamp_alpha)
        if final_name and stamp_scale <= 1.05:
            draw = ImageDraw.Draw(canvas)
            ff = _font("Poppins-Bold.ttf", 22)
            fb = f"FINAL BLOW  ·  {_clean(final_name)}"
            _pill(draw, W - 330 - (draw.textlength(fb, font=ff) + 36) / 2, H // 2 + 120, fb, ff, (87, 242, 135), (8, 30, 14))
    elif status == "escaped":
        _stamp(canvas, "ESCAPED", (255, 90, 90), (W - 330, H // 2), 12, stamp_scale, stamp_alpha)

    edge = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(edge).rounded_rectangle((8, 8, W - 9, H - 9), radius=34, outline=((255, 59, 48) if hot else accent) + (170,), width=3)
    canvas.alpha_composite(edge)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), radius=40, fill=255)
    out.paste(canvas, (0, 0), mask)
    return out


def banner(f, names: dict[int, str], ranking: list, fighters_count: int, **kw) -> bytes:
    buf = io.BytesIO()
    card(f, names, ranking, fighters_count, **kw).save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _ease(t: float) -> float:
    return 1 - (1 - t) ** 3


def _shake(img: Image.Image, dx: int, dy: int) -> Image.Image:
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.alpha_composite(img, (max(0, dx), max(0, dy)), (max(0, -dx), max(0, -dy)))
    return out


def _flash(img: Image.Image, color, amount: float) -> Image.Image:
    if amount <= 0:
        return img
    layer = Image.new("RGBA", img.size, color + (int(255 * min(1.0, amount)),))
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), img.getchannel("A")))
    return Image.alpha_composite(img, layer)


def _shout(img: Image.Image, title: str, sub: str, color, progress: float) -> Image.Image:
    alpha = min(1.0, progress * 3) if progress < 0.8 else max(0.0, (1 - progress) * 5)
    if alpha <= 0:
        return img
    band = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    cy = H // 2
    bd.rectangle((0, cy - 95, W, cy + 95), fill=(0, 0, 0, int(190 * alpha)))
    bd.rectangle((0, cy - 95, W, cy - 89), fill=color + (int(255 * alpha),))
    bd.rectangle((0, cy + 89, W, cy + 95), fill=color + (int(255 * alpha),))
    slide = int((1 - _ease(min(1.0, progress * 2.5))) * 160)
    bd.text((W // 2 + slide, cy - 18), title, font=_font("Poppins-Bold.ttf", 86), fill=INK + (int(255 * alpha),), anchor="mm")
    bd.text((W // 2 - slide, cy + 52), sub, font=_font("Poppins-SemiBold.ttf", 28), fill=color + (int(255 * alpha),), anchor="mm")
    band.putalpha(ImageChops.multiply(band.getchannel("A"), img.getchannel("A")))
    return Image.alpha_composite(img, band)


def _small(frame: Image.Image) -> tuple[Image.Image, Image.Image]:
    small = frame.resize((GW, GH), Image.LANCZOS)
    flat = Image.new("RGB", small.size, BG)
    flat.paste(small, (0, 0), small)
    return small, flat


def _palette(*keys: Image.Image) -> Image.Image:
    flats = [_small(k)[1] for k in keys]
    sample = Image.new("RGB", (GW, GH * len(flats)))
    for i, fr in enumerate(flats):
        sample.paste(fr, (0, GH * i))
    return sample.quantize(colors=255, method=Image.Quantize.MEDIANCUT)


def _gif(frames, palette: Image.Image) -> bytes:
    out, durations = [], []
    for frame, duration in frames:
        small, flat = _small(frame)
        del frame
        q = flat.quantize(palette=palette, dither=Image.Dither.FLOYDSTEINBERG)
        q.paste(255, (0, 0), small.getchannel("A").point(lambda a: 255 if a < 128 else 0))
        out.append(q)
        durations.append(duration)
    buf = io.BytesIO()
    out[0].save(buf, "GIF", save_all=True, append_images=out[1:], duration=durations, loop=0, disposal=1, transparency=255)
    return buf.getvalue()


def spawn_gif(f, names: dict[int, str], ranking: list, fighters_count: int, **kw) -> bytes:
    info = ROSTER.get(f["boss"], {"name": f["boss"], "color": 0xFF5A36})
    final = card(f, names, ranking, fighters_count, **kw)
    accent = _rgb(info["color"])
    name = info["name"].upper()

    def frames():
        black = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        for i in range(10):
            t = _ease((i + 1) / 10)
            scale = 1.25 - 0.25 * t
            size = (int(W * scale), int(H * scale))
            fr = black.copy()
            fr.alpha_composite(final.resize(size, Image.BILINEAR), ((W - size[0]) // 2, (H - size[1]) // 2))
            fr = Image.blend(black, fr, min(1.0, t * 1.4))
            yield _shout(fr, "A BOSS APPEARS", name, accent, i / 18), 70
        for amount in (0.85, 0.45, 0.15):
            yield _flash(final, (255, 255, 255), amount), 60
        for i in range(7):
            yield _shout(final, "A BOSS APPEARS", name, accent, 11 / 18 + i / 18), 90
        yield final, 8000

    palette = _palette(final, _shout(final, "A BOSS APPEARS", name, accent, 0.5), _flash(final, (255, 255, 255), 0.6))
    return _gif(frames(), palette)


def milestone_gif(f, pct: int, names: dict[int, str], ranking: list, fighters_count: int, **kw) -> bytes:
    info = ROSTER.get(f["boss"], {"name": f["boss"], "color": 0xFF5A36})
    alive = {**dict(f), "status": "active", "ended_at": None}
    higher = [m for m in (100, *MILESTONES) if m > pct]
    before = int(f["hp"] * (1 - min(higher) / 100))
    after = int(f["hp"] * (1 - pct / 100))
    if pct == ENRAGED_AT:
        title, sub, color = "ENRAGED!", f"{info['name'].upper()} IS FIGHTING BACK", (255, 59, 48)
    elif pct <= 10:
        title, sub, color = f"{pct}% LEFT", "ONE MORE PUSH", (255, 59, 48)
    elif pct == 25:
        title, sub, color = "LAST STAND", f"{info['name'].upper()} IS BREAKING", (255, 120, 40)
    else:
        title, sub, color = f"{pct}% HP", "KEEP HITTING", _rgb(info["color"])
    base = card(alive, names, ranking, fighters_count, damage=before, **kw)
    end = card(alive, names, ranking, fighters_count, damage=after, **kw)

    def frames():
        for dx, dy, fl in ((18, -6, 0.5), (-16, 8, 0.35), (12, 6, 0.25), (-8, -4, 0.12), (4, 2, 0.05)):
            yield _flash(_shake(base, dx, dy), (255, 40, 30), fl), 50
        steps = 8
        for i in range(1, steps + 1):
            d = int(before + (after - before) * _ease(i / steps))
            yield card(alive, names, ranking, fighters_count, damage=d, trail_from=before, **kw), 60
        for i in range(10):
            yield _shout(end, title, sub, color, i / 12), 90
        yield end, 6000

    palette = _palette(_flash(base, (255, 40, 30), 0.4), end, _shout(end, title, sub, color, 0.5))
    return _gif(frames(), palette)


def defeat_gif(f, names: dict[int, str], ranking: list, fighters_count: int, final_name: str | None = None, **kw) -> bytes:
    alive = {**dict(f), "status": "active", "ended_at": None}
    last = card(f, names, ranking, fighters_count, final_name=final_name, **kw)
    white = _flash(card(alive, names, ranking, fighters_count, damage=f["hp"], **kw), (255, 255, 255), 1.0)

    def frames():
        for i in range(7):
            d = int(f["hp"] * (0.96 + 0.04 * i / 6))
            amp = 6 + i * 3
            base = card(alive, names, ranking, fighters_count, damage=d, **kw)
            yield _flash(_shake(base, amp if i % 2 else -amp, (amp // 2) * (1 if i % 3 else -1)), (255, 40, 30), 0.1 + i * 0.04), 55
        yield white, 70
        yield white, 70
        for i, (scale, alpha) in enumerate(((2.4, 0.3), (1.9, 0.55), (1.45, 0.8), (1.12, 1.0), (0.96, 1.0), (1.0, 1.0))):
            fr = card(f, names, ranking, fighters_count, stamp_scale=scale, stamp_alpha=alpha, final_name=final_name, **kw)
            if i < 2:
                fr = _flash(fr, (255, 255, 255), 0.5 - i * 0.25)
            yield (_shake(fr, 10, 4) if i == 4 else fr), 60
        yield last, 8000

    palette = _palette(_flash(card(alive, names, ranking, fighters_count, damage=int(f["hp"] * 0.97), **kw), (255, 40, 30), 0.3), white, last)
    return _gif(frames(), palette)
