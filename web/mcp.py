import asyncio
import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import secrets
import socket
from io import BytesIO
from types import SimpleNamespace
from urllib.parse import urljoin, urlsplit

import aiohttp
from aiohttp import web
from aiohttp.abc import AbstractResolver
from aiohttp.resolver import ThreadedResolver

import config
from database import now
from utils import vouch_template as VT
from web import serialize as S

log = logging.getLogger(__name__)

TOKEN_KEY = "mcp_token"
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
MAX_DOWNLOAD = 12 * 1024 * 1024
USER_AGENT = "MidnightCardBot/1.0 (one image import for a card design) aiohttp"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def token_info(db) -> dict | None:
    raw = await db.get_value(TOKEN_KEY)
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


async def new_token(db, actor_id: int) -> str:
    token = "lmcp_" + secrets.token_urlsafe(24)
    await db.set_value(TOKEN_KEY, json.dumps({"hash": _hash(token), "created_by": str(actor_id), "created_at": now(),
                                              "last_used": None, "hint": token[-4:]}))
    return token


async def revoke_token(db) -> None:
    await db.delete_value(TOKEN_KEY)


class _PublicResolver(AbstractResolver):

    def __init__(self):
        self._inner = ThreadedResolver()

    async def resolve(self, host, port=0, family=socket.AF_INET):
        hosts = [h for h in await self._inner.resolve(host, port, family) if ipaddress.ip_address(h["host"]).is_global]
        if not hosts:
            raise OSError(f"{host} is not a public address")
        return hosts

    async def close(self):
        await self._inner.close()


def _check_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ToolError("Give a full http(s) image URL.")
    try:
        if not ipaddress.ip_address(parts.hostname).is_global:
            raise ToolError("That address is not allowed.")
    except ValueError:
        pass
    return url


async def _download(url: str) -> bytes:
    connector = aiohttp.TCPConnector(resolver=_PublicResolver())
    timeout = aiohttp.ClientTimeout(total=25)
    async with aiohttp.ClientSession(connector=connector, timeout=timeout, headers={"User-Agent": USER_AGENT}) as session:
        for _ in range(5):
            async with session.get(_check_url(url), allow_redirects=False) as resp:
                if resp.status in (301, 302, 303, 307, 308) and resp.headers.get("Location"):
                    url = urljoin(url, resp.headers["Location"])
                    continue
                if resp.status != 200:
                    raise ToolError(f"The image URL answered with HTTP {resp.status}.")
                data = bytearray()
                async for chunk in resp.content.iter_chunked(65536):
                    data += chunk
                    if len(data) > MAX_DOWNLOAD:
                        raise ToolError("That file is bigger than 12 MB.")
                return bytes(data)
        raise ToolError("Too many redirects.")


def _shrink(data: bytes, max_side: int = 2000) -> bytes:
    from PIL import Image
    try:
        image = Image.open(BytesIO(data))
        image.seek(0)
        image.load()
    except Exception:
        raise ToolError("That file is not an image PIL can read (PNG, JPG, WEBP, GIF work).")
    if len(data) <= VT.MAX_ASSET and max(image.size) <= max_side and image.format in ("PNG", "JPEG", "WEBP"):
        return data
    image = image.convert("RGBA")
    side = max_side
    while True:
        copy = image.copy()
        copy.thumbnail((side, side))
        out = BytesIO()
        copy.save(out, "WEBP", quality=88, method=4)
        if out.tell() <= VT.MAX_ASSET or side <= 400:
            return out.getvalue()
        side = int(side * 0.75)


def _jpeg(data: bytes, max_width: int = 1200) -> bytes:
    from PIL import Image
    image = Image.open(BytesIO(data))
    image.seek(0)
    rgba = image.convert("RGBA")
    if rgba.width > max_width:
        rgba = rgba.resize((max_width, round(rgba.height * max_width / rgba.width)), Image.LANCZOS)
    flat = Image.new("RGB", rgba.size, (24, 24, 30))
    flat.paste(rgba, mask=rgba.getchannel("A"))
    out = BytesIO()
    flat.save(out, "JPEG", quality=88)
    return out.getvalue()


