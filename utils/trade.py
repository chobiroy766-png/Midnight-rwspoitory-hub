import io
import json
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

import config
from database import now
from utils import chest as K

SCHEMA = """
CREATE TABLE IF NOT EXISTS chest_trades (
    id BIGSERIAL PRIMARY KEY,
    a_id BIGINT NOT NULL,
    b_id BIGINT NOT NULL,
    a_items TEXT NOT NULL,
    b_items TEXT NOT NULL,
    a_value INTEGER NOT NULL,
    b_value INTEGER NOT NULL,
    kind TEXT NOT NULL DEFAULT 'trade',
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS chest_trades_a ON chest_trades (a_id);
CREATE INDEX IF NOT EXISTS chest_trades_b ON chest_trades (b_id);
"""

W, H = 1200, 620
SLOTS = 5
TILE = 136
SLOT_GAP = 18
PANEL = 540
INK = (236, 238, 246)
MUTED = (132, 136, 160)
GREEN = (48, 209, 88)
SIDE_COLORS = ((100, 210, 255), (255, 159, 10))


class TradeError(Exception):
    pass


async def setup(db) -> None:
    await db.execute(SCHEMA)


def total(items: dict[str, int], counts: dict[str, int]) -> int:
    return sum(K.value_of(i, counts) * q for i, q in items.items())


async def execute(db, a_id: int, b_id: int, a_items: dict[str, int], b_items: dict[str, int], kind: str = "trade") -> dict:
    if not a_items and not b_items:
        raise TradeError("Nothing to trade.")
    counts = await K.copies(db)
    a_value, b_value = total(a_items, counts), total(b_items, counts)
    t = now()
    new: dict[int, list[str]] = {a_id: [], b_id: []}
    async with db.pool.acquire() as conn, conn.transaction():
        for uid in sorted({a_id, b_id}):
            await conn.execute("SELECT pg_advisory_xact_lock($1)", uid)
        for giver, items in ((a_id, a_items), (b_id, b_items)):
            for item_id, qty in items.items():
                left = await conn.fetchval(
                    "UPDATE chest_items SET count = count - $3 WHERE user_id = $1 AND item_id = $2 AND count >= $3 RETURNING count",
                    giver, item_id, qty)
                if left is None:
                    raise TradeError(f"<@{giver}> doesn't have {qty}× {K.catalog()[item_id]['name']} anymore.")
                if left == 0:
                    await conn.execute("DELETE FROM chest_items WHERE user_id = $1 AND item_id = $2", giver, item_id)
        for taker, items in ((b_id, a_items), (a_id, b_items)):
            for item_id, qty in items.items():
                count = await conn.fetchval(
                    "INSERT INTO chest_items (user_id, item_id, count, first_at) VALUES ($1, $2, $3, $4) "
                    "ON CONFLICT (user_id, item_id) DO UPDATE SET count = chest_items.count + EXCLUDED.count RETURNING count",
                    taker, item_id, qty, t)
                if count == qty:
                    new[taker].append(item_id)
        trade_id = await conn.fetchval(
            "INSERT INTO chest_trades (a_id, b_id, a_items, b_items, a_value, b_value, kind, created_at) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8) RETURNING id",
            a_id, b_id, json.dumps(a_items), json.dumps(b_items), a_value, b_value, kind, t)
    return {"id": trade_id, "new": new, "a_value": a_value, "b_value": b_value}


async def history(db, user_id: int, limit: int = 10) -> list[dict]:
    rows = await db.fetch_all("SELECT * FROM chest_trades WHERE a_id = ? OR b_id = ? ORDER BY id DESC LIMIT ?", user_id, user_id, limit)
    return [{**dict(r), "a_items": json.loads(r["a_items"]), "b_items": json.loads(r["b_items"])} for r in rows]


@lru_cache(maxsize=8)
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(config.ASSETS / "fonts" / name), size)


@lru_cache(maxsize=256)
def _tile(item_id: str) -> Image.Image | None:
    path = K.image(item_id)
    return Image.open(path).convert("RGBA").resize((TILE, TILE), Image.LANCZOS) if path else None


