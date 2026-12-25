"""money.data_versions: the per-user MM5 cache-key counter (DB_DESIGN 4.2, choice B). RLS: owner."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, updated_at


class DataVersion(Base):
    __tablename__ = "data_versions"
    __table_args__ = {"schema": "money"}

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("auth.users.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    updated_at: Mapped[datetime] = updated_at()
