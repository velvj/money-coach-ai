"""money.budgets (versioned by month, BR-B1) and money.alerts (DB_DESIGN 4.2). RLS: owner."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, ForeignKeyConstraint, Numeric, SmallInteger, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, created_at, user_fk, uuid_pk


class Budget(Base):
    __tablename__ = "budgets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["money.categories.user_id", "money.categories.id"],
            name="budgets_category_fkey",
        ),
        {"schema": "money"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    category_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))  # NULL = budget ended from this month
    effective_from: Mapped[date] = mapped_column(Date)  # always the 1st of a month
    created_at: Mapped[datetime] = created_at()


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["money.categories.user_id", "money.categories.id"],
            name="alerts_category_fkey",
        ),
        {"schema": "money"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    category_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    category_name_snapshot: Mapped[str] = mapped_column(Text)
    month: Mapped[date] = mapped_column(Date)
    threshold: Mapped[int] = mapped_column(SmallInteger)  # 80 or 100
    spend_at_fire: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    budget_at_fire: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    created_at: Mapped[datetime] = created_at()
