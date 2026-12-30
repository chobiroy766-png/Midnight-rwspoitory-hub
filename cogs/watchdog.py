import hashlib
import json
import logging
import re
import sys
import threading
import time
import traceback
from collections import deque
from pathlib import Path

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

import config
from database import now
from utils import heavy
from utils.checks import is_admin
from utils.ui import GREEN, RED, YELLOW, Card, divider, reply_error

log = logging.getLogger(__name__)

HEARTBEAT_KEY = "watchdog_heartbeat"
CLEAN_KEY = "watchdog_clean_stop"
REPEAT_AFTER = 30 * 60
MEMORY_WARN, MEMORY_URGENT = 85, 93
ROOT = Path(__file__).resolve().parent.parent


def build_id() -> str:
    digest = hashlib.sha1()
    for path in sorted([*ROOT.glob("*.py"), *ROOT.glob("cogs/*.py"), *ROOT.glob("utils/*.py"), *ROOT.glob("web/*.py")]):
        try:
            digest.update(path.read_bytes())
        except OSError:
            pass
    return digest.hexdigest()[:8]


BUILD = build_id()


def _read(path: str) -> str | None:
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def _megabytes(size: int | None) -> int | None:
    return round(size / (1024 * 1024)) if size else None


def memory() -> dict:
    used = limit = None
    for current, maximum in (("/sys/fs/cgroup/memory.current", "/sys/fs/cgroup/memory.max"),
                             ("/sys/fs/cgroup/memory/memory.usage_in_bytes", "/sys/fs/cgroup/memory/memory.limit_in_bytes")):
        raw_used, raw_max = _read(current), _read(maximum)
        if raw_used and raw_used.isdigit():
            used = int(raw_used)
            if raw_max and raw_max.isdigit() and int(raw_max) < 1 << 60:
                limit = int(raw_max)
            break
    if used is None:
        status = _read("/proc/self/status") or ""
        match = re.search(r"VmRSS:\s+(\d+) kB", status)
        if match:
            used = int(match.group(1)) * 1024
    if limit is None:
        limit = config_limit() or None
    return {
        "used_mb": _megabytes(used),
        "limit_mb": _megabytes(limit),
        "pct": round(100 * used / limit) if used and limit else None,
    }


def config_limit() -> int | None:
    import os
    value = os.getenv("MEMORY_LIMIT_MB", "")
    return int(value) * 1024 * 1024 if value.isdigit() else None


def _where(record: logging.LogRecord) -> str:
    tb = record.exc_info[2] if record.exc_info else None
    spot = None
    for frame in traceback.extract_tb(tb) if tb else []:
        try:
            rel = Path(frame.filename).resolve().relative_to(ROOT)
        except ValueError:
            continue
        if ".venv" not in rel.parts and "site-packages" not in rel.parts:
            spot = f"{rel.as_posix()}:{frame.lineno}"
    return spot or f"{record.module}.py:{record.lineno}"


class Collector(logging.Handler):

    def __init__(self):
        super().__init__(level=logging.ERROR)
        self.items_lock = threading.Lock()
        self.pending: dict[str, dict] = {}
        self.history: deque = deque(maxlen=200)

    def emit(self, record: logging.LogRecord) -> None:
        if record.name == __name__:
            return
        try:
            message = record.getMessage()
        except Exception:
            message = str(record.msg)
        exc = record.exc_info[1] if record.exc_info else None
        error = f"{type(exc).__name__}: {exc}" if exc else ""
        where = _where(record)
        kind = type(exc).__name__ if exc else re.sub(r"\d+", "#", message)[:80]
        key = f"{where}|{kind}"
        tb = "".join(traceback.format_exception(*record.exc_info))[-1400:] if record.exc_info else ""
        with self.items_lock:
            item = self.pending.setdefault(key, {"message": message[:200], "error": error[:300], "where": where, "count": 0,
                                                 "first": time.time(), "tb": tb})
            item["count"] += 1
            self.history.append((time.time(), key, message[:200], where))

    def take(self) -> dict[str, dict]:
        with self.items_lock:
            pending, self.pending = self.pending, {}
        return pending


collector = Collector()


