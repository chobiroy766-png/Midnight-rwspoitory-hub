import base64
import json
import math
import re
import secrets
import time
from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

import config

S = 2
MAX_LAYERS = 200
FONT_DIR = config.ASSETS / "fonts"
FONT_FILES = {
    ("poppins", "regular"): "Poppins-Regular.ttf",
    ("poppins", "medium"): "Poppins-Medium.ttf",
    ("poppins", "semibold"): "Poppins-SemiBold.ttf",
    ("poppins", "bold"): "Poppins-Bold.ttf",
}
SERIF = "PlayfairDisplay-Black.ttf"
SLOTS = ("avatar_customer", "avatar_helper", "game_art", "logo", "helper_badge", "stars")
VARIABLES = ("customer", "helper", "game", "runs", "rating", "rating_label", "comment", "vouch_id", "date",
             "code", "helper_vouches", "helper_average", "helper_rank", "brand")

_COLOR = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def _num(lo, hi, default):
    return ("num", lo, hi, default)


def _enum(*values):
    return ("enum", values, values[0])


COMMON = {
    "x": _num(-5000, 5000, 0), "y": _num(-5000, 5000, 0), "w": _num(1, 5000, 100), "h": _num(1, 5000, 100),
    "rotation": _num(-360, 360, 0), "opacity": _num(0, 1, 1),
    "visible": ("bool", True), "locked": ("bool", False),
    "shadowColor": ("color", "#00000099"), "shadowBlur": _num(0, 200, 0), "shadowY": _num(-200, 200, 0),
}
SHAPE = {
    "fill": ("color", "#ffffff22"), "fill2": ("color", ""), "angle": _num(0, 360, 90), "radius": _num(0, 2500, 0),
    "stroke": ("color", ""), "strokeWidth": _num(0, 100, 0), "blur": _num(0, 100, 0), "feather": _num(0, 200, 0),
}
PROPS = {
    "rect": SHAPE,
    "ellipse": SHAPE,
    "text": {
        "text": ("str", 2000, "Text"), "font": _enum("poppins", "playfair"),
        "weight": _enum("regular", "medium", "semibold", "bold"), "size": _num(4, 400, 32), "color": ("color", "#ffffff"),
        "align": _enum("left", "center", "right"), "valign": _enum("top", "middle", "bottom"),
        "letterSpacing": _num(-20, 100, 0), "lineHeight": _num(0.5, 4, 1.25), "maxLines": _num(0, 50, 0),
        "uppercase": ("bool", False), "strokeColor": ("color", "#000000"), "strokeWidth": _num(0, 40, 0),
    },
    "image": {"src": ("str", 64, ""), "fit": _enum("cover", "contain"), "radius": _num(0, 2500, 0), "imgBlur": _num(0, 60, 0)},
    "slot": {
        "slot": _enum(*SLOTS), "shape": _enum("circle", "rounded", "square"), "radius": _num(0, 2500, 24),
        "fit": _enum("cover", "contain"), "imgBlur": _num(0, 60, 0),
        "ringWidth": _num(0, 60, 0), "ringColor": ("color", "#ed4245"), "ringColor2": ("color", "#ff8c42"), "ringGap": _num(0, 40, 3),
        "starOn": ("color", "#ffc83d"), "starOff": ("color", "#ffffff2e"), "starGap": _num(0, 2, 0.25),
        "align": _enum("left", "center", "right"),
    },
}


def _clean_value(spec, value):
    kind = spec[0]
    if kind == "num":
        _, lo, hi, default = spec
        try:
            number = float(value)
        except (TypeError, ValueError):
            return default
        return default if math.isnan(number) else min(hi, max(lo, number))
    if kind == "bool":
        return bool(value) if isinstance(value, bool) else spec[1]
    if kind == "color":
        return value if isinstance(value, str) and (value == "" or _COLOR.match(value)) else spec[1]
    if kind == "enum":
        return value if value in spec[1] else spec[2]
    if kind == "str":
        return value[:spec[1]] if isinstance(value, str) else spec[2]
    return None


