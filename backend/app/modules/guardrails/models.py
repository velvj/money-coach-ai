"""ai.guardrail_events: input/output refusals, reason codes only (DB_DESIGN 4.3). No RLS (system log)."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Identity, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, created_at, user_fk


class GuardrailEvent(Base):
    __tablename__ = "guardrail_events"
    __table_args__ = {"schema": "ai"}

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[uuid.UUID | None] = user_fk(nullable=True, on_delete="SET NULL")
    stage: Mapped[str] = mapped_column(Text)  # input | output
    reason_code: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