class Watchdog(commands.Cog):
    watchdog = app_commands.Group(name="watchdog", description="Admins: bot health, errors and memory", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.last_sent: dict[str, float] = {}
        self.quiet: dict[str, dict] = {}
        self.memory_alert = 0.0
        self.started = False

    async def cog_load(self) -> None:
        root = logging.getLogger()
        if collector not in root.handlers:
            root.addHandler(collector)
        self.flush.start()
        self.heartbeat.start()

    async def cog_unload(self) -> None:
        self.flush.cancel()
        self.heartbeat.cancel()
        logging.getLogger().removeHandler(collector)


    def _targets(self) -> list[int]:
        import os
        ids = {int(v) for v in os.getenv("WATCHDOG_USERS", "").replace(" ", "").split(",") if v.isdigit()}
        return sorted(ids or {config.CHEST_OWNER_ID})

    async def send(self, view: Card) -> None:
        import os
        channel_id = os.getenv("WATCHDOG_CHANNEL_ID", "")
        channel = self.bot.get_channel(int(channel_id)) if channel_id.isdigit() else None
        if channel is not None:
            try:
                await channel.send(view=view, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                log.warning("Watchdog couldn't post in its channel", exc_info=True)
        for user_id in self._targets():
            try:
                user = self.bot.get_user(user_id) or await self.bot.fetch_user(user_id)
                await user.send(view=view)
            except discord.HTTPException:
                log.warning("Watchdog couldn't DM %s", user_id)


    @tasks.loop(seconds=60)
    async def flush(self) -> None:
        fresh = collector.take()
        t = time.time()
        report = []
        for key, item in fresh.items():
            if t - self.last_sent.get(key, 0) < REPEAT_AFTER:
                quiet = self.quiet.setdefault(key, {**item, "count": 0})
                quiet["count"] += item["count"]
                continue
            self.last_sent[key] = t
            report.append(item)
        for key, item in list(self.quiet.items()):
            if t - self.last_sent.get(key, 0) >= REPEAT_AFTER and item["count"]:
                self.last_sent[key] = t
                report.append({**item, "repeat": True})
                del self.quiet[key]
        if not report:
            return
        total = sum(i["count"] for i in report)
        lines = []
        for item in report[:6]:
            again = " · still happening" if item.get("repeat") else ""
            lines.append(f"**{discord.utils.escape_markdown(item['message'][:120]) or 'Error'}** ×{item['count']}{again}\n"
                         f"-# `{item['where']}`{' · ' + discord.utils.escape_markdown(item['error'][:160]) if item['error'] else ''}")
        if len(report) > 6:
            lines.append(f"-# and {len(report) - 6} more kinds of errors")
        items: list[ui.Item] = [ui.TextDisplay(f"### 🚨 {total} error{'s' if total != 1 else ''} in the bot"), divider(),
                                ui.TextDisplay("\n".join(lines))]
        first_tb = next((i["tb"] for i in report if i["tb"]), "")
        if first_tb:
            items.append(ui.TextDisplay(f"```py\n{first_tb[-900:]}\n```"))
        items.append(ui.TextDisplay(f"-# Same errors are grouped and repeat at most every {REPEAT_AFTER // 60} min · build {BUILD}"))
        await self.send(Card(*items, color=RED))

    @flush.before_loop
    async def _wait_flush(self) -> None:
        await self.bot.wait_until_ready()


    @tasks.loop(seconds=60)
    async def heartbeat(self) -> None:
        mem = memory()
        if not self.started:
            self.started = True
            await self._after_restart(mem)
        await self.bot.db.set_value(HEARTBEAT_KEY, json.dumps({"t": now(), "build": BUILD, **mem}))
        await self._check_memory(mem)

    @heartbeat.before_loop
    async def _wait_heartbeat(self) -> None:
        await self.bot.wait_until_ready()

    async def _after_restart(self, mem: dict) -> None:
        try:
            beat = json.loads(await self.bot.db.get_value(HEARTBEAT_KEY) or "null")
            clean = int(await self.bot.db.get_value(CLEAN_KEY) or 0)
        except (ValueError, TypeError):
            beat, clean = None, 0
        if not beat:
            return
        down = max(0, now() - beat["t"])
        clean_stop = clean >= beat["t"] - 5
        updated = beat.get("build") != BUILD
        last_mem = (f"{beat['used_mb']} / {beat['limit_mb']} MB ({beat['pct']}%)" if beat.get("pct") is not None
                    else f"{beat['used_mb']} MB" if beat.get("used_mb") else "unknown")
        if clean_stop and updated:
            text = f"### ✅ Update is live\nThe bot restarted with new code (build `{BUILD}`) and was offline for **{down}s**."
            color = GREEN
        elif clean_stop:
            text = f"### 🔄 The bot restarted\nIt shut down cleanly and was offline for **{down}s**."
            color = GREEN
        elif updated:
            text = (f"### 🔄 Restarted for an update\nNew code is running (build `{BUILD}`), offline for **{down}s**. "
                    f"It didn't shut down cleanly, which is normal if the host stopped it hard.")
            color = YELLOW
        else:
            likely = (" It was almost out of memory, so the host most likely killed it."
                      if (beat.get("pct") or 0) >= MEMORY_WARN else "")
            text = (f"### 🚨 The bot crashed and came back\nLast sign of life <t:{beat['t']}:R>, offline for about **{down}s**.\n"
                    f"Memory just before: **{last_mem}**.{likely}")
            color = RED
        now_mem = f"{mem['used_mb']} / {mem['limit_mb']} MB" if mem.get("limit_mb") else f"{mem.get('used_mb')} MB"
        await self.send(Card(ui.TextDisplay(text), ui.TextDisplay(f"-# Memory now {now_mem} · build {BUILD}"), color=color))

    async def _check_memory(self, mem: dict) -> None:
        pct = mem.get("pct")
        if pct is None or pct < MEMORY_WARN:
            return
        urgent = pct >= MEMORY_URGENT
        if time.time() - self.memory_alert < (10 * 60 if urgent else 30 * 60):
            return
        self.memory_alert = time.time()
        heavy.release_memory()
        after = memory()
        freed = f" Freed what I could: now {after['used_mb']} MB ({after['pct']}%)." if after.get("pct") is not None else ""
        text = (f"### {'🚨' if urgent else '⚠️'} Memory is {'almost full' if urgent else 'getting full'}\n"
                f"**{mem['used_mb']} / {mem['limit_mb']} MB ({pct}%)**.{freed}\n"
                f"-# If this keeps happening, the host plan needs more memory or a feature is using too much.")
        await self.send(Card(ui.TextDisplay(text), color=RED if urgent else YELLOW))

    async def mark_clean(self) -> None:
        try:
            await self.bot.db.set_value(CLEAN_KEY, str(now()))
        except Exception:
            pass


    @watchdog.command(name="status", description="Memory, uptime and recent errors")
    async def status(self, interaction: discord.Interaction) -> None:
        if not is_admin(interaction.user):
            return await reply_error(interaction, "Only admins can use this.")
        mem = memory()
        since = time.time() - 86400
        recent = [h for h in collector.history if h[0] >= since]
        counts: dict[str, list] = {}
        for _, key, message, where in recent:
            counts.setdefault(key, [0, message, where])[0] += 1
        top = sorted(counts.values(), key=lambda c: -c[0])[:5]
        lines = [f"×{n} **{discord.utils.escape_markdown(m[:90])}** · `{w}`" for n, m, w in top] or ["No errors since the last restart. 🎉"]
        mem_line = (f"**{mem['used_mb']} / {mem['limit_mb']} MB ({mem['pct']}%)**" if mem.get("limit_mb")
                    else f"**{mem.get('used_mb')} MB** (no limit found, set MEMORY_LIMIT_MB to get warnings)")
        uptime = int(time.time()) - getattr(self.bot, "started_at", int(time.time()))
        view = Card(
            ui.TextDisplay(f"### 🩺 Bot health\nMemory {mem_line}\nUp for **{uptime // 3600}h {uptime % 3600 // 60}m** · "
                           f"build `{BUILD}` · Python {sys.version.split()[0]}"),
            divider(), ui.TextDisplay("**Errors since the restart**\n" + "\n".join(lines)),
            ui.TextDisplay(f"-# Alerts go to {', '.join(f'<@{u}>' for u in self._targets())} by DM"),
            color=GREEN if (mem.get("pct") or 0) < MEMORY_WARN and not recent else YELLOW,
        )
        await interaction.response.send_message(view=view, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @watchdog.command(name="test", description="Send a test alert to check the DMs arrive")
    async def test(self, interaction: discord.Interaction) -> None:
        if not is_admin(interaction.user):
            return await reply_error(interaction, "Only admins can use this.")
        await interaction.response.send_message(view=Card(ui.TextDisplay("Sending a test alert…"), color=YELLOW), ephemeral=True)
        await self.send(Card(ui.TextDisplay(f"### 🧪 Test alert\n{interaction.user.mention} checked the watchdog. Alerts reach you."),
                             color=GREEN))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Watchdog(bot))