def clean(name: str) -> str:
    text = "".join(c for c in name if ord(c) < 0x2000).strip()
    return text or "Player"


def _fit(draw: ImageDraw.ImageDraw, text: str, font, width: int) -> str:
    if draw.textlength(text, font=font) <= width:
        return text
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def _rgb(color: int) -> tuple[int, int, int]:
    return (color >> 16) & 255, (color >> 8) & 255, color & 255


def _gem(draw: ImageDraw.ImageDraw, x: int, y: int, s: int) -> None:
    draw.polygon([(x + s * 0.2, y), (x + s * 0.8, y), (x + s, y + s * 0.32), (x + s * 0.5, y + s), (x, y + s * 0.32)], fill=(100, 210, 255))
    draw.polygon([(x + s * 0.2, y), (x + s * 0.8, y), (x + s, y + s * 0.32), (x, y + s * 0.32)], fill=(170, 236, 255))


def _pill(draw: ImageDraw.ImageDraw, right: int, y: int, text: str, fill, ink) -> None:
    font = _font("Poppins-SemiBold.ttf", 17)
    w = draw.textlength(text, font=font)
    draw.rounded_rectangle((right - w - 32, y, right, y + 34), radius=17, fill=fill)
    draw.text((right - w - 16, y + 17), text, font=font, fill=ink, anchor="lm")


def _slot_empty(draw: ImageDraw.ImageDraw, x: int, y: int) -> None:
    draw.rounded_rectangle((x, y, x + TILE, y + TILE), radius=22, fill=(21, 23, 40), outline=(48, 51, 72), width=2)
    cx, cy = x + TILE // 2, y + TILE // 2
    draw.line((cx - 12, cy, cx + 12, cy), fill=(64, 67, 92), width=3)
    draw.line((cx, cy - 12, cx, cy + 12), fill=(64, 67, 92), width=3)


