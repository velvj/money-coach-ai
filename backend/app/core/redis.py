"""Shared async Redis client (`redis.asyncio`, ARCHITECTURE section 3.2)."""

from functools import lru_cache

from redis.asyncio import Redis

from app.core.settings import get_settings


@lru_cache
def get_redis() -> Redis:
    return Redis.from_url(get_settings().redis_url, decode_responses=True)
