import asyncio
import io
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from PIL import Image

from database import now

SCHEMA = """
CREATE TABLE IF NOT EXISTS helper_teams (
    user_id BIGINT NOT NULL,
    game TEXT NOT NULL,
    image BYTEA NOT NULL,
    note TEXT,
    updated_at BIGINT NOT NULL,
    PRIMARY KEY (user_id, game)
);
CREATE TABLE IF NOT EXISTS helper_hours (
    user_id BIGINT PRIMARY KEY,
    zone TEXT NOT NULL,
    start_hour INTEGER NOT NULL,
    end_hour INTEGER NOT NULL,
    days TEXT NOT NULL DEFAULT 'daily',
    updated_at BIGINT NOT NULL
);
"""

ZONES = {
    "Europe/Berlin": "EU",
    "Europe/London": "UK",
    "America/New_York": "US East",
    "America/Chicago": "US Central",
    "America/Los_Angeles": "US West",
    "America/Sao_Paulo": "Brazil",
    "Asia/Manila": "Asia",
    "Asia/Kolkata": "India",
    "Australia/Sydney": "Australia",
}
DAYS = {"daily": "every day", "weekdays": "Monday to Friday", "weekends": "on weekends"}
MAX_BYTES = 1_500_000


async def setup(db) -> None:
    await db.execute(SCHEMA)


def _shrink(raw: bytes) -> bytes:
    with Image.open(io.BytesIO(raw)) as img:
        img = img.convert("RGB")
        img.thumbnail((1400, 1400), Image.LANCZOS)
        for quality in (88, 80, 70, 60):
            out = io.BytesIO()
            img.save(out, "JPEG", quality=quality, optimize=True)
            if out.tell() <= MAX_BYTES:
                return out.getvalue()
    raise ValueError("too big")


async def shrink(raw: bytes) -> bytes:
    return await asyncio.to_thread(_shrink, raw)


async def save_team(db, user_id: int, game: str, image: bytes, note: str | None) -> None:
    await db.execute(
        "INSERT INTO helper_teams (user_id, game, image, note, updated_at) VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT (user_id, game) DO UPDATE SET image = EXCLUDED.image, note = EXCLUDED.note, updated_at = EXCLUDED.updated_at",
        user_id, game, image, note, now())


async def team(db, user_id: int, game: str):
    return await db.fetch_one("SELECT game, image, note, updated_at FROM helper_teams WHERE user_id = ? AND game = ?", user_id, game)


async def team_games(db, user_id: int) -> list[str]:
    rows = await db.fetch_all("SELECT game FROM helper_teams WHERE user_id = ? ORDER BY game", user_id)
    return [r["game"] for r in rows]


async def remove_team(db, user_id: int, game: str) -> bool:
    return bool(await db.execute("DELETE FROM helper_teams WHERE user_id = ? AND game = ?", user_id, game))


async def save_hours(db, user_id: int, zone: str, start: int, end: int, days: str) -> None:
    await db.execute(
        "INSERT INTO helper_hours (user_id, zone, start_hour, end_hour, days, updated_at) VALUES (?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (user_id) DO UPDATE SET zone = EXCLUDED.zone, start_hour = EXCLUDED.start_hour, "
        "end_hour = EXCLUDED.end_hour, days = EXCLUDED.days, updated_at = EXCLUDED.updated_at",
        user_id, zone, start, end, days, now())


async def hours(db, user_id: int):
    return await db.fetch_one("SELECT * FROM helper_hours WHERE user_id = ?", user_id)


async def clear_hours(db, user_id: int) -> bool:
    return bool(await db.execute("DELETE FROM helper_hours WHERE user_id = ?", user_id))


def _open_day(day: datetime, days: str) -> bool:
    return days == "daily" or (days == "weekdays" and day.weekday() < 5) or (days == "weekends" and day.weekday() >= 5)


def window(row, t: int | None = None) -> dict:
    zone = ZoneInfo(row["zone"])
    t = t or now()
    local = datetime.fromtimestamp(t, zone)
    start_h, end_h = row["start_hour"], row["end_hour"]
    length = (end_h - start_h) % 24 or 24
    for offset in range(-1, 8):
        day = (local + timedelta(days=offset)).replace(hour=0, minute=0, second=0, microsecond=0)
        if not _open_day(day, row["days"]):
            continue
        start = day.replace(hour=start_h)
        start_ts = int(start.timestamp())
        end_ts = start_ts + length * 3600
        if end_ts <= t:
            continue
        return {"start": start_ts, "end": end_ts, "now": start_ts <= t < end_ts,
                "region": ZONES.get(row["zone"], row["zone"]), "days": DAYS.get(row["days"], row["days"])}
    return {"start": None, "end": None, "now": False, "region": ZONES.get(row["zone"], row["zone"]), "days": DAYS.get(row["days"], row["days"])}


def stars(average: float | None) -> str:
    if not average:
        return "☆☆☆☆☆"
    full = int(round(average))
    return "★" * full + "☆" * (5 - full)


async def latest_comments(db, helper_id: int, limit: int = 3):
    return await db.fetch_all(
        "SELECT rating, comment, requester_id, created_at FROM vouches WHERE helper_id = ? AND comment IS NOT NULL AND comment <> '' "
        "ORDER BY created_at DESC LIMIT ?", helper_id, limit)
