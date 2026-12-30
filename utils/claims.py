import re

from database import now

PREFIX = "?"
NAME = re.compile(r"^[a-z0-9_-]{2,32}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS claim_commands (
    name TEXT PRIMARY KEY,
    chests INTEGER NOT NULL DEFAULT 1,
    presents INTEGER NOT NULL DEFAULT 0,
    role_id BIGINT,
    repeat_hours INTEGER NOT NULL DEFAULT 0,
    max_uses INTEGER NOT NULL DEFAULT 0,
    ends_at BIGINT,
    message TEXT,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS claim_uses (
    name TEXT NOT NULL,
    user_id BIGINT NOT NULL,
    times INTEGER NOT NULL DEFAULT 1,
    last_at BIGINT NOT NULL,
    PRIMARY KEY (name, user_id)
);
ALTER TABLE claim_commands ADD COLUMN IF NOT EXISTS needs_tag BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE claim_commands ADD COLUMN IF NOT EXISTS auto_tag BOOLEAN NOT NULL DEFAULT FALSE;
"""

FIELDS = ("chests", "presents", "role_id", "repeat_hours", "max_uses", "ends_at", "message", "enabled", "needs_tag", "auto_tag")
CACHE: dict[str, dict] = {}


async def setup(db) -> None:
    await db.execute(SCHEMA)
    await refresh(db)


async def refresh(db) -> dict[str, dict]:
    rows = await db.fetch_all("SELECT * FROM claim_commands")
    CACHE.clear()
    CACHE.update({r["name"]: dict(r) for r in rows})
    return CACHE


def parse(content: str) -> str | None:
    text = content.strip()
    if not text.startswith(PREFIX) or len(text) < 3:
        return None
    name = text[1:].split(maxsplit=1)[0].lower()
    return name if name in CACHE else None


async def listing(db) -> list[dict]:
    rows = await db.fetch_all("SELECT c.*, COALESCE(SUM(u.times), 0)::bigint AS uses, COUNT(u.user_id) AS people "
                              "FROM claim_commands c LEFT JOIN claim_uses u ON u.name = c.name GROUP BY c.name ORDER BY c.created_at")
    return [dict(r) for r in rows]


async def save(db, name: str, data: dict, original: str | None = None) -> dict:
    values = [bool(data.get(k)) if k in ("needs_tag", "auto_tag") else data.get(k) for k in FIELDS]
    if original and original != name:
        await db.execute("UPDATE claim_commands SET name = ? WHERE name = ?", name, original)
        await db.execute("UPDATE claim_uses SET name = ? WHERE name = ?", name, original)
    await db.execute(
        "INSERT INTO claim_commands (name, chests, presents, role_id, repeat_hours, max_uses, ends_at, message, enabled, needs_tag, auto_tag, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (name) DO UPDATE SET chests = EXCLUDED.chests, presents = EXCLUDED.presents, "
        "role_id = EXCLUDED.role_id, repeat_hours = EXCLUDED.repeat_hours, max_uses = EXCLUDED.max_uses, ends_at = EXCLUDED.ends_at, "
        "message = EXCLUDED.message, enabled = EXCLUDED.enabled, needs_tag = EXCLUDED.needs_tag, auto_tag = EXCLUDED.auto_tag", name, *values, now())
    await refresh(db)
    return CACHE[name]


async def delete(db, name: str) -> bool:
    row = await db.fetch_one("DELETE FROM claim_commands WHERE name = ? RETURNING name", name)
    await db.execute("DELETE FROM claim_uses WHERE name = ?", name)
    await refresh(db)
    return row is not None


async def reset_uses(db, name: str) -> None:
    await db.execute("DELETE FROM claim_uses WHERE name = ?", name)


def tag_roles() -> set[int]:
    return {c["role_id"] for c in CACHE.values() if c["needs_tag"] and c["role_id"]}


def auto_commands() -> list[str]:
    return [n for n, c in CACHE.items() if c["enabled"] and c["auto_tag"]]


async def claim(db, name: str, user_id: int, t: int | None = None, tag: bool = True) -> dict:
    t = t or now()
    cmd = CACHE.get(name)
    if cmd is None or not cmd["enabled"]:
        return {"error": "off"}
    if cmd["needs_tag"] and not tag:
        return {"error": "tag"}
    if cmd["ends_at"] and t >= cmd["ends_at"]:
        return {"error": "ended"}
    if cmd["max_uses"]:
        total = await db.fetch_one("SELECT COALESCE(SUM(times), 0)::bigint AS n FROM claim_uses WHERE name = ?", name)
        if total["n"] >= cmd["max_uses"]:
            return {"error": "gone"}
    used = await db.fetch_one("SELECT times, last_at FROM claim_uses WHERE name = ? AND user_id = ?", name, user_id)
    if used:
        if not cmd["repeat_hours"]:
            return {"error": "done", "at": used["last_at"]}
        ready = used["last_at"] + cmd["repeat_hours"] * 3600
        if t < ready:
            return {"error": "wait", "at": ready}
        row = await db.fetch_one("UPDATE claim_uses SET times = times + 1, last_at = ? WHERE name = ? AND user_id = ? AND last_at = ? "
                                 "RETURNING times", t, name, user_id, used["last_at"])
    else:
        row = await db.fetch_one("INSERT INTO claim_uses (name, user_id, last_at) VALUES (?, ?, ?) ON CONFLICT DO NOTHING RETURNING times",
                                 name, user_id, t)
    if row is None:
        return {"error": "done", "at": t}
    if cmd["chests"]:
        from utils import growth as G
        await G.give_chests(db, user_id, cmd["chests"])
    presents = 0
    if cmd["presents"]:
        from utils import xmas as X
        if X.live(t) and await X.add(db, user_id, cmd["presents"], f"{PREFIX}{name}") is not None:
            presents = cmd["presents"]
    nxt = t + cmd["repeat_hours"] * 3600 if cmd["repeat_hours"] else None
    return {"chests": cmd["chests"], "presents": presents, "role_id": cmd["role_id"], "times": row["times"], "next": nxt,
            "message": cmd["message"]}
