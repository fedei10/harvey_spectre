"""Per-user request limits (roadmap Phase XI). Redis fixed windows when
Redis answers; an in-process window otherwise, so a Redis outage degrades
to per-instance limits instead of no limits or no service."""
import time
from collections import defaultdict

from redis import asyncio as aioredis
from redis.exceptions import RedisError


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int = 60, redis: aioredis.Redis | None = None):
        self.limit, self.window, self.redis = limit, window_seconds, redis
        self._redis_after = 0.0
        self._local: dict[tuple[str, int], int] = defaultdict(int)

    async def hit(self, key: str) -> tuple[bool, int]:
        """(allowed, seconds until the window resets)."""
        window = int(time.time() // self.window)
        retry_after = self.window - int(time.time() % self.window)
        if self.redis is not None and time.monotonic() >= self._redis_after:
            try:
                name = f"ratelimit:{key}:{window}"
                async with self.redis.pipeline(transaction=True) as pipe:
                    count, _ = await pipe.incr(name).expire(name, self.window + 5).execute()
                return count <= self.limit, retry_after
            except (RedisError, OSError):
                # Use the local window, and do not make every request wait on an outage.
                self._redis_after = time.monotonic() + 60
        for stale in [k for k in self._local if k[1] < window]:
            del self._local[stale]
        self._local[(key, window)] += 1
        return self._local[(key, window)] <= self.limit, retry_after
