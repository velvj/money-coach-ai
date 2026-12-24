"""money.transactions and its helpers, plus ai.merchant_embeddings (DB_DESIGN 4.2, 4.3). RLS: owner on all."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import Computed, Date, ForeignKeyConstraint, LargeBinary, Numeric, Text, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, created_at, row_version, updated_at, user_fk, uuid_pk


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["money.categories.user_id", "money.categories.id"],
            name="transactions_category_fkey",
        ),
        ForeignKeyConstraint(
            ["user_id", "import_job_id"],
            ["money.import_jobs.user_id", "money.import_jobs.id"],
            name="transactions_import_job_fkey",
        ),
        {"schema": "money"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    category_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    type: Mapped[str] = mapped_column(Text)
    txn_date: Mapped[date] = mapped_column(Date)
    description: Mapped[str] = mapped_column(Text, server_default=text("''"))
    merchant_key: Mapped[str] = mapped_column(Text, server_default=text("''"))
    original_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    original_currency: Mapped[str] = mapped_column(Text)
    fx_rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    fx_rate_date: Mapped[date | None] = mapped_column(Date)
    base_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))  # NULL while rate_pending (MM6)
    status: Mapped[str] = mapped_column(Text, server_default=text("'posted'"))
    source: Mapped[str] = mapped_column(Text)
    import_job_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    fingerprint: Mapped[bytes] = mapped_column(LargeBinary)
    custom_fields: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    description_tsv: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('simple'::regconfig, COALESCE(description, ''::text))", persisted=True),
    )
    row_version: Mapped[int] = row_version()
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class DeletedFingerprint(Base):
    __tablename__ = "deleted_fingerprints"
    __table_args__ = {"schema": "money"}

    user_id: Mapped[uuid.UUID] = user_fk(primary_key=True)
    fingerprint: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    deleted_at: Mapped[datetime] = created_at()


class UserRule(Base):
    """ "Always use this category for this merchant" (BR-L3)."""

    __tablename__ = "user_rules"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["money.categories.user_id", "money.categories.id"],
            name="user_rules_category_fkey",
            ondelete="CASCADE",
        ),
        {"schema": "money"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    merchant_key: Mapped[str] = mapped_column(Text)
    category_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class MerchantCategoryCache(Base):
    __tablename__ = "merchant_category_cache"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["money.categories.user_id", "money.categories.id"],
            name="merchant_category_cache_category_fkey",
            ondelete="CASCADE",
        ),
        {"schema": "money"},
    )

    user_id: Mapped[uuid.UUID] = user_fk(primary_key=True)
    merchant_key: Mapped[str] = mapped_column(Text, primary_key=True)
    category_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = created_at()


class MerchantEmbedding(Base):
    """ai.merchant_embeddings: exact per-user search, no vector index (choice C)."""

    __tablename__ = "merchant_embeddings"
    __table_args__ = {"schema": "ai"}

    user_id: Mapped[uuid.UUID] = user_fk(primary_key=True)
    merchant_key: Mapped[str] = mapped_column(Text, primary_key=True)
    embedding: Mapped[list[float]] = mapped_column(Vector(768))
    model: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
