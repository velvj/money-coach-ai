"""money.fx_rates: global daily rates from Frankfurter (DB_DESIGN 4.2). No RLS (global table)."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, Numeric, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, created_at


class FxRate(Base):
    __tablename__ = "fx_rates"
    __table_args__ = {"schema": "money"}

    base: Mapped[str] = mapped_column(Text, primary_key=True)
    quote: Mapped[str] = mapped_column(Text, primary_key=True)
    rate_date: Mapped[date] = mapped_column(Date, primary_key=True)
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 8))
    provider: Mapped[str] = mapped_column(Text, server_default=text("'frankfurter'"))
    fetched_at: Mapped[datetime] = created_at()
