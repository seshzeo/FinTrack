import os
from uuid import uuid4

import pytest
from fastapi import HTTPException, Request
from redis.asyncio import from_url

from app.core.rate_limit import InMemoryRateLimiter, RedisRateLimiter


def request(host="127.0.0.1", forwarded=b"203.0.113.10"):
    return Request({"type": "http", "client": (host, 4321), "headers": [(b"x-forwarded-for", forwarded)]})


async def test_memory_limiter_ignores_untrusted_forwarded_header(monkeypatch):
    clock = [120.0]
    monkeypatch.setattr("app.core.rate_limit.time", type("Clock", (), {"monotonic": staticmethod(lambda: clock[0])}))
    limiter = InMemoryRateLimiter(1, 60)
    await limiter(request())
    with pytest.raises(HTTPException) as error:
        await limiter(request(forwarded=b"203.0.113.11"))
    assert error.value.status_code == 429
    assert error.value.headers == {"Retry-After": "60"}
    await limiter(request(host="127.0.0.2"))
    clock[0] += 60
    await limiter(request())


async def test_redis_limiter_shares_counter_and_repairs_ttl(monkeypatch):
    url = os.getenv("FINTRACK_TEST_REDIS_URL")
    if not url:
        pytest.skip("Для интеграционного теста требуется FINTRACK_TEST_REDIS_URL")
    monkeypatch.setattr("app.core.rate_limit.settings.redis_url", url)
    name = f"test:{uuid4().hex}"
    key = f"rl:{name}:127.0.0.1"
    first, second = RedisRateLimiter(2, 30, name), RedisRateLimiter(2, 30, name)
    async with from_url(url) as redis:
        try:
            await redis.set(key, 1)
            await first(request())
            assert 0 < await redis.ttl(key) <= 30
            with pytest.raises(HTTPException) as error:
                await second(request())
            assert error.value.status_code == 429
        finally:
            await redis.delete(key)
            await first.aclose()
            await second.aclose()
