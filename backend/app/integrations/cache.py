import asyncio
import logging
from collections import OrderedDict, deque
from collections.abc import Awaitable, Callable
from time import monotonic

from app.integrations.providers import ProviderUnavailable

logger = logging.getLogger(__name__)


class ProviderCache[T]:
    def __init__(self, name: str, capacity: int, ttl: int, limit: int) -> None:
        self.name = name
        self.capacity = capacity
        self.ttl = ttl
        self.limit = limit
        self.cache: OrderedDict[str, tuple[float, T | None]] = OrderedDict()
        self.pending: dict[str, asyncio.Task[T | None]] = {}
        self.attempts: deque[float] = deque()
        self.cooldown = 0.0

    async def get(self, word: str, fetch: Callable[[str], Awaitable[T]]) -> T | None:
        now = monotonic()
        cached = self.cache.get(word)
        if cached and cached[0] > now:
            self.cache.move_to_end(word)
            return cached[1]
        if existing := self.pending.get(word):
            return await asyncio.shield(existing)
        while self.attempts and self.attempts[0] <= now - 60:
            self.attempts.popleft()
        if self.cooldown > now or len(self.attempts) >= self.limit or len(self.pending) >= 4:
            return None
        self.attempts.append(now)
        task = asyncio.create_task(self._load(word, fetch))
        self.pending[word] = task
        return await asyncio.shield(task)

    async def _load(self, word: str, fetch: Callable[[str], Awaitable[T]]) -> T | None:
        try:
            ttl = self.ttl
            result: T | None = await fetch(word)
        except ProviderUnavailable as error:
            logger.warning("provider_unavailable", extra={"provider": self.name})
            result = None
            ttl = min(self.ttl, 15)
            if error.retry_after:
                self.cooldown = monotonic() + error.retry_after
        finally:
            self.pending.pop(word, None)
        if ttl:
            self.cache[word] = (monotonic() + ttl, result)
            self.cache.move_to_end(word)
            if len(self.cache) > self.capacity:
                self.cache.popitem(last=False)
        return result

    async def close(self) -> None:
        tasks = list(self.pending.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
