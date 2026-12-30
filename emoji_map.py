import json
import logging
import os
import re

import aiohttp
import discord

import config

log = logging.getLogger(__name__)

EMOJI_DIR = config.ASSETS / "emojis"
CDN = "https://cdn.discordapp.com/emojis/{id}.{ext}"
ID_PATTERN = re.compile(r"^(?:<a?:\w+:)?(\d{15,25})>?$")

EMOJIS = {
    "hunt_lens": ("hunt_lens", "🔎"),
    "hunt_key": ("hunt_key", "🔑"),
    "hunt_prize": ("hunt_prize", "🏆"),
    "logo": ("midnight", "🔴"),
    "carry": ("carry", "🎮"),
    "booster": ("booster", "⚡"),
    "helper": ("helper", "📝"),
    "ticket": ("ticket", "🎫"),
    "game": ("game", "🎮"),
    "runs": ("runs", "🔁"),
    "user": ("user", "👤"),
    "info": ("info", "📝"),
    "claim": ("claim", "🙋"),
    "finish": ("finish", "✅"),
    "close": ("close", "🔒"),
    "unclaim": ("unclaim", "↩️"),
    "transfer": ("transfer", "🔄"),
    "admin": ("admin", "🚨"),
    "status": ("status", "📌"),
    "open": ("open", "🟢"),
    "progress": ("progress", "🟡"),
    "completed": ("completed", "🔵"),
    "closed": ("closed", "⚫"),
    "vouch": ("vouch", "💬"),
    "star": ("star", "⭐"),
    "trophy": ("trophy", "🏆"),
    "chart": ("chart", "📊"),
    "calendar": ("calendar", "📅"),
    "clock": ("clock", "⏳"),
    "check": ("check", "✅"),
    "cross": ("cross", "❌"),
    "bar_start_full": ("bar_start_full", "▰"),
    "bar_mid_full": ("bar_mid_full", "▰"),
    "bar_end_full": ("bar_end_full", "▰"),
    "bar_start_empty": ("bar_start_empty", "▱"),
    "bar_mid_empty": ("bar_mid_empty", "▱"),
    "bar_end_empty": ("bar_end_empty", "▱"),
    "rank_1": ("rank_1", "🥇"),
    "rank_2": ("rank_2", "🥈"),
    "rank_3": ("rank_3", "🥉"),
    "game_astd": ("astd", "🗼"),
    "game_av": ("av", "⚔️"),
    "game_az": ("az", "🌀"),
    "game_aotr": ("aotr", "🗡️"),
    "game_aa": ("aa_game", "🗺️"),
    "game_acx": ("acx_game", "⚔️"),
    "game_bf": ("bf", "🍎"),
    "game_dqr": ("dqr", "🐉"),
    "game_ps2": ("ps2", "🔥"),
}
EMOJIS = {key: (os.getenv(f"EMOJI_{key.upper()}", "").strip() or custom, fallback)
          for key, (custom, fallback) in EMOJIS.items()}

_client: discord.Client | None = None
_app_emojis: dict[str, discord.Emoji] = {}


for _c in "abcdefghijklmnopqrstuvwxyz":
    EMOJIS[f"wg_{_c}"] = (f"wg_{_c}", chr(0x1F1E6 + ord(_c) - 97))
EMOJIS.update({"wg_crown": ("wg_crown", "👑"), "wg_timer": ("wg_timer", "⏱️"), "wg_go": ("wg_go", "▶️"), "wg_players": ("wg_players", "👥"),
               "wg_best": ("wg_best", "🏅"), "wg_fire": ("wg_fire", "🔥"), "wg_second": ("wg_second", "🥈"), "wg_third": ("wg_third", "🥉"),
               "wg_dot": ("wg_dot", "▫️"), "wg_yes": ("wg_yes", "✅"), "wg_no": ("wg_no", "❌")})
EMOJIS.update({"mx_mythic": ("mx_mythic", "💎"), "mx_galaxy": ("mx_galaxy", "🌌"), "mx_warning": ("mx_warning", "⚠️"),
               "mx_crown": ("mx_crown", "👑"), "mx_fire": ("mx_fire", "🔥"), "mx_wow": ("mx_wow", "🤯"),
               "mx_scream": ("mx_scream", "😱"), "mx_party": ("mx_party", "🎉"), "mx_sparkles": ("mx_sparkles", "✨"),
               "cv_gem": ("cv_gem", "💎"), "cv_trade": ("cv_trade", "🤝"), "cv_gift": ("cv_gift", "🎁"), "cv_fair": ("cv_fair", "⚖️"),
               "cv_accept": ("cv_accept", "✅"), "cv_decline": ("cv_decline", "❌"), "cv_bag": ("cv_bag", "🎒"),
               "cv_stop": ("cv_stop", "🛑"), "cv_wait": ("cv_wait", "⏳"), "cv_swap": ("cv_swap", "↔️"), "cv_new": ("cv_new", "🌟")})
