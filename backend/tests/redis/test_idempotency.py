"""Idempotency-Key store against the real Redis (Docker locally, a service container in CI)."""

import uuid
from collections.abc import AsyncIterator

import pytest
from redis.asyncio import Redis

from app.core.errors import ProblemError, ProblemType
from app.core.idempotency import PENDING_TTL_SECONDS, STORED_TTL_SECONDS, IdempotencyStore
from app.core.settings import get_settings

KEY = "0190a000-0000-7000-8000-000000000001"


@pytest.fixture
async def redis() -> AsyncIterator[Redis]:
    client = Redis.from_url(get_settings().redis_url, decode_responses=True)
    yield client
    await client.aclose()


@pytest.fixture
async def user(redis: Redis) -> AsyncIterator[uuid.UUID]:
    """A fresh user ID per test, so tests never share keys; its keys are deleted afterwards."""
    uid = uuid.uuid7()
    yield uid
    async for k in redis.scan_iter(f"idem:{uid}:*"):
        await redis.delete(k)


async def test_second_request_replays_the_first_answer(redis: Redis, user: uuid.UUID) -> None:
    store = IdempotencyStore(redis)
    runs = 0
    for _ in range(2):
        async with store.guard(user, KEY, "fp-1") as slot:
            if slot.replay:
                replay = slot.replay
                continue
            runs += 1
            slot.save(202, {"job_id": "j1"}, {"Location": "/api/v1/imports/j1"})
    assert runs == 1  # the job was created once
    assert (replay.status, replay.body, replay.headers) == (
        202,
        {"job_id": "j1"},
        {"Location": "/api/v1/imports/j1"},
    )
    ttl = await redis.ttl(IdempotencyStore.redis_key(user, KEY))
    assert STORED_TTL_SECONDS - 5 < ttl <= STORED_TTL_SECONDS  # 24 h (ARCHITECTURE 7)


async def test_same_key_different_request_is_422(redis: Redis, user: uuid.UUID) -> None:
    store = IdempotencyStore(redis)
    async with store.guard(user, KEY, "fp-1") as slot:
        slot.save(202, {})
    with pytest.raises(ProblemError) as caught:
        async with store.guard(user, KEY, "fp-2"):
            pytest.fail("must not run")
    assert caught.value.status == 422 and caught.value.type_ is ProblemType.IDEMPOTENCY_KEY_REUSED


async def test_repeat_while_first_is_running_is_409(redis: Redis, user: uuid.UUID) -> None:
    store = IdempotencyStore(redis)
    async with store.guard(user, KEY, "fp-1") as slot:
        ttl = await redis.ttl(IdempotencyStore.redis_key(user, KEY))
        assert 0 < ttl <= PENDING_TTL_SECONDS  # a crashed request frees the key on its own
        with pytest.raises(ProblemError) as caught:
            async with store.guard(user, KEY, "fp-1"):
                pytest.fail("must not run")
        assert caught.value.status == 409
        assert caught.value.type_ is ProblemType.IDEMPOTENCY_REQUEST_IN_PROGRESS
        assert caught.value.headers == {"Retry-After": "1"}
        slot.save(202, {})


async def test_failure_releases_the_key_so_a_retry_runs(redis: Redis, user: uuid.UUID) -> None:
    store = IdempotencyStore(redis)
    with pytest.raises(ProblemError):
        async with store.guard(user, KEY, "fp-1"):
            raise ProblemError(409, ProblemType.POSSIBLE_DUPLICATE)
    assert await redis.exists(IdempotencyStore.redis_key(user, KEY)) == 0
    async with store.guard(user, KEY, "fp-1") as slot:
        assert slot.replay is None  # runs again
        slot.save(202, {"ok": True})


async def test_nothing_saved_releases_the_key(redis: Redis, user: uuid.UUID) -> None:
    store = IdempotencyStore(redis)
    async with store.guard(user, KEY, "fp-1"):
        pass
    assert await redis.exists(IdempotencyStore.redis_key(user, KEY)) == 0


async def test_keys_are_per_user(redis: Redis, user: uuid.UUID) -> None:
    store = IdempotencyStore(redis)
    other = uuid.uuid7()
    try:
        async with store.guard(user, KEY, "fp-1") as slot:
            slot.save(202, {"owner": "a"})
        async with store.guard(other, KEY, "fp-other") as slot:
            assert slot.replay is None  # B's identical key is a different record
            slot.save(202, {"owner": "b"})
    finally:
        await redis.delete(IdempotencyStore.redis_key(other, KEY))