def normalize(template) -> dict:
    if not isinstance(template, dict) or not isinstance(template.get("layers"), list):
        raise ValueError("A template needs a layers list.")
    layers = []
    for raw in template["layers"][:MAX_LAYERS]:
        if not isinstance(raw, dict) or raw.get("type") not in PROPS:
            continue
        layer = {"id": str(raw.get("id") or len(layers))[:40], "type": raw["type"], "name": str(raw.get("name") or raw["type"])[:60]}
        for key, spec in {**COMMON, **PROPS[raw["type"]]}.items():
            layer[key] = _clean_value(spec, raw.get(key))
        layers.append(layer)
    return {
        "version": 1,
        "width": int(_clean_value(_num(200, 3000, 1200), template.get("width"))),
        "height": int(_clean_value(_num(200, 3000, 700), template.get("height"))),
        "background": _clean_value(("color", "#120f1a"), template.get("background")) or "#120f1a",
        "layers": layers,
    }


def assets_of(template: dict) -> set[str]:
    return {layer["src"] for layer in template.get("layers", []) if layer.get("type") == "image" and layer.get("src")}


def color(value: str, default=(0, 0, 0, 0)) -> tuple[int, int, int, int]:
    if not value or not _COLOR.match(value):
        return default
    hexa = value[1:]
    if len(hexa) == 3:
        hexa = "".join(c * 2 for c in hexa)
    if len(hexa) == 6:
        hexa += "ff"
    return tuple(int(hexa[i:i + 2], 16) for i in (0, 2, 4, 6))


@lru_cache
def font(family: str, weight: str, size: float) -> ImageFont.FreeTypeFont:
    px = max(1, round(size * S))
    name = SERIF if family == "playfair" else FONT_FILES.get((family, weight), FONT_FILES[("poppins", "regular")])
    try:
        loaded = ImageFont.truetype(str(FONT_DIR / name), px)
        if name == SERIF:
            try:
                loaded.set_variation_by_name("Black")
            except (OSError, ValueError):
                pass
        return loaded
    except OSError:
        return ImageFont.load_default(px)


def _open(data: bytes | None) -> Image.Image | None:
    if not data:
        return None
    try:
        image = Image.open(BytesIO(data))
        image.seek(0)
        return image.convert("RGBA")
    except (OSError, EOFError):
        return None


def _fit(image: Image.Image, size: tuple[int, int], mode: str) -> Image.Image:
    w, h = size
    scale = (max if mode == "cover" else min)(w / image.width, h / image.height)
    resized = image.resize((max(1, math.ceil(image.width * scale)), max(1, math.ceil(image.height * scale))), Image.LANCZOS)
    left, top = (resized.width - w) // 2, (resized.height - h) // 2
    if mode == "cover":
        return resized.crop((left, top, left + w, top + h))
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.alpha_composite(resized, (-left, -top))
    return out


def _shape_mask(size: tuple[int, int], shape: str, radius: float) -> Image.Image:
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    box = (0, 0, size[0] - 1, size[1] - 1)
    if shape == "ellipse":
        draw.ellipse(box, fill=255)
    elif radius > 0:
        draw.rounded_rectangle(box, radius=min(radius * S, min(size) / 2), fill=255)
    else:
        draw.rectangle(box, fill=255)
    return mask


