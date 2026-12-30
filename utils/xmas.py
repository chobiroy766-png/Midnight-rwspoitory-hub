import json
import random
from datetime import datetime, timezone

from database import now

TEAMS = {
    "elves": {"name": "Elves", "emoji": "xm_tree", "icon": "🧝", "color": 0x2ECC71, "hex": "#2ECC71"},
    "reindeer": {"name": "Reindeer", "emoji": "xm_deer", "icon": "🦌", "color": 0xE74C3C, "hex": "#E74C3C"},
}

PER_MESSAGE = 1
MESSAGE_GAP = 20
MIN_LENGTH = 3
DROP_MINUTES = 40
DROP_MIN = 10
DROP_MAX = 40
GOLD_CHANCE = 5
GOLD_AMOUNT = 100
ADVENT = 15
FRENZY_MULT = 2
FRENZY_MINUTES = 30
PRIZE_DAYS = 30
TOP_CHESTS = 5
TEAM_CHESTS = 1
TEAM_MIN = 50
SETTINGS = {
    "per_message": ("PER_MESSAGE", 0, 10), "message_gap": ("MESSAGE_GAP", 3, 600), "drop_minutes": ("DROP_MINUTES", 5, 600),
    "drop_min": ("DROP_MIN", 1, 1000), "drop_max": ("DROP_MAX", 1, 1000), "gold_chance": ("GOLD_CHANCE", 0, 100),
    "gold_amount": ("GOLD_AMOUNT", 1, 10000), "advent": ("ADVENT", 0, 1000), "frenzy_mult": ("FRENZY_MULT", 1, 10),
    "frenzy_minutes": ("FRENZY_MINUTES", 1, 1440), "prize_days": ("PRIZE_DAYS", 0, 365), "top_chests": ("TOP_CHESTS", 0, 50),
    "team_chests": ("TEAM_CHESTS", 0, 20), "team_min": ("TEAM_MIN", 0, 100000),
}
ADVENT_CHEST_DAYS = {6: 1, 12: 1, 18: 1, 24: 2, 25: 3}

SCHEMA = """
CREATE TABLE IF NOT EXISTS xmas_members (
    user_id BIGINT PRIMARY KEY,
    team TEXT NOT NULL,
    presents BIGINT NOT NULL DEFAULT 0,
    msgs INTEGER NOT NULL DEFAULT 0,
    advent TEXT,
    joined_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS xmas_members_team ON xmas_members (team, presents DESC);
CREATE TABLE IF NOT EXISTS xmas_log (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT,
    team TEXT NOT NULL,
    amount INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS xmas_log_time ON xmas_log (created_at);
"""

DEFAULT_STATE = {"status": "off", "started_at": None, "ends_at": None, "winner": None, "perk_until": 0, "board": None,
                 "panel": None, "frenzy_until": 0, "next_drop": 0, "bonus": {"elves": 0, "reindeer": 0}, "top": [],
                 "totals": None, "perk_ids": [], "cleaned": False}

STATE: dict = dict(DEFAULT_STATE)
PERK: set[int] = set()


async def setup(db) -> None:
    await db.execute(SCHEMA)
    await load(db)


async def load(db) -> dict:
    raw = await db.get_value("xmas")
    STATE.clear()
    STATE.update({**DEFAULT_STATE, **(json.loads(raw) if raw else {})})
    STATE["bonus"] = {**DEFAULT_STATE["bonus"], **(STATE.get("bonus") or {})}
    PERK.clear()
    if STATE["winner"] and STATE["perk_until"] > now():
        if STATE.get("perk_ids"):
            PERK.update(int(i) for i in STATE["perk_ids"])
        else:
            rows = await db.fetch_all("SELECT user_id FROM xmas_members WHERE team = ?", STATE["winner"])
            PERK.update(r["user_id"] for r in rows)
    return STATE


async def save(db) -> None:
    await db.set_value("xmas", json.dumps(STATE))


def live(t: int | None = None) -> bool:
    t = t or now()
    return STATE["status"] == "live" and (not STATE["ends_at"] or t < STATE["ends_at"])


def has_perk(user_id: int) -> bool:
    return user_id in PERK and STATE["perk_until"] > now()


def multiplier(t: int | None = None) -> int:
    return FRENZY_MULT if (t or now()) < (STATE.get("frenzy_until") or 0) else 1


async def member(db, user_id: int):
    return await db.fetch_one("SELECT * FROM xmas_members WHERE user_id = ?", user_id)


async def counts(db) -> dict[str, int]:
    rows = await db.fetch_all("SELECT team, COUNT(*) AS n FROM xmas_members GROUP BY team")
    out = {k: 0 for k in TEAMS}
    out.update({r["team"]: r["n"] for r in rows})
    return out


async def join(db, user_id: int, rng: random.Random | None = None) -> tuple[str, bool]:
    existing = await member(db, user_id)
    if existing:
        return existing["team"], False
    sizes = await counts(db)
    low = min(sizes.values())
    team = (rng or random).choice([k for k, v in sizes.items() if v == low])
    await db.execute("INSERT INTO xmas_members (user_id, team, joined_at) VALUES (?, ?, ?) ON CONFLICT (user_id) DO NOTHING",
                     user_id, team, now())
    row = await member(db, user_id)
    return row["team"], row["team"] == team


async def add(db, user_id: int, amount: int, reason: str) -> int | None:
    row = await db.fetch_one("UPDATE xmas_members SET presents = GREATEST(0, presents + ?) WHERE user_id = ? RETURNING presents, team",
                             amount, user_id)
    if row is None:
        return None
    await db.execute("INSERT INTO xmas_log (user_id, team, amount, reason, created_at) VALUES (?, ?, ?, ?, ?)",
                     user_id, row["team"], amount, reason[:120], now())
    return row["presents"]


