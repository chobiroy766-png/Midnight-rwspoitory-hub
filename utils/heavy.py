import asyncio
import ctypes
import ctypes.util
import gc
import io
import sys

from PIL import Image

_slot = asyncio.Semaphore(1)
_libc = ctypes.CDLL(ctypes.util.find_library("c")) if sys.platform == "linux" else None


def release_memory() -> None:
    gc.collect()
    if _libc is not None:
        try:
            _libc.malloc_trim(0)
        except (AttributeError, OSError):
            pass


_card_locks: dict[int, asyncio.Lock] = {}


async def run(func, *args):
    async with _slot:
        try:
            return await asyncio.to_thread(func, *args)
        finally:
            release_memory()


def card_lock(vouch_id: int) -> asyncio.Lock:
    return _card_locks.setdefault(vouch_id, asyncio.Lock())


def _to_webp(png: bytes) -> bytes:
    buffer = io.BytesIO()
    with Image.open(io.BytesIO(png)) as image:
        image.save(buffer, "WEBP", quality=90, method=4)
    return buffer.getvalue()


async def to_webp(png: bytes) -> bytes:
    return await run(_to_webp, png)
