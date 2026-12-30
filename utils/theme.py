from datetime import datetime, timezone

import config

MODES = ("auto", "christmas", "off")
FESTIVE = {
    0x5865F2: 0x1E8449,
    0x57F287: 0x2ECC71,
    0xFEE75C: 0xF1C40F,
    0xED4245: 0xD42426,
}


def christmas(t: float | None = None) -> bool:
    mode = getattr(config, "THEME", "auto")
    if mode == "christmas":
        return True
    if mode == "off":
        return False
    d = datetime.fromtimestamp(t, timezone.utc) if t else datetime.now(timezone.utc)
    return d.month == 12 or (d.month == 1 and d.day <= 6)


def color(value: int | None) -> int:
    value = config.BRAND_COLOR if value is None else value
    if christmas():
        return FESTIVE.get(value, 0xD42426 if value == config.BRAND_COLOR else value)
    return value


def footer_text() -> str:
    if christmas():
        return f"-# ❄️ {config.BRAND_NAME} · {config.BRAND_SHORT} · Merry Christmas 🎄"
    return f"-# {config.BRAND_NAME} · {config.BRAND_SHORT}"


def heading_text(text: str) -> str:
    if christmas():
        return f"**❄ ━━━━━━ {text} ━━━━━━ ❄**"
    return f"**◆ ━━━━━━ {text} ━━━━━━ ◆**"


def status_line() -> str | None:
    return "🎄 Merry Christmas from Midnight!" if christmas() else None