async def add_messages(db, batch: dict[int, int]) -> None:
    if not batch:
        return
    mult = multiplier()
    for user_id, n in batch.items():
        await db.execute("UPDATE xmas_members SET presents = presents + ?, msgs = msgs + ? WHERE user_id = ?",
                         n * PER_MESSAGE * mult, n, user_id)


async def team_bonus(db, team: str, amount: int, reason: str, actor: int | None = None) -> None:
    STATE["bonus"][team] = max(-10 ** 9, STATE["bonus"].get(team, 0) + amount)
    await save(db)
    await db.execute("INSERT INTO xmas_log (user_id, team, amount, reason, created_at) VALUES (?, ?, ?, ?, ?)",
                     actor, team, amount, f"team: {reason}"[:120], now())


async def standings(db, limit: int = 10) -> dict:
    rows = await db.fetch_all("SELECT team, COUNT(*) AS members, COALESCE(SUM(presents), 0)::bigint AS presents FROM xmas_members GROUP BY team")
    teams = {k: {"key": k, **{x: v for x, v in TEAMS[k].items()}, "members": 0, "presents": 0, "bonus": STATE["bonus"].get(k, 0)} for k in TEAMS}
    for r in rows:
        if r["team"] in teams:
            teams[r["team"]]["members"] = r["members"]
            teams[r["team"]]["presents"] = int(r["presents"])
    for t in teams.values():
        t["total"] = t["presents"] + t["bonus"]
    top = await db.fetch_all("SELECT user_id, team, presents, msgs FROM xmas_members WHERE presents > 0 ORDER BY presents DESC, joined_at LIMIT ?", limit)
    return {"teams": teams, "top": [dict(r) for r in top]}


async def rank_of(db, user_id: int) -> int | None:
    row = await db.fetch_one("SELECT presents FROM xmas_members WHERE user_id = ?", user_id)
    if row is None:
        return None
    higher = await db.fetch_one("SELECT COUNT(*) AS n FROM xmas_members WHERE presents > ?", row["presents"])
    return higher["n"] + 1


def advent_day(t: int | None = None) -> int | None:
    d = datetime.fromtimestamp(t or now(), timezone.utc)
    return d.day if d.month == 12 and 1 <= d.day <= 25 else None


async def open_advent(db, user_id: int, t: int | None = None) -> dict:
    day = advent_day(t)
    if day is None:
        return {"error": "The advent calendar is open from December 1 to 25."}
    row = await member(db, user_id)
    if row is None:
        return {"error": "join"}
    key = datetime.fromtimestamp(t or now(), timezone.utc).strftime("%Y-%m-%d")
    if row["advent"] == key:
        return {"error": "done", "day": day}
    updated = await db.fetch_one("UPDATE xmas_members SET advent = ? WHERE user_id = ? AND (advent IS NULL OR advent <> ?) RETURNING user_id",
                                 key, user_id, key)
    if updated is None:
        return {"error": "done", "day": day}
    presents = ADVENT * (3 if day == 25 else 2 if day == 24 else 1)
    total = await add(db, user_id, presents, f"advent day {day}")
    chests = ADVENT_CHEST_DAYS.get(day, 0)
    if chests:
        from utils import growth as G
        await G.give_chests(db, user_id, chests)
    return {"day": day, "presents": presents, "chests": chests, "total": total}


def next_drop_in() -> int:
    base = max(5, DROP_MINUTES) * 60
    return int(random.uniform(base * 0.5, base * 1.5))


def drop_amount(rng: random.Random | None = None) -> tuple[int, bool]:
    rng = rng or random
    if rng.random() * 100 < GOLD_CHANCE:
        return GOLD_AMOUNT, True
    low, high = sorted((DROP_MIN, DROP_MAX))
    return rng.randint(low, high), False


async def start(db, ends_at: int) -> None:
    STATE.update({"status": "live", "started_at": now(), "ends_at": ends_at, "winner": None, "top": [], "totals": None,
                  "next_drop": now() + 600})
    await save(db)


async def finish(db) -> dict:
    board = await standings(db, 3)
    teams = board["teams"]
    elves, deer = teams["elves"]["total"], teams["reindeer"]["total"]
    winner = None if elves == deer else ("elves" if elves > deer else "reindeer")
    perk_ids = [r["user_id"] for r in await db.fetch_all("SELECT user_id FROM xmas_members WHERE team = ?", winner)] if winner else []
    STATE.update({"status": "ended", "winner": winner, "top": [r["user_id"] for r in board["top"]], "perk_ids": perk_ids, "cleaned": False,
                  "totals": {k: v["total"] for k, v in teams.items()},
                  "perk_until": now() + PRIZE_DAYS * 86400 if winner and PRIZE_DAYS else 0, "frenzy_until": 0})
    await save(db)
    await load(db)
    return {"winner": winner, "teams": teams, "top": board["top"]}


async def reset(db, keep_perk: bool = True) -> None:
    keep = {k: STATE.get(k) for k in ("winner", "perk_until", "perk_ids")} if keep_perk and STATE.get("perk_until", 0) > now() else {}
    if keep and not keep.get("perk_ids") and keep.get("winner"):
        keep["perk_ids"] = [r["user_id"] for r in await db.fetch_all("SELECT user_id FROM xmas_members WHERE team = ?", keep["winner"])]
    await db.execute("DELETE FROM xmas_members")
    await db.execute("DELETE FROM xmas_log")
    STATE.clear()
    STATE.update(json.loads(json.dumps(DEFAULT_STATE)))
    STATE.update(keep)
    await save(db)
    await load(db)


async def recent_log(db, limit: int = 15):
    return await db.fetch_all("SELECT * FROM xmas_log ORDER BY id DESC LIMIT ?", limit)
