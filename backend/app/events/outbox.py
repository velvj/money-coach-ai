"""The transactional outbox write helper (MM5 + MM5a; ARCHITECTURE 5 "Write rule"; ADR-0002).

Every money-data write runs in ONE transaction, in this order:
  1. the data change                   (the caller, before calling `write`)
  2. INSERT INTO ops.outbox …          (`write`)
  3. LAST, bump money.data_versions    (`write`, when `bump_version_for` is given)

Bumping last keeps the version-row lock as short as possible: a 5,000-row import doesn't block that user's
manual entries for the whole job. Either everything commits or nothing does, so an event can never be lost
(no commit without its event) or invented (no event without its commit).

The order is enforced, not just documented: after the bump, the session refuses any further INSERT, UPDATE
or DELETE until the transaction ends (`OutboxOrderError`). The relay (worker) publishes the rows later.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from pydantic_core import to_jsonable_python
from sqlalchemy import event, insert, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import ORMExecuteState, Session, SessionTransaction
from sqlalchemy.sql.elements import TextClause

from app.events.cloudevents import Producer, Topic, ce_headers
from app.events.models import Outbox

_BUMPED = "mm5.version_bumped"  # session.info flag, cleared when the transaction ends

# DB_DESIGN 8 (MM5 / MM5a), word for word
_BUMP_VERSION = text(
    "UPDATE money.data_versions SET version = version + 1, updated_at = now() WHERE user_id = :user_id"
)


class OutboxOrderError(RuntimeError):
    """A write came after the version bump, or the bump did not hit exactly one row."""


@dataclass(frozen=True, slots=True)
class Event:
    topic: Topic
    key: str  # the Kafka key = aggregate ID: user_id for user events, doc_id for documents (ARCHITECTURE 6)
    data: dict[str, Any]


async def write(
    session: AsyncSession,
    events: Sequence[Event],
    *,
    producer: Producer,
    bump_version_for: uuid.UUID | None = None,
) -> None:
    """Steps 2 and 3 of the write rule. Call it once, as the last write of the transaction.

    `bump_version_for` = the user whose money data changed (dashboard caches key on the version). Leave it
    None for events that change no money data (an import request, a document upload). A category rename
    passes no events and only bumps the version.
    """
    if not session.in_transaction():
        raise OutboxOrderError("outbox.write needs the caller's open transaction")
    if session.sync_session.info.get(_BUMPED):
        raise OutboxOrderError("outbox.write called again after the version bump")
    if events:
        rows = [
            {
                "topic": e.topic,
                "msg_key": e.key,
                "payload": to_jsonable_python(e.data),
                "headers": ce_headers(e.topic, e.key, producer),
            }
            for e in events
        ]
        # Core insert with no RETURNING: mc_mcp may INSERT but only SELECT (id) (DB_DESIGN 6.1)
        await session.execute(insert(Outbox), rows)
    if bump_version_for is not None:
        result = await session.execute(_BUMP_VERSION, {"user_id": bump_version_for})
        if getattr(result, "rowcount", None) != 1:  # DB_DESIGN L5: the bump must hit exactly one row
            raise OutboxOrderError("data_versions bump did not hit exactly one row")
        session.sync_session.info[_BUMPED] = True


_WRITE_WORDS = frozenset({"insert", "update", "delete", "merge"})


def _is_text_write(statement: Any) -> bool:
    if not isinstance(statement, TextClause):
        return False
    words = statement.text.split(None, 1)
    return bool(words) and words[0].lower() in _WRITE_WORDS


@event.listens_for(Session, "do_orm_execute")
def _no_write_after_bump(state: ORMExecuteState) -> None:
    if state.session.info.get(_BUMPED) and (
        state.is_insert or state.is_update or state.is_delete or _is_text_write(state.statement)
    ):
        raise OutboxOrderError("write after the data_versions bump: the bump must be the last write (MM5)")


@event.listens_for(Session, "before_flush")
def _no_flush_after_bump(session: Session, _ctx: Any, _instances: Any) -> None:
    if session.info.get(_BUMPED) and (session.new or session.dirty or session.deleted):
        raise OutboxOrderError("flush after the data_versions bump: the bump must be the last write (MM5)")


@event.listens_for(Session, "after_transaction_end")
def _clear_flag(session: Session, transaction: SessionTransaction) -> None:
    if transaction.parent is None:  # the outermost transaction ended (commit or rollback)
        session.info.pop(_BUMPED, None)
