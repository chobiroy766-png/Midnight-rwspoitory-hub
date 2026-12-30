import json
import math
import random
import time
from functools import lru_cache
from pathlib import Path

import config
from database import now

ROOT = Path(__file__).resolve().parent.parent / "assets" / "chest"

SCHEMA = """
CREATE TABLE IF NOT EXISTS chest_state (
    user_id BIGINT PRIMARY KEY,
    opened INTEGER NOT NULL DEFAULT 0,
    bonus INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS chest_items (
    user_id BIGINT NOT NULL,
    item_id TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 1,
    first_at BIGINT NOT NULL,
    PRIMARY KEY (user_id, item_id)
);
CREATE TABLE IF NOT EXISTS chest_log (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    reward TEXT NOT NULL,
    rarity TEXT NOT NULL,
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS chest_log_user ON chest_log (user_id);
ALTER TABLE chest_state ADD COLUMN IF NOT EXISTS favorite TEXT;
ALTER TABLE chest_state ADD COLUMN IF NOT EXISTS astra_unlocked BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE chest_state ADD COLUMN IF NOT EXISTS msgs INTEGER NOT NULL DEFAULT 0;
ALTER TABLE chest_state ADD COLUMN IF NOT EXISTS since_legendary INTEGER NOT NULL DEFAULT 0;
ALTER TABLE chest_state ADD COLUMN IF NOT EXISTS since_mythic INTEGER NOT NULL DEFAULT 0;
"""

RARITIES = {
    "common": ("Common", 0x9396A6, 34.0),
    "uncommon": ("Uncommon", 0x30D158, 26.0),
    "rare": ("Rare", 0x0A84FF, 18.0),
    "epic": ("Epic", 0xBF5AF2, 12.0),
    "legendary": ("Legendary", 0xFFD60A, 7.0),
    "mythic": ("Mythic", 0x64D2FF, 3.0),
}
ORDER = list(RARITIES)

PERKS = {
    "skip": ("Cooldown Skip", "Your message cooldown is done, you can open your next ticket right away.", 3.0),
    "raffle": ("Raffle Boost", "+2 entries in this month's vouch raffle.", 3.0),
    "chest": ("Bonus Chest", "You got another chest. Open it with `/chest open`.", 4.0),
}
PERK_COLOR = 0xFF9F0A
LEGENDARY_PITY = 20
MYTHIC_PITY = 60
NEW_ITEM_BIAS = 0.65
GUARDIAN_CHANCE = 0.05
BASE_VALUE = {"common": 5, "uncommon": 12, "rare": 30, "epic": 75, "legendary": 200, "mythic": 600}
COPIES_TTL = 60
_copies: tuple[float, dict[str, int]] = (-1e9, {})


async def setup(db) -> None:
    await db.execute(SCHEMA)


@lru_cache(maxsize=1)
def catalog() -> dict[str, dict]:
    return {item["id"]: item for item in json.loads((ROOT / "items.json").read_text(encoding="utf-8"))}


def image(item_id: str) -> Path | None:
    path = ROOT / f"{item_id}.png"
    return path if path.exists() else None


def rarity_rank(item_id: str) -> int:
    return ORDER.index(catalog()[item_id]["rarity"])


def roll(rng: random.Random | None = None, floor: str | None = None, have: set[str] | frozenset = frozenset()) -> tuple[str, str]:
    rng = rng or random
    perk_total = sum(w for *_, w in PERKS.values())
    if floor is None and rng.random() * 100 < perk_total:
        keys = list(PERKS)
        return "perk", rng.choices(keys, weights=[PERKS[k][2] for k in keys])[0]
    tiers = ORDER[ORDER.index(floor):] if floor else ORDER
    rarity = rng.choices(tiers, weights=[RARITIES[r][2] for r in tiers])[0]
    pool = [i["id"] for i in catalog().values() if i["rarity"] == rarity]
    if rarity == "mythic":
        guardian = rng.random() < GUARDIAN_CHANCE
        pool = [key for key in pool if (catalog()[key]["game"] == "Midnight") == guardian]
    fresh = [i for i in pool if i not in have]
    if fresh and rng.random() < NEW_ITEM_BIAS:
        return "item", rng.choice(fresh)
    return "item", rng.choice(pool)


