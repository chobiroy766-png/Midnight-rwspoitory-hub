import asyncio
from collections import deque


class Hub:
    def __init__(self, size: int = 2000):
        self._events: deque[tuple[int, str, object]] = deque(maxlen=size)
        self._next = 1
        self._changed = asyncio.Event()

    @property
    def last_id(self) -> int:
        return self._next - 1

    def publish(self, name: str, data: object) -> None:
        self._events.append((self._next, name, data))
        self._next += 1
        self._changed.set()
        self._changed = asyncio.Event()

    def since(self, after: int) -> list[dict]:
        return [{"id": i, "event": name, "data": data} for i, name, data in self._events if i > after]

    async def wait(self, after: int, timeout: float = 25) -> list[dict]:
        if after >= self.last_id:
            try:
                await asyncio.wait_for(self._changed.wait(), timeout)
                await asyncio.sleep(0.15)
            except asyncio.TimeoutError:
                return []
        return self.since(after)
