"""Optional, run once: removes the previous bot's GLOBAL slash commands from the Midnight application.

Midnight registers its commands on GUILD_ID only, so old global commands would show next to them.
    python tools/clear_old_global_commands.py          lists them
    python tools/clear_old_global_commands.py --delete removes them
"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config

API = "https://discord.com/api/v10"
ENTRY_POINT = 4


def call(method: str, path: str):
    request = urllib.request.Request(API + path, method=method,
                                     headers={"Authorization": f"Bot {config.TOKEN}", "User-Agent": "MidnightBot"})
    while True:
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                body = response.read()
                return json.loads(body) if body else None
        except urllib.error.HTTPError as exc:
            if exc.code != 429:
                raise
            time.sleep(float(exc.headers.get("Retry-After") or 5))


def main() -> None:
    if not config.TOKEN or not config.GUILD_ID:
        raise SystemExit("Fill in DISCORD_TOKEN and GUILD_ID in .env first. Without GUILD_ID, Midnight's own commands are global.")
    app_id = call("GET", "/applications/@me")["id"]
    commands = [c for c in call("GET", f"/applications/{app_id}/commands") if c.get("type") != ENTRY_POINT]
    if not commands:
        return print("No old global commands found.")
    for command in commands:
        print(("Removing " if "--delete" in sys.argv else "Found ") + command["name"])
        if "--delete" in sys.argv:
            call("DELETE", f"/applications/{app_id}/commands/{command['id']}")
    if "--delete" not in sys.argv:
        print("Nothing was removed. Run again with --delete to remove them.")


if __name__ == "__main__":
    main()
