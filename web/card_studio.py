import json
import logging
import time
from collections import defaultdict
from types import SimpleNamespace

import discord
from aiohttp import web
from discord import ui

import config
from database import now
from utils import vouch_template as VT
from web import serialize as S
from web.api import _body, _int, error, ok

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS card_submissions (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    name TEXT NOT NULL,
    note TEXT,
    template TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    reviewer_id BIGINT,
    review_note TEXT,
    design_id TEXT,
    created_at BIGINT NOT NULL,
    reviewed_at BIGINT
);
CREATE INDEX IF NOT EXISTS card_submissions_status ON card_submissions (status);
"""
MAX_PENDING = 3
UPLOADS_PER_HOUR = 30
_uploads: dict[int, list[float]] = defaultdict(list)


async def setup(db) -> None:
    await db.execute(SCHEMA)


def _bot(request):
    return request.app["bot"]


def _helper(request) -> web.Response | None:
    if request["level"] not in ("helper", "admin"):
        return error(403, "forbidden", "The card studio is for helpers.")
    return None


async def _rows_out(bot, rows, with_template: bool = False) -> list[dict]:
    refs = await S.user_refs(bot, [r["user_id"] for r in rows] + [r["reviewer_id"] for r in rows if r["reviewer_id"]])
    out = []
    for r in rows:
        template = json.loads(r["template"])
        item = {"id": r["id"], "name": r["name"], "note": r["note"], "status": r["status"],
                "review_note": r["review_note"], "design_id": r["design_id"], "created_at": r["created_at"],
                "reviewed_at": r["reviewed_at"], "layers": len(template.get("layers", [])),
                "user": refs.get(r["user_id"]), "reviewer": refs.get(r["reviewer_id"]) if r["reviewer_id"] else None}
        if with_template:
            item["template"] = template
        out.append(item)
    return out


async def studio_state(request: web.Request) -> web.Response:
    if (denied := _helper(request)):
        return denied
    bot = _bot(request)
    st = await VT.state(bot.db)
    return ok({"draft": None, "live": st["live"] if st["enabled"] else None, "enabled": st["enabled"], "updated_at": None,
               "updated_by": None, "published_at": st["published_at"], "variables": list(VT.VARIABLES), "slots": list(VT.SLOTS)})


async def studio_sample(request: web.Request) -> web.Response:
    if (denied := _helper(request)):
        return denied
    from web.api import template_sample
    return await template_sample(request)


async def studio_preview(request: web.Request) -> web.Response:
    if (denied := _helper(request)):
        return denied
    from web.api import template_preview
    return await template_preview(request)


async def studio_asset(request: web.Request) -> web.Response:
    if (denied := _helper(request)):
        return denied
    from web.api import template_asset
    return await template_asset(request)


async def studio_upload(request: web.Request) -> web.Response:
    if (denied := _helper(request)):
        return denied
    user_id = request["user_id"]
    recent = [t for t in _uploads[user_id] if t > time.monotonic() - 3600]
    if request["level"] != "admin" and len(recent) >= UPLOADS_PER_HOUR:
        return error(429, "slow_down", "That's a lot of images. Try again in a bit.")
    _uploads[user_id] = recent + [time.monotonic()]
    from web.api import upload_template_asset
    return await upload_template_asset(request)


async def my_submissions(request: web.Request) -> web.Response:
    if (denied := _helper(request)):
        return denied
    bot = _bot(request)
    rows = await bot.db.fetch_all("SELECT * FROM card_submissions WHERE user_id = ? ORDER BY id DESC LIMIT 30", request["user_id"])
    return ok({"submissions": await _rows_out(bot, rows), "max_pending": MAX_PENDING})


async def submit(request: web.Request) -> web.Response:
    if (denied := _helper(request)):
        return denied
    bot, body = _bot(request), await _body(request)
    name = " ".join(str(body.get("name") or "").split())[:60]
    note = str(body.get("note") or "").strip()[:500] or None
    if len(name) < 2:
        return error(400, "name_required", "Give your design a name.")
    try:
        template = VT.normalize(body.get("template"))
    except ValueError as exc:
        return error(400, "invalid_template", str(exc))
    if len(template["layers"]) < 2:
        return error(400, "too_empty", "Add a bit more to the card before sending it.")
    pending = await bot.db.fetch_one("SELECT COUNT(*) AS n FROM card_submissions WHERE user_id = ? AND status = 'PENDING'", request["user_id"])
    if pending and pending["n"] >= MAX_PENDING:
        return error(400, "too_many", f"You already have {MAX_PENDING} designs waiting. Wait until the team looked at them.")
    row = await bot.db.fetch_one(
        "INSERT INTO card_submissions (user_id, name, note, template, created_at) VALUES (?, ?, ?, ?, ?) RETURNING *",
        request["user_id"], name, note, json.dumps(template), now())
    request.app["hub"].publish("card_submission.updated", {"id": row["id"], "status": "PENDING"})
    bot.loop.create_task(_announce(bot, row, template))
    return ok((await _rows_out(bot, [row]))[0])


async def withdraw(request: web.Request) -> web.Response:
    if (denied := _helper(request)):
        return denied
    bot = _bot(request)
    done = await bot.db.execute("DELETE FROM card_submissions WHERE id = ? AND user_id = ? AND status = 'PENDING'",
                                _int(request.match_info["id"]), request["user_id"])
    if not done:
        return error(404, "not_found", "Only designs that are still waiting can be taken back.")
    request.app["hub"].publish("card_submission.updated", {"id": _int(request.match_info["id"]), "status": "WITHDRAWN"})
    return ok({"ok": True})


async def _render(bot, template: dict):
    from cogs.vouch_system import render_vouch
    vouch = await bot.db.newest_vouch()
    if vouch is None:
        return None
    return await render_vouch(SimpleNamespace(guild=S.guild_of(bot), client=bot), dict(vouch), template=template)


async def _announce(bot, row, template: dict) -> None:
    channel = bot.get_channel(config.LOG_CHANNEL_ID) if config.LOG_CHANNEL_ID else None
    if channel is None:
        return
    try:
        from utils.ui import YELLOW, Card
        file = await _render(bot, template)
        items = [ui.TextDisplay(f"### 🎨 New vouch card idea\n<@{row['user_id']}> sent **{discord.utils.escape_markdown(row['name'])}**"
                                + (f"\n> {discord.utils.escape_markdown(row['note'])}" if row["note"] else ""))]
        if file:
            file.filename = "card.png"
            items.append(ui.MediaGallery(discord.MediaGalleryItem("attachment://card.png")))
        if config.DASHBOARD_URL:
            items.append(ui.ActionRow(ui.Button(label="Review in the dashboard", style=discord.ButtonStyle.link,
                                                url=f"{config.DASHBOARD_URL}/vouch-editor?submissions=1")))
        await channel.send(view=Card(*items, color=YELLOW), files=[file] if file else [],
                           allowed_mentions=discord.AllowedMentions.none())
    except Exception:
        log.exception("Couldn't announce card submission %s", row["id"])


async def _tell(bot, row, accepted: bool, note: str | None) -> None:
    try:
        from utils.ui import GREEN, RED, Card
        user = bot.get_user(row["user_id"]) or await bot.fetch_user(row["user_id"])
        name = discord.utils.escape_markdown(row["name"])
        text = (f"### 🎨 Your card design was accepted\n**{name}** is in the team's design library now. Thanks for making it!"
                if accepted else f"### 🎨 About your card design\nThe team passed on **{name}** this time.")
        if note:
            text += f"\n> {discord.utils.escape_markdown(note)}"
        await user.send(view=Card(ui.TextDisplay(text), color=GREEN if accepted else RED))
    except discord.HTTPException:
        pass
    except Exception:
        log.exception("Couldn't DM about card submission %s", row["id"])


async def list_submissions(request: web.Request) -> web.Response:
    bot = _bot(request)
    status = request.query.get("status", "PENDING").upper()
    if status == "ALL":
        rows = await bot.db.fetch_all("SELECT * FROM card_submissions ORDER BY id DESC LIMIT 100")
    else:
        rows = await bot.db.fetch_all("SELECT * FROM card_submissions WHERE status = ? ORDER BY id DESC LIMIT 100", status)
    pending = await bot.db.fetch_one("SELECT COUNT(*) AS n FROM card_submissions WHERE status = 'PENDING'")
    return ok({"submissions": await _rows_out(bot, rows), "pending": pending["n"] if pending else 0})


async def get_submission(request: web.Request) -> web.Response:
    bot = _bot(request)
    row = await bot.db.fetch_one("SELECT * FROM card_submissions WHERE id = ?", _int(request.match_info["id"]))
    if row is None:
        return error(404, "not_found", "That design is gone.")
    return ok((await _rows_out(bot, [row], with_template=True))[0])


async def review_submission(request: web.Request) -> web.Response:
    bot, body = _bot(request), await _body(request)
    sub_id = _int(request.match_info["id"])
    row = await bot.db.fetch_one("SELECT * FROM card_submissions WHERE id = ?", sub_id)
    if row is None:
        return error(404, "not_found", "That design is gone.")
    if row["status"] != "PENDING":
        return error(400, "already_reviewed", "Someone already reviewed this one.")
    accepted = bool(body.get("accept"))
    note = str(body.get("note") or "").strip()[:500] or None
    design_id = None
    if accepted:
        who = await S.user_ref(bot, row["user_id"]) or {}
        entry = await VT.save_design(bot.db, f"{row['name']} · by {who.get('display_name') or who.get('name') or 'a helper'}",
                                     json.loads(row["template"]), str(request["user_id"]), now(), source="helper")
        design_id = entry["id"]
    updated = await bot.db.fetch_one(
        "UPDATE card_submissions SET status = ?, reviewer_id = ?, review_note = ?, design_id = ?, reviewed_at = ? "
        "WHERE id = ? AND status = 'PENDING' RETURNING *",
        "ACCEPTED" if accepted else "REJECTED", request["user_id"], note, design_id, now(), sub_id)
    if updated is None:
        return error(400, "already_reviewed", "Someone already reviewed this one.")
    await bot.db.audit(request["user_id"], "card_submission.accepted" if accepted else "card_submission.rejected",
                       f"Card design #{sub_id}", {"name": row["name"], "helper": str(row["user_id"])})
    request.app["hub"].publish("card_submission.updated", {"id": sub_id, "status": updated["status"]})
    if accepted:
        request.app["hub"].publish("vouch_template.updated", {"what": "designs", "by": "review"})
    bot.loop.create_task(_tell(bot, row, accepted, note))
    return ok((await _rows_out(bot, [updated]))[0])


def routes() -> list[web.RouteDef]:
    return [
        web.get("/api/portal/card-studio", studio_state),
        web.get("/api/portal/card-studio/sample", studio_sample),
        web.post("/api/portal/card-studio/preview", studio_preview),
        web.post("/api/portal/card-studio/assets", studio_upload),
        web.get(r"/api/portal/card-studio/assets/{id:[0-9a-f]{16}}", studio_asset),
        web.get("/api/portal/card-studio/submissions", my_submissions),
        web.post("/api/portal/card-studio/submissions", submit),
        web.delete(r"/api/portal/card-studio/submissions/{id:\d+}", withdraw),
        web.get("/api/card-submissions", list_submissions),
        web.get(r"/api/card-submissions/{id:\d+}", get_submission),
        web.post(r"/api/card-submissions/{id:\d+}/review", review_submission),
    ]
