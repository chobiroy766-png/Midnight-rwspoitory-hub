import asyncio
import io
import logging
import re
from datetime import datetime, timezone

import aiohttp
import discord
from PIL import Image
from discord import ui

import config
from database import now
import emoji_map
from emoji_map import get as E
from utils import files, heavy, transcript
from utils.events import record
from utils.ui import RED, Card, divider, footer, notice

log = logging.getLogger(__name__)

CUSTOM_EMOJI = re.compile(r"<a?:(\w+):\d+>")
MENTION = re.compile(r"<(@!?|@&|#)(\d+)>")
TIMESTAMP = re.compile(r"<t:(\d+)(?::\w)?>")
MAX_MESSAGES = 2000
MAX_IMAGES_PER_MESSAGE = 4
GALLERY_LIMIT = 10

_closing: set[int] = set()


def is_closing(channel_id: int) -> bool:
    return channel_id in _closing


def _component_text(components) -> list[str]:
    out = []
    for component in components:
        content = getattr(component, "content", None)
        if isinstance(content, str):
            out.append(content)
        out += _component_text(getattr(component, "children", None) or [])
    return out


def _message_text(message: discord.Message) -> str:
    parts = [message.content] if message.content else []
    parts += _component_text(message.components)
    for embed in message.embeds:
        parts += [part for part in (embed.title, embed.description) if part]
    return "\n".join(parts)


def _readable(text: str, names: dict[int, str], guild: discord.Guild, keep_emoji_names: bool) -> str:
    def mention(match: re.Match) -> str:
        kind, target = match.group(1), int(match.group(2))
        if kind == "@&":
            role = guild.get_role(target)
            return f"@{role.name}" if role else "@role"
        if kind == "#":
            channel = guild.get_channel(target)
            return f"#{channel.name}" if channel else "#channel"
        return f"@{names.get(target, 'user')}"

    text = MENTION.sub(mention, text)
    text = TIMESTAMP.sub(lambda m: datetime.fromtimestamp(int(m.group(1)), tz=timezone.utc).strftime("%d.%m.%Y %H:%M"), text)
    return CUSTOM_EMOJI.sub(lambda m: f":{m.group(1)}:" if keep_emoji_names else "", text)


async def _avatar(user: discord.abc.User) -> bytes | None:
    try:
        return await user.display_avatar.replace(size=64, format="png").read()
    except discord.HTTPException:
        return None


async def _user(bot: discord.Client, guild: discord.Guild, user_id: int | None) -> discord.abc.User | None:
    if not user_id:
        return None
    user = guild.get_member(user_id) or bot.get_user(user_id)
    if user is None:
        try:
            user = await bot.fetch_user(user_id)
        except discord.HTTPException:
            return None
    return user


