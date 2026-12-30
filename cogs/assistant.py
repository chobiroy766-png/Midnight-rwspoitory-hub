import asyncio
import logging

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

import config
from cogs import ticket_system as ts
from database import now
from emoji_map import get as E
from utils import ai
from utils.checks import is_admin, is_helper
from utils.ui import BLURPLE, Card, reply_error, reply_success

log = logging.getLogger(__name__)


class StopButton(ui.DynamicItem[ui.Button], template=r"ai:stop:(?P<id>\d+)"):
    def __init__(self, ticket_id: int):
        super().__init__(ui.Button(label="Wait for a helper instead", style=discord.ButtonStyle.secondary, custom_id=f"ai:stop:{ticket_id}"))
        self.ticket_id = ticket_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: ui.Button, match):
        return cls(int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        ticket = await interaction.client.db.ticket(self.ticket_id)
        if ticket is None:
            return await reply_error(interaction, "This ticket doesn't exist anymore.")
        if interaction.user.id != ticket["requester_id"] and not is_helper(interaction.user):
            return await reply_error(interaction, "Only the customer or a helper can do this.")
        await ai.set_state(interaction.client.db, self.ticket_id, stopped=True)
        cog = interaction.client.get_cog("Assistant")
        if cog:
            cog.cancel(self.ticket_id)
        await interaction.response.send_message(view=bot_card("Got it, I'll stay quiet. A helper will answer you here."))


def bot_card(text: str, ticket_id: int | None = None, last: bool = False) -> Card:
    items: list[ui.Item] = [ui.TextDisplay(text)]
    if last:
        note = "that's my last answer here, the helpers take it from now"
    elif config.AI_ALWAYS:
        note = "automatic answer, I'm here the whole time"
    else:
        note = "automatic answer, a helper takes over when they claim"
    items.append(ui.TextDisplay(f"-# {E('info')} {config.AI_NAME} · bot · {note}"))
    if ticket_id is not None and not last and not config.AI_ALWAYS:
        items.append(ui.ActionRow(StopButton(ticket_id)))
    return Card(*items, color=BLURPLE)


class Assistant(commands.Cog):
    assistant = app_commands.Group(name="assistant", description="The AI assistant in tickets", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.pending: dict[int, asyncio.Task] = {}

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(StopButton)
        if getattr(self.bot.db, "pool", None) is not None:
            await ai.setup(self.bot.db)
        else:
            asyncio.get_running_loop().create_task(self._setup_later())
        self.greeter.start()

    async def _setup_later(self) -> None:
        await self.bot.wait_until_ready()
        await ai.setup(self.bot.db)

    async def cog_unload(self) -> None:
        self.greeter.cancel()
        for task in self.pending.values():
            task.cancel()

    def cancel(self, ticket_id: int) -> None:
        task = self.pending.pop(ticket_id, None)
        if task and not task.done() and task is not asyncio.current_task():
            task.cancel()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None or message.channel.id not in ts._open_channels:
            return
        if not ai.available():
            return
        try:
            ticket = await self.bot.db.ticket_by_channel(message.channel.id)
            if ticket is None or ticket["closed_at"]:
                return
            text = message.content.strip()
            if message.attachments:
                text += f"\n[sent {len(message.attachments)} file(s)]"
            if message.author.id != ticket["requester_id"]:
                if is_helper(message.author):
                    self.cancel(ticket["id"])
                    if config.AI_ALWAYS:
                        if text:
                            await ai.remember(self.bot.db, ticket["id"], "helper", f"{message.author.display_name}: {text}", message.author.id)
                    else:
                        await ai.set_state(self.bot.db, ticket["id"], stopped=True)
                return
            if not text:
                return
            await ai.remember(self.bot.db, ticket["id"], "user", text, message.author.id)
            if not config.AI_ALWAYS and ticket["status"] != "OPEN":
                return
            current = await ai.state(self.bot.db, ticket["id"])
            if current["stopped"] or (not config.AI_ALWAYS and current["replies"] >= config.AI_MAX_REPLIES):
                return
            self.cancel(ticket["id"])
            self.pending[ticket["id"]] = asyncio.create_task(self._answer_later(ticket["id"], message.channel))
        except Exception:
            log.exception("Assistant could not handle a ticket message")

    async def _answer_later(self, ticket_id: int, channel: discord.TextChannel, wait: bool = True) -> None:
        try:
            if wait:
                await asyncio.sleep(max(5, config.AI_REPLY_DELAY))
            ticket = await self.bot.db.ticket(ticket_id)
            current = await ai.state(self.bot.db, ticket_id)
            always = config.AI_ALWAYS
            if (ticket is None or ticket["closed_at"] or current["stopped"] or not ai.available()
                    or (not always and (ticket["status"] != "OPEN" or current["replies"] >= config.AI_MAX_REPLIES))):
                return
            async with channel.typing():
                text = await ai.reply(self.bot, ticket)
            fresh = await self.bot.db.ticket(ticket_id)
            if (fresh is None or fresh["closed_at"] or (not always and fresh["status"] != "OPEN")
                    or (await ai.state(self.bot.db, ticket_id))["stopped"]):
                return
            replies = current["replies"] + 1
            last = not always and replies >= config.AI_MAX_REPLIES
            await channel.send(view=bot_card(text, ticket_id, last), allowed_mentions=discord.AllowedMentions.none())
            await ai.remember(self.bot.db, ticket_id, "model", text)
            await ai.set_state(self.bot.db, ticket_id, replies=replies, greeted=True)
        except asyncio.CancelledError:
            pass
        except ai.AiError as exc:
            log.info("Assistant skipped ticket #%s: %s", ticket_id, exc)
        except discord.HTTPException as exc:
            log.warning("Assistant could not post in ticket #%s: %s", ticket_id, exc)
        except Exception:
            log.exception("Assistant answer for ticket #%s failed", ticket_id)
        finally:
            if self.pending.get(ticket_id) is asyncio.current_task():
                self.pending.pop(ticket_id, None)

    @commands.Cog.listener()
    async def on_ticket_event(self, event: dict) -> None:
        if event["type"] in ("closed", "auto_closed") or (not config.AI_ALWAYS and event["type"] in ("claimed", "transferred", "finished")):
            self.cancel(event["ticket_id"])

    async def catch_up(self) -> None:
        t = now()
        rows = await self.bot.db.fetch_all(
            "SELECT t.id, t.channel_id FROM ai_messages m "
            "JOIN (SELECT ticket_id, MAX(id) AS last FROM ai_messages WHERE created_at >= ? GROUP BY ticket_id) x ON m.id = x.last "
            "JOIN tickets t ON t.id = m.ticket_id "
            "WHERE m.role = 'user' AND m.created_at <= ? AND t.closed_at IS NULL", t - 900, t - max(5, config.AI_REPLY_DELAY) - 5)
        for row in rows:
            task = self.pending.get(row["id"])
            channel = self.bot.get_channel(row["channel_id"])
            if channel is None or (task and not task.done()):
                continue
            self.pending[row["id"]] = asyncio.create_task(self._answer_later(row["id"], channel, wait=False))

    @tasks.loop(minutes=1)
    async def greeter(self) -> None:
        if not ai.available():
            return
        try:
            await self.catch_up()
        except Exception:
            log.exception("Assistant catch-up failed")
        if config.AI_GREET_MINUTES <= 0:
            return
        db = self.bot.db
        try:
            rows = await db.fetch_all(
                "SELECT t.* FROM tickets t LEFT JOIN ai_tickets a ON a.ticket_id = t.id "
                "WHERE t.status = 'OPEN' AND t.closed_at IS NULL AND t.created_at <= ? AND t.created_at >= ? "
                "AND COALESCE(a.greeted, FALSE) = FALSE AND COALESCE(a.stopped, FALSE) = FALSE ORDER BY t.created_at LIMIT 10",
                now() - int(config.AI_GREET_MINUTES * 60), now() - 6 * 3600)
        except Exception:
            return log.exception("Assistant greeter query failed")
        for ticket in rows:
            try:
                await ai.set_state(db, ticket["id"], greeted=True)
                channel = self.bot.get_channel(ticket["channel_id"])
                if channel is None:
                    continue
                ctx = await ai.ticket_context(self.bot, ticket)
                wait = f"You're **#{ctx['position']}** in the {ctx['game']} queue" + (f", estimated wait {ctx['eta']}" if ctx["eta"] else "")
                online = ("there's a helper on duty for your game, they'll grab it soon" if ctx["helpers_online"] == 1
                          else f"{ctx['helpers_online']} helpers are on duty for your game" if ctx["helpers_online"]
                          else "no helper for your game is on duty right now, but they get notified")
                tip = "" if ctx["roblox"] else "\nTip: link your Roblox account with `/roblox set` so your helper can add you right away."
                text = (f"Hey <@{ticket['requester_id']}>! All helpers are busy right now. {wait}, and {online}.\n"
                        f"I'm the {config.AI_NAME}, a bot. If you have a question while you wait, just write it here.{tip}")
                await channel.send(view=bot_card(text, ticket["id"]), allowed_mentions=discord.AllowedMentions(users=[discord.Object(ticket["requester_id"])]))
                await ai.remember(db, ticket["id"], "model", text.replace(f"<@{ticket['requester_id']}>", ctx["customer"]))
            except Exception:
                log.exception("Assistant greeting for ticket #%s failed", ticket["id"])

    @greeter.before_loop
    async def _ready(self) -> None:
        await self.bot.wait_until_ready()

    @assistant.command(name="off", description="Stop the AI assistant in this ticket")
    async def assistant_off(self, interaction: discord.Interaction) -> None:
        ticket = await self._ticket_for(interaction)
        if ticket is None:
            return
        await ai.set_state(self.bot.db, ticket["id"], stopped=True)
        self.cancel(ticket["id"])
        await reply_success(interaction, "The assistant stays quiet in this ticket now.")

    @assistant.command(name="on", description="Let the AI assistant answer in this ticket again")
    async def assistant_on(self, interaction: discord.Interaction) -> None:
        ticket = await self._ticket_for(interaction)
        if ticket is None:
            return
        if not ai.available():
            return await reply_error(interaction, "The assistant is turned off or no Gemini key is set.")
        await ai.set_state(self.bot.db, ticket["id"], stopped=False, replies=0)
        await reply_success(interaction, "The assistant answers in this ticket again.")

    async def _ticket_for(self, interaction: discord.Interaction):
        ticket = await self.bot.db.ticket_by_channel(interaction.channel_id)
        if ticket is None or ticket["closed_at"]:
            await reply_error(interaction, "Use this inside a ticket.")
            return None
        if interaction.user.id != ticket["requester_id"] and not is_helper(interaction.user) and not is_admin(interaction.user):
            await reply_error(interaction, "Only the customer or a helper can do this.")
            return None
        return ticket


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Assistant(bot))
