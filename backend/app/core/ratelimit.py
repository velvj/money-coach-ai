"""Rate limits in Redis (PRD BR-A5; ARCHITECTURE 7: `rl:{scope}:{id}:{window}`, 8: 429 with Retry-After).

Fixed windows: one counter per (scope, who, window number), expiring with its window. Simple and cheap; the
known edge is a burst across a window boundary (up to 2× the limit in a short span), acceptable for this app.

Limits from BR-A5 (owner's choices, 2026-12-24):
- `login`    : 5 failed logins per 15 min per email + IP
- `login_ip` : 20 failed logins per 15 min per IP, across all emails; a successful login clears neither
- `signup`   : 5 sign-ups per hour per IP (every attempt counts, so the "email taken" answer can't be used
               to test many emails)
Emails are hashed before they go into a key, so Redis never holds a readable address.
"""

import hashlib
import math
import time
from dataclasses import dataclass

from redis.asyncio import Redis

from app.core.errors import ProblemError


@dataclass(frozen=True, slots=True)
class Limit:
    scope: str
    limit: int
    window_s: int


LOGIN = Limit("login", 5, 15 * 60)
LOGIN_IP = Limit("login_ip", 20, 15 * 60)
SIGNUP = Limit("signup", 5, 60 * 60)


def email_ip_id(email: str, ip: str) -> str:
    digest = hashlib.sha256(email.strip().lower().encode()).hexdigest()[:32]
    return f"{digest}:{ip}"


def too_many(retry_after_s: int) -> ProblemError:
    minutes = max(1, math.ceil(retry_after_s / 60))
    return ProblemError(
        429,
        detail=f"Too many attempts. Try again in {minutes} minute{'s' if minutes != 1 else ''}.",
        headers={"Retry-After": str(retry_after_s)},
        retry_after=retry_after_s,  # the screen shows the wait (S1, S2)
    )


class RateLimiter:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    @staticmethod
    def _window(limit: Limit, now: float) -> tuple[int, int]:
        window = int(now // limit.window_s)
        retry_after = max(1, math.ceil((window + 1) * limit.window_s - now))
        return window, retry_after

    def _key(self, limit: Limit, who: str, window: int) -> str:
        return f"rl:{limit.scope}:{who}:{window}"

    async def check(self, limit: Limit, who: str, *, now: float | None = None) -> None:
        """429 if `who` has already used up this window (counts only; does not add one)."""
        window, retry_after = self._window(limit, now or time.time())
        count = await self._redis.get(self._key(limit, who, window))
        if count is not None and int(count) >= limit.limit:
            raise too_many(retry_after)

    async def hit(self, limit: Limit, who: str, *, now: float | None = None) -> int:
        """Add one to this window's counter and return the new count."""
        window, _ = self._window(limit, now or time.time())
        key = self._key(limit, who, window)
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, limit.window_s)
            count, _ = await pipe.execute()
        return int(count)

    async def consume(self, limit: Limit, who: str, *, now: float | None = None) -> None:
        """Count this request, then 429 if it went over the limit."""
        moment = now or time.time()
        if await self.hit(limit, who, now=moment) > limit.limit:
            raise too_many(self._window(limit, moment)[1])
