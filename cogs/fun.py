import asyncio
import logging
import time

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

import config
import settings
from database import now
from emoji_map import get as E
from utils import fun as F
from utils.checks import admin_only
from utils.ui import BLURPLE, GREEN, RED, Card, divider, footer, notice, progress_bar, reply_error, reply_success

log = logging.getLogger(__name__)

STATUS = {
    "open": ("Open for votes", BLURPLE),
    "accepted": ("Accepted", GREEN),
    "declined": ("Declined", RED),
    "done": ("Done", GREEN),
}


async def suggestion_card(bot, row) -> Card:
    up, down = await F.votes(bot.db, row["id"])
    label, color = STATUS.get(row["status"], STATUS["open"])
    total = up + down
    bar = ""
    if total:
        filled = round(up / total * 12)
        bar = f"\n`{'█' * filled}{'░' * (12 - filled)}` {round(up / total * 100)}% for it"
    items: list[ui.Item] = [
        ui.TextDisplay(f"### {E('info')} Suggestion #{row['id']}\n{row['text']}"),
        divider(),
        ui.TextDisplay(f"-# by <@{row['user_id']}> · <t:{row['created_at']}:R> · **{label}**{bar}"),
    ]
    if row["note"]:
        items.append(ui.TextDisplay(f"> **Team:** {row['note']}"))
    if row["status"] == "open":
        items.append(ui.ActionRow(VoteButton(row["id"], 1, up), VoteButton(row["id"], -1, down)))
    items.append(footer())
    return Card(*items, color=color)


class VoteButton(ui.DynamicItem[ui.Button], template=r"sg:vote:(?P<id>\d+):(?P<v>up|down)"):
    def __init__(self, suggestion_id: int, value: int, count: int = 0):
        side = "up" if value > 0 else "down"
        super().__init__(ui.Button(label=str(count), emoji="👍" if value > 0 else "👎",
                                   style=discord.ButtonStyle.success if value > 0 else discord.ButtonStyle.secondary,
                                   custom_id=f"sg:vote:{suggestion_id}:{side}"))
        self.suggestion_id = suggestion_id
        self.value = value

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: ui.Button, match):
        return cls(int(match["id"]), 1 if match["v"] == "up" else -1)

    async def callback(self, interaction: discord.Interaction) -> None:
        bot = interaction.client
        row = await F.suggestion(bot.db, self.suggestion_id)
        if row is None or row["status"] != "open":
            return await reply_error(interaction, "Voting on this suggestion is closed.")
        if row["user_id"] == interaction.user.id:
            return await reply_error(interaction, "You can't vote on your own suggestion.")
        await F.vote(bot.db, self.suggestion_id, interaction.user.id, self.value)
        await interaction.response.edit_message(view=await suggestion_card(bot, row))


