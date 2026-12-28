"""ai.chat_threads, ai.chat_messages, ai.user_memories (DB_DESIGN 4.3). RLS: owner.

LangGraph's checkpoint tables are created later by AsyncPostgresSaver.setup() (brick 4.4), not modelled here.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKeyConstraint, Text, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import TIMESTAMPTZ, Base, created_at, row_version, updated_at, user_fk, uuid_pk


class ChatThread(Base):
    __tablename__ = "chat_threads"
    __table_args__ = {"schema": "ai"}

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    title: Mapped[str] = mapped_column(Text, server_default=text("'New chat'"))
    row_version: Mapped[int] = row_version()
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    deleted_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMPTZ
    )  # soft delete, purged after 5 min (choice E)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "thread_id"],
            ["ai.chat_threads.user_id", "ai.chat_threads.id"],
            name="chat_messages_thread_fkey",
            ondelete="CASCADE",
        ),
        {"schema": "ai"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()  # uuidv7 = message order (fix 16)
    user_id: Mapped[uuid.UUID] = user_fk()
    thread_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    role: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    created_at: Mapped[datetime] = created_at()


class UserMemory(Base):
    """BR-G11: notes the user agreed to keep; added and deleted, never edited."""

    __tablename__ = "user_memories"
    __table_args__ = {"schema": "ai"}

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