def _slot_item(canvas: Image.Image, draw: ImageDraw.ImageDraw, x: int, y: int, item_id: str, qty: int) -> None:
    tile = _tile(item_id)
    if tile:
        canvas.alpha_composite(tile, (x, y))
    item = K.catalog()[item_id]
    font = _font("Poppins-SemiBold.ttf", 15)
    draw.text((x + TILE // 2, y + TILE + 16), _fit(draw, item["name"], font, TILE + 12), font=font,
              fill=_rgb(K.RARITIES[item["rarity"]][1]), anchor="mm")
    if qty > 1:
        badge = f"x{qty}"
        bf = _font("Poppins-Bold.ttf", 18)
        bw = draw.textlength(badge, font=bf)
        draw.rounded_rectangle((x + TILE - bw - 26, y + 8, x + TILE - 8, y + 38), radius=12, fill=(0, 0, 0))
        draw.text((x + TILE - bw - 17, y + 23), badge, font=bf, fill=INK, anchor="lm")


def _panel(canvas: Image.Image, x: int, y: int, name: str, items: dict[str, int], value: int, ready: bool, accent, done: bool) -> None:
    draw = ImageDraw.Draw(canvas)
    border = GREEN if ready or done else (54, 57, 78)
    draw.rounded_rectangle((x, y, x + PANEL, y + 470), radius=30, fill=(17, 19, 34), outline=border, width=3)
    draw.rounded_rectangle((x + 24, y + 26, x + 30, y + 72), radius=3, fill=accent)
    draw.text((x + 44, y + 22), "GAVE" if done else "GIVES", font=_font("Poppins-SemiBold.ttf", 15), fill=MUTED)
    big = _font("Poppins-Bold.ttf", 30)
    draw.text((x + 44, y + 38), _fit(draw, clean(name), big, 300), font=big, fill=INK)
    if done:
        _pill(draw, x + PANEL - 24, y + 30, "DONE", GREEN, (8, 30, 14))
    elif ready:
        _pill(draw, x + PANEL - 24, y + 30, "READY", GREEN, (8, 30, 14))
    else:
        _pill(draw, x + PANEL - 24, y + 30, "WAITING", (44, 47, 66), MUTED)
    _gem(draw, x + 44, y + 96, 24)
    draw.text((x + 78, y + 108), f"{value:,}", font=_font("Poppins-Bold.ttf", 26), fill=INK, anchor="lm")
    draw.text((x + PANEL - 24, y + 108), f"{sum(items.values())}/{SLOTS} items", font=_font("Poppins-Medium.ttf", 17), fill=MUTED, anchor="rm")
    entries = sorted(items.items(), key=lambda kv: (-K.rarity_rank(kv[0]), kv[0]))
    slots: list[tuple[str, int] | None] = list(entries)[:SLOTS] + [None] * (0 if done else max(0, SLOTS - sum(items.values())))
    top = y + 150
    for row, chunk in enumerate((slots[:3], slots[3:5])):
        row_w = len(chunk) * TILE + (len(chunk) - 1) * SLOT_GAP
        sx = x + (PANEL - row_w) // 2
        sy = top + row * (TILE + 40)
        for entry in chunk:
            if entry is None:
                _slot_empty(draw, sx, sy)
            else:
                _slot_item(canvas, draw, sx, sy, *entry)
            sx += TILE + SLOT_GAP


def balance(a_name: str, b_name: str, a_value: int, b_value: int) -> str:
    if not a_value and not b_value:
        return "Choose items to start"
    high, low = max(a_value, b_value), min(a_value, b_value)
    if low >= high * 0.85:
        return "Fair trade"
    return f"{clean(b_name if a_value > b_value else a_name)} gets +{high - low:,} value"


def board(a_name: str, b_name: str, a_items: dict[str, int], b_items: dict[str, int], counts: dict[str, int],
          ready: tuple[bool, bool] = (False, False), status: str = "", done: bool = False) -> bytes:
    canvas = Image.new("RGBA", (W, H), (9, 11, 22, 255))
    draw = ImageDraw.Draw(canvas)
    for i in range(40):
        draw.ellipse((W // 2 - 560 + i * 12, -300 + i * 6, W // 2 + 560 - i * 12, 300 - i * 6),
                     fill=(10 + i // 5, 12 + i // 5, 24 + i // 3))
    a_value, b_value = total(a_items, counts), total(b_items, counts)
    _panel(canvas, 40, 30, a_name, a_items, a_value, ready[0], SIDE_COLORS[0], done)
    _panel(canvas, W - 40 - PANEL, 30, b_name, b_items, b_value, ready[1], SIDE_COLORS[1], done)
    draw = ImageDraw.Draw(canvas)
    cx, cy = W // 2, 265
    draw.ellipse((cx - 30, cy - 30, cx + 30, cy + 30), fill=(26, 29, 48), outline=(70, 74, 100), width=2)
    for dy, sign in ((-8, 1), (8, -1)):
        yy = cy + dy
        draw.line((cx - 15, yy, cx + 15, yy), fill=INK, width=4)
        tip = cx + 15 * sign
        draw.polygon([(tip + 5 * sign, yy), (tip - 6 * sign, yy - 7), (tip - 6 * sign, yy + 7)], fill=INK)
    left, right, bar_y = 40, W - 40, 580
    total_value = a_value + b_value
    draw.rounded_rectangle((left, bar_y, right, bar_y + 12), radius=6, fill=(30, 33, 52))
    if total_value:
        split = left + (right - left) * a_value / total_value
        if a_value:
            draw.rounded_rectangle((left, bar_y, max(left + 12, split), bar_y + 12), radius=6, fill=SIDE_COLORS[0])
        if b_value:
            draw.rounded_rectangle((min(right - 12, split), bar_y, right, bar_y + 12), radius=6, fill=SIDE_COLORS[1])
        draw.rounded_rectangle((split - 3, bar_y - 6, split + 3, bar_y + 18), radius=3, fill=INK)
    text = status or balance(a_name, b_name, a_value, b_value)
    draw.text((W // 2, 548), text, font=_font("Poppins-Bold.ttf", 24), fill=GREEN if done else INK, anchor="mm")
    buf = io.BytesIO()
    canvas.convert("RGB").save(buf, "PNG")
    return buf.getvalue()