def _server_images() -> dict[str, dict]:
    from utils import boss, chest
    found: dict[str, dict] = {}
    for item in chest.catalog().values():
        path = chest.image(item["id"])
        if path:
            found[f"chest:{item['id']}"] = {"name": item.get("name", item["id"]), "kind": "chest item",
                                            "game": item.get("game"), "rarity": item.get("rarity"), "path": path}
    for key, info in boss.ROSTER.items():
        path = config.ASSETS / "boss" / f"{key}.webp"
        if path.exists():
            found[f"boss:{key}"] = {"name": info["name"], "kind": "boss art", "game": info.get("game"), "path": path}
    for path in sorted((config.ASSETS / "emojis").glob("*.png")):
        if path.stem.startswith("game_") or path.stem in ("logo", "helper"):
            found[f"icon:{path.stem}"] = {"name": path.stem.replace("_", " "), "kind": "icon", "path": path}
    return found


class ToolError(Exception):
    pass


def _layer_doc() -> dict:
    def spec(s):
        kind = s[0]
        if kind == "num":
            return f"number {s[1]}..{s[2]} (default {s[3]})"
        if kind == "enum":
            return " | ".join(s[1])
        if kind == "color":
            return f"color #rgb/#rrggbb/#rrggbbaa or \"\" for none (default \"{s[1]}\")"
        if kind == "bool":
            return f"boolean (default {str(s[1]).lower()})"
        return f"string up to {s[1]} chars"
    return {"common_to_all_layers": {k: spec(v) for k, v in VT.COMMON.items()},
            **{t: {k: spec(v) for k, v in props.items()} for t, props in VT.PROPS.items()}}


GUIDE = """Midnight vouch cards. The bot posts one PNG card in Discord for every vouch a customer leaves a helper.

TEMPLATE: {"width": 1200, "height": 700, "background": "#120f1a", "layers": [...]}
- width/height 200..3000 px. 1200x700 is the usual card. Discord shows it about 550 px wide, so body text
  should be 22 px or bigger and names 36 px or bigger.
- layers are drawn bottom to top. Every layer: {"id": "unique", "type": ..., "name": "Readable name", x, y, w, h, ...}.
  x/y is the top left corner of the layer box, w/h its size. rotation turns it around its center.
- types: rect, ellipse (shapes: fill, fill2 + angle for a gradient, radius for round corners, stroke, blur,
  feather for soft edges), text, image (an uploaded picture by its asset id in src), slot.
- SLOTS are placeholders the bot fills for each vouch: avatar_customer, avatar_helper (profile pictures),
  game_art (the game's icon), logo (server logo), helper_badge, stars (the rating as 5 stars, colors starOn/starOff).
  Slots take shape circle|rounded|square and an optional ring (ringWidth, ringColor, ringColor2 gradient, ringGap).
- TEXT can contain {variables}: {customer} {helper} {game} {runs} {rating} {rating_label} {comment} {vouch_id}
  {date} {code} {helper_vouches} {helper_average} {helper_rank} {brand}. Fonts: poppins (regular, medium,
  semibold, bold) or playfair (a heavy serif). Use maxLines so long comments don't spill out of the box.
- shadows: shadowColor, shadowBlur, shadowY on any layer. opacity 0..1.

WORKFLOW
1. get_current to see what is live and in the draft (or start fresh).
2. Build or edit the template, then render_preview it and LOOK at the image. Fix what reads badly. Repeat.
3. For pictures: find_server_images (the server's own chest items, boss art, game icons) and import_server_image,
   or add_image_from_url with a direct image link you found. Put the returned asset id in an image layer's src.
4. save_draft puts it in the dashboard editor for the admins. save_design keeps it in the design library.
   publish makes new vouch cards use it right away; only do that when the user asked for it.
Keep designs clean and readable: strong contrast, one accent color, the helper name and the stars easy to see."""


def _text(value) -> dict:
    return {"type": "text", "text": value if isinstance(value, str) else json.dumps(value, indent=1)}


def _image(data: bytes, mime: str = "image/jpeg") -> dict:
    return {"type": "image", "data": base64.b64encode(data).decode(), "mimeType": mime}


TEMPLATE_ARG = {"type": "object", "description": "A full template: {width, height, background, layers: [...]}. See get_design_guide."}

