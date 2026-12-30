import hashlib
import hmac
import math
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

import config

S = 2
W = 1200
PAD = 48
LINE = 40

WHITE = (255, 255, 255)
TEXT = (246, 245, 252)
MUTED = (186, 182, 204)
STAR_OFF = (255, 255, 255, 46)
GOLD_TOP, GOLD_BOTTOM = (255, 226, 120), (255, 166, 20)
ACCENT = tuple((config.BRAND_COLOR >> shift) & 0xFF for shift in (16, 8, 0))
ACCENT_2 = (255, 140, 66)

RATING_LABELS = {1: "Poor", 2: "Okay", 3: "Good", 4: "Great", 5: "Outstanding"}

FONT_DIR = config.ASSETS / "fonts"
WEIGHTS = {
    "regular": ("Poppins-Regular.ttf", "arial.ttf", "DejaVuSans.ttf"),
    "medium": ("Poppins-Medium.ttf", "arial.ttf", "DejaVuSans.ttf"),
    "semibold": ("Poppins-SemiBold.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"),
    "bold": ("Poppins-Bold.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"),
}


@dataclass
class HelperStats:
    vouches: int
    average: float | None
    rank: int | None = None


def verification_code(vouch_id: int, ticket_id: int, created_at: int) -> str:
    secret = (config.VOUCH_SECRET or config.TOKEN or "midnight").encode()
    digest = hmac.new(secret, f"{vouch_id}:{ticket_id}:{created_at}".encode(), hashlib.sha256).hexdigest()
    return f"{config.BRAND_SHORT}-{digest[:6].upper()}"


@lru_cache
def _serif(size: int) -> ImageFont.FreeTypeFont | None:
    path = FONT_DIR / "PlayfairDisplay-Black.ttf"
    try:
        font = ImageFont.truetype(str(path), size * S)
        font.set_variation_by_name("Black")
        return font
    except (OSError, ValueError):
        return None


@lru_cache
def _font(size: int, weight: str = "regular") -> ImageFont.FreeTypeFont:
    for name in WEIGHTS[weight]:
        path = FONT_DIR / name
        try:
            return ImageFont.truetype(str(path) if path.exists() else name, size * S)
        except OSError:
            continue
    return ImageFont.load_default(size * S)


def _s(*values: float) -> tuple[int, ...]:
    return tuple(round(v * S) for v in values)


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    kept = "".join(c for c in text if ord(c) < 0x250 or 0x2000 <= ord(c) <= 0x206F)
    return " ".join(kept.split())


def _width(text: str, font, tracking: float = 0) -> float:
    return font.getlength(text) / S + tracking * max(len(text) - 1, 0)