async def pity(db, user_id: int) -> dict:
    row = await db.fetch_one("SELECT since_legendary, since_mythic FROM chest_state WHERE user_id = ?", user_id)
    legendary, mythic = (row["since_legendary"], row["since_mythic"]) if row else (0, 0)
    return {"legendary": max(1, LEGENDARY_PITY - legendary), "mythic": max(1, MYTHIC_PITY - mythic)}


async def roll_for(db, user_id: int, rng: random.Random | None = None, floor: str | None = None) -> tuple[str, str]:
    row = await db.fetch_one("SELECT since_legendary, since_mythic FROM chest_state WHERE user_id = ?", user_id)
    legendary, mythic = (row["since_legendary"], row["since_mythic"]) if row else (0, 0)
    floor = floor or ("mythic" if mythic + 1 >= MYTHIC_PITY else "legendary" if legendary + 1 >= LEGENDARY_PITY else None)
    have = {r["item_id"] for r in await db.fetch_all("SELECT item_id FROM chest_items WHERE user_id = ?", user_id)}
    kind, key = roll(rng, floor, have)
    rarity = catalog()[key]["rarity"] if kind == "item" else None
    if rarity == "mythic":
        legendary, mythic = 0, 0
    elif rarity == "legendary":
        legendary, mythic = 0, mythic + 1
    else:
        legendary, mythic = legendary + 1, mythic + 1
    await db.execute("UPDATE chest_state SET since_legendary = ?, since_mythic = ? WHERE user_id = ?", legendary, mythic, user_id)
    return kind, key


async def status(db, user_id: int) -> dict:
    row = await db.fetch_one("SELECT opened, bonus, msgs, favorite FROM chest_state WHERE user_id = ?", user_id)
    every = max(1, config.CHEST_EVERY)
    opened = row["opened"] if row else 0
    earned = row["bonus"] if row else 0
    messages = min(row["msgs"] if row else 0, every - 1)
    return {
        "favorite": row["favorite"] if row else None,
        "opened": opened,
        "available": max(0, earned - opened),
        "msgs": messages,
        "next_in": every - messages,
        "every": every,
    }


async def favorite(db, user_id: int, item_id: str | None) -> bool:
    if item_id is None:
        await db.execute("UPDATE chest_state SET favorite = NULL WHERE user_id = ?", user_id)
        return True
    if item_id not in catalog():
        return False
    return bool(await db.fetch_one(
        "INSERT INTO chest_state (user_id, favorite) SELECT user_id, item_id FROM chest_items "
        "WHERE user_id = ? AND item_id = ? AND count > 0 "
        "ON CONFLICT (user_id) DO UPDATE SET favorite = EXCLUDED.favorite RETURNING favorite", user_id, item_id))


async def take_chest(db, user_id: int) -> bool:
    row = await db.fetch_one("UPDATE chest_state SET opened = opened + 1 WHERE user_id = ? AND opened < bonus RETURNING opened", user_id)
    return row is not None


