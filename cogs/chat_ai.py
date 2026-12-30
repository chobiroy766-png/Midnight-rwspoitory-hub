import logging
import re

import discord
from discord.ext import commands

import config
from utils import ai
from utils import chat_ai as CA

log = logging.getLogger(__name__)


class ChatAssistant(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def _wanted(self, message: discord.Message) -> bool:
        if self.bot.user in message.mentions and not message.mention_everyone:
            return True
        ref = message.reference
        return bool(ref and CA.is_answer(ref.message_id))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None or not config.CHAT_AI_ENABLED or not ai.configured():
            return
        if config.GUILD_ID and message.guild.id != config.GUILD_ID:
            return
        if not self._wanted(message):
            return
        if config.CHAT_AI_CHANNELS and message.channel.id not in config.CHAT_AI_CHANNELS:
            return
        from cogs import ticket_system as ts
        if message.channel.id in ts._open_channels:
            return
        if not CA.allowed(message.author.id):
            return
        text = re.sub(rf"<@!?{self.bot.user.id}>", "", message.content).strip()
        if not text:
            text = "Hi!"
        try:
            async with message.channel.typing():
                reply = await CA.answer(self.bot, message.guild, message.author, message.channel.id, text)
        except ai.AiError as exc:
            log.info("Chat assistant skipped: %s", exc)
            CA._memory[(message.channel.id, message.author.id)].clear()
            return
        except Exception:
            log.exception("Chat assistant failed")
            return
        try:
            sent = await message.reply(reply, mention_author=False, allowed_mentions=discord.AllowedMentions.none())
            CA.remember_answer(sent.id, message.author.id)
        except discord.HTTPException as exc:
            log.warning("Chat assistant reply failed: %s", exc)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ChatAssistant(bot))
