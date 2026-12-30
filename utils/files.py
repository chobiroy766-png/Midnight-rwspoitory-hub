import asyncio
import logging
from urllib.parse import quote

import aiohttp

import config

log = logging.getLogger(__name__)

_session: aiohttp.ClientSession | None = None


def remote() -> bool:
    return bool(config.SUPABASE_URL and config.SUPABASE_SERVICE_KEY)


def _local(path: str):
    return config.DATA_DIR / path


def _headers(extra: dict | None = None) -> dict:
    return {"Authorization": f"Bearer {config.SUPABASE_SERVICE_KEY}", "apikey": config.SUPABASE_SERVICE_KEY, **(extra or {})}


def _http() -> aiohttp.ClientSession:
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60))
    return _session


async def close() -> None:
    if _session and not _session.closed:
        await _session.close()


async def ensure_bucket() -> None:
    if not remote():
        return
    url = f"{config.SUPABASE_URL}/storage/v1/bucket"
    async with _http().get(f"{url}/{config.STORAGE_BUCKET}", headers=_headers()) as resp:
        if resp.status == 200:
            return
    async with _http().post(url, json={"id": config.STORAGE_BUCKET, "name": config.STORAGE_BUCKET, "public": False},
                            headers=_headers()) as resp:
        if resp.status not in (200, 201, 409):
            log.warning("Creating storage bucket failed (%s): %s", resp.status, (await resp.text())[:200])


async def put(path: str, data: bytes, content_type: str) -> None:
    if not remote():
        target = _local(path)
        await asyncio.to_thread(lambda: (target.parent.mkdir(parents=True, exist_ok=True), target.write_bytes(data)))
        return
    url = f"{config.SUPABASE_URL}/storage/v1/object/{config.STORAGE_BUCKET}/{quote(path)}"
    for attempt in range(3):
        async with _http().post(url, data=data, headers=_headers({"Content-Type": content_type, "x-upsert": "true"})) as resp:
            if resp.status in (200, 201):
                return
            error = f"{resp.status} {(await resp.text())[:200]}"
        await asyncio.sleep(1 + attempt)
    raise RuntimeError(f"Upload of {path} failed: {error}")


async def signed_url(path: str, expires: int = 3600, download: str | None = None) -> str | None:
    if not remote():
        return None
    url = f"{config.SUPABASE_URL}/storage/v1/object/sign/{config.STORAGE_BUCKET}/{quote(path)}"
    async with _http().post(url, json={"expiresIn": expires}, headers=_headers()) as resp:
        if resp.status != 200:
            return None
        signed = (await resp.json()).get("signedURL")
    if not signed:
        return None
    full = f"{config.SUPABASE_URL}/storage/v1{signed}"
    return f"{full}&download={quote(download)}" if download else full


def local_path(path: str):
    target = _local(path)
    return target if target.exists() else None


async def delete(paths: list[str]) -> None:
    if not paths:
        return
    if not remote():
        for path in paths:
            target = _local(path)
            if target.exists():
                await asyncio.to_thread(target.unlink)
        return
    url = f"{config.SUPABASE_URL}/storage/v1/object/{config.STORAGE_BUCKET}"
    for start in range(0, len(paths), 100):
        async with _http().delete(url, json={"prefixes": paths[start:start + 100]}, headers=_headers()) as resp:
            if resp.status not in (200, 204):
                log.warning("Deleting files failed (%s): %s", resp.status, (await resp.text())[:200])


def transcript_path(ticket_id: int, name: str) -> str:
    return f"transcripts/{ticket_id:06d}/{name}"


def card_path(vouch_id: int) -> str:
    return f"cards/{vouch_id}.webp"