async def count_message(db, user_id: int) -> bool:
    every = max(1, config.CHEST_EVERY)
    row = await db.fetch_one(
        "INSERT INTO chest_state (user_id, msgs, bonus) VALUES (?, ?, ?) ON CONFLICT (user_id) DO UPDATE SET "
        "bonus = chest_state.bonus + (chest_state.msgs + 1) / ?, msgs = (chest_state.msgs + 1) % ? RETURNING msgs",
        user_id, 1 % every, 1 // every, every, every)
    return row["msgs"] == 0


async def grant(db, user_id: int, kind: str, key: str) -> dict:
    t = now()
    result = {"kind": kind, "key": key, "new": False, "count": 0}
    if kind == "item":
        row = await db.fetch_one(
            "INSERT INTO chest_items (user_id, item_id, count, first_at) VALUES (?, ?, 1, ?) "
            "ON CONFLICT (user_id, item_id) DO UPDATE SET count = chest_items.count + 1 RETURNING count", user_id, key, t)
        result.update(new=row["count"] == 1, count=row["count"])
        rarity = catalog()[key]["rarity"]
    else:
        rarity = "perk"
        if key == "skip":
            await db.execute("INSERT INTO message_counts (user_id, count) VALUES (?, ?) "
                             "ON CONFLICT (user_id) DO UPDATE SET count = GREATEST(message_counts.count, EXCLUDED.count)",
                             user_id, config.MESSAGE_COOLDOWN)
        elif key == "raffle":
            await db.execute("INSERT INTO raffle_bonus (user_id, entries, created_at) VALUES (?, 2, ?)", user_id, t)
        elif key == "chest":
            await db.execute("UPDATE chest_state SET bonus = bonus + 1 WHERE user_id = ?", user_id)
    await db.execute("INSERT INTO chest_log (user_id, reward, rarity, created_at) VALUES (?, ?, ?, ?)", user_id, key, rarity, t)
    return result


async def owned(db, user_id: int) -> list[dict]:
    rows = await db.fetch_all("SELECT item_id, count, first_at FROM chest_items WHERE user_id = ?", user_id)
    items = catalog()
    out = [{**items[r["item_id"]], "count": r["count"], "first_at": r["first_at"]} for r in rows if r["item_id"] in items]
    return sorted(out, key=lambda i: (-ORDER.index(i["rarity"]), i["name"]))


ASTRA_CHANCE = 0.001


async def roll_astra(db, user_id: int, count: int) -> bool:
    if not any(random.random() < ASTRA_CHANCE for _ in range(count)):
        return False
    row = await db.fetch_one(
        "WITH unlocked AS (UPDATE chest_state SET astra_unlocked = TRUE "
        "WHERE user_id = ? AND NOT astra_unlocked RETURNING user_id) "
        "INSERT INTO chest_log (user_id, reward, rarity, created_at) "
        "SELECT user_id, 'astra', 'secret', ? FROM unlocked RETURNING user_id", user_id, now())
    return row is not None


async def secret_unlocked(db, user_id: int) -> bool:
    row = await db.fetch_one("SELECT astra_unlocked FROM chest_state WHERE user_id = ?", user_id)
    return bool(row and row["astra_unlocked"])


async def copies(db, fresh: bool = False) -> dict[str, int]:
    global _copies
    t = time.monotonic()
    if fresh or t - _copies[0] > COPIES_TTL:
        rows = await db.fetch_all("SELECT item_id, SUM(count) AS n FROM chest_items GROUP BY item_id")
        _copies = (t, {r["item_id"]: int(r["n"]) for r in rows})
    return _copies[1]


def value_of(item_id: str, counts: dict[str, int]) -> int:
    base = BASE_VALUE[catalog()[item_id]["rarity"]]
    return max(1, round(base * (0.6 + 2.4 / math.sqrt(1 + counts.get(item_id, 0)))))


async def owners(db, item_id: str) -> int:
    row = await db.fetch_one("SELECT COUNT(*) AS n FROM chest_items WHERE item_id = ?", item_id)
    return row["n"] if row else 0


async def top(db, limit: int = 10) -> list:
    return await db.fetch_all(
        "SELECT user_id, COUNT(*) AS unique_items, SUM(count) AS total FROM chest_items GROUP BY user_id "
        "ORDER BY unique_items DESC, total DESC LIMIT ?", limit)


def is_earn_moment(done: int) -> bool:
    every = max(1, config.CHEST_EVERY)
    return done > 0 and done % every == 0