def _gradient(size: tuple[int, int], start, end, angle: float) -> Image.Image:
    w, h = size
    sw, sh = max(1, math.ceil(w / 4)), max(1, math.ceil(h / 4))
    rad = math.radians(angle)
    span = max(1, round(abs(sw * math.cos(rad)) + abs(sh * math.sin(rad))))
    side = math.ceil(math.hypot(sw, sh)) + 2
    ramp = Image.new("L", (side, side), 255)
    ramp.paste(0, (0, 0, side, (side - span) // 2))
    ramp.paste(Image.linear_gradient("L").resize((side, span)), (0, (side - span) // 2))
    ramp = ramp.rotate(90 - angle, resample=Image.BICUBIC, fillcolor=None)
    left, top = (side - sw) // 2, (side - sh) // 2
    ramp = ramp.crop((left, top, left + sw, top + sh)).resize(size, Image.BILINEAR)
    return Image.composite(Image.new("RGBA", size, end), Image.new("RGBA", size, start), ramp)


def _ring(size: tuple[int, int], shape: str, radius: float, width: float, c1, c2) -> Image.Image:
    outer = _shape_mask(size, shape, radius)
    inset = round(width * S)
    inner = Image.new("L", size, 0)
    if size[0] > inset * 2 and size[1] > inset * 2:
        inner_size = (size[0] - inset * 2, size[1] - inset * 2)
        inner.paste(_shape_mask(inner_size, shape, max(0, radius - width)), (inset, inset))
    band = ImageChops.subtract(outer, inner)
    tile = _gradient(size, c1, c2, 45)
    tile.putalpha(ImageChops.multiply(band, tile.getchannel("A")))
    return tile


def _star_points(cx, cy, r):
    points = []
    for i in range(10):
        a = math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.47
        points.append((cx + rr * math.cos(a), cy - rr * math.sin(a)))
    return points


def wrap(text: str, fnt, width: float, spacing: float, max_lines: int) -> list[str]:
    def measure(s: str) -> float:
        return fnt.getlength(s) / S + spacing * max(len(s) - 1, 0)

    def clip(s: str) -> str:
        if measure(s) <= width:
            return s
        while s and measure(s + "…") > width:
            s = s[:-1]
        return s.rstrip() + "…"

    lines: list[str] = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split(" "):
            trial = f"{line} {word}" if line else word
            if measure(trial) <= width or not line:
                line = trial if measure(trial) <= width else clip(trial)
            else:
                lines.append(line)
                line = word if measure(word) <= width else clip(word)
        lines.append(line)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = clip(lines[-1] + "…") if not lines[-1].endswith("…") else lines[-1]
    return lines


def fill_vars(text: str, values: dict) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: str(values[m.group(1)]) if m.group(1) in values else m.group(0), text)


def _tile_shape(layer, size):
    shape = "ellipse" if layer["type"] == "ellipse" else "rect"
    mask = _shape_mask(size, shape, layer["radius"])
    start = color(layer["fill"])
    tile = _gradient(size, start, color(layer["fill2"]), layer["angle"]) if layer["fill2"] else Image.new("RGBA", size, start)
    tile.putalpha(ImageChops.multiply(mask, tile.getchannel("A")))
    if layer["stroke"] and layer["strokeWidth"] > 0:
        sw = layer["strokeWidth"]
        tile.alpha_composite(_ring(size, shape, layer["radius"], sw, color(layer["stroke"]), color(layer["stroke"])))
    return tile, mask


def _tile_text(layer, size, values):
    text = fill_vars(layer["text"], values)
    if layer["uppercase"]:
        text = text.upper()
    fnt = font(layer["font"], layer["weight"], layer["size"])
    spacing = layer["letterSpacing"]
    w, h = size[0] / S, size[1] / S
    lines = wrap(text, fnt, w, spacing, int(layer["maxLines"]))
    lh = layer["size"] * layer["lineHeight"]
    total = lh * len(lines)
    top = {"top": 0, "middle": (h - total) / 2, "bottom": h - total}[layer["valign"]]
    ascent, descent = (v / S for v in fnt.getmetrics())
    tile = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    fill = color(layer["color"], (255, 255, 255, 255))
    stroke = round(layer["strokeWidth"] * S)
    stroke_fill = color(layer["strokeColor"], (0, 0, 0, 255))
    for i, line in enumerate(lines):
        width = fnt.getlength(line) / S + spacing * max(len(line) - 1, 0)
        x = {"left": 0, "center": (w - width) / 2, "right": w - width}[layer["align"]]
        baseline = top + i * lh + lh / 2 + (ascent - descent) / 2
        chars = list(line) if spacing else [line]
        for chunk in chars:
            draw.text((round(x * S), round(baseline * S)), chunk, font=fnt, fill=fill, anchor="ls",
                      stroke_width=stroke, stroke_fill=stroke_fill)
            x += fnt.getlength(chunk) / S + (spacing if spacing else 0)
    return tile, None


def _tile_picture(image, size, fit, shape, radius, blur):
    if image is None:
        return None
    pic = _fit(image, size, fit)
    if blur:
        pic = pic.filter(ImageFilter.GaussianBlur(blur * S / 2))
    mask = _shape_mask(size, shape, radius)
    pic.putalpha(ImageChops.multiply(mask, pic.getchannel("A")))
    return pic


def _tile_slot(layer, size, images, values):
    kind = layer["slot"]
    if kind == "stars":
        return _tile_stars(layer, size, values), None
    shape = {"circle": "ellipse", "rounded": "rect", "square": "rect"}[layer["shape"]]
    radius = layer["radius"] if layer["shape"] == "rounded" else 0
    tile = Image.new("RGBA", size, (0, 0, 0, 0))
    ring = layer["ringWidth"] if kind.startswith("avatar") else 0
    inset = round((ring + (layer["ringGap"] if ring else 0)) * S)
    inner = (max(1, size[0] - inset * 2), max(1, size[1] - inset * 2))
    image = images.get(kind)
    if image is None and kind.startswith("avatar"):
        name = values.get("customer" if kind == "avatar_customer" else "helper", "?")
        image = Image.new("RGBA", (256, 256), (52, 46, 66, 255))
        ImageDraw.Draw(image).text((128, 128), (str(name)[:1] or "?").upper(), font=font("poppins", "bold", 55),
                                   fill=(246, 245, 252, 255), anchor="mm")
    pic = _tile_picture(image, inner, layer["fit"], shape, max(0, radius - ring - layer["ringGap"]), layer["imgBlur"])
    if pic is not None:
        tile.alpha_composite(pic, (inset, inset))
    if ring:
        tile.alpha_composite(_ring(size, shape, radius, ring, color(layer["ringColor"]), color(layer["ringColor2"])))
    return tile, None


def _tile_stars(layer, size, values):
    tile = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    w, h = size[0] / S, size[1] / S
    gap = layer["starGap"]
    star = min(h, w / (5 + 4 * gap))
    total = star * 5 + star * gap * 4
    x0 = {"left": 0, "center": (w - total) / 2, "right": w - total}[layer["align"]]
    rating = int(values.get("rating") or 0)
    on, off = color(layer["starOn"]), color(layer["starOff"])
    for i in range(5):
        cx = x0 + star / 2 + i * star * (1 + gap)
        pts = [(px * S, py * S) for px, py in _star_points(cx, h / 2 + star * 0.04, star / 2)]
        draw.polygon(pts, fill=on if i < rating else off)
    return tile


def _feather(tile: Image.Image, amount: float) -> Image.Image:
    radius = amount * S / 2
    pad = math.ceil(radius * 3)
    out = Image.new("RGBA", (tile.width + pad * 2, tile.height + pad * 2), (0, 0, 0, 0))
    out.paste(tile, (pad, pad))
    return out.filter(ImageFilter.GaussianBlur(radius))


def _place(canvas: Image.Image, layer: dict, tile: Image.Image, mask: Image.Image | None) -> None:
    cx, cy = (layer["x"] + layer["w"] / 2) * S, (layer["y"] + layer["h"] / 2) * S
    if layer.get("feather"):
        tile = _feather(tile, layer["feather"])
        mask = None
    if layer["rotation"]:
        tile = tile.rotate(-layer["rotation"], resample=Image.BICUBIC, expand=True)
        if mask is not None:
            mask = mask.rotate(-layer["rotation"], resample=Image.BICUBIC, expand=True)
    left, top = round(cx - tile.width / 2), round(cy - tile.height / 2)
    opacity = layer["opacity"]

    blur = layer.get("blur", 0)
    if blur and mask is not None:
        region = (left, top, left + tile.width, top + tile.height)
        frosted = canvas.crop(region).filter(ImageFilter.GaussianBlur(blur * S / 2))
        if opacity < 1:
            mask = mask.point(lambda v: round(v * opacity))
        canvas.paste(frosted, (left, top), mask)

    if opacity < 1:
        tile.putalpha(tile.getchannel("A").point(lambda v: round(v * opacity)))

    if layer["shadowBlur"] or layer["shadowY"]:
        sc = color(layer["shadowColor"])
        if sc[3]:
            radius = layer["shadowBlur"] * S / 2
            pad = math.ceil(radius * 3)
            alpha = Image.new("L", (tile.width + pad * 2, tile.height + pad * 2), 0)
            alpha.paste(tile.getchannel("A"), (pad, pad))
            alpha = alpha.point(lambda v: v * sc[3] // 255)
            if radius:
                alpha = alpha.filter(ImageFilter.GaussianBlur(radius))
            shadow = Image.new("RGBA", alpha.size, sc[:3] + (0,))
            shadow.putalpha(alpha)
            _composite(canvas, shadow, left - pad, top - pad + round(layer["shadowY"] * S))
    _composite(canvas, tile, left, top)


def _composite(canvas: Image.Image, tile: Image.Image, left: int, top: int) -> None:
    x0, y0 = max(0, left), max(0, top)
    x1, y1 = min(canvas.width, left + tile.width), min(canvas.height, top + tile.height)
    if x0 >= x1 or y0 >= y1:
        return
    canvas.alpha_composite(tile.crop((x0 - left, y0 - top, x1 - left, y1 - top)), (x0, y0))


def render(template: dict, values: dict, images: dict[str, bytes | None], assets: dict[str, bytes | None],
           fmt: str = "png") -> BytesIO:
    template = normalize(template)
    opened = {k: _open(v) for k, v in images.items()}
    uploads = {k: _open(v) for k, v in assets.items()}
    canvas = Image.new("RGBA", (template["width"] * S, template["height"] * S), color(template["background"], (18, 15, 26, 255)))
    for layer in template["layers"]:
        if not layer["visible"] or layer["opacity"] <= 0:
            continue
        size = (max(1, round(layer["w"] * S)), max(1, round(layer["h"] * S)))
        kind = layer["type"]
        if kind in ("rect", "ellipse"):
            tile, mask = _tile_shape(layer, size)
        elif kind == "text":
            tile, mask = _tile_text(layer, size, values)
        elif kind == "image":
            tile, mask = _tile_picture(uploads.get(layer["src"]), size, layer["fit"], "rect", layer["radius"], layer["imgBlur"]), None
        else:
            tile, mask = _tile_slot(layer, size, opened, values)
        if tile is not None:
            _place(canvas, layer, tile, mask)
    out = BytesIO()
    if fmt == "webp":
        canvas.convert("RGB").save(out, "WEBP", quality=90, method=4)
    else:
        canvas.save(out, "PNG", optimize=False)
    out.seek(0)
    return out


STATE_KEY = "vouch_template"
ASSET_KEY = "vouch_template_asset:"
MAX_ASSET = 900 * 1024
_asset_cache: dict[str, bytes | None] = {}
_live: dict | None = None
_loaded = 0.0


async def state(db) -> dict:
    raw = await db.get_value(STATE_KEY)
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        data = {}
    return {"draft": data.get("draft"), "live": data.get("live"), "enabled": bool(data.get("enabled")),
            "updated_at": data.get("updated_at"), "updated_by": data.get("updated_by"), "published_at": data.get("published_at")}


async def _write(db, data: dict) -> None:
    global _live, _loaded
    await db.set_value(STATE_KEY, json.dumps(data))
    _live = data["live"] if data.get("enabled") else None
    _loaded = time.monotonic()


async def live(db) -> dict | None:
    global _live, _loaded
    if not _loaded or time.monotonic() - _loaded > 30:
        current = await state(db)
        _live = current["live"] if current["enabled"] else None
        _loaded = time.monotonic()
    return _live


async def save_draft(db, template, actor: str, timestamp: int) -> dict:
    data = await state(db)
    data.update(draft=normalize(template), updated_at=timestamp, updated_by=actor)
    await _write(db, data)
    await _prune(db, data)
    return data


async def publish(db, template, actor: str, timestamp: int) -> dict:
    data = await state(db)
    clean = normalize(template)
    data.update(draft=clean, live=clean, enabled=True, updated_at=timestamp, updated_by=actor, published_at=timestamp)
    await _write(db, data)
    await _prune(db, data)
    return data


async def set_enabled(db, enabled: bool, actor: str, timestamp: int) -> dict:
    data = await state(db)
    if enabled and not data["live"]:
        raise ValueError("Publish a template first.")
    data.update(enabled=enabled, updated_at=timestamp, updated_by=actor)
    await _write(db, data)
    return data


async def add_asset(db, data: bytes) -> str:
    if len(data) > MAX_ASSET:
        raise ValueError("The image is too big. Keep it under 900 KB.")
    image = _open(data)
    if image is None:
        raise ValueError("That file isn't an image.")
    asset_id = secrets.token_hex(8)
    await db.set_value(ASSET_KEY + asset_id, base64.b64encode(data).decode())
    _asset_cache[asset_id] = data
    index = json.loads(await db.get_value(ASSET_KEY + "index") or "[]")
    await db.set_value(ASSET_KEY + "index", json.dumps(index + [asset_id]))
    return asset_id


async def asset(db, asset_id: str) -> bytes | None:
    if not re.fullmatch(r"[0-9a-f]{16}", asset_id or ""):
        return None
    if asset_id not in _asset_cache:
        raw = await db.get_value(ASSET_KEY + asset_id)
        _asset_cache[asset_id] = base64.b64decode(raw) if raw else None
    return _asset_cache[asset_id]


async def assets_for(db, template: dict) -> dict[str, bytes | None]:
    return {asset_id: await asset(db, asset_id) for asset_id in assets_of(template)}


async def _prune(db, data: dict) -> None:
    used = set()
    for key in ("draft", "live"):
        if data.get(key):
            used |= assets_of(data[key])
    for design in await _designs(db):
        used |= assets_of(design["template"])
    try:
        for row in await db.fetch_all("SELECT template FROM card_submissions WHERE status = 'PENDING'"):
            used |= assets_of(json.loads(row["template"]))
    except Exception:
        return
    index = json.loads(await db.get_value(ASSET_KEY + "index") or "[]")
    keep = [a for a in index if a in used or a in _asset_cache]
    for asset_id in index:
        if asset_id not in keep:
            await db.delete_value(ASSET_KEY + asset_id)
    if keep != index:
        await db.set_value(ASSET_KEY + "index", json.dumps(keep))


DESIGNS_KEY = "vouch_template_designs"
MAX_DESIGNS = 40


async def _designs(db) -> list[dict]:
    try:
        return json.loads(await db.get_value(DESIGNS_KEY) or "[]")
    except ValueError:
        return []


def _summary(design: dict) -> dict:
    return {k: design.get(k) for k in ("id", "name", "saved_at", "saved_by", "source")} | {
        "layers": len(design["template"]["layers"]), "width": design["template"]["width"], "height": design["template"]["height"]}


async def designs(db) -> list[dict]:
    return [_summary(d) for d in reversed(await _designs(db))]


async def design(db, design_id: str) -> dict | None:
    return next((d for d in await _designs(db) if d["id"] == design_id), None)


async def save_design(db, name: str, template, actor: str, timestamp: int, source: str = "editor",
                      design_id: str | None = None) -> dict:
    name = " ".join(str(name or "").split())[:60] or "Untitled design"
    items = await _designs(db)
    entry = {"id": design_id or secrets.token_hex(6), "name": name, "template": normalize(template),
             "saved_at": timestamp, "saved_by": actor, "source": source}
    items = [d for d in items if d["id"] != entry["id"]] + [entry]
    await db.set_value(DESIGNS_KEY, json.dumps(items[-MAX_DESIGNS:]))
    return entry


async def delete_design(db, design_id: str) -> bool:
    items = await _designs(db)
    left = [d for d in items if d["id"] != design_id]
    if len(left) == len(items):
        return False
    await db.set_value(DESIGNS_KEY, json.dumps(left))
    await _prune(db, await state(db))
    return True


async def asset_ids(db) -> list[str]:
    return json.loads(await db.get_value(ASSET_KEY + "index") or "[]")
