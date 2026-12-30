import io
import json
import logging
from datetime import datetime, timezone

import discord
from discord import ui
from PIL import Image, ImageDraw, ImageFont

import changelog
import config
import emoji_map
from database import now
from emoji_map import get as E
from utils import heavy
from utils.ui import Card, divider, footer

log = logging.getLogger(__name__)

FONTS = config.ASSETS / "fonts"
W, H = 1200, 420


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


RED = (232, 65, 66)
INK = (17, 16, 20)
PAPER = (241, 236, 228)
AUTHOR = "Server Team"


def _spaced(draw, xy, text, font, fill, spacing):
    x, y = xy
    for char in text:
        draw.text((x, y), char, font=font, fill=fill)
        x += draw.textlength(char, font=font) + spacing
    return x


def _spaced_width(draw, text, font, spacing):
    return sum(draw.textlength(c, font=font) for c in text) + spacing * max(len(text) - 1, 0)


def render_banner(entry: dict, logo: bytes | None) -> bytes:
    canvas = Image.new("RGB", (W, H), INK)
    draw = ImageDraw.Draw(canvas)
    block = 450
    draw.rectangle((0, 0, block, H), fill=RED)

    small = _font("Poppins-SemiBold.ttf", 15)
    x = 40
    if logo:
        mark = Image.open(io.BytesIO(logo)).convert("RGBA").resize((34, 34), Image.LANCZOS)
        mask = Image.new("L", (34, 34), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, 33, 33), radius=9, fill=255)
        canvas.paste(mark, (40, 34), mask)
        x = 86
    _spaced(draw, (x, 42), "MIDNIGHT CARRY", small, PAPER, 3)
    _spaced(draw, (40, 104), "UPDATE", _font("Poppins-Bold.ttf", 34), INK, 6)

    version = entry["version"]
    size = 230
    big = _font("PlayfairDisplay-Black.ttf", size)
    while draw.textlength(version, font=big) > block - 70 and size > 90:
        size -= 6
        big = _font("PlayfairDisplay-Black.ttf", size)
    top = draw.textbbox((0, 0), version, font=big)
    draw.text((34 - top[0], H - 34 - top[3]), version, font=big, fill=PAPER)

    left = block + 64
    right = W - 60
    label = _font("Poppins-SemiBold.ttf", 14)
    _spaced(draw, (left, 44), "IN THIS UPDATE", label, (150, 144, 152), 3)
    date = datetime.strptime(entry["date"], "%Y-%m-%d")
    date_text = f"{date.day} {date.strftime('%b %Y')}".upper()
    _spaced(draw, (right - _spaced_width(draw, date_text, label, 3), 44), date_text, label, (150, 144, 152), 3)
    draw.line((left, 76, right, 76), fill=(58, 55, 62), width=1)

    sections = entry["sections"][:5]
    row = min(56, 250 // max(len(sections), 1))
    num_font = _font("Poppins-SemiBold.ttf", 16)
    title_font = _font("Poppins-SemiBold.ttf", 27 if row >= 50 else 23)
    y = 90
    for i, section in enumerate(sections, start=1):
        draw.text((left, y + row / 2 - 10), f"{i:02d}", font=num_font, fill=RED)
        title = section["title"]
        while draw.textlength(title, font=title_font) > right - left - 50 and len(title) > 4:
            title = title[:-2].rstrip() + "…"
        draw.text((left + 44, y + row / 2 - 19), title, font=title_font, fill=PAPER)
        y += row
        if i < len(sections):
            draw.line((left + 44, y, right, y), fill=(40, 38, 44), width=1)

    if len(sections) <= 3 and entry.get("intro"):
        intro_font = _font("Poppins-Regular.ttf", 19)
        words, lines, line = entry["intro"].split(), [], ""
        for word in words:
            test = f"{line} {word}".strip()
            if draw.textlength(test, font=intro_font) > right - left - 44:
                lines.append(line)
                line = word
            else:
                line = test
        lines.append(line)
        for i, text in enumerate(lines[:2]):
            draw.text((left + 44, y + 22 + i * 28), text, font=intro_font, fill=(150, 144, 152))

    sign = _font("Poppins-Medium.ttf", 18)
    by = "notes by "
    name_font = _font("Poppins-Bold.ttf", 20)
    total = draw.textlength(by, font=sign) + draw.textlength(AUTHOR, font=name_font)
    sx, sy = right - total, H - 58
    draw.text((sx, sy + 1), by, font=sign, fill=(150, 144, 152))
    nx = sx + draw.textlength(by, font=sign)
    draw.text((nx, sy), AUTHOR, font=name_font, fill=PAPER)
    draw.line((nx, sy + 30, right, sy + 30), fill=RED, width=3)

    out = io.BytesIO()
    canvas.save(out, "PNG", optimize=True)
    return out.getvalue()


def build_card(entry: dict, role_id: int | None) -> Card:
    stamp = int(datetime.strptime(entry["date"], "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
    items: list[ui.Item] = [
        ui.MediaGallery(discord.MediaGalleryItem("attachment://update.png")),
        ui.TextDisplay(f"# {entry['title']}\n{entry['intro']}\n-# <t:{stamp}:D>"),
        divider(large=True),
    ]
    for section in entry["sections"]:
        points = "\n".join(f"- {p}" for p in section["points"])
        items.append(ui.TextDisplay(f"### {E(section['emoji'])} {section['title']}\n{points}"))
    if entry.get("commands"):
        channel = entry.get("channel") or config.COMMANDS_CHANNEL_ID
        where = f" in <#{channel}>" if channel else ""
        items += [divider(), ui.TextDisplay(f"Commands you can use{where}: " + " ".join(f"`{c}`" for c in entry["commands"]))]
    if entry.get("outro"):
        items.append(ui.TextDisplay(entry["outro"]))
    buttons: list[ui.Item] = []
    if config.DASHBOARD_URL:
        buttons.append(ui.Button(label="Open dashboard", style=discord.ButtonStyle.link, url=config.DASHBOARD_URL, emoji=E("logo")))
    if config.COMMANDS_CHANNEL_ID and config.GUILD_ID:
        buttons.append(ui.Button(label="Commands", style=discord.ButtonStyle.link, emoji=E("info"),
                                 url=f"https://discord.com/channels/{config.GUILD_ID}/{config.COMMANDS_CHANNEL_ID}"))
    if buttons:
        items.append(ui.ActionRow(*buttons))
    items.append(footer())
    return Card(*items, color=config.BRAND_COLOR, above=f"<@&{role_id}>" if role_id else None)


async def posted(db) -> dict[str, dict]:
    raw = await db.get_value("update_posts")
    return json.loads(raw) if raw else {}


async def post(bot, entry: dict, actor_id: int | None = None) -> discord.Message:
    channel = bot.get_channel(config.UPDATES_CHANNEL_ID) if config.UPDATES_CHANNEL_ID else None
    if channel is None:
        raise RuntimeError("The update channel isn't set or the bot can't see it.")
    role_id = config.UPDATES_ROLE_ID or None
    banner = await heavy.run(render_banner, entry, await emoji_map.image("logo"))
    message = await channel.send(view=build_card(entry, role_id), file=discord.File(io.BytesIO(banner), filename="update.png"),
                                 allowed_mentions=discord.AllowedMentions(roles=[discord.Object(role_id)] if role_id else False,
                                                                          users=False, everyone=False))
    if channel.type == discord.ChannelType.news:
        try:
            await message.publish()
        except discord.HTTPException:
            log.info("Update post couldn't be published to followers")
    history = await posted(bot.db)
    history[entry["version"]] = {"message_id": str(message.id), "channel_id": str(channel.id), "at": now()}
    await bot.db.set_value("update_posts", json.dumps(history))
    await bot.db.audit(actor_id, "update.posted", f"#{channel.name}", {"version": entry["version"]})
    return message


async def edit(bot, entry: dict, actor_id: int | None = None) -> discord.Message:
    sent = (await posted(bot.db)).get(entry["version"])
    if sent is None:
        raise RuntimeError("This update hasn't been posted yet.")
    channel = bot.get_channel(int(sent["channel_id"])) or await bot.fetch_channel(int(sent["channel_id"]))
    message = await channel.fetch_message(int(sent["message_id"]))
    banner = await heavy.run(render_banner, entry, await emoji_map.image("logo"))
    message = await message.edit(view=build_card(entry, config.UPDATES_ROLE_ID or None), attachments=[discord.File(io.BytesIO(banner), filename="update.png")],
                                 allowed_mentions=discord.AllowedMentions.none())
    await bot.db.audit(actor_id, "update.edited", f"#{channel.name}", {"version": entry["version"]})
    return message


async def post_latest_if_new(bot) -> None:
    if not config.UPDATES_CHANNEL_ID or not changelog.ENTRIES:
        return
    entry = changelog.latest()
    if entry["version"] in await posted(bot.db):
        return
    try:
        await post(bot, entry)
        log.info("Posted update %s", entry["version"])
    except Exception:
        log.exception("Posting update %s failed", entry["version"])
