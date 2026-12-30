import asyncio
import io
import random
import secrets
import time

from PIL import Image, ImageFilter

from utils import chest as K

ROUNDS = 10
ROUND_SECONDS = 15
REVEAL_SECONDS = 4
COUNTDOWN_SECONDS = 3
STEP = 2.5
BLUR = (26, 17, 11, 7, 4, 2)
SIZE = 360
CHESTS_FIRST = 2
CHESTS_SECOND = 1
MIN_PLAYERS = 2
DAILY_REWARDS = 3
ENABLED = True
IDLE = 12
SETTINGS = {"rounds": ("ROUNDS", 3, 30), "round_seconds": ("ROUND_SECONDS", 8, 40), "chests_first": ("CHESTS_FIRST", 0, 20),
            "chests_second": ("CHESTS_SECOND", 0, 20), "min_players": ("MIN_PLAYERS", 1, 20), "daily_rewards": ("DAILY_REWARDS", 0, 50)}

SCHEMA = """
CREATE TABLE IF NOT EXISTS rush_games (
    id BIGSERIAL PRIMARY KEY,
    instance TEXT NOT NULL,
    channel_id BIGINT,
    players INTEGER NOT NULL,
    winner BIGINT,
    results TEXT NOT NULL,
    created_at BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS rush_rewards (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    chests INTEGER NOT NULL,
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS rush_rewards_user ON rush_rewards (user_id, created_at);
"""


def clock() -> float:
    return time.time()


class Player:
    def __init__(self, user_id: int, name: str):
        self.id, self.name = user_id, name
        self.score = 0
        self.correct = 0
        self.last = 0
        self.streak = 0
        self.best = 0
        self.seen = clock()