TOOLS = [
    {"name": "get_design_guide", "description": "Read first. How a vouch card template is built: canvas, layer types, every property with its range, slots, text variables and the workflow.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "get_current", "description": "The template in the dashboard draft and the one that is live on new vouch cards, and whether the custom card is switched on.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "render_preview", "description": "Render a template exactly like the bot will post it, filled with a real vouch, and return the image. Leave template out to render the saved draft.",
     "inputSchema": {"type": "object", "properties": {"template": TEMPLATE_ARG, "vouch_id": {"type": "integer", "description": "Fill it with this vouch instead of the newest one"}}},
     "annotations": {"readOnlyHint": True}},
    {"name": "sample_values", "description": "The text variables and their values for a real vouch (the newest one, or vouch_id), to see how long names and comments get.",
     "inputSchema": {"type": "object", "properties": {"vouch_id": {"type": "integer"}}}, "annotations": {"readOnlyHint": True}},
    {"name": "save_draft", "description": "Save a template as the dashboard draft. Admins see it in the vouch editor right away. Live cards don't change.",
     "inputSchema": {"type": "object", "properties": {"template": TEMPLATE_ARG}, "required": ["template"]}},
    {"name": "publish", "description": "Make a template live: every new vouch card uses it from now on. Only when the user asked to publish. Leave template out to publish the saved draft.",
     "inputSchema": {"type": "object", "properties": {"template": TEMPLATE_ARG}}, "annotations": {"destructiveHint": True}},
    {"name": "save_design", "description": "Keep a template in the design library under a name (admins can load it in the editor). Pass design_id to overwrite one.",
     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}, "template": TEMPLATE_ARG, "design_id": {"type": "string"}}, "required": ["name", "template"]}},
    {"name": "list_designs", "description": "The saved designs in the library, newest first.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "get_design", "description": "One saved design with its full template.",
     "inputSchema": {"type": "object", "properties": {"design_id": {"type": "string"}}, "required": ["design_id"]}, "annotations": {"readOnlyHint": True}},
    {"name": "delete_design", "description": "Remove a design from the library.",
     "inputSchema": {"type": "object", "properties": {"design_id": {"type": "string"}}, "required": ["design_id"]}, "annotations": {"destructiveHint": True}},
    {"name": "find_server_images", "description": "Search the server's own pictures: 300+ chest items from the games (Blox Fruits, Anime Vanguards, AoTR, ...), boss art and game icons. Returns refs for import_server_image.",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string", "description": "Name, game code (BF, AV, AA, AOTR, PS2, ASTD, ...) or kind (boss, icon, mythic)"},
                                                      "limit": {"type": "integer", "default": 30}}}, "annotations": {"readOnlyHint": True}},
    {"name": "import_server_image", "description": "Turn a server picture (ref from find_server_images, like chest:av_gilgamesh) into an asset id for an image layer's src.",
     "inputSchema": {"type": "object", "properties": {"ref": {"type": "string"}}, "required": ["ref"]}},
    {"name": "add_image_from_url", "description": "Download a picture from a direct image URL (PNG, JPG, WEBP, GIF) and store it. Returns the asset id for an image layer's src. Big images are shrunk.",
     "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}},
    {"name": "add_image_base64", "description": "Store a picture sent as base64 (or a data: URL). Returns the asset id.",
     "inputSchema": {"type": "object", "properties": {"data": {"type": "string"}}, "required": ["data"]}},
    {"name": "list_images", "description": "Asset ids of the pictures already stored for templates.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "view_image", "description": "Look at a stored picture (asset id) or a server picture (ref).",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}, "annotations": {"readOnlyHint": True}},
]


class Session:
    def __init__(self, bot, actor, hub=None):
        self.bot, self.actor, self.db, self.hub = bot, actor, bot.db, hub

    def _template(self, raw) -> dict:
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except ValueError:
                raise ToolError("template must be a JSON object.")
        try:
            return VT.normalize(raw)
        except ValueError as exc:
            raise ToolError(str(exc))

    async def _vouch(self, vouch_id):
        vouch = await self.db.vouch(int(vouch_id)) if vouch_id else await self.db.newest_vouch()
        if vouch is not None:
            return dict(vouch)
        return {"id": 42, "ticket_id": 0, "rating": 5, "game": next(iter(config.GAMES)), "runs": 3,
                "helper_id": self.actor.id, "requester_id": self.actor.id, "created_at": now(),
                "comment": "Super fast and friendly, finished all my runs in no time. Would book again!"}

    def _ctx(self):
        return SimpleNamespace(guild=S.guild_of(self.bot), client=self.bot)

    def _changed(self, what: str) -> None:
        if self.hub:
            self.hub.publish("vouch_template.updated", {"what": what, "by": "ai"})

    async def _missing_assets(self, template: dict) -> list[str]:
        return [a for a in VT.assets_of(template) if await VT.asset(self.db, a) is None]


    async def get_design_guide(self, args):
        return [_text(GUIDE), _text({"properties": _layer_doc()})]

    async def get_current(self, args):
        st = await VT.state(self.db)
        return [_text({"enabled": st["enabled"], "draft": st["draft"], "live": st["live"],
                       "note": "draft is what the dashboard editor shows; live is what new vouch cards use when enabled"})]

    async def render_preview(self, args):
        from cogs.vouch_system import render_vouch
        if args.get("template") is not None:
            template = self._template(args["template"])
        else:
            template = (await VT.state(self.db))["draft"]
            if not template:
                raise ToolError("There is no draft yet. Pass a template.")
        file = await render_vouch(self._ctx(), await self._vouch(args.get("vouch_id")), template=template, fmt="webp")
        out = [_image(await asyncio.to_thread(_jpeg, file.fp.getvalue()))]
        missing = await self._missing_assets(template)
        if missing:
            out.append(_text(f"These image asset ids don't exist, so they render empty: {', '.join(missing)}"))
        return out

    async def sample_values(self, args):
        from cogs.vouch_system import card_inputs, template_values
        inputs = await card_inputs(self._ctx(), await self._vouch(args.get("vouch_id")))
        return [_text(template_values(inputs))]

    async def save_draft(self, args):
        template = self._template(args.get("template"))
        await VT.save_draft(self.db, template, str(self.actor.id), now())
        self._changed("draft")
        return [_text(f"Saved as the draft ({len(template['layers'])} layers). The admins see it in the dashboard vouch editor.")]

    async def publish(self, args):
        template = self._template(args["template"]) if args.get("template") is not None else (await VT.state(self.db))["draft"]
        if not template:
            raise ToolError("There is no draft to publish. Pass a template.")
        await VT.publish(self.db, template, str(self.actor.id), now())
        await self.db.audit(self.actor.id, "vouch_template.published", "Vouch template", {"layers": len(template["layers"]), "via": "mcp"})
        self._changed("live")
        return [_text("Published. New vouch cards use this design from now on.")]

    async def save_design(self, args):
        entry = await VT.save_design(self.db, args.get("name"), self._template(args.get("template")), str(self.actor.id), now(),
                                     source="ai", design_id=args.get("design_id"))
        self._changed("designs")
        return [_text({"saved": True, "design_id": entry["id"], "name": entry["name"]})]

    async def list_designs(self, args):
        return [_text(await VT.designs(self.db))]

    async def get_design(self, args):
        found = await VT.design(self.db, str(args.get("design_id")))
        if not found:
            raise ToolError("No design with that id. Use list_designs.")
        return [_text(found)]

    async def delete_design(self, args):
        if not await VT.delete_design(self.db, str(args.get("design_id"))):
            raise ToolError("No design with that id.")
        self._changed("designs")
        return [_text("Deleted.")]

    async def find_server_images(self, args):
        words = str(args.get("query") or "").lower().split()
        limit = max(1, min(100, int(args.get("limit") or 30)))
        hits = []
        for ref, info in _server_images().items():
            hay = " ".join(str(v) for k, v in info.items() if k != "path").lower() + " " + ref.lower()
            if all(w in hay for w in words):
                hits.append({"ref": ref, **{k: v for k, v in info.items() if k != "path" and v}})
        return [_text({"count": len(hits), "results": hits[:limit]})]

    async def _store(self, data: bytes) -> list:
        data = await asyncio.to_thread(_shrink, data)
        try:
            asset_id = await VT.add_asset(self.db, data)
        except ValueError as exc:
            raise ToolError(str(exc))
        return [_text({"asset_id": asset_id, "use": {"type": "image", "src": asset_id}})]

    async def import_server_image(self, args):
        info = _server_images().get(str(args.get("ref")))
        if not info:
            raise ToolError("Unknown ref. Use find_server_images.")
        return await self._store(info["path"].read_bytes())

    async def add_image_from_url(self, args):
        try:
            data = await _download(str(args.get("url") or ""))
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as exc:
            raise ToolError(f"Could not download that image: {exc}")
        return await self._store(data)

    async def add_image_base64(self, args):
        raw = str(args.get("data") or "")
        if raw.startswith("data:"):
            raw = raw.split(",", 1)[-1]
        try:
            data = base64.b64decode(raw, validate=False)
        except (ValueError, base64.binascii.Error):
            raise ToolError("That isn't valid base64.")
        return await self._store(data)

    async def list_images(self, args):
        return [_text({"asset_ids": await VT.asset_ids(self.db)})]

    async def view_image(self, args):
        ref = str(args.get("id") or "")
        info = _server_images().get(ref)
        data = info["path"].read_bytes() if info else await VT.asset(self.db, ref)
        if not data:
            raise ToolError("No picture with that id.")
        return [_image(await asyncio.to_thread(_jpeg, data, 800))]


def _result(msg_id, result) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


async def _handle(session: Session, msg) -> dict | None:
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return _error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid request")
    method, msg_id, params = msg["method"], msg.get("id"), msg.get("params") or {}
    if "id" not in msg:
        return None
    if method == "initialize":
        asked = params.get("protocolVersion")
        return _result(msg_id, {
            "protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "midnight-vouch-cards", "title": "Midnight vouch cards", "version": "1.0.0"},
            "instructions": "Design the Midnight Discord server's vouch cards. Call get_design_guide first, "
                            "render_preview after every change and look at the result.",
        })
    if method == "ping":
        return _result(msg_id, {})
    if method == "tools/list":
        return _result(msg_id, {"tools": TOOLS})
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        if name not in {t["name"] for t in TOOLS}:
            return _error(msg_id, -32602, f"Unknown tool: {name}")
        try:
            content = await getattr(session, name)(args)
            return _result(msg_id, {"content": content, "isError": False})
        except ToolError as exc:
            return _result(msg_id, {"content": [_text(str(exc))], "isError": True})
        except Exception:
            log.exception("MCP tool %s failed", name)
            return _result(msg_id, {"content": [_text("The tool failed on the bot. Try again or simplify the template.")], "isError": True})
    if method in ("resources/list", "prompts/list"):
        return _result(msg_id, {method.split("/")[0]: []})
    return _error(msg_id, -32601, f"Method not found: {method}")


async def endpoint(request: web.Request) -> web.Response:
    bot = request.app["bot"]
    info = await token_info(bot.db)
    given = request.match_info.get("token", "")
    if not info or not hmac.compare_digest(_hash(given), info["hash"]):
        return web.json_response(_error(None, -32001, "Unknown or revoked connector link. Make a new one in the dashboard."), status=401)
    if request.method != "POST":
        return web.Response(status=405, headers={"Allow": "POST"})
    try:
        body = await request.json()
    except ValueError:
        return web.json_response(_error(None, -32700, "Parse error"), status=400)
    guild = S.guild_of(bot)
    actor_id = int(info["created_by"])
    from web import auth
    level, _ = await auth.access(bot, actor_id)
    if level != "admin":
        return web.json_response(_error(None, -32001, "The admin who made this link is no longer an admin. Make a new one."), status=403)
    actor = (guild.get_member(actor_id) if guild else None) or await bot.fetch_user(actor_id)
    session = Session(bot, actor, request.app.get("hub"))
    if (info.get("last_used") or 0) < now() - 300:
        info["last_used"] = now()
        await bot.db.set_value(TOKEN_KEY, json.dumps(info))
    if isinstance(body, list):
        replies = [r for r in [await _handle(session, m) for m in body] if r is not None]
        return web.json_response(replies) if replies else web.Response(status=202)
    reply = await _handle(session, body)
    return web.json_response(reply) if reply is not None else web.Response(status=202)


def _public(info: dict | None) -> dict:
    if not info:
        return {"active": False}
    return {"active": True, "created_by": info.get("created_by"), "created_at": info.get("created_at"),
            "last_used": info.get("last_used"), "hint": info.get("hint")}


async def get_connector(request: web.Request) -> web.Response:
    from web.api import ok
    return ok(_public(await token_info(request.app["bot"].db)))


async def create_connector(request: web.Request) -> web.Response:
    from web.api import ok
    db = request.app["bot"].db
    token = await new_token(db, request["user_id"])
    await db.audit(request["user_id"], "mcp.token_created", "AI connector", {})
    return ok({**_public(await token_info(db)), "token": token})


async def delete_connector(request: web.Request) -> web.Response:
    from web.api import ok
    db = request.app["bot"].db
    await revoke_token(db)
    await db.audit(request["user_id"], "mcp.token_revoked", "AI connector", {})
    return ok({"active": False})


def routes() -> list[web.RouteDef]:
    return [
        web.route("*", r"/api/mcp/{token}", endpoint),
        web.get("/api/mcp-connector", get_connector),
        web.post("/api/mcp-connector", create_connector),
        web.delete("/api/mcp-connector", delete_connector),
    ]
