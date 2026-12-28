"""auth schema (DB_DESIGN 4.1). RLS: users and refresh_tokens; deleted_users is a system table."""

import uuid
from datetime import datetime

from sqlalchemy import LargeBinary, Text, Uuid, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import TIMESTAMPTZ, Base, created_at, row_version, updated_at, user_fk, uuid_pk


class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "auth"}

    id: Mapped[uuid.UUID] = (
        uuid_pk()
    )  # sign-up passes a Python uuid7, because users_signup checks id = current user
    email: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text, server_default=text("'user'"))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    base_currency: Mapped[str | None] = mapped_column(Text)
    display_currency: Mapped[str | None] = mapped_column(Text)
    timezone: Mapped[str] = mapped_column(Text, server_default=text("'Asia/Kolkata'"))
    onboarded_at: Mapped[datetime | None] = mapped_column(TIMESTAMPTZ)
    last_login_at: Mapped[datetime | None] = mapped_column(TIMESTAMPTZ)
    row_version: Mapped[int] = row_version()
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = {"schema": "auth"}

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ)
    used_at: Mapped[datetime | None] = mapped_column(TIMESTAMPTZ)
    revoked_at: Mapped[datetime | None] = mapped_column(TIMESTAMPTZ)
    created_at: Mapped[datetime] = created_at()


class DeletedUser(Base):
    """BR-S4 tombstone; no FK on purpose."""

    __tablename__ = "deleted_users"
    __table_args__ = {"schema": "auth"}

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    deleted_at: Mapped[datetime] = created_at()
    pending_thread_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid), server_default=text("'{}'"))
    cleanup_done_at: Mapped[datetime | None] = mapped_column(TIMESTAMPTZ)
