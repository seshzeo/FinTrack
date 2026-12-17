import asyncio
import math
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status
from redis.asyncio import from_url
from redis.exceptions import RedisError

from app.core.config import get_settings

settings = get_settings()
_redis_limiters: list["RedisRateLimiter"] = []

# Атомарный INCR + установка TTL при создании ключа (один Lua-скрипт).
# Без этого падение между INCR и EXPIRE оставляло бы "вечный" ключ,
# который после достижения лимита блокирует клиента навсегда.
_INCR_EXPIRE_LUA = """
local count = redis.call('INCR', KEYS[1])
local ttl = redis.call('TTL', KEYS[1])
if ttl < 0 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
    ttl = tonumber(ARGV[1])
end
return {count, ttl}
"""


def _client_key(request: Request) -> str:
    # Прокси-заголовки обрабатывает ASGI-сервер для явно доверенных peers.
    return request.client.host if request.client else "unknown"


def _too_many_requests(retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Слишком много запросов. Повторите позже.",
        headers={"Retry-After": str(max(1, retry_after))},
    )


class InMemoryRateLimiter:
    """Sliding window. Только для ОДНОГО процесса.

    При горизонтальном масштабировании задайте REDIS_URL —
    тогда build_rate_limiter вернёт RedisRateLimiter.
    """

    def __init__(self, max_requests: int, period_seconds: int) -> None:
        self.max_requests = max_requests
        self.period_seconds = period_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()
        self._calls = 0

    async def __call__(self, request: Request) -> None:
        key = _client_key(request)
        now = time.monotonic()
        async with self._lock:
            self._calls += 1
            if self._calls % 1000 == 0:
                self._prune(now)
            hits = self._hits[key]
            while hits and now - hits[0] >= self.period_seconds:
                hits.popleft()
            if len(hits) >= self.max_requests:
                raise _too_many_requests(
                    math.ceil(self.period_seconds - (now - hits[0]))
                )
            hits.append(now)

    def _prune(self, now: float) -> None:
        stale = [
            key
            for key, hits in self._hits.items()
            if not hits or now - hits[-1] >= self.period_seconds
        ]
        for key in stale:
            del self._hits[key]


class RedisRateLimiter:
    """Fixed window на Redis — корректен при нескольких инстансах backend."""

    def __init__(self, max_requests: int, period_seconds: int, name: str) -> None:
        self.max_requests = max_requests
        self.period_seconds = period_seconds
        self.name = name
        self._redis = None
        self._lock = asyncio.Lock()

    async def _get_redis(self):
        if self._redis is None:
            async with self._lock:
                if self._redis is None:
                    self._redis = from_url(
                        settings.redis_url, socket_connect_timeout=2, socket_timeout=2
                    )
        return self._redis

    async def __call__(self, request: Request) -> None:
        client = await self._get_redis()
        key = f"rl:{self.name}:{_client_key(request)}"
        try:
            count, ttl = await client.eval(_INCR_EXPIRE_LUA, 1, key, self.period_seconds)
        except RedisError as exc:
            raise HTTPException(503, "Сервис ограничения запросов недоступен") from exc
        if count > self.max_requests:
            raise _too_many_requests(ttl)

    async def aclose(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None


def build_rate_limiter(max_requests: int, period_seconds: int, name: str):
    if settings.redis_url:
        limiter = RedisRateLimiter(max_requests, period_seconds, name)
        _redis_limiters.append(limiter)
        return limiter
    return InMemoryRateLimiter(max_requests, period_seconds)


async def close_rate_limiters() -> None:
    for limiter in _redis_limiters:
        await limiter.aclose()
