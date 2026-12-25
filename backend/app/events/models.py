"""ops.outbox, ops.processed_messages, ops.dead_letters: event plumbing (DB_DESIGN 4.4). No RLS.

Insert with a Core insert(), not ORM objects: mc_mcp has only SELECT (id) for RETURNING (DB_DESIGN 6.1).
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Identity, SmallInteger, Text, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import TIMESTAMPTZ, Base, created_at, user_fk


class Outbox(Base):
    __tablename__ = "outbox"
    __table_args__ = {"schema": "ops"}

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    topic: Mapped[str] = mapped_column(Text)
    msg_key: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    headers: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    created_at: Mapped[datetime] = created_at()
    published_at: Mapped[datetime | None] = mapped_column(TIMESTAMPTZ)


class ProcessedMessage(Base):
    """Idempotent consumers: one row per (group, message) already handled."""

    __tablename__ = "processed_messages"
    __table_args__ = {"schema": "ops"}

    consumer_group: Mapped[str] = mapped_column(Text, primary_key=True)
    message_id: Mapped[str] = mapped_column(Text, primary_key=True)
    processed_at: Mapped[datetime] = created_at()


class DeadLetter(Base):
    __tablename__ = "dead_letters"
    __table_args__ = {"schema": "ops"}

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    topic: Mapped[str] = mapped_column(Text)
    consumer_group: Mapped[str] = mapped_column(Text)
    msg_key: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[uuid.UUID | None] = user_fk(nullable=True, on_delete="SET NULL")
    job_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    ce_type: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)  # fixed code + SQLSTATE, never exception text (BR-AD1)
    attempts: Mapped[int] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = created_at()
