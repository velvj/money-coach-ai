"""ai.eval_runs (DB_DESIGN 4.3, PRD BR-V2). No RLS (admin-only)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, created_at, uuid_pk


class EvalRun(Base):
    __tablename__ = "eval_runs"
    __table_args__ = {"schema": "ai"}

    id: Mapped[uuid.UUID] = uuid_pk()
    mode: Mapped[str] = mapped_column(Text)  # recorded | live
    model_id: Mapped[str] = mapped_column(Text)
    prompt_version: Mapped[str] = mapped_column(Text)
    git_sha: Mapped[str] = mapped_column(Text)
    scores: Mapped[dict[str, Any]] = mapped_column(JSONB)
    passed: Mapped[bool]
    experiment_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
