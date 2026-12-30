import base64
import hashlib
import hmac
import os
import re

import config
from database import now

SCHEMA = """
CREATE TABLE IF NOT EXISTS ticket_links (
    ticket_id BIGINT PRIMARY KEY,
    secret TEXT NOT NULL,
    set_by BIGINT NOT NULL,
    set_at BIGINT NOT NULL
);
"""

LINK = re.compile(r"https?://(?:www\.|web\.)?roblox\.com/(?:share\?[^\s<>]*code=[^\s<>]+|games/\d+[^\s<>]*privateServerLinkCode=[^\s<>]+)", re.I)
URL = re.compile(r"https://[^\s<>]{4,500}")
CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{2,30}[A-Za-z0-9]")
CHAT_CODE = re.compile(r"(?:(?:private\s*)?(?:server\s*)?code\s*(?:is)?\s*[:=-]?\s*)?([A-Za-z0-9-]{4,20})[.!]?", re.I)
CODE_GAMES = {"AOTR"}


def _key() -> bytes:
    return hashlib.sha256(b"aether-ticket-link:" + (config.PROXY_SECRET or config.TOKEN).encode()).digest()


def _stream(key: bytes, nonce: bytes, size: int) -> bytes:
    out = b""
    counter = 0
    while len(out) < size:
        out += hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        counter += 1
    return out[:size]


def seal(text: str) -> str:
    key, nonce, raw = _key(), os.urandom(16), text.encode()
    body = bytes(a ^ b for a, b in zip(raw, _stream(key, nonce, len(raw))))
    tag = hmac.new(key, b"tag" + nonce + body, hashlib.sha256).digest()[:16]
    return base64.urlsafe_b64encode(nonce + tag + body).decode()


def unseal(secret: str) -> str | None:
    try:
        blob = base64.urlsafe_b64decode(secret.encode())
    except ValueError:
        return None
    key, nonce, tag, body = _key(), blob[:16], blob[16:32], blob[32:]
    if not hmac.compare_digest(tag, hmac.new(key, b"tag" + nonce + body, hashlib.sha256).digest()[:16]):
        return None
    return bytes(a ^ b for a, b in zip(body, _stream(key, nonce, len(body)))).decode()


def clean(text: str) -> str | None:
    text = (text or "").strip()
    match = LINK.search(text) or URL.fullmatch(text) or CODE.fullmatch(text)
    return match.group(0) if match else None


def is_link(value: str) -> bool:
    return value.startswith("https://")


def uses_code(game: str) -> bool:
    return game in CODE_GAMES


def find_code(text: str) -> str | None:
    text = (text or "").strip()
    match = CHAT_CODE.fullmatch(text)
    if not match:
        return None
    code = match.group(1).strip("-")
    prefixed = match.group(0).lower().lstrip().startswith(("code", "server", "private"))
    if len(code) < 4 or not any(c.isdigit() for c in code) and not prefixed:
        return None
    return code


def find(text: str) -> str | None:
    match = LINK.search(text or "")
    return match.group(0) if match else None


async def setup(db) -> None:
    await db.execute(SCHEMA)


async def save(db, ticket_id: int, link: str, user_id: int) -> bool:
    replaced = await db.fetch_one("SELECT 1 FROM ticket_links WHERE ticket_id = ?", ticket_id) is not None
    await db.execute(
        "INSERT INTO ticket_links (ticket_id, secret, set_by, set_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (ticket_id) DO UPDATE SET secret = EXCLUDED.secret, set_by = EXCLUDED.set_by, set_at = EXCLUDED.set_at",
        ticket_id, seal(link), user_id, now())
    return replaced


async def load(db, ticket_id: int) -> dict | None:
    row = await db.fetch_one("SELECT * FROM ticket_links WHERE ticket_id = ?", ticket_id)
    if row is None:
        return None
    return {"link": unseal(row["secret"]), "set_by": row["set_by"], "set_at": row["set_at"]}


async def first_view(db, ticket_id: int, user_id: int, since: int) -> bool:
    return await db.fetch_one(
        "SELECT 1 FROM ticket_events WHERE ticket_id = ? AND type = 'link_viewed' AND actor_id = ? AND created_at >= ? LIMIT 1",
        ticket_id, user_id, since) is None


async def remove(db, ticket_id: int) -> None:
    await db.execute("DELETE FROM ticket_links WHERE ticket_id = ?", ticket_id)


async def purge(db) -> int:
    rows = await db.fetch_all(
        "DELETE FROM ticket_links l USING tickets t WHERE t.id = l.ticket_id AND t.closed_at IS NOT NULL RETURNING l.ticket_id")
    return len(rows)


async def has_link(db, ticket_id: int) -> bool:
    return await db.fetch_one("SELECT 1 FROM ticket_links WHERE ticket_id = ?", ticket_id) is not None
