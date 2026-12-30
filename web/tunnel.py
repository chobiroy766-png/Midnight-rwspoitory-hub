import asyncio
import logging
import os
import platform
import re
import shutil
import subprocess
import sys

from pathlib import Path

import aiohttp

import config

log = logging.getLogger(__name__)

URL_PATTERN = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
KV_KEY = "backend_url"
WINDOWS_PATHS = (r"C:\Program Files (x86)\cloudflared\cloudflared.exe", r"C:\Program Files\cloudflared\cloudflared.exe")


PID_FILE = config.DATA_DIR / "cloudflared.pid"
_jobs: list = []


def _kill_leftover() -> None:
    try:
        pid = int(PID_FILE.read_text())
    except (OSError, ValueError):
        return
    if sys.platform == "win32":
        listing = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                                 capture_output=True, text=True).stdout
        if "cloudflared" in listing.lower():
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
            log.info("Stopped leftover dashboard tunnel (pid %s)", pid)
    else:
        try:
            if "cloudflared" in Path(f"/proc/{pid}/comm").read_text():
                os.kill(pid, 9)
                log.info("Stopped leftover dashboard tunnel (pid %s)", pid)
        except (OSError, ValueError):
            pass
    PID_FILE.unlink(missing_ok=True)


def _tie_to_bot(pid: int) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(pid))
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

        class Io(ctypes.Structure):
            _fields_ = [(name, ctypes.c_uint64) for name in ("Read", "Write", "Other", "ReadBytes", "WriteBytes", "OtherBytes")]

        class Extended(ctypes.Structure):
            _fields_ = [("Basic", Basic), ("Io", Io), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.OpenProcess.restype = wintypes.HANDLE
        job = kernel32.CreateJobObjectW(None, None)
        info = Extended()
        info.Basic.LimitFlags = 0x2000
        kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        process = kernel32.OpenProcess(0x0001 | 0x0100, False, pid)
        if job and process and kernel32.AssignProcessToJobObject(job, process):
            _jobs.append(job)
        if process:
            kernel32.CloseHandle(process)
    except Exception:
        log.warning("Couldn't tie the tunnel to the bot process", exc_info=True)


LOCAL_BINARY = config.DATA_DIR / "bin" / "cloudflared"
RELEASE = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-{arch}"


def _executable() -> str | None:
    found = shutil.which("cloudflared") or next((p for p in WINDOWS_PATHS if os.path.exists(p)), None)
    if found:
        return found
    return str(LOCAL_BINARY) if LOCAL_BINARY.exists() else None


async def _download() -> str | None:
    if sys.platform != "linux":
        return None
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(platform.machine().lower())
    if arch is None:
        log.error("No cloudflared build for %s", platform.machine())
        return None
    log.info("Downloading cloudflared (%s)", arch)
    try:
        async with aiohttp.ClientSession() as http:
            async with http.get(RELEASE.format(arch=arch), timeout=aiohttp.ClientTimeout(total=180)) as resp:
                if resp.status != 200:
                    log.error("cloudflared download failed (%s)", resp.status)
                    return None
                data = await resp.read()
    except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
        log.error("cloudflared download failed: %s", exc)
        return None
    LOCAL_BINARY.parent.mkdir(parents=True, exist_ok=True)
    partial = LOCAL_BINARY.with_suffix(".part")
    partial.write_bytes(data)
    partial.chmod(0o755)
    partial.replace(LOCAL_BINARY)
    return str(LOCAL_BINARY)


_published: dict[str, str] = {}


async def publish(url: str) -> bool:
    if not (config.CLOUDFLARE_ACCOUNT_ID and config.CLOUDFLARE_API_TOKEN and config.CLOUDFLARE_KV_NAMESPACE_ID):
        log.warning("Cloudflare KV is not configured, the dashboard can't find the tunnel %s", url)
        return False
    endpoint = (f"https://api.cloudflare.com/client/v4/accounts/{config.CLOUDFLARE_ACCOUNT_ID}"
                f"/storage/kv/namespaces/{config.CLOUDFLARE_KV_NAMESPACE_ID}/values/{KV_KEY}")
    headers = {"Authorization": f"Bearer {config.CLOUDFLARE_API_TOKEN}", "Content-Type": "text/plain"}
    for attempt in range(5):
        try:
            async with aiohttp.ClientSession() as http:
                async with http.put(endpoint, data=url, headers=headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                    if resp.status == 200:
                        if _published.get("url") != url:
                            log.info("Dashboard backend published: %s", url)
                        _published["url"] = url
                        return True
                    log.warning("Publishing the tunnel URL failed (%s): %s", resp.status, (await resp.text())[:300])
        except aiohttp.ClientError as exc:
            log.warning("Publishing the tunnel URL failed: %s", exc)
        await asyncio.sleep(2 ** attempt)
    return False


class Tunnel:
    def __init__(self, port: int):
        self.port = port
        self.url: str | None = None
        self.published = False
        self._process: asyncio.subprocess.Process | None = None
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.get_running_loop().create_task(self._run())

    async def _run(self) -> None:
        backoff = 5
        while True:
            exe = _executable() or await _download()
            if exe is None:
                log.error("cloudflared is not installed, the dashboard tunnel can't start")
                return
            try:
                _kill_leftover()
                self._process = await asyncio.create_subprocess_exec(
                    exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{self.port}",
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                )
                _tie_to_bot(self._process.pid)
                async for raw in self._process.stdout:
                    line = raw.decode(errors="replace")
                    if self.url is None and (match := URL_PATTERN.search(line)):
                        self.url = match.group(0)
                        self.published = await publish(self.url)
                        backoff = 5
                await self._process.wait()
                log.warning("Dashboard tunnel stopped (exit %s), restarting in %ss", self._process.returncode, backoff)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Dashboard tunnel crashed, restarting in %ss", backoff)
            self.url, self.published = None, False
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 300)

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
        if self._process and self._process.returncode is None:
            self._process.terminate()
            try:
                await asyncio.wait_for(self._process.wait(), 5)
            except asyncio.TimeoutError:
                self._process.kill()
        PID_FILE.unlink(missing_ok=True)
