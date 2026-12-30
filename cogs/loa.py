import asyncio
import logging

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

from emoji_map import get as E
from utils import loa
from utils.checks import is_admin, is_helper
from utils.ui import BLURPLE, Card, divider, footer, reply_error, reply_success

log = logging.getLogger(__name__)

STATE_LABEL = {"pending": "waiting for approval", "upcoming": "approved, starts soon", "active": "active"}


def _describe(row) -> str:
    state = loa.state(row)
    return (f"`#{row['id']}` · <t:{row['start_at']}:D> – <t:{row['end_at']}:D> · **{STATE_LABEL.get(state, state)}**\n"
            f"> {row['reason']}")


class Loa(commands.GroupCog, group_name="loa", group_description="Leave of absence for helpers"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self) -> None:
        if getattr(self.bot.db, "pool", None) is not None:
            await loa.setup(self.bot.db)
        else:
            asyncio.get_running_loop().create_task(self._setup_later())
        self.ticker.start()

    async def _setup_later(self) -> None:
        await self.bot.wait_until_ready()
        await loa.setup(self.bot.db)

    async def cog_unload(self) -> None:
        self.ticker.cancel()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if is_helper(interaction.user) or is_admin(interaction.user):
            return True
        await reply_error(interaction, "Only helpers can use LOA commands.")
        return False

    @app_commands.command(name="request", description="Ask for a break (leave of absence)")
    @app_commands.describe(days="How many days you'll be away", reason="Why you need the break (admins see this)",
                           starts_in="Start in how many days (0 = today)")
    async def request(self, interaction: discord.Interaction, days: app_commands.Range[int, 1, 365],
                      reason: app_commands.Range[str, 3, 300], starts_in: app_commands.Range[int, 0, 60] = 0) -> None:
        try:
            row = await loa.request(self.bot, interaction.user.id, days, reason, starts_in)
        except loa.LoaError as exc:
            return await reply_error(interaction, str(exc))
        if row["status"] == "approved":
            await reply_success(interaction, f"Your LOA is set: <t:{row['start_at']}:D> – <t:{row['end_at']}:D>. Enjoy your break!")
        else:
            await reply_success(interaction, f"LOA request `#{row['id']}` sent. You'll get a DM as soon as an admin answers.")

    @app_commands.command(name="status", description="See your current LOA or request")
    async def status(self, interaction: discord.Interaction) -> None:
        row = await loa.current(self.bot.db, interaction.user.id)
        if row is None:
            return await reply_success(interaction, "You don't have a LOA right now. Use `/loa request` if you need a break.")
        await interaction.response.send_message(view=Card(ui.TextDisplay(f"### {E('calendar')} Your LOA\n{_describe(row)}"), footer(),
                                                          color=BLURPLE), ephemeral=True)

    @app_commands.command(name="end", description="End your LOA early or take back your request")
    async def end(self, interaction: discord.Interaction) -> None:
        row = await loa.current(self.bot.db, interaction.user.id)
        if row is None:
            return await reply_error(interaction, "You don't have a LOA to end.")
        try:
            row = await loa.end(self.bot, row["id"], interaction.user.id)
        except loa.LoaError as exc:
            return await reply_error(interaction, str(exc))
        text = "Request taken back." if row["status"] == "cancelled" else "Welcome back! Your LOA is over. Use `/duty` to go on duty."
        await reply_success(interaction, text)

    @app_commands.command(name="list", description="Admins: see running, upcoming and pending LOAs")
    async def list_(self, interaction: discord.Interaction) -> None:
        if not is_admin(interaction.user):
            return await reply_error(interaction, "Only admins can see all LOAs.")
        rows = await self.bot.db.fetch_all("SELECT * FROM loa WHERE status IN ('pending', 'approved') AND end_at > extract(epoch from now())::bigint "
                                           "ORDER BY status DESC, start_at LIMIT 20")
        if not rows:
            return await reply_success(interaction, "Nobody is on LOA and there are no open requests.")
        lines = "\n".join(f"<@{r['user_id']}> · {_describe(r)}" for r in rows)
        await interaction.response.send_message(view=Card(ui.TextDisplay(f"### {E('calendar')} LOAs"), divider(), ui.TextDisplay(lines), footer()),
                                                ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="approve", description="Admins: approve a LOA request")
    @app_commands.describe(loa_id="The request number", note="Optional note for the helper")
    async def approve(self, interaction: discord.Interaction, loa_id: int, note: app_commands.Range[str, 1, 300] | None = None) -> None:
        await self._review(interaction, loa_id, True, note)

    @app_commands.command(name="deny", description="Admins: deny a LOA request")
    @app_commands.describe(loa_id="The request number", note="Why (sent to the helper)")
    async def deny(self, interaction: discord.Interaction, loa_id: int, note: app_commands.Range[str, 1, 300] | None = None) -> None:
        await self._review(interaction, loa_id, False, note)

    @app_commands.command(name="give", description="Admins: put a helper on LOA")
    @app_commands.describe(helper="The helper", days="How many days", reason="Reason", starts_in="Start in how many days (0 = today)")
    async def give(self, interaction: discord.Interaction, helper: discord.Member, days: app_commands.Range[int, 1, 365],
                   reason: app_commands.Range[str, 3, 300], starts_in: app_commands.Range[int, 0, 60] = 0) -> None:
        if not is_admin(interaction.user):
            return await reply_error(interaction, "Only admins can put someone on LOA.")
        try:
            row = await loa.request(self.bot, helper.id, days, reason, starts_in, actor_id=interaction.user.id, approve=True)
        except loa.LoaError as exc:
            return await reply_error(interaction, str(exc))
        await reply_success(interaction, f"{helper.mention} is on LOA from <t:{row['start_at']}:D> to <t:{row['end_at']}:D>.")

    async def _review(self, interaction: discord.Interaction, loa_id: int, approve: bool, note: str | None) -> None:
        if not is_admin(interaction.user):
            return await reply_error(interaction, "Only admins can review LOA requests.")
        try:
            row = await loa.review(self.bot, loa_id, interaction.user.id, approve, note)
        except loa.LoaError as exc:
            return await reply_error(interaction, str(exc))
        await reply_success(interaction, f"LOA `#{loa_id}` for <@{row['user_id']}> {'approved' if approve else 'denied'}.")

    @tasks.loop(minutes=5)
    async def ticker(self) -> None:
        try:
            await loa.tick(self.bot)
        except Exception:
            log.exception("LOA check failed")

    @ticker.before_loop
    async def _ready(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Loa(bot))