class Room:
    def __init__(self, instance: str, channel_id: int | None, guild_id: int | None):
        self.id = instance
        self.channel_id, self.guild_id = channel_id, guild_id
        self.players: dict[int, Player] = {}
        self.phase = "lobby"
        self.round = 0
        self.total = ROUNDS
        self.item: str | None = None
        self.options: list[str] = []
        self.answer = -1
        self.answers: dict[int, tuple[int, float]] = {}
        self.first: int | None = None
        self.starts_at = 0.0
        self.ends_at = 0.0
        self.level = 0
        self.used: set[str] = set()
        self.results: list[dict] = []
        self.rewards: dict[int, int] = {}
        self.version = 1
        self.empty_since: float | None = None
        self.cond = asyncio.Condition()
        self.cache: dict[tuple[int, int], bytes] = {}

    def bump(self) -> None:
        self.version += 1

    def active(self, t: float | None = None) -> list[Player]:
        t = t or clock()
        return [p for p in self.players.values() if t - p.seen <= IDLE]

    def join(self, user_id: int, name: str) -> None:
        player = self.players.get(user_id)
        if player is None:
            self.players[user_id] = Player(user_id, name)
            self.bump()
        else:
            player.name = name
            player.seen = clock()

    def touch(self, user_id: int) -> None:
        if player := self.players.get(user_id):
            was_idle = clock() - player.seen > IDLE
            player.seen = clock()
            if was_idle:
                self.bump()

    def start(self) -> bool:
        if self.phase not in ("lobby", "done"):
            return False
        for p in self.players.values():
            p.score = p.correct = p.last = p.streak = p.best = 0
        self.round, self.used, self.results, self.rewards = 0, set(), [], {}
        self.total = ROUNDS
        self.phase = "countdown"
        self.starts_at = clock() + COUNTDOWN_SECONDS
        self.bump()
        return True

    def _pick(self, rng: random.Random) -> None:
        catalog = K.catalog()
        pool = [k for k in catalog if k not in self.used and K.image(k)]
        if not pool:
            self.used.clear()
            pool = [k for k in catalog if K.image(k)]
        key = rng.choice(pool)
        self.used.add(key)
        item = catalog[key]
        names = {item["name"]}
        same = [v["name"] for v in catalog.values() if v.get("game") == item.get("game") and v["name"] not in names]
        other = [v["name"] for v in catalog.values() if v["name"] not in names]
        rng.shuffle(same)
        rng.shuffle(other)
        wrong: list[str] = []
        for name in same + other:
            if name not in names:
                wrong.append(name)
                names.add(name)
            if len(wrong) == 3:
                break
        options = [item["name"]] + wrong
        rng.shuffle(options)
        self.item, self.options, self.answer = key, options, options.index(item["name"])

    def _next(self, t: float, rng: random.Random) -> None:
        self.round += 1
        self._pick(rng)
        self.answers, self.first, self.level, self.cache = {}, None, 0, {}
        for p in self.players.values():
            p.last = 0
        self.phase = "round"
        self.starts_at, self.ends_at = t, t + ROUND_SECONDS
        self.bump()

    def submit(self, user_id: int, round_no: int, choice: int) -> dict | None:
        if self.phase != "round" or round_no != self.round or user_id in self.answers or user_id not in self.players:
            return None
        if not 0 <= choice < len(self.options):
            return None
        t = clock()
        self.answers[user_id] = (choice, t)
        player = self.players[user_id]
        player.seen = t
        correct = choice == self.answer
        points = 0
        if correct:
            left = max(0.0, self.ends_at - t) / ROUND_SECONDS
            points = 300 + round(700 * left)
            if self.first is None:
                self.first = user_id
                points += 100
            player.streak += 1
            player.best = max(player.best, player.streak)
            points += min(200, 50 * (player.streak - 1))
            player.score += points
            player.correct += 1
        player.last = points
        self.bump()
        return {"correct": correct, "points": points}

    def advance(self, t: float, rng: random.Random) -> bool:
        if self.phase == "countdown" and t >= self.starts_at:
            self._next(t, rng)
        elif self.phase == "round":
            level = min(len(BLUR) - 1, int((t - self.starts_at) / STEP))
            if level != self.level:
                self.level = level
                self.bump()
            active = self.active(t)
            if t >= self.ends_at or (active and all(p.id in self.answers for p in active)):
                for p in self.players.values():
                    if self.answers.get(p.id, (None,))[0] != self.answer:
                        p.streak = 0
                self.phase = "reveal"
                self.ends_at = t + REVEAL_SECONDS
                self.bump()
        elif self.phase == "reveal" and t >= self.ends_at:
            if self.round >= self.total:
                self.phase = "done"
                self.results = self.ranking()
                self.bump()
                return True
            self._next(t, rng)
        if not self.active(t):
            self.empty_since = self.empty_since or t
        else:
            self.empty_since = None
        return False

    def ranking(self) -> list[dict]:
        ordered = sorted(self.players.values(), key=lambda p: (-p.score, -p.correct, p.name.lower()))
        return [{"id": str(p.id), "name": p.name, "score": p.score, "correct": p.correct, "best": p.best} for p in ordered]

    def state(self, user_id: int) -> dict:
        t = clock()
        show = self.phase in ("round", "reveal")
        level = len(BLUR) if self.phase == "reveal" else self.level
        mine = self.answers.get(user_id)
        me = self.players.get(user_id)
        players = sorted(self.players.values(), key=lambda p: (-p.score, p.name.lower()))
        return {
            "version": self.version,
            "now": int(t * 1000),
            "phase": self.phase,
            "round": self.round,
            "total": self.total,
            "starts_at": int(self.starts_at * 1000),
            "ends_at": int(self.ends_at * 1000),
            "round_ms": ROUND_SECONDS * 1000,
            "level": level,
            "levels": len(BLUR),
            "image": f"/api/rush/img?i={self.id}&r={self.round}&l={level}" if show else None,
            "options": self.options if show else [],
            "answer": self.answer if self.phase == "reveal" else None,
            "item": (K.catalog()[self.item]["name"] if self.phase == "reveal" and self.item else None),
            "item_game": (K.catalog()[self.item].get("game") if self.phase == "reveal" and self.item else None),
            "item_rarity": (K.catalog()[self.item]["rarity"] if self.phase == "reveal" and self.item else None),
            "mine": {"choice": mine[0], "correct": mine[0] == self.answer, "points": me.last if me else 0, "streak": me.streak if me else 0} if mine else None,
            "first": str(self.first) if self.first and self.phase == "reveal" else None,
            "players": [{"id": str(p.id), "name": p.name, "score": p.score, "answered": p.id in self.answers, "streak": p.streak,
                         "last": p.last if self.phase == "reveal" else None, "active": t - p.seen <= IDLE} for p in players],
            "results": self.results if self.phase == "done" else None,
            "rewards": {str(k): v for k, v in self.rewards.items()} if self.phase == "done" else None,
            "chests": [CHESTS_FIRST, CHESTS_SECOND],
            "min_players": MIN_PLAYERS,
        }


