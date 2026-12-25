"""`Idempotency-Key` for job-creating POSTs (ARCHITECTURE 7 and 8; api-conventions "Idempotency").

Pressing Save twice, or a network retry, must create ONE job. The client sends a fresh key per action; the
server keeps `idem:{user}:{key}` → the stored answer for 24 h and replays it for a repeat.

Errors follow the IETF draft `draft-ietf-httpapi-idempotency-key-header` (error scenarios):
- key missing on an endpoint that needs it  → 400 `idempotency-key-missing`
- same key, different request body          → 422 `idempotency-key-reused`
- same key while the first is still running → 409 `idempotency-request-in-progress` (with Retry-After)

The record is per user, so one user's key never matches another's, and the account clean-up job deletes
`idem:{uid}:*` (ARCHITECTURE 7).
"""

import hashlib
import json
import re
import secrets
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from redis.asyncio import Redis

from app.core.errors import ProblemError, ProblemType

STORED_TTL_SECONDS = 24 * 60 * 60  # ARCHITECTURE 7: 24 h
# A claim that never finishes (the process died mid-request) frees itself after this, so a retry can run.
# Long enough for the slowest job-creating POST (a CSV upload to storage).
PENDING_TTL_SECONDS = 5 * 60

# Clients send a UUID; this also accepts other short opaque tokens, and nothing that could break the key.
_KEY_FORMAT = re.compile(r"[A-Za-z0-9_-]{8,128}")

# Delete or overwrite the record only if it is still OUR pending claim (an atomic compare-and-set).
_RELEASE = "if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) end return 0"
_FINISH = (
    "if redis.call('GET', KEYS[1]) == ARGV[1] then "
    "return redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3]) end return nil"
)


def require_key(header: str | None) -> str:
    if not header:
        raise ProblemError(
            400, ProblemType.IDEMPOTENCY_KEY_MISSING, "Send an Idempotency-Key header with this request."
        )
    if _KEY_FORMAT.fullmatch(header) is None:
        raise ProblemError(400, detail="The Idempotency-Key must be 8-128 letters, digits, '-' or '_'.")
    return header


def fingerprint(*parts: str | bytes) -> str:
    """A hash of what makes two requests "the same" (method, path, body, or a file's sha256)."""
    digest = hashlib.sha256()
    for part in parts:
        data = part.encode() if isinstance(part, str) else part
        digest.update(len(data).to_bytes(8, "big"))  # length prefix: ("ab","c") ≠ ("a","bc")
        digest.update(data)
    return digest.hexdigest()


@dataclass
class StoredResponse:
    status: int
    body: Any
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class Slot:
    """What the endpoint sees inside `guard()`: a replay to return, or a place to save its own answer."""

    replay: StoredResponse | None
    response: StoredResponse | None = None

    def save(self, status: int, body: Any, headers: dict[str, str] | None = None) -> None:
        self.response = StoredResponse(status, body, headers or {})


class IdempotencyStore:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    @staticmethod
    def redis_key(user_id: uuid.UUID, key: str) -> str:
        return f"idem:{user_id}:{key}"

    async def _claim(self, rkey: str, fp: str) -> tuple[str | None, StoredResponse | None]:
        """(our pending value, None) when we may run; (None, stored answer) for a replay."""
        pending = json.dumps({"state": "pending", "fp": fp, "owner": secrets.token_hex(8)})
        for _ in range(2):  # the second try covers a record that expired between SET NX and GET
            if await self._redis.set(rkey, pending, nx=True, ex=PENDING_TTL_SECONDS):
                return pending, None
            raw = await self._redis.get(rkey)
            if raw is None:
                continue
            record = json.loads(raw)
            if record["fp"] != fp:
                raise ProblemError(
                    422,
                    ProblemType.IDEMPOTENCY_KEY_REUSED,
                    "This Idempotency-Key was already used for a different request.",
                )
            if record["state"] == "pending":
                raise ProblemError(
                    409,
                    ProblemType.IDEMPOTENCY_REQUEST_IN_PROGRESS,
                    "The first request with this Idempotency-Key is still running. Try again shortly.",
                    headers={"Retry-After": "1"},
                )
            return None, StoredResponse(**record["response"])
        raise RuntimeError("idempotency record kept vanishing")  # pragma: no cover

    @asynccontextmanager
    async def guard(self, user_id: uuid.UUID, key: str, fp: str) -> AsyncIterator[Slot]:
        """Run the body once per (user, key). On a repeat, `slot.replay` holds the first answer.

        The body calls `slot.save(...)` with its success answer. If it raises (a problem answer included)
        or saves nothing, the claim is released, so the client may retry with the same key.
        """
        rkey = self.redis_key(user_id, key)
        pending, replay = await self._claim(rkey, fp)
        slot = Slot(replay)
        if pending is None:
            yield slot
            return
        try:
            yield slot
        except BaseException:
            await self._redis.eval(_RELEASE, 1, rkey, pending)
            raise
        if slot.response is None:
            await self._redis.eval(_RELEASE, 1, rkey, pending)
            return
        done = json.dumps({"state": "done", "fp": fp, "response": slot.response.__dict__})
        await self._redis.eval(_FINISH, 1, rkey, pending, done, str(STORED_TTL_SECONDS))
