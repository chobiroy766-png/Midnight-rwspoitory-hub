import re
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

import config
from utils.vouch_card import FONT_DIR, WEIGHTS, _clean, _cover, _open

W = 900
PAD = 24
AVATAR = 40
TEXT_X = PAD + AVATAR + 16
TEXT_W = W - TEXT_X - PAD
LINE = 22
PAGE_BODY = 2600
GROUP_SECONDS = 7 * 60

BG = (49, 51, 56)
HEADER_BG = (30, 31, 34)
TILE_BG = (43, 45, 49)
TEXT = (219, 222, 225)
NAME = (242, 243, 245)
MUTED = (148, 155, 164)
LINK = (0, 168, 252)
BOT_BADGE = (88, 101, 242)
ACCENT = tuple((config.BRAND_COLOR >> shift) & 0xFF for shift in (16, 8, 0))


@dataclass
class Entry:
    author_id: int
    author_name: str
    color: tuple[int, int, int] | None
    is_bot: bool
    created_at: datetime
    text: str
    images: list[bytes] = field(default_factory=list)
    files: list[str] = field(default_factory=list)


@dataclass
class TicketInfo:
    ticket_id: int
    customer: str
    helper: str
    game: str
    runs: int
    status: str
    opened: datetime
    closed: datetime
    closed_by: str
    reason: str


@lru_cache
def _font(size: int, weight: str = "regular") -> ImageFont.FreeTypeFont:
    for name in WEIGHTS[weight]:
        path = FONT_DIR / name
        try:
            return ImageFont.truetype(str(path) if path.exists() else name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


MARKDOWN = [
    (re.compile(r"^#{1,3} ", re.M), ""),
    (re.compile(r"^-# ", re.M), ""),
    (re.compile(r"^>>> ?", re.M), ""),
    (re.compile(r"^> ?", re.M), ""),
    (re.compile(r"\*\*|__|~~|`"), ""),
    (re.compile(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])"), r"\1"),
]


def strip_markdown(text: str) -> str:
    for pattern, repl in MARKDOWN:
        text = pattern.sub(repl, text)
    return text


def _wrap(text: str, font, width: int, max_lines: int = 80) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split(" "):
            trial = f"{line} {word}" if line else word
            if font.getlength(trial) <= width:
                line = trial
                continue
            if line:
                lines.append(line)
            while font.getlength(word) > width:
                cut = len(word)
                while cut > 1 and font.getlength(word[:cut]) > width:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        lines.append(line)
    if len(lines) > max_lines:
        lines = lines[:max_lines] + ["… (message shortened, see .txt transcript)"]
    return lines


def _thumbnail(data: bytes) -> Image.Image | None:
    try:
        image = Image.open(BytesIO(data))
        image.draft("RGB", (760, 520))
        image.thumbnail((380, 260), Image.LANCZOS, reducing_gap=2.0)
        return image.convert("RGBA")
    except Exception:
        return None


@dataclass
class _Block:
    entry: Entry
    header: bool
    lines: list[str]
    thumbs: list[Image.Image]
    height: int


def _blocks(entries: list[Entry]) -> list[_Block]:
    blocks, previous = [], None
    body = _font(15)
    for entry in entries:
        header = (previous is None or previous.author_id != entry.author_id
                  or (entry.created_at - previous.created_at).total_seconds() > GROUP_SECONDS)
        text = _clean_keep_lines(entry.text)
        lines = _wrap(text, body, TEXT_W) if text else []
        thumbs = [t for t in (_thumbnail(d) for d in entry.images) if t is not None]
        height = (16 + LINE if header else 2) + len(lines) * LINE
        height += sum(t.height + 8 for t in thumbs) + len(entry.files) * 52
        blocks.append(_Block(entry, header, lines, thumbs, height + 2))
        previous = entry
    return blocks


def _clean_keep_lines(text: str) -> str:
    return "\n".join(_clean(line) if line.strip() else "" for line in text.split("\n")).strip("\n")


def _circle(image: Image.Image, size: int) -> Image.Image:
    image = _cover(image, (size, size))
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    image.putalpha(mask.resize((size, size), Image.LANCZOS))
    return image


def _header_height() -> int:
    return 24 + 56 + 24 + 3 * 52 + 12


def _draw_header(canvas: Image.Image, info: TicketInfo, logo: Image.Image | None, messages: int) -> None:
    draw = ImageDraw.Draw(canvas)
    height = _header_height()
    draw.rectangle((0, 0, W, height), fill=HEADER_BG)
    draw.rectangle((0, 0, W, 4), fill=ACCENT)
    x = PAD
    if logo is not None:
        icon = _cover(logo, (56, 56))
        mask = Image.new("L", (56, 56), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, 55, 55), radius=12, fill=255)
        canvas.paste(icon, (PAD, 24), mask)
        x += 56 + 16
    draw.text((x, 30), f"Ticket #{info.ticket_id:04d} · Transcript", font=_font(22, "bold"), fill=NAME)
    draw.text((x, 60), config.BRAND_NAME.upper(), font=_font(12, "semibold"), fill=ACCENT)

    fields = [
        ("CUSTOMER", info.customer), ("HELPER", info.helper), ("GAME", f"{info.game} · {info.runs} runs"),
        ("STATUS", info.status), ("MESSAGES", str(messages)), ("CLOSED BY", info.closed_by),
        ("OPENED", f"{info.opened:%d %b %Y · %H:%M} UTC"), ("CLOSED", f"{info.closed:%d %b %Y · %H:%M} UTC"),
        ("REASON", info.reason),
    ]
    col_w = (W - PAD * 2 - 16) / 3
    for i, (label, value) in enumerate(fields):
        cx = PAD + (i % 3) * (col_w + 8)
        cy = 104 + (i // 3) * 52
        draw.rounded_rectangle((cx, cy, cx + col_w, cy + 44), radius=8, fill=TILE_BG)
        draw.text((cx + 12, cy + 7), label, font=_font(10, "semibold"), fill=MUTED)
        value = _clean(value) or "—"
        font = _font(14, "semibold")
        while value and font.getlength(value) > col_w - 24:
            value = value[:-2] + "…"
        draw.text((cx + 12, cy + 21), value, font=font, fill=TEXT)


def _draw_block(canvas: Image.Image, block: _Block, y: int, avatars: dict[int, Image.Image]) -> None:
    draw = ImageDraw.Draw(canvas)
    entry = block.entry
    if block.header:
        y += 16
        avatar = avatars.get(entry.author_id)
        if avatar is not None:
            canvas.paste(avatar, (PAD, y), avatar)
        else:
            draw.ellipse((PAD, y, PAD + AVATAR, y + AVATAR), fill=TILE_BG)
            draw.text((PAD + AVATAR / 2, y + AVATAR / 2), (_clean(entry.author_name)[:1] or "?").upper(),
                      font=_font(16, "bold"), fill=NAME, anchor="mm")
        name_font = _font(16, "semibold")
        name = _clean(entry.author_name) or "Unknown"
        draw.text((TEXT_X, y), name, font=name_font, fill=entry.color or NAME)
        x = TEXT_X + name_font.getlength(name) + 8
        if entry.is_bot:
            draw.rounded_rectangle((x, y + 3, x + 30, y + 19), radius=4, fill=BOT_BADGE)
            draw.text((x + 15, y + 11), "APP", font=_font(10, "bold"), fill=(255, 255, 255), anchor="mm")
            x += 38
        draw.text((x, y + 4), f"{entry.created_at:%d.%m.%Y %H:%M}", font=_font(12), fill=MUTED)
        y += LINE
    else:
        y += 2

    body = _font(15)
    for line in block.lines:
        draw.text((TEXT_X, y), line, font=body, fill=TEXT)
        y += LINE
    for thumb in block.thumbs:
        y += 4
        mask = Image.new("L", thumb.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, thumb.width - 1, thumb.height - 1), radius=8, fill=255)
        canvas.paste(thumb, (TEXT_X, y), mask)
        y += thumb.height + 4
    for name in entry.files:
        y += 6
        draw.rounded_rectangle((TEXT_X, y, TEXT_X + 380, y + 40), radius=8, fill=HEADER_BG, outline=TILE_BG)
        draw.text((TEXT_X + 14, y + 20), "FILE", font=_font(11, "bold"), fill=MUTED, anchor="lm")
        label = _clean(name)
        while label and _font(14, "medium").getlength(label) > 300:
            label = label[:-2] + "…"
        draw.text((TEXT_X + 56, y + 20), label, font=_font(14, "medium"), fill=LINK, anchor="lm")
        y += 46


