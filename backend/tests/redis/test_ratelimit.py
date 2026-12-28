"""Rate limiter against the real Redis (PRD BR-A5; ARCHITECTURE 7 key `rl:{scope}:{id}:{window}`)."""

import uuid
from collections.abc import AsyncIterator

import pytest
from redis.asyncio import Redis

from app.core.errors import ProblemError
from app.core.ratelimit import LOGIN, LOGIN_IP, SIGNUP, Limit, RateLimiter, email_ip_id
from app.core.settings import get_settings

NOW = 1_800_000_000.0  # a fixed moment, 0 s into a 15-minute window (1_800_000_000 / 900 is whole)


@pytest.fixture
async def redis() -> AsyncIterator[Redis]:
    client = Redis.from_url(get_settings().redis_url, decode_responses=True)
    yield client
    await client.aclose()


@pytest.fixture
def who() -> str:
    return f"test-{uuid.uuid7()}"


def test_limits_match_br_a5() -> None:
    assert (LOGIN.limit, LOGIN.window_s) == (5, 900)
    assert (LOGIN_IP.limit, LOGIN_IP.window_s) == (20, 900)
    assert (SIGNUP.limit, SIGNUP.window_s) == (5, 3600)


async def test_check_blocks_after_the_limit(redis: Redis, who: str) -> None:
    limiter = RateLimiter(redis)
    for _ in range(5):
        await limiter.check(LOGIN, who, now=NOW)
        await limiter.hit(LOGIN, who, now=NOW)
    with pytest.raises(ProblemError) as caught:
        await limiter.check(LOGIN, who, now=NOW + 60)
    assert caught.value.status == 429
    assert caught.value.headers == {"Retry-After": "840"}  # 14 minutes left in the window
    assert caught.value.extra["retry_after"] == 840
    assert caught.value.detail == "Too many attempts. Try again in 14 minutes."


async def test_next_window_starts_fresh(redis: Redis, who: str) -> None:
    limiter = RateLimiter(redis)
    for _ in range(5):
        await limiter.hit(LOGIN, who, now=NOW)
    await limiter.check(LOGIN, who, now=NOW + 900)  # no error


async def test_consume_counts_then_blocks(redis: Redis, who: str) -> None:
    limiter = RateLimiter(redis)
    small = Limit(f"test-{uuid.uuid7()}", 2, 60)
    await limiter.consume(small, who, now=NOW)
    await limiter.consume(small, who, now=NOW)
    with pytest.raises(ProblemError):
        await limiter.consume(small, who, now=NOW)


async def test_counters_expire_with_their_window(redis: Redis, who: str) -> None:
    await RateLimiter(redis).hit(SIGNUP, who, now=NOW)
    ttl = await redis.ttl(f"rl:signup:{who}:{int(NOW // 3600)}")
    assert 0 < ttl <= 3600


def test_email_is_hashed_in_the_key() -> None:
    key = email_ip_id(" Asha@Example.com ", "10.0.0.1")
    assert "asha" not in key.lower() and key.endswith(":10.0.0.1")
    assert key == email_ip_id("asha@example.com", "10.0.0.1")  # case and spaces ignored
