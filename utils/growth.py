from database import now

SCHEMA = """
CREATE TABLE IF NOT EXISTS invite_joins (
    member_id BIGINT PRIMARY KEY,
    inviter_id BIGINT,
    code TEXT,
    joined_at BIGINT NOT NULL,
    msgs INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    flagged TEXT,
    rewarded_at BIGINT
);
CREATE INDEX IF NOT EXISTS invite_joins_inviter ON invite_joins (inviter_id, status);
CREATE TABLE IF NOT EXISTS invite_links (
    code TEXT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    created_at BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS bump_log (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS bump_log_user ON bump_log (user_id);
"""

INVITE_CHESTS = 3
INVITE_MESSAGES = 20
INVITE_DAYS = 3
MIN_ACCOUNT_DAYS = 14
BUMP_CHESTS = 1
BUMP_EVERY = 7200
SETTINGS = {
    "invite_chests": ("INVITE_CHESTS", 0, 50), "invite_messages": ("INVITE_MESSAGES", 0, 1000), "invite_days": ("INVITE_DAYS", 0, 60),
    "min_account_days": ("MIN_ACCOUNT_DAYS", 0, 365), "bump_chests": ("BUMP_CHESTS", 0, 20),
}


async def setup(db) -> None:
    await db.execute(SCHEMA)


async def record_join(db, member_id: int, inviter_id: int | None, code: str | None, flagged: str | None) -> str:
    existing = await db.fetch_one("SELECT status FROM invite_joins WHERE member_id = ?", member_id)
    if existing:
        await db.execute("UPDATE invite_joins SET status = CASE WHEN status = 'rewarded' THEN 'rewarded' ELSE 'rejoined' END "
                         "WHERE member_id = ?", member_id)
        return "rejoined"
    status = "pending" if inviter_id and not flagged and inviter_id != member_id else "ignored"
    await db.execute("INSERT INTO invite_joins (member_id, inviter_id, code, joined_at, status, flagged) VALUES (?, ?, ?, ?, ?, ?)",
                     member_id, inviter_id, code, now(), status, flagged)
    return status


async def mark_left(db, member_id: int) -> None:
    await db.execute("UPDATE invite_joins SET status = 'left' WHERE member_id = ? AND status = 'pending'", member_id)


async def pending_ids(db) -> set[int]:
    return {r["member_id"] for r in await db.fetch_all("SELECT member_id FROM invite_joins WHERE status = 'pending'")}


async def add_messages(db, counts: dict[int, int]) -> None:
    if not counts:
        return
    ids, amounts = list(counts), list(counts.values())
    await db.execute("UPDATE invite_joins j SET msgs = j.msgs + c.n FROM unnest(?::bigint[], ?::int[]) AS c(id, n) "
                     "WHERE j.member_id = c.id AND j.status = 'pending'", ids, amounts)


async def ready(db) -> list:
    return await db.fetch_all("SELECT * FROM invite_joins WHERE status = 'pending' AND msgs >= ? AND joined_at <= ?",
                              INVITE_MESSAGES, now() - int(INVITE_DAYS * 86400))


async def reward(db, member_id: int) -> dict | None:
    row = await db.fetch_one("UPDATE invite_joins SET status = 'rewarded', rewarded_at = ? WHERE member_id = ? AND status = 'pending' "
                             "RETURNING inviter_id", now(), member_id)
    if row is None or not row["inviter_id"]:
        return None
    if INVITE_CHESTS:
        await give_chests(db, row["inviter_id"], INVITE_CHESTS)
    return {"inviter_id": row["inviter_id"], "total": await rewarded_count(db, row["inviter_id"])}


async def give_chests(db, user_id: int, amount: int) -> None:
    await db.execute("INSERT INTO chest_state (user_id, bonus) VALUES (?, ?) "
                     "ON CONFLICT (user_id) DO UPDATE SET bonus = chest_state.bonus + EXCLUDED.bonus", user_id, amount)


async def rewarded_count(db, user_id: int) -> int:
    row = await db.fetch_one("SELECT COUNT(*) AS n FROM invite_joins WHERE inviter_id = ? AND status = 'rewarded'", user_id)
    return row["n"] if row else 0


async def stats(db, user_id: int) -> dict:
    rows = await db.fetch_all("SELECT status, COUNT(*) AS n FROM invite_joins WHERE inviter_id = ? GROUP BY status", user_id)
    by = {r["status"]: r["n"] for r in rows}
    pending = await db.fetch_all("SELECT member_id, msgs, joined_at FROM invite_joins WHERE inviter_id = ? AND status = 'pending' "
                                 "ORDER BY joined_at DESC LIMIT 5", user_id)
    bumps = await db.fetch_one("SELECT COUNT(*) AS n FROM bump_log WHERE user_id = ?", user_id)
    return {"rewarded": by.get("rewarded", 0), "pending": by.get("pending", 0), "left": by.get("left", 0) + by.get("rejoined", 0),
            "ignored": by.get("ignored", 0), "waiting": list(pending), "bumps": bumps["n"] if bumps else 0}


async def leaderboard(db, limit: int = 10) -> list:
    return await db.fetch_all(
        "SELECT inviter_id AS user_id, COUNT(*) AS n FROM invite_joins WHERE status = 'rewarded' AND inviter_id IS NOT NULL "
        "GROUP BY inviter_id ORDER BY n DESC, MIN(rewarded_at) ASC LIMIT ?", limit)


async def bump_leaderboard(db, since: int, limit: int = 10) -> list:
    return await db.fetch_all("SELECT user_id, COUNT(*) AS n FROM bump_log WHERE created_at >= ? GROUP BY user_id "
                              "ORDER BY n DESC, MAX(created_at) ASC LIMIT ?", since, limit)


async def link_of(db, user_id: int) -> str | None:
    row = await db.fetch_one("SELECT code FROM invite_links WHERE user_id = ? ORDER BY created_at DESC LIMIT 1", user_id)
    return row["code"] if row else None


async def save_link(db, code: str, user_id: int) -> None:
    await db.execute("INSERT INTO invite_links (code, user_id, created_at) VALUES (?, ?, ?) ON CONFLICT (code) DO NOTHING",
                     code, user_id, now())


async def link_owner(db, code: str) -> int | None:
    row = await db.fetch_one("SELECT user_id FROM invite_links WHERE code = ?", code)
    return row["user_id"] if row else None


async def log_bump(db, user_id: int) -> int:
    await db.execute("INSERT INTO bump_log (user_id, created_at) VALUES (?, ?)", user_id, now())
    row = await db.fetch_one("SELECT COUNT(*) AS n FROM bump_log WHERE user_id = ?", user_id)
    return row["n"] if row else 1