def render(info: TicketInfo, entries: list[Entry], avatars: dict[int, bytes], logo: bytes | None = None) -> list[BytesIO]:
    circles = {uid: _circle(img, AVATAR) for uid, data in avatars.items() if (img := _open(data)) is not None}
    blocks = _blocks(entries)

    pages: list[list[_Block]] = [[]]
    used = 0
    for block in blocks:
        if pages[-1] and used + block.height > PAGE_BODY:
            pages.append([])
            used = 0
        pages[-1].append(block)
        used += block.height

    logo_img = _open(logo)
    out = []
    for number, page in enumerate(pages, start=1):
        top = _header_height() if number == 1 else 0
        if page and not page[0].header:
            page[0].header = True
            page[0].height += 14 + LINE
        body = sum(b.height for b in page) or 40
        height = top + 8 + body + 24 + 40
        canvas = Image.new("RGBA", (W, height), BG + (255,))
        if number == 1:
            _draw_header(canvas, info, logo_img, len(entries))
        y = top + 8
        if not page:
            ImageDraw.Draw(canvas).text((PAD, y + 12), "No messages in this ticket.", font=_font(15), fill=MUTED)
        for block in page:
            _draw_block(canvas, block, y, circles)
            y += block.height
        footer = f"Page {number}/{len(pages)} · {config.BRAND_NAME} · Ticket #{info.ticket_id:04d}"
        ImageDraw.Draw(canvas).text((W / 2, height - 24), footer, font=_font(12, "medium"), fill=MUTED, anchor="mm")

        buffer = BytesIO()
        canvas.convert("RGB").save(buffer, "PNG", optimize=True)
        buffer.seek(0)
        out.append(buffer)
    return out


def render_text(info: TicketInfo, entries: list[Entry], raw: list[str]) -> BytesIO:
    head = [
        f"{config.BRAND_NAME} · Ticket #{info.ticket_id:04d} transcript",
        f"Customer: {info.customer} | Helper: {info.helper} | Game: {info.game} ({info.runs} runs)",
        f"Status: {info.status} | Opened: {info.opened:%Y-%m-%d %H:%M} UTC | Closed: {info.closed:%Y-%m-%d %H:%M} UTC",
        f"Closed by: {info.closed_by} | Reason: {info.reason} | Messages: {len(entries)}",
        "=" * 80,
        "",
    ]
    return BytesIO("\n".join(head + raw).encode("utf-8"))
