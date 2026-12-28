"""ai.llm_usage: one row per model call, written by the LLM gateway (DB_DESIGN 4.3). No RLS (system log)."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Identity, Numeric, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, created_at, user_fk


class LlmUsage(Base):
    __tablename__ = "llm_usage"
    __table_args__ = {"schema": "ai"}

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[uuid.UUID | None] = user_fk(nullable=True, on_delete="SET NULL")
    purpose: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(Text)
    model_family: Mapped[str] = mapped_column(Text)
    tokens_in: Mapped[int] = mapped_column(server_default=text("0"))
    tokens_out: Mapped[int] = mapped_column(server_default=text("0"))
    latency_ms: Mapped[int | None]
    est_cost: Mapped[Decimal] = mapped_column(Numeric(12, 6), server_default=text("0"))
    status: Mapped[str] = mapped_column(Text)
    trace_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
