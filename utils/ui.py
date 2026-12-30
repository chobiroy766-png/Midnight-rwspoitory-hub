import discord
from discord import ui

import config
from emoji_map import get as E

GREEN = 0x57F287
YELLOW = 0xFEE75C
BLURPLE = 0x5865F2
GREY = 0x4F545C
RED = 0xED4245


def footer() -> ui.TextDisplay:
    from utils import theme
    return ui.TextDisplay(theme.footer_text())


def divider(large: bool = False) -> ui.Separator:
    return ui.Separator(spacing=discord.SeparatorSpacing.large if large else discord.SeparatorSpacing.small)


def heading(text: str) -> ui.TextDisplay:
    from utils import theme
    return ui.TextDisplay(theme.heading_text(text))


class Card(ui.LayoutView):
    def __init__(self, *items: ui.Item, color: int | None = None, above: str | None = None):
        super().__init__(timeout=None)
        from utils import theme
        if above:
            self.add_item(ui.TextDisplay(above))
        self.add_item(ui.Container(*items, accent_colour=theme.color(color)))


def notice(text: str, color: int | None = None) -> Card:
    return Card(ui.TextDisplay(text), color=color)


def progress_bar(value: int, total: int, segments: int = 10) -> str:
    value = max(0, min(value, total))
    filled = round(segments * value / total) if total else segments
    if 0 < value < total:
        filled = min(max(filled, 1), segments - 1)
    parts = []
    for i in range(segments):
        part = "start" if i == 0 else "end" if i == segments - 1 else "mid"
        parts.append(E(f"bar_{part}_{'full' if i < filled else 'empty'}"))
    return "".join(parts)


async def reply_view(interaction: discord.Interaction, view: Card) -> None:
    if interaction.response.is_done():
        await interaction.followup.send(view=view, ephemeral=True)
    else:
        await interaction.response.send_message(view=view, ephemeral=True)


async def reply_error(interaction: discord.Interaction, text: str) -> None:
    await reply_view(interaction, notice(f"{E('cross')} {text}", RED))


async def reply_success(interaction: discord.Interaction, text: str) -> None:
    await reply_view(interaction, notice(f"{E('check')} {text}", GREEN))
