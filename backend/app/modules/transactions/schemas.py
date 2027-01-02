"""What the transaction endpoints accept and return (ARCHITECTURE 8; PRD F5).

Pydantic checks every value on its own here: type, length, amount above 0. A rule that needs the database (the
user's own "today", the category's group) lives in rules.py. In Brick 2.2 every entry is in the base currency;
the currency field and the duplicate warning arrive with F5b (Brick 2.6).
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.transactions.fingerprint import TransactionType


def _no_control_characters(value: str) -> str:
    if any(ord(char) < 32 or 127 <= ord(char) < 160 for char in value):
        raise ValueError("must not contain line breaks or control characters")
    return value


# numeric(14,2) in the database: at most 12 digits before the point and 2 after it
Amount = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=500), AfterValidator(_no_control_characters)
]


class TransactionIn(BaseModel):
    """A new entry."""

    model_config = ConfigDict(extra="forbid")

    type: TransactionType
    category_id: uuid.UUID
    txn_date: date
    original_amount: Amount
    description: Description = ""


class TransactionPatch(BaseModel):
    """An edit: only the fields that are sent change."""

    model_config = ConfigDict(extra="forbid")

    type: TransactionType | None = None
    category_id: uuid.UUID | None = None
    txn_date: date | None = None
    original_amount: Amount | None = None
    description: Description | None = None

    @model_validator(mode="after")
    def _something_to_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("send at least one field to change")
        if any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("a field can't be null; leave it out to keep its value")
        return self


class TransactionOut(BaseModel):
    """Every field the list and the edit form show, so no "get one" call is needed (DB_DESIGN 7)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    txn_date: date
    description: str
    merchant_key: str
    type: TransactionType
    category_id: uuid.UUID
    original_amount: Decimal
    original_currency: str
    fx_rate: Decimal | None
    fx_rate_date: date | None
    base_amount: Decimal | None
    status: str
    source: str
    custom_fields: dict[str, Any]
    row_version: int