async def refresh_suggestion(bot, suggestion_id: int) -> None:
    row = await F.suggestion(bot.db, suggestion_id)
    if row is None or not row["channel_id"] or not row["message_id"]:
        return
    channel = bot.get_channel(row["channel_id"])
    if channel is None:
        return
    try:
        await channel.get_partial_message(row["message_id"]).edit(view=await suggestion_card(bot, row), allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException as exc:
        log.warning("Could not update suggestion #%s: %s", suggestion_id, exc)


async def post_suggestion(bot, user_id: int, text: str) -> dict:
    if not config.SUGGEST_ENABLED:
        raise F.FunError("Suggestions are turned off right now.")
    channel = bot.get_channel(config.SUGGEST_CHANNEL_ID) if config.SUGGEST_CHANNEL_ID else None
    if channel is None:
        raise F.FunError("The suggestion channel isn't set up yet. Ask an admin.")
    suggestion_id = await F.create_suggestion(bot.db, user_id, text)
    row = await F.suggestion(bot.db, suggestion_id)
    try:
        message = await channel.send(view=await suggestion_card(bot, row), allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException:
        await bot.db.execute("DELETE FROM suggestions WHERE id = ?", suggestion_id)
        raise F.FunError("Couldn't post in the suggestion channel.") from None
    await bot.db.execute("UPDATE suggestions SET channel_id = ?, message_id = ? WHERE id = ?", channel.id, message.id, suggestion_id)
    return {"id": suggestion_id, "url": message.jump_url}


class Round:
    def __init__(self, prompt: str, ends: float):
        self.prompt = prompt
        self.ends = ends
        self.best: dict[int, str] = {}
        self.used: set[str] = set()
        self.first: dict[str, float] = {}


async def word_role(guild: discord.Guild, db, create: bool = False) -> discord.Role | None:
    role = guild.get_role(config.WORD_PING_ROLE_ID) if config.WORD_PING_ROLE_ID else None
    if role or not create:
        return role
    role = discord.utils.get(guild.roles, name="Word Game")
    if role is None:
        role = await guild.create_role(name="Word Game", mentionable=False, reason="Word game ping role")
    await settings.save(db, {"fun": {"word_ping_role_id": str(role.id)}})
    return role


async def toggle_word_role(interaction: discord.Interaction) -> None:
    member = interaction.user
    try:
        role = await word_role(interaction.guild, interaction.client.db, create=True)
        if role in member.roles:
            await member.remove_roles(role, reason="Word game pings off")
            return await reply_success(interaction, "You won't get word game pings anymore.")
        await member.add_roles(role, reason="Word game pings on")
        await reply_success(interaction, f"You'll get pinged when a word match starts. {E('wg_go')}")
    except discord.HTTPException:
        log.exception("Word game role toggle failed")
        await reply_error(interaction, "I couldn't change your role. My role has to be above the Word Game role.")


class PingButton(ui.DynamicItem[ui.Button], template=r"wg:ping"):
    def __init__(self):
        super().__init__(ui.Button(label="Ping me for matches", emoji="🔔", style=discord.ButtonStyle.secondary, custom_id="wg:ping"))

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: ui.Button, match):
        return cls()

    async def callback(self, interaction: discord.Interaction) -> None:
        await toggle_word_role(interaction)


class Fun(commands.Cog):
    wordgame = app_commands.Group(name="wordgame", description="The word game", guild_only=True)
    birthday = app_commands.Group(name="birthday", description="Your birthday", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.round: Round | None = None
        self.last_round = time.monotonic()
        self.last_chat = 0.0
        self.task: asyncio.Task | None = None
        self.match_running = False

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(VoteButton, PingButton)
        if getattr(self.bot.db, "pool", None) is not None:
            await F.setup(self.bot.db)
        else:
            asyncio.get_running_loop().create_task(self._setup_later())
        self.auto_round.start()
        self.birthdays.start()

    async def _setup_later(self) -> None:
        await self.bot.wait_until_ready()
        await F.setup(self.bot.db)

    async def cog_unload(self) -> None:
        self.auto_round.cancel()
        self.birthdays.cancel()
        if self.task:
            self.task.cancel()

    def channel(self):
        return self.bot.get_channel(config.WORD_CHANNEL_ID) if config.WORD_GAME and config.WORD_CHANNEL_ID else None

    async def start_round(self, channel) -> Round | None:
        if self.round is not None or self.match_running:
            return None
        count = max(1, min(5, config.WORD_ROUNDS))
        sizes = [3] if count == 1 else list(range(1, count + 1))
        first = self.round = Round(F.new_prompt(sizes[0]), 0)
        self.match_running = True
        self.task = asyncio.create_task(self._match(channel, sizes, first))
        return first

    async def _match(self, channel, sizes: list[int], first: Round) -> None:
        totals: dict[int, int] = {}
        try:
            await self._ping(channel)
            for index, size in enumerate(sizes, start=1):
                current = first if index == 1 else Round(F.new_prompt(size), 0)
                self.round = current
                await self._run(channel, current, max(10, config.WORD_SECONDS), index, len(sizes), totals)
                if index < len(sizes):
                    await asyncio.sleep(5)
            if len(sizes) > 1:
                await self._final(channel, totals)
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception("Word game match failed")
        finally:
            self.round = None
            self.match_running = False
            self.last_round = time.monotonic()

    async def _ping(self, channel) -> None:
        try:
            role = await word_role(channel.guild, self.bot.db, create=True)
        except discord.HTTPException as exc:
            log.warning("Could not create the word game role: %s", exc)
            role = None
        view = ui.View(timeout=None)
        view.add_item(PingButton())
        mention = f"{role.mention} " if role else ""
        try:
            await channel.send(f"{mention}{E('wg_go')} **A word match is starting!** Jump in.\n-# want a ping next time? tap the button",
                               view=view, allowed_mentions=discord.AllowedMentions(roles=[role] if role else []))
        except discord.HTTPException as exc:
            log.warning("Word game ping failed: %s", exc)

    async def _final(self, channel, totals: dict[int, int]) -> None:
        if not totals:
            await channel.send(f"## {E('wg_timer')} Match over\nNobody scored this time. Next one!", allowed_mentions=discord.AllowedMentions.none())
            return
        ranked = sorted(totals.items(), key=lambda kv: -kv[1])
        uid, points = ranked[0]
        rest = "\n".join(f"{E(['wg_second', 'wg_third'][i - 1]) if i < 3 else E('wg_dot')} <@{u}> · **{p}** pts" for i, (u, p) in enumerate(ranked[1:8], start=1))
        await channel.send(f"# {E('wg_crown')} MATCH WINNER\n## <@{uid}> with **{points}** points!\n" + (f"{rest}\n" if rest else "")
                           + "-# /wordgame top for the weekly leaderboard", allowed_mentions=discord.AllowedMentions.none())

    async def _run(self, channel, current: Round, seconds: int, index: int = 1, total: int = 1, totals: dict | None = None) -> None:
        size = len(current.prompt)
        label = f"Round {index}/{total} · {size} letter{'s' if size != 1 else ''}" if total > 1 else "A word round is starting…"
        next_note = f"-# round {index + 1} with {size + 1} letters starts in 5 seconds" if index < total else ""
        message = await channel.send(f"## {E('wg_go')} {label}\n-# get your keyboard ready")
        for step in ("# 3", "# 2", "# 1"):
            await asyncio.sleep(1)
            await message.edit(content=f"## {E('wg_go')} {label}\n{step}")
        await asyncio.sleep(1)
        ends = now() + seconds
        current.ends = time.monotonic() + seconds
        tag = f"Round {index}/{total} · " if total > 1 else ""

        def board(left: int) -> str:
            players = len(current.best)
            top = max((len(w) for w in current.best.values()), default=0)
            hurry = f" {E('wg_fire')} **hurry!**" if 0 < left <= 10 else ""
            stats = (f"{E('wg_players')} **{players}** player{'s' if players != 1 else ''} · {E('wg_best')} best so far **{top}** letters" if players
                     else f"{E('wg_players')} nobody yet, be the first!")
            return (f"# {F.big_letters(current.prompt)}\n"
                    f"### {tag}Type the **longest word** with `{current.prompt.upper()}` in it\n"
                    f"{progress_bar(left, seconds, 12)} {E('wg_timer')} **{left}s**{hurry}\n"
                    f"{stats}\n"
                    f"-# one word per message · English words count · ends <t:{ends}:R>")

        await message.edit(content=board(seconds))
        while (left := round(current.ends - time.monotonic())) > 0:
            await asyncio.sleep(min(3, left))
            left = max(0, round(current.ends - time.monotonic()))
            if left:
                try:
                    await message.edit(content=board(left))
                except discord.HTTPException:
                    pass
        if not current.best:
            examples = await asyncio.get_running_loop().run_in_executor(None, F.examples, current.prompt)
            await message.edit(content=f"# {F.big_letters(current.prompt)}\n### {E('wg_timer')} {tag}Round over")
            await channel.send(f"## {E('wg_timer')} Nobody got it\n" + (f"Words like **{', '.join(examples)}** would have worked.\n" if examples else "") + next_note,
                               allowed_mentions=discord.AllowedMentions.none())
            return
        ranked = sorted(current.best.items(), key=lambda kv: (-len(kv[1]), current.first.get(kv[1], 0)))
        uid, word = ranked[0]
        await F.record_round(self.bot.db, ranked[0], current.best)
        if totals is not None:
            for u, w in current.best.items():
                totals[u] = totals.get(u, 0) + (len(w) if u == uid else 1)
        await message.edit(content=f"# {F.big_letters(current.prompt)}\n### {E('wg_timer')} {tag}Round over, {len(ranked)} player{'s' if len(ranked) != 1 else ''}")
        podium = "\n".join(f"{E(['wg_second', 'wg_third'][i - 1]) if i < 3 else E('wg_dot')} <@{u}> · {w} ({len(w)})" for i, (u, w) in enumerate(ranked[1:6], start=1))
        standings = ""
        if total > 1 and totals:
            table = sorted(totals.items(), key=lambda kv: -kv[1])[:5]
            standings = f"{E('wg_best')} **Standings** · " + " · ".join(f"<@{u}> {pts}" for u, pts in table) + "\n"
        title = f"wins round {index}" if total > 1 else "wins"
        await channel.send(f"# {F.big_letters(word)}\n## {E('wg_crown')} <@{uid}> {title} with {len(word)} letters! **+{len(word)}**\n"
                           + (f"{podium}\n" if podium else "") + standings + (next_note or "-# /wordgame top for the leaderboard"),
                           allowed_mentions=discord.AllowedMentions.none())

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None or message.channel.id != config.WORD_CHANNEL_ID or not config.WORD_GAME:
            return
        self.last_chat = time.monotonic()
        current = self.round
        if current is None or time.monotonic() > current.ends:
            return
        word = F.check_answer(current.prompt, message.content)
        if word is None:
            return
        try:
            if word == "" or word in current.used:
                await message.add_reaction(E("wg_no"))
                return
            current.used.add(word)
            current.first.setdefault(word, time.monotonic())
            if len(word) > len(current.best.get(message.author.id, "")):
                current.best[message.author.id] = word
            await message.add_reaction(E("wg_yes"))
        except discord.HTTPException:
            pass

    @tasks.loop(minutes=1)
    async def auto_round(self) -> None:
        channel = self.channel()
        if channel is None or self.round is not None or self.match_running or config.WORD_INTERVAL <= 0:
            return
        if time.monotonic() - self.last_round < config.WORD_INTERVAL * 60 or time.monotonic() - self.last_chat > 600:
            return
        try:
            await self.start_round(channel)
        except discord.HTTPException as exc:
            log.warning("Could not start a word game round: %s", exc)

    @tasks.loop(minutes=15)
    async def birthdays(self) -> None:
        if not config.BIRTHDAY_ENABLED or not config.BIRTHDAY_CHANNEL_ID:
            return
        if time.gmtime().tm_hour < config.BIRTHDAY_HOUR:
            return
        channel = self.bot.get_channel(config.BIRTHDAY_CHANNEL_ID)
        if channel is None:
            return
        try:
            guild = channel.guild
            ids = [i for i in await F.birthdays_today(self.bot.db) if guild.get_member(i)]
            if not ids:
                return
            await F.mark_wished(self.bot.db, ids)
            names = ", ".join(f"<@{i}>" for i in ids)
            await channel.send(view=Card(
                ui.TextDisplay(f"## 🎂 Happy birthday!\n{names}, the whole Midnight team wishes you an amazing day! 🎉"),
                ui.TextDisplay("-# Want a shoutout on yours? Use `/birthday set`"),
                color=BLURPLE), allowed_mentions=discord.AllowedMentions(users=[discord.Object(i) for i in ids]))
        except Exception:
            log.exception("Birthday wishes failed")

    @auto_round.before_loop
    @birthdays.before_loop
    async def _ready(self) -> None:
        await self.bot.wait_until_ready()

    @wordgame.command(name="start", description="Admins: start a word game round for everyone")
    @admin_only()
    async def wordgame_start(self, interaction: discord.Interaction) -> None:
        channel = self.channel()
        if channel is None:
            return await reply_error(interaction, "The word game isn't set up yet.")
        if self.round is not None or self.match_running:
            return await reply_error(interaction, "A match is already running.")
        await reply_success(interaction, "Round starting!" if interaction.channel_id == channel.id else f"Round starting in {channel.mention}!")
        await self.start_round(channel)

    @wordgame.command(name="ping", description="Get pinged (or stop) when a word match starts")
    async def wordgame_ping(self, interaction: discord.Interaction) -> None:
        if not config.WORD_GAME:
            return await reply_error(interaction, "The word game is turned off right now.")
        await toggle_word_role(interaction)

    @wordgame.command(name="top", description="The best word game players")
    @app_commands.describe(period="This week or all time")
    @app_commands.choices(period=[app_commands.Choice(name="This week", value="week"), app_commands.Choice(name="All time", value="all")])
    async def wordgame_top(self, interaction: discord.Interaction, period: app_commands.Choice[str] | None = None) -> None:
        if not config.WORD_GAME:
            return await reply_error(interaction, "The word game is turned off right now.")
        await interaction.response.send_message(await leaderboard_text(self.bot, period.value if period else "week", interaction.user.id),
                                                ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @wordgame.command(name="stats", description="Word game stats of you or someone else")
    async def wordgame_stats(self, interaction: discord.Interaction, user: discord.Member | None = None) -> None:
        if not config.WORD_GAME:
            return await reply_error(interaction, "The word game is turned off right now.")
        member = user or interaction.user
        s = await F.word_stats(self.bot.db, member.id)
        if not s["words"]:
            return await reply_error(interaction, f"{member.mention} hasn't played yet." if user else "You haven't played yet. Jump into the next round!")
        week = await F.word_rank(self.bot.db, member.id, "week")
        rate = round(s["wins"] / s["words"] * 100)
        text = (f"# {E('wg_crown')} {member.display_name}\n"
                f"## {s['points']} points · #{s['rank']} all time\n"
                f"{E('wg_best')} **{s['wins']}** wins out of {s['words']} rounds ({rate}%)\n"
                f"{E('wg_fire')} this week: " + (f"**{week['points']}** points, #{week['rank']} of {week['of']}" if week else "not played yet") + "\n"
                + (f"{E('wg_players')} best word: **{s['best_word']}** ({s['best_len']} letters)\n" if s["best_word"] else "")
                + "-# /wordgame top for the leaderboard")
        await interaction.response.send_message(text, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="daily", description="Claim your daily streak")
    @app_commands.guild_only()
    async def daily(self, interaction: discord.Interaction) -> None:
        if not config.DAILY_ENABLED:
            return await reply_error(interaction, "Daily streaks are turned off right now.")
        try:
            r = await F.claim_daily(self.bot.db, interaction.user.id)
        except F.FunError:
            stats = await F.daily_stats(self.bot.db, interaction.user.id)
            return await reply_error(interaction, f"You already claimed today. Streak **{stats['streak']}** 🔥 · next one <t:{F.next_reset()}:R>.")
        fire = "🔥" * min(5, 1 + r["streak"] // 7)
        extra = ""
        if r["streak"] in (7, 30, 100, 365):
            extra = f"\n🏅 **{r['streak']} days in a row!** New achievement unlocked."
        elif r["lost"]:
            extra = "\n-# You missed a day, so your streak started over."
        await interaction.response.send_message(view=Card(
            ui.TextDisplay(f"## {fire} Day {r['streak']}\nStreak claimed! Come back <t:{F.next_reset()}:R> to keep it going.{extra}"),
            ui.TextDisplay(f"-# Best streak {r['best']} · {r['total']} days claimed in total"), color=GREEN), ephemeral=True)

    @birthday.command(name="set", description="Save your birthday, the bot wishes you on the day")
    @app_commands.describe(month="Month (1-12)", day="Day of the month")
    async def birthday_set(self, interaction: discord.Interaction, month: app_commands.Range[int, 1, 12], day: app_commands.Range[int, 1, 31]) -> None:
        if not config.BIRTHDAY_ENABLED:
            return await reply_error(interaction, "Birthdays are turned off right now.")
        try:
            await F.set_birthday(self.bot.db, interaction.user.id, month, day)
        except F.FunError as exc:
            return await reply_error(interaction, str(exc))
        days = F.days_until(month, day)
        await reply_success(interaction, f"Saved: **{day} {F.MONTHS[month - 1]}** 🎂" + (" That's today, happy birthday!" if days == 0 else f" Only {days} days to go."))

    @birthday.command(name="remove", description="Remove your birthday")
    async def birthday_remove(self, interaction: discord.Interaction) -> None:
        await F.set_birthday(self.bot.db, interaction.user.id, None, None)
        await reply_success(interaction, "Your birthday is removed.")

    @birthday.command(name="upcoming", description="See whose birthday is next")
    async def birthday_upcoming(self, interaction: discord.Interaction) -> None:
        if not config.BIRTHDAY_ENABLED:
            return await reply_error(interaction, "Birthdays are turned off right now.")
        guild = interaction.guild
        items = [b for b in await F.upcoming_birthdays(self.bot.db, 30) if guild.get_member(b["user_id"])][:10]
        if not items:
            return await reply_error(interaction, "No birthdays saved yet. Add yours with `/birthday set`.")
        lines = "\n".join(f"🎂 <@{b['user_id']}> · {b['day']} {F.MONTHS[b['month'] - 1]} · " + ("**today!**" if b["in_days"] == 0 else f"in {b['in_days']} days")
                          for b in items)
        await interaction.response.send_message(view=Card(ui.TextDisplay(f"## Upcoming birthdays\n{lines}"), color=BLURPLE),
                                                ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="suggest", description="Suggest an idea for the server or the bot")
    @app_commands.describe(idea="Your idea, be specific")
    @app_commands.guild_only()
    async def suggest(self, interaction: discord.Interaction, idea: app_commands.Range[str, 10, 800]) -> None:
        try:
            r = await post_suggestion(self.bot, interaction.user.id, idea)
        except F.FunError as exc:
            return await reply_error(interaction, str(exc))
        await reply_success(interaction, f"Thanks! Your suggestion is up for votes: {r['url']}")

    @app_commands.command(name="suggestion", description="Admins: accept or decline a suggestion")
    @app_commands.describe(suggestion_id="The number of the suggestion", note="Optional note shown on the suggestion")
    @app_commands.choices(status=[app_commands.Choice(name=n, value=v) for v, n in (("accepted", "Accept"), ("declined", "Decline"), ("done", "Done"), ("open", "Reopen"))])
    @app_commands.guild_only()
    @admin_only()
    async def suggestion_cmd(self, interaction: discord.Interaction, suggestion_id: int, status: app_commands.Choice[str], note: str | None = None) -> None:
        if await F.suggestion(self.bot.db, suggestion_id) is None:
            return await reply_error(interaction, "That suggestion doesn't exist.")
        await decide_and_notify(self.bot, suggestion_id, status.value, note, interaction.user.id)
        await reply_success(interaction, f"Suggestion #{suggestion_id} is now **{STATUS[status.value][0].lower()}**.")


async def leaderboard_text(bot, period: str, viewer_id: int | None = None) -> str:
    rows = await F.word_top(bot.db, 10, period)
    title = "This week" if period == "week" else "All time"
    if not rows:
        return f"# {E('wg_crown')} Word game · {title}\nNobody has played {'this week' if period == 'week' else 'yet'}. Be the first!"
    medals = [E("wg_crown"), E("wg_second"), E("wg_third")]
    lines = [f"# {E('wg_crown')} Word game · {title}"]
    for i, r in enumerate(rows[:3]):
        best = f" · *{r['best_word']}*" if r["best_word"] else ""
        lines.append(f"{'##' if i == 0 else '###'} {medals[i]} <@{r['user_id']}> · {r['points']} pts")
        lines.append(f"-# {r['wins']} win{'s' if r['wins'] != 1 else ''} · {r['words']} rounds{best}")
    for i, r in enumerate(rows[3:], start=4):
        lines.append(f"{E('wg_dot')} `#{i}` <@{r['user_id']}> · **{r['points']}** pts · {r['wins']} wins")
    if viewer_id:
        mine = await F.word_rank(bot.db, viewer_id, period)
        if mine and mine["rank"] > 3:
            lines.append(f"\n{E('wg_best')} You're **#{mine['rank']}** of {mine['of']} with **{mine['points']}** points")
        elif not mine:
            lines.append(f"\n{E('wg_best')} You're not on the board yet, play a round!")
    top = await F.longest_words(bot.db, 1)
    if top:
        lines.append(f"-# longest word ever: **{top[0]['word']}** ({len(top[0]['word'])}) by <@{top[0]['user_id']}>")
    if period == "week":
        lines.append(f"-# resets <t:{F.week_start() + 7 * 86400}:R>")
    return "\n".join(lines)


async def decide_and_notify(bot, suggestion_id: int, status: str, note: str | None, actor_id: int) -> None:
    from utils import community as C
    await F.decide(bot.db, suggestion_id, status, note, actor_id)
    await refresh_suggestion(bot, suggestion_id)
    await bot.db.audit(actor_id, "suggestion.decided", f"Suggestion #{suggestion_id}", {"status": status})
    row = await F.suggestion(bot.db, suggestion_id)
    if status in ("accepted", "declined", "done") and row:
        label, color = STATUS[status]
        text = f"Your suggestion #{suggestion_id} was **{label.lower()}**." + (f"\n> {row['note']}" if row["note"] else "")
        await C.dm(bot, row["user_id"], notice(f"{E('info')} {text}", color))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Fun(bot))
