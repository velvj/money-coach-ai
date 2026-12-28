"""money.export_jobs (DB_DESIGN 4.2). RLS: owner."""

import uuid
from datetime import date, datetime

from sqlalchemy import Date, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import TIMESTAMPTZ, Base, created_at, updated_at, user_fk, uuid_pk


class ExportJob(Base):
    __tablename__ = "export_jobs"
    __table_args__ = {"schema": "money"}

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    date_from: Mapped[date | None] = mapped_column(Date)
    date_to: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text, server_default=text("'queued'"))
    storage_key: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(TIMESTAMPTZ)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[datetime | None] = mapped_column(TIMESTAMPTZ)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