def _fit(text: str, font, width: float) -> str:
    if _width(text, font) <= width:
        return text
    while text and _width(text + "…", font) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def _wrap(text: str, font, width: float, max_lines: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if _width(trial, font) <= width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = _fit(word, font, width)
    if line:
        lines.append(line)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = _fit(lines[-1] + " …", font, width)
    return lines


def _open(data: bytes | None) -> Image.Image | None:
    if not data:
        return None
    try:
        image = Image.open(BytesIO(data))
        image.seek(0)
        return image.convert("RGBA")
    except (OSError, EOFError):
        return None


def _cover(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    scale = max(size[0] / image.width, size[1] / image.height)
    resized = image.resize((math.ceil(image.width * scale), math.ceil(image.height * scale)), Image.LANCZOS)
    left, top = (resized.width - size[0]) // 2, (resized.height - size[1]) // 2
    return resized.crop((left, top, left + size[0], top + size[1]))


def _layer(size) -> Image.Image:
    return Image.new("RGBA", size, (0, 0, 0, 0))


def _soft(canvas: Image.Image, layer: Image.Image, box, radius: float) -> None:
    margin = radius * 3
    x0, y0, x1, y1 = (max(0, v) for v in _s(box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin))
    x1, y1 = min(x1, canvas.width), min(y1, canvas.height)
    region = layer.crop((x0, y0, x1, y1)).filter(ImageFilter.GaussianBlur(radius * S))
    canvas.alpha_composite(region, (x0, y0))


def _text(canvas: Image.Image, xy, text: str, font, fill, anchor="la", tracking: float = 0, shadow: bool = True) -> None:
    x, y = xy
    if tracking:
        total = _width(text, font, tracking)
        x -= {"r": total, "m": total / 2}.get(anchor[0], 0)
        anchor = "l" + anchor[1]
    if shadow:
        layer = _layer(canvas.size)
        draw = ImageDraw.Draw(layer)
        _draw_text(draw, (x, y + 2), text, font, (0, 0, 0, 150), anchor, tracking)
        bbox = layer.getbbox()
        if bbox:
            _soft(canvas, layer, tuple(v / S for v in bbox), 3)
    _draw_text(ImageDraw.Draw(canvas), (x, y), text, font, fill, anchor, tracking)


def _draw_text(draw: ImageDraw.ImageDraw, xy, text, font, fill, anchor, tracking) -> None:
    x, y = xy
    if not tracking:
        draw.text(_s(x, y), text, font=font, fill=fill, anchor=anchor)
        return
    for char in text:
        draw.text(_s(x, y), char, font=font, fill=fill, anchor=anchor)
        x += _width(char, font) + tracking


def _background(height: int, art: Image.Image | None) -> Image.Image:
    size = _s(W, height)
    if art is not None:
        small = _cover(art.convert("RGB"), (W // 4, height // 4)).filter(ImageFilter.GaussianBlur(5))
        base = small.resize(size, Image.BICUBIC).convert("RGBA")
    else:
        g = Image.linear_gradient("L").resize(size)
        base = Image.composite(Image.new("RGBA", size, (14, 12, 20, 255)), Image.new("RGBA", size, (34, 24, 40, 255)), g)

    horizontal = Image.linear_gradient("L").rotate(90).resize(size).point(lambda v: 105 + v * 85 // 255)
    vertical = Image.linear_gradient("L").resize(size).point(lambda v: 90 + v * 100 // 255)
    darkness = ImageChops.lighter(horizontal.transpose(Image.FLIP_LEFT_RIGHT), vertical)
    base.alpha_composite(Image.composite(Image.new("RGBA", size, (8, 7, 12, 255)), _layer(size), darkness))

    glow = _layer((W // 8, height // 8))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((W // 8 - 70, height // 8 - 45, W // 8 + 30, height // 8 + 25), fill=ACCENT + (150,))
    gd.ellipse((-40, -40, 40, 25), fill=ACCENT + (70,))
    base.alpha_composite(glow.filter(ImageFilter.GaussianBlur(14)).resize(size, Image.BICUBIC))

    streak = Image.new("L", (W // 4, height // 4), 0)
    ImageDraw.Draw(streak).polygon([(W // 4 * 0.52, 0), (W // 4 * 0.64, 0), (W // 4 * 0.40, height // 4), (W // 4 * 0.28, height // 4)], fill=255)
    streak = streak.filter(ImageFilter.GaussianBlur(9)).resize(size, Image.BICUBIC).point(lambda v: v * 16 // 255)
    base.alpha_composite(Image.composite(Image.new("RGBA", size, (255, 255, 255, 255)), _layer(size), streak))

    noise = Image.effect_noise(size, 40).point(lambda v: 255 if v > 128 else 0)
    base.alpha_composite(Image.composite(Image.new("RGBA", size, (255, 255, 255, 7)), _layer(size), noise))
    return base


def _gradient(size, start=ACCENT, end=ACCENT_2, angle: float = 0) -> Image.Image:
    g = Image.linear_gradient("L").rotate(90 + angle, expand=False).resize(size)
    return Image.composite(Image.new("RGBA", size, end + (255,)), Image.new("RGBA", size, start + (255,)), g)


def _frame(canvas: Image.Image, radius: float = 30) -> Image.Image:
    w, h = canvas.size
    r = round(radius * S)
    border = Image.new("L", canvas.size, 0)
    d = ImageDraw.Draw(border)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=255)
    d.rounded_rectangle((2 * S, 2 * S, w - 1 - 2 * S, h - 1 - 2 * S), radius=r - 2 * S, fill=0)
    fade = Image.linear_gradient("L").rotate(45, expand=True).resize(canvas.size).point(lambda v: 255 - v * 200 // 255)
    canvas.paste(_gradient(canvas.size, angle=-45), (0, 0), ImageChops.multiply(border, fade))
    mask = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=255)
    canvas.putalpha(mask)
    return canvas


def _quote_mark(canvas: Image.Image, x: float, y: float, size: int) -> bool:
    font = _serif(size)
    if font is None:
        return False
    mask = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(mask).text(_s(x, y), "“", font=font, fill=255)
    canvas.paste(_gradient(canvas.size, angle=-30), (0, 0), mask)
    return True


def _seal(canvas: Image.Image, right: float, cy: float, code: str) -> None:
    label_font, code_font = _font(11, "bold"), _font(13, "semibold")
    label, label_w = "VERIFIED", _width("VERIFIED", _font(11, "bold"), 1.6)
    width = 14 + 22 + 10 + label_w + 12 + _width(code, code_font, 0.6) + 16
    x = right - width
    _glass(canvas, (x, cy - 17, right, cy + 17), radius=17, tint=20)
    cx = x + 14 + 11
    d = ImageDraw.Draw(canvas)
    d.ellipse(_s(cx - 11, cy - 11, cx + 11, cy + 11), fill=(87, 242, 135, 255))
    d.line([_s(cx - 5, cy), _s(cx - 1.5, cy + 4), _s(cx + 5.5, cy - 4.5)], fill=(14, 40, 22, 255), width=round(2.6 * S), joint="curve")
    _text(canvas, (cx + 21, cy), label, label_font, (87, 242, 135), "lm", tracking=1.6, shadow=False)
    _text(canvas, (cx + 21 + label_w + 12, cy), code, code_font, MUTED, "lm", tracking=0.6, shadow=False)


def _glass(canvas: Image.Image, box, radius: float = 22, tint: int = 18) -> None:
    x0, y0, x1, y1 = box
    shadow = _layer(canvas.size)
    ImageDraw.Draw(shadow).rounded_rectangle(_s(x0, y0 + 8, x1, y1 + 8), radius=radius * S, fill=(0, 0, 0, 110))
    _soft(canvas, shadow, (x0, y0 + 8, x1, y1 + 8), 12)

    region = _s(x0, y0, x1, y1)
    frosted = canvas.crop(region).filter(ImageFilter.GaussianBlur(10 * S))
    mask = Image.new("L", frosted.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, frosted.width - 1, frosted.height - 1), radius=radius * S, fill=255)
    canvas.paste(frosted, region[:2], mask)

    panel = _layer(canvas.size)
    d = ImageDraw.Draw(panel)
    d.rounded_rectangle(_s(x0, y0, x1, y1), radius=radius * S, fill=(255, 255, 255, tint), outline=(255, 255, 255, 38), width=S)
    d.line(_s(x0 + radius, y0 + 1, x1 - radius, y0 + 1), fill=(255, 255, 255, 60), width=S)
    canvas.alpha_composite(panel)


def _gradient_ring(canvas: Image.Image, x: float, y: float, size: float, width: float) -> None:
    px = round((size + width * 2) * S)
    ring = Image.new("L", (px, px), 0)
    d = ImageDraw.Draw(ring)
    d.ellipse((0, 0, px - 1, px - 1), fill=255)
    inner = round(width * S)
    d.ellipse((inner, inner, px - 1 - inner, px - 1 - inner), fill=0)
    g = Image.linear_gradient("L").rotate(45, expand=False).resize((px, px))
    colors = Image.composite(Image.new("RGBA", (px, px), ACCENT_2 + (255,)), Image.new("RGBA", (px, px), ACCENT + (255,)), g)
    canvas.paste(colors, _s(x - width, y - width), ring)


def _avatar(canvas: Image.Image, image: Image.Image | None, name: str, x: float, y: float, size: float, ring: float = 4) -> None:
    glow = _layer(canvas.size)
    ImageDraw.Draw(glow).ellipse(_s(x - 6, y - 6, x + size + 6, y + size + 6), fill=ACCENT + (120,))
    _soft(canvas, glow, (x - 6, y - 6, x + size + 6, y + size + 6), 10)
    _gradient_ring(canvas, x, y, size, ring)

    px = round(size * S)
    gap = round(3 * S)
    mask = Image.new("L", (px, px), 0)
    ImageDraw.Draw(mask).ellipse((gap, gap, px - 1 - gap, px - 1 - gap), fill=255)
    hole = Image.new("L", (px, px), 0)
    ImageDraw.Draw(hole).ellipse((0, 0, px - 1, px - 1), fill=255)
    canvas.paste((14, 12, 20, 255), _s(x, y), hole)
    if image is not None:
        canvas.paste(_cover(image, (px, px)), _s(x, y), mask)
    else:
        face = Image.new("RGBA", (px, px), (52, 46, 66, 255))
        _draw_text(ImageDraw.Draw(face), (size / 2, size / 2), (name[:1] or "?").upper(),
                   _font(round(size * 0.42), "bold"), TEXT, "mm", 0)
        canvas.paste(face, _s(x, y), mask)


def _icon(canvas: Image.Image, image: Image.Image, x: float, y: float, size: float, radius: float) -> None:
    px = round(size * S)
    mask = Image.new("L", (px, px), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, px - 1, px - 1), radius=round(radius * S), fill=255)
    fitted = _cover(image, (px, px))
    mask = ImageChops.multiply(mask, fitted.getchannel("A"))
    canvas.paste(fitted, _s(x, y), mask)


def _star(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill) -> None:
    points = []
    for i in range(10):
        angle = math.pi / 2 + i * math.pi / 5
        radius = r if i % 2 == 0 else r * 0.47
        points.append(_s(cx + radius * math.cos(angle), cy - radius * math.sin(angle)))
    draw.polygon(points, fill=fill)


def _stars(canvas: Image.Image, x: float, cy: float, rating: int, r: float = 21, step: float = 52) -> float:
    on = Image.new("L", canvas.size, 0)
    off = _layer(canvas.size)
    for i in range(5):
        _star(ImageDraw.Draw(on if i < rating else off), x + r + i * step, cy, r, 255 if i < rating else STAR_OFF)
    canvas.alpha_composite(off)
    glow = Image.composite(Image.new("RGBA", canvas.size, GOLD_BOTTOM + (170,)), _layer(canvas.size), on)
    _soft(canvas, glow, (x, cy - r, x + 4 * step + r * 2, cy + r), 9)
    g = Image.linear_gradient("L").resize(canvas.size)
    gold = Image.composite(Image.new("RGBA", canvas.size, GOLD_BOTTOM + (255,)), Image.new("RGBA", canvas.size, GOLD_TOP + (255,)), g)
    canvas.paste(gold, (0, 0), on)
    return x + 4 * step + r * 2


def _pill(canvas: Image.Image, x: float, cy: float, text: str) -> None:
    font = _font(14, "bold")
    width = _width(text, font, 1.2) + 34
    glow = _layer(canvas.size)
    ImageDraw.Draw(glow).rounded_rectangle(_s(x, cy - 16, x + width, cy + 16), radius=16 * S, fill=ACCENT + (110,))
    _soft(canvas, glow, (x, cy - 16, x + width, cy + 16), 8)
    box = _s(x, cy - 16, x + width, cy + 16)
    mask = Image.new("L", (box[2] - box[0], box[3] - box[1]), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), radius=16 * S, fill=255)
    canvas.paste(_gradient(mask.size), box[:2], mask)
    _text(canvas, (x + 17, cy), text, font, WHITE, "lm", tracking=1.2, shadow=False)


def _tile(canvas: Image.Image, x: float, cy: float, label: str, value: str, icon: Image.Image | None = None) -> float:
    label_font, value_font = _font(12, "semibold"), _font(19, "semibold")
    icon_size = 40 if icon is not None else 0
    text_x = x + 18 + (icon_size + 14 if icon is not None else 0)
    width = text_x - x + max(_width(label, label_font, 1.4), _width(value, value_font)) + 22
    _glass(canvas, (x, cy - 34, x + width, cy + 34), radius=18, tint=16)
    if icon is not None:
        tone = icon.convert("RGB").resize((1, 1), Image.LANCZOS).getpixel((0, 0))
        glow = _layer(canvas.size)
        box = (x + 12, cy - icon_size / 2 - 4, x + 20 + icon_size, cy + icon_size / 2 + 4)
        ImageDraw.Draw(glow).rounded_rectangle(_s(*box), radius=12 * S, fill=tone + (200,))
        _soft(canvas, glow, box, 7)
        _icon(canvas, icon, x + 16, cy - icon_size / 2, icon_size, 10)
    _text(canvas, (text_x, cy - 11), label, label_font, MUTED, "lm", tracking=1.4, shadow=False)
    _text(canvas, (text_x, cy + 12), value, value_font, TEXT, "lm", shadow=False)
    return x + width + 12


def render(*, vouch_id: int, ticket_id: int, rating: int, comment: str | None, game: str, runs: int,
           reviewer_name: str, reviewer_avatar: bytes | None, helper_name: str, helper_avatar: bytes | None,
           created_at: datetime | None = None, helper_stats: HelperStats | None = None,
           game_art: bytes | None = None, logo: bytes | None = None, helper_badge: bytes | None = None,
           code: str | None = None) -> BytesIO:
    created_at = created_at or datetime.now(timezone.utc)
    reviewer_name = _clean(reviewer_name) or "Customer"
    helper_name = _clean(helper_name) or "Helper"
    comment = _clean(comment or "")
    art, logo_img, badge = _open(game_art), _open(logo), _open(helper_badge)
    reviewer_img, helper_img = _open(reviewer_avatar), _open(helper_avatar)

    right = W - PAD
    inner = 36
    quote_font = _font(25, "medium")
    indent = 58 if _serif(10) is not None else 0
    lines = _wrap(comment, quote_font, W - PAD * 2 - inner * 2 - indent, 4) if comment else []
    panel_top = 144
    stars_y = panel_top + inner + 22
    text_top = stars_y + 46
    panel_bottom = text_top + max(len(lines), 1) * LINE + inner - 6
    row_y = panel_bottom + 30 + 58
    height = row_y + 58 + 40

    canvas = _background(height, art if art is not None else helper_img)

    name_font, sub_font = _font(22, "bold"), _font(14, "medium")
    name = _fit(reviewer_name, name_font, 360)
    sub = f"VOUCHED  ·  {created_at:%d %b %Y}".upper()
    pill_w = 12 + 60 + 16 + max(_width(name, name_font), _width(sub, sub_font, 1.0)) + 26
    _glass(canvas, (PAD, 36, PAD + pill_w, 112), radius=38)
    _avatar(canvas, reviewer_img, reviewer_name, PAD + 10, 46, 56, ring=3)
    _text(canvas, (PAD + 88, 62), name, name_font, TEXT, "lm")
    _text(canvas, (PAD + 88, 90), sub, sub_font, MUTED, "lm", tracking=1.0, shadow=False)

    text_right = right
    if logo_img is not None:
        _icon(canvas, logo_img, right - 64, 42, 64, 16)
        text_right = right - 64 - 18
    _text(canvas, (text_right, 64), f"VOUCH #{vouch_id:04d}", _font(26, "bold"), TEXT, "rm")
    _text(canvas, (text_right, 94), config.BRAND_NAME.upper(), _font(13, "bold"), ACCENT_2, "rm", tracking=2.2)

    _glass(canvas, (PAD, panel_top, right, panel_bottom), radius=26)
    x = _stars(canvas, PAD + inner, stars_y, rating)
    score_font = _font(38, "bold")
    _text(canvas, (x + 20, stars_y + 2), f"{rating}.0", score_font, TEXT, "lm")
    x += 20 + _width(f"{rating}.0", score_font) + 8
    _text(canvas, (x, stars_y + 6), "/ 5", _font(20, "medium"), MUTED, "lm", shadow=False)
    _pill(canvas, x + _width("/ 5", _font(20, "medium")) + 20, stars_y + 2, RATING_LABELS[rating].upper())
    if code:
        _seal(canvas, right - inner, stars_y + 2, code)

    if lines:
        if indent:
            _quote_mark(canvas, PAD + inner - 4, text_top - 30, 104)
        for i, line in enumerate(lines):
            _text(canvas, (PAD + inner + indent, text_top + i * LINE + LINE / 2), line, quote_font, TEXT, "lm")
    else:
        _text(canvas, (PAD + inner, text_top + LINE / 2), "No written review, just stars.", _font(24, "medium"), MUTED, "lm")

    x = _tile(canvas, PAD, row_y, "GAME", _fit(game, _font(19, "semibold"), 240), art)
    x = _tile(canvas, x, row_y, "RUNS", str(runs))
    _tile(canvas, x, row_y, "TICKET", f"#{ticket_id:04d}")

    size = 92
    hn_font = _font(28, "bold")
    helper_line = _fit(helper_name, hn_font, 300)
    stats = ""
    if helper_stats and helper_stats.vouches:
        stats = f"{helper_stats.vouches} VOUCH{'ES' if helper_stats.vouches != 1 else ''}"
        if helper_stats.average:
            stats = f"{helper_stats.average:.1f} AVG  ·  {stats}"
    stat_font = _font(13, "semibold")
    text_w = max(_width(helper_line, hn_font), _width("CARRIED BY", _font(13, "bold"), 2.2), _width(stats, stat_font, 1.0))
    card_x = right - (26 + text_w + 22 + size + 20)
    _glass(canvas, (card_x, row_y - 58, right, row_y + 58), radius=28, tint=22)
    avatar_x = right - 20 - size
    _avatar(canvas, helper_img, helper_name, avatar_x, row_y - size / 2, size, ring=4)
    if badge is not None:
        bx, by = avatar_x + size - 30, row_y + size / 2 - 32
        ImageDraw.Draw(canvas).ellipse(_s(bx - 3, by - 3, bx + 39, by + 39), fill=(18, 16, 24, 255))
        _icon(canvas, badge, bx + 3, by + 3, 30, 15)
    if helper_stats and helper_stats.rank:
        rank_text, rank_font = f"#{helper_stats.rank}", _font(14, "bold")
        rw = _width(rank_text, rank_font) + 20
        rx, ry = avatar_x - 4, row_y - size / 2 - 6
        box = _s(rx, ry, rx + rw, ry + 26)
        mask = Image.new("L", (box[2] - box[0], box[3] - box[1]), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), radius=13 * S, fill=255)
        outline = Image.new("L", (mask.width + 6 * S, mask.height + 6 * S), 0)
        ImageDraw.Draw(outline).rounded_rectangle((0, 0, outline.width - 1, outline.height - 1), radius=16 * S, fill=255)
        canvas.paste((18, 16, 24, 255), (box[0] - 3 * S, box[1] - 3 * S), outline)
        canvas.paste(_gradient(mask.size, GOLD_TOP, GOLD_BOTTOM, angle=90), box[:2], mask)
        _text(canvas, (rx + rw / 2, ry + 13), rank_text, rank_font, (40, 26, 0), "mm", shadow=False)
    name_x = avatar_x - 22
    top = row_y - (14 if stats else 0)
    _text(canvas, (name_x, top - 20), "CARRIED BY", _font(13, "bold"), ACCENT_2, "rm", tracking=2.2, shadow=False)
    _text(canvas, (name_x, top + 10), helper_line, hn_font, TEXT, "rm")
    if stats:
        _text(canvas, (name_x, top + 40), stats, stat_font, MUTED, "rm", tracking=1.0, shadow=False)

    image = _frame(canvas).resize((W, height), Image.LANCZOS)
    buffer = BytesIO()
    image.save(buffer, "PNG", optimize=True)
    buffer.seek(0)
    return buffer