EMOJIS.update({"bs_sword": ("bs_sword", "⚔️"), "bs_skull": ("bs_skull", "💀"), "bs_heart": ("bs_heart", "❤️"),
               "bs_fire": ("bs_fire", "🔥"), "bs_shield": ("bs_shield", "🛡️"), "bs_clock": ("bs_clock", "⏳"),
               "bs_hit": ("bs_hit", "💥"), "bs_boss": ("bs_boss", "🐲"), "bs_blood": ("bs_blood", "🩸"), "bs_crown": ("bs_crown", "👑"),
               "set_book": ("set_book", "📚"), "set_done": ("set_done", "✅"), "set_piece": ("set_piece", "🧩"),
               "set_medal": ("set_medal", "🏅"), "set_lock": ("set_lock", "🔒")})
try:
    for _item in json.loads((config.ASSETS / "chest" / "items.json").read_text(encoding="utf-8")):
        EMOJIS[f"ci_{_item['id']}"] = (f"ci_{_item['id']}", _item.get("glyph") or "▫️")
except (OSError, ValueError):
    pass


def _source_id(custom: str) -> int | None:
    match = ID_PATTERN.match(custom)
    return int(match.group(1)) if match else None


def _mirror_name(source_id: int) -> str:
    return f"lc_{source_id}"


def _resolve(custom: str) -> discord.Emoji | None:
    if source_id := _source_id(custom):
        emoji = _app_emojis.get(_mirror_name(source_id))
        if emoji is None and _client is not None:
            emoji = _client.get_emoji(source_id)
        return emoji
    emoji = _app_emojis.get(custom)
    if emoji is None and _client is not None:
        emoji = discord.utils.find(lambda e: e.name == custom and e.available, _client.emojis)
    return emoji


def _find(custom: str) -> str | None:
    emoji = _resolve(custom)
    return str(emoji) if emoji else None


_images: dict[str, bytes] = {}


async def image(key: str) -> bytes | None:
    if key in _images:
        return _images[key]
    emoji = _resolve(EMOJIS[key][0])
    if emoji is None:
        return None
    try:
        _images[key] = await emoji.read()
    except discord.HTTPException:
        return None
    return _images[key]


def get(key: str) -> str:
    custom, fallback = EMOJIS.get(key, (key, "▫️"))
    return _find(custom) or fallback


def is_custom(key: str) -> bool:
    return _find(EMOJIS[key][0]) is not None


async def _download(session: aiohttp.ClientSession, source_id: int) -> bytes | None:
    for ext in ("gif", "png"):
        async with session.get(CDN.format(id=source_id, ext=ext)) as response:
            if response.status == 200:
                return await response.read()
    return None


async def _upload(client: discord.Client, name: str, image: bytes) -> None:
    try:
        _app_emojis[name] = await client.create_application_emoji(name=name, image=image)
        log.info("Uploaded application emoji %s", name)
    except discord.HTTPException as exc:
        log.warning("Failed to upload emoji %s: %s", name, exc)


async def sync(client: discord.Client) -> None:
    global _client
    _client = client
    _app_emojis.clear()
    _images.clear()
    try:
        _app_emojis.update({emoji.name: emoji for emoji in await client.fetch_application_emojis()})
    except discord.HTTPException as exc:
        log.warning("Could not fetch application emojis: %s", exc)
        return

    async with aiohttp.ClientSession() as session:
        for key, (custom, _) in EMOJIS.items():
            if source_id := _source_id(custom):
                name = _mirror_name(source_id)
                if name in _app_emojis:
                    continue
                try:
                    image = await _download(session, source_id)
                except aiohttp.ClientError as exc:
                    log.warning("Could not download emoji %s (%s): %s", key, source_id, exc)
                    continue
                if image is None:
                    log.warning("Emoji %s (%s) not found on Discord's CDN", key, source_id)
                    continue
                await _upload(client, name, image)
                continue

            path = next((p for p in (EMOJI_DIR / f"{key}.gif", EMOJI_DIR / f"{key}.png") if p.exists()), None)
            if custom not in _app_emojis and path:
                await _upload(client, custom, path.read_bytes())

    custom_count = sum(is_custom(key) for key in EMOJIS)
    log.info("Emojis: %d custom, %d Unicode fallback", custom_count, len(EMOJIS) - custom_count)
