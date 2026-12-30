from pathlib import Path

import config
from database import DAY, now
from utils import files


def _size(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) if path.exists() else 0


def local_files_size() -> int:
    return _size(config.DATA_DIR / "transcripts") + _size(config.DATA_DIR / "cards")


def human(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit in ("B", "KB") else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


async def cleanup(db) -> dict[str, int]:
    t = now()
    removed = {"cards": 0, "transcripts": 0}

    cards = await db.fetch_all("SELECT id FROM vouches WHERE card_cached_at IS NOT NULL AND card_cached_at < ?",
                               t - config.CARD_CACHE_DAYS * DAY) if config.CARD_CACHE_DAYS > 0 else []
    if cards:
        await files.delete([files.card_path(r["id"]) for r in cards])
        await db.execute(f"UPDATE vouches SET card_cached_at = NULL WHERE id IN ({','.join('?' * len(cards))})",
                         *(r["id"] for r in cards))
        removed["cards"] = len(cards)

    if config.TRANSCRIPT_KEEP_DAYS > 0:
        old = await db.fetch_all("SELECT id, transcript_pages FROM tickets WHERE transcript_pages IS NOT NULL "
                                 "AND closed_at < ?", t - config.TRANSCRIPT_KEEP_DAYS * DAY)
        for row in old:
            names = [f"page-{n}.png" for n in range(1, row["transcript_pages"] + 1)] + ["transcript.txt"]
            await files.delete([files.transcript_path(row["id"], name) for name in names])
            await db.set_transcript_pages(row["id"], None)
        removed["transcripts"] = len(old)
    return removed