async def _small_image(attachment: discord.Attachment) -> bytes | None:
    url = attachment.proxy_url + ("&" if "?" in attachment.proxy_url else "?") + "width=760&height=520"
    try:
        async with aiohttp.ClientSession() as http:
            async with http.get(url, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                if resp.status == 200:
                    return await resp.read()
    except (aiohttp.ClientError, asyncio.TimeoutError):
        pass
    try:
        return await attachment.read()
    except discord.HTTPException:
        return None


def _compress(page) -> bytes:
    buffer = io.BytesIO()
    Image.open(page).convert("RGB").quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(
        buffer, "PNG", optimize=True)
    page.seek(0)
    return buffer.getvalue()


async def store_transcript(bot, ticket_id: int, pages, text_file) -> None:
    compressed = await heavy.run(lambda: [_compress(page) for page in pages])
    for number, data in enumerate(compressed, start=1):
        await files.put(files.transcript_path(ticket_id, f"page-{number}.png"), data, "image/png")
    await files.put(files.transcript_path(ticket_id, "transcript.txt"), text_file.getvalue(), "text/plain; charset=utf-8")
    text_file.seek(0)
    await bot.db.set_transcript_pages(ticket_id, len(compressed))


async def post_transcript(bot, channel: discord.TextChannel, ticket, closed_by: discord.abc.User | None, reason: str) -> None:
    log_channel = bot.get_channel(config.TRANSCRIPT_CHANNEL_ID) if config.TRANSCRIPT_CHANNEL_ID else None
    guild = channel.guild
    customer = await _user(bot, guild, ticket["requester_id"])
    helper = await _user(bot, guild, ticket["helper_id"])
    names = {u.id: u.display_name for u in (customer, helper) if u}

    messages = [m async for m in channel.history(limit=MAX_MESSAGES, oldest_first=True)]
    authors: dict[int, discord.abc.User] = {}
    for message in messages:
        authors[message.author.id] = message.author
        names[message.author.id] = message.author.display_name
        names.update({u.id: u.display_name for u in message.mentions})

    entries, raw = [], []
    for message in messages:
        author = message.author
        source = _message_text(message)
        images, files, urls = [], [], []
        for attachment in message.attachments:
            urls.append(attachment.url)
            is_image = (attachment.content_type or "").startswith("image/")
            if is_image and attachment.size <= 8_000_000 and len(images) < MAX_IMAGES_PER_MESSAGE:
                if (data := await _small_image(attachment)) is not None:
                    images.append(data)
                    continue
            files.append(attachment.filename)
        color = author.color.to_rgb() if isinstance(author, discord.Member) and author.color.value else None
        entries.append(transcript.Entry(
            author_id=author.id,
            author_name=author.display_name,
            color=color,
            is_bot=author.bot,
            created_at=message.created_at,
            text=transcript.strip_markdown(_readable(source, names, guild, keep_emoji_names=not author.bot)),
            images=images,
            files=files,
        ))
        line = _readable(source, names, guild, keep_emoji_names=True).replace("\n", "\n    ")
        raw.append(f"[{message.created_at:%Y-%m-%d %H:%M:%S}] {author} ({author.id}): {line}"
                   + "".join(f"\n    [attachment] {url}" for url in urls))

    avatars = dict(zip(authors, await asyncio.gather(*(_avatar(u) for u in authors.values()))))
    game = config.GAMES.get(ticket["game"], ticket["game"])
    status = "Completed" if ticket["status"] == "COMPLETED" else "Closed"
    info = transcript.TicketInfo(
        ticket_id=ticket["id"],
        customer=f"{customer.display_name} (@{customer.name})" if customer else str(ticket["requester_id"]),
        helper=f"{helper.display_name} (@{helper.name})" if helper else "Unclaimed",
        game=game,
        runs=ticket["runs"],
        status=status,
        opened=datetime.fromtimestamp(ticket["created_at"], tz=timezone.utc),
        closed=datetime.now(timezone.utc),
        closed_by=closed_by.display_name if closed_by else "Auto-close",
        reason=reason,
    )
    logo = await emoji_map.image("logo")
    pages = await heavy.run(transcript.render, info, entries, avatars, logo)
    text_file = transcript.render_text(info, entries, raw)
    text_bytes = text_file.getvalue()
    await store_transcript(bot, ticket["id"], pages, text_file)
    if log_channel is None:
        return text_bytes

    base = f"transcript-{ticket['id']:04d}"
    chunks = [pages[i:i + GALLERY_LIMIT] for i in range(0, len(pages), GALLERY_LIMIT)]
    for index, chunk in enumerate(chunks):
        start = index * GALLERY_LIMIT
        names_ = [f"{base}-{start + i + 1}.png" for i in range(len(chunk))]
        files = [discord.File(page, filename=name) for page, name in zip(chunk, names_)]
        gallery = ui.MediaGallery(*(discord.MediaGalleryItem(f"attachment://{name}") for name in names_))
        if index == 0:
            closer = closed_by.mention if closed_by else "Auto-close"
            items = [
                ui.TextDisplay(f"## {E('ticket')} Transcript · Ticket `#{ticket['id']:04d}`\n-# {reason}"),
                divider(),
                ui.TextDisplay(
                    f"> {E('user')} **Customer** · <@{ticket['requester_id']}>\n"
                    f"> {E('helper')} **Helper** · {f'<@{helper.id}>' if helper else 'Unclaimed'}\n"
                    f"> {E(config.game_emoji_key(ticket['game']))} **Game** · {game} · {ticket['runs']} runs\n"
                    f"> {E('status')} **Status** · {status}\n"
                    f"> {E('close')} **Closed by** · {closer}\n"
                    f"> {E('info')} **Messages** · {len(entries)} · {len(pages)} page{'s' if len(pages) != 1 else ''}"
                ),
                gallery,
                ui.File(f"attachment://{base}.txt"),
                footer(),
            ]
            text_file.seek(0)
            files.append(discord.File(text_file, filename=f"{base}.txt"))
        else:
            items = [ui.TextDisplay(f"-# Ticket `#{ticket['id']:04d}` · pages {start + 1}–{start + len(chunk)}"), gallery]
        await log_channel.send(view=Card(*items), files=files, allowed_mentions=discord.AllowedMentions.none())
    return text_bytes


async def close_ticket_channel(bot, channel: discord.TextChannel, ticket, closed_by: discord.abc.User | None, reason: str) -> bool:
    if channel.id in _closing:
        return False
    _closing.add(channel.id)
    try:
        text_bytes = None
        try:
            text_bytes = await post_transcript(bot, channel, ticket, closed_by, reason)
        except Exception:
            log.exception("Transcript for ticket #%s failed", ticket["id"])
            retried = await bot.db.fetch_one(
                "SELECT 1 FROM ticket_events WHERE ticket_id = ? AND type = 'transcript_failed' LIMIT 1", ticket["id"])
            await record(bot, ticket, "transcript_failed", closed_by)
            if not retried:
                try:
                    await channel.send(view=notice(
                        f"{E('cross')} **Couldn't save the transcript**, so this channel was kept. "
                        f"Press **Close** again to close it without a transcript.", RED
                    ))
                except discord.HTTPException:
                    pass
                return False
            reason = f"{reason} (no transcript)"
        await bot.db.close_ticket(ticket["id"], closed_by.id if closed_by else None, reason)
        from utils import ticket_links
        await ticket_links.remove(bot.db, ticket["id"])
        bot.dispatch("ticket_queue_changed", ticket["game"])
        await record(bot, ticket, "closed" if closed_by else "auto_closed", closed_by, reason=reason)
        if config.TRANSCRIPT_DM and text_bytes:
            from utils import extras
            asyncio.get_running_loop().create_task(extras.dm_transcript(bot, ticket, text_bytes, reason))
        await asyncio.sleep(config.CLOSE_DELAY)
        await delete_channel(channel, f"Ticket #{ticket['id']}: {reason}")
        return True
    finally:
        _closing.discard(channel.id)


async def delete_channel(channel: discord.abc.GuildChannel, reason: str) -> bool:
    for attempt in range(3):
        try:
            await channel.delete(reason=reason[:500])
            return True
        except discord.NotFound:
            return True
        except discord.HTTPException as exc:
            log.warning("Deleting #%s failed (%s), attempt %s", getattr(channel, "name", channel.id), exc.status, attempt + 1)
            await asyncio.sleep(2 * (attempt + 1))
    return False


async def sweep_closed(bot) -> int:
    rows = await bot.db.fetch_all("SELECT id, channel_id, closed_at FROM tickets WHERE closed_at IS NOT NULL AND closed_at > ?",
                                  now() - 30 * 86_400)
    removed = 0
    for row in rows:
        channel = bot.get_channel(row["channel_id"])
        if channel is None or channel.id in _closing or now() - row["closed_at"] < config.CLOSE_DELAY + 60:
            continue
        if await delete_channel(channel, f"Ticket #{row['id']} was already closed"):
            removed += 1
            log.info("Removed leftover channel of closed ticket #%s", row["id"])
    return removed