def _blurred(path, radius: int | None) -> bytes:
    with Image.open(path) as img:
        img = img.convert("RGBA")
        img.thumbnail((SIZE - 40, SIZE - 40), Image.LANCZOS)
        canvas = Image.new("RGBA", (SIZE, SIZE), (20, 22, 38, 255))
        canvas.alpha_composite(img, ((SIZE - img.width) // 2, (SIZE - img.height) // 2))
        out = canvas.convert("RGB")
        if radius:
            out = out.resize((SIZE // 3, SIZE // 3), Image.BILINEAR).filter(ImageFilter.GaussianBlur(radius / 3)).resize((SIZE, SIZE), Image.BILINEAR)
        buf = io.BytesIO()
        out.save(buf, "JPEG", quality=82)
        return buf.getvalue()


async def picture(room: Room, round_no: int, level: int) -> bytes | None:
    if room.phase not in ("round", "reveal") or round_no != room.round or room.item is None:
        return None
    allowed = len(BLUR) if room.phase == "reveal" else room.level
    if level > allowed or level < 0:
        return None
    key = (round_no, level)
    if key not in room.cache:
        radius = BLUR[level] if level < len(BLUR) else None
        room.cache[key] = await asyncio.to_thread(_blurred, K.image(room.item), radius)
    return room.cache[key]


class Sessions:
    def __init__(self):
        self.items: dict[str, tuple[int, float]] = {}

    def create(self, user_id: int) -> str:
        token = secrets.token_urlsafe(24)
        self.items[token] = (user_id, clock() + 12 * 3600)
        return token

    def user(self, token: str | None) -> int | None:
        hit = self.items.get(token or "")
        if not hit or hit[1] < clock():
            return None
        return hit[0]

    def sweep(self) -> None:
        t = clock()
        for token in [k for k, v in self.items.items() if v[1] < t]:
            self.items.pop(token, None)


async def setup(db) -> None:
    await db.execute(SCHEMA)


def month_start(t: int) -> int:
    import datetime as dt
    d = dt.datetime.fromtimestamp(t, dt.timezone.utc)
    return int(dt.datetime(d.year, d.month, 1, tzinfo=dt.timezone.utc).timestamp())


async def leaderboard(db, since: int, limit: int = 10) -> list[dict]:
    import json
    rows = await db.fetch_all("SELECT results, winner, players FROM rush_games WHERE created_at >= ?", since)
    table: dict[str, dict] = {}
    for row in rows:
        for place, r in enumerate(json.loads(row["results"])):
            entry = table.setdefault(r["id"], {"id": r["id"], "name": r["name"], "points": 0, "wins": 0, "games": 0, "best": 0})
            entry["points"] += r["score"]
            entry["games"] += 1
            entry["best"] = max(entry["best"], r.get("best", 0))
            if place == 0 and row["players"] >= 2 and r["score"] > 0:
                entry["wins"] += 1
    return sorted(table.values(), key=lambda e: (-e["wins"], -e["points"]))[:limit]


async def rewards_today(db, user_id: int, since: int) -> int:
    row = await db.fetch_one("SELECT COUNT(*) AS n FROM rush_rewards WHERE user_id = ? AND created_at >= ?", user_id, since)
    return row["n"]
