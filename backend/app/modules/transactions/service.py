"""Add, edit and delete a transaction (PRD F5: BR-C1, BR-C7 to BR-C9; MM1, MM3 to MM5a).

Each function runs inside the caller's transaction, already set to this user. The order is always the same:
    check  →  save the change  →  announce it (LAST: `_announce` writes the event and bumps the data version)

The later features copy this pattern. Base currency only for now; other currencies come with Brick 2.6.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.concurrency import NOT_FOUND_DETAIL, delete_if_version, update_if_version
from app.core.errors import ProblemError
from app.events import outbox
from app.modules.fx.money import has_valid_decimals, to_base
from app.modules.templates.models import Category
from app.modules.transactions import repository
from app.modules.transactions.fingerprint import DIRECTION, TransactionType, fingerprint
from app.modules.transactions.merchant import extract_merchant
from app.modules.transactions.models import Transaction
from app.modules.transactions.rules import check_category, check_date, refuse
from app.modules.transactions.schemas import TransactionIn, TransactionPatch

type Pair = tuple[uuid.UUID, date]  # (category, first day of the month)

_SAME_CURRENCY = Decimal(1)  # the rate when an entry is in the base currency (DB_DESIGN 9)


# --- helpers, ready to use ------------------------------------------------------------------------------


async def _usable_category(
    session: AsyncSession, category_id: uuid.UUID, txn_type: TransactionType, *, keep: uuid.UUID | None = None
) -> Category:
    """The user's category, locked and checked against the type. An archived one is refused (BR-T9),
    unless it is `keep`: the category the entry already has (DB_DESIGN 8)."""
    category = await repository.lock_category(session, category_id)
    if category is None:
        raise refuse("category_id", "Choose one of your categories.")
    if category.archived_at is not None and category.id != keep:
        raise refuse("category_id", "This category is archived. Choose another one.")
    check_category(txn_type, category)
    return category


def _computed(user_id: uuid.UUID, entry: TransactionIn, currency: str) -> dict[str, Any]:
    """The columns the app works out itself: merchant key, conversion and fingerprint."""
    if not has_valid_decimals(entry.original_amount, currency):
        raise refuse("original_amount", f"{currency} amounts have no decimals.")
    merchant_key = extract_merchant(entry.description)
    return {
        "merchant_key": merchant_key,
        "original_currency": currency,
        "fx_rate": _SAME_CURRENCY,
        "fx_rate_date": entry.txn_date,
        "base_amount": to_base(entry.original_amount, _SAME_CURRENCY, currency),
        "fingerprint": fingerprint(
            user_id=user_id,
            txn_date=entry.txn_date,
            amount=entry.original_amount,
            currency=currency,
            direction=DIRECTION[entry.type],
            merchant_key=merchant_key,
        ),
    }


def _merge(current: Transaction, patch: TransactionPatch) -> TransactionIn:
    """The full entry after the edit: the saved values, with the sent fields on top."""
    saved = {name: getattr(current, name) for name in TransactionIn.model_fields}
    return TransactionIn(**{**saved, **patch.model_dump(exclude_unset=True)})


def _pair(row: Transaction) -> Pair:
    """Which category and month this row counts in (MM5)."""
    return row.category_id, row.txn_date.replace(day=1)


async def _announce(session: AsyncSession, user_id: uuid.UUID, pairs: set[Pair]) -> None:
    """MM5 + MM5a: one `transactions.changed` event, then the version bump. Nothing may be saved after it."""
    event = outbox.Event(
        topic="transactions.changed",
        key=str(user_id),
        data={"user_id": user_id, "source": "manual", "pairs": sorted(pairs)},
    )
    await outbox.write(session, [event], producer="api", bump_version_for=user_id)


# --- OWNER'S HAND-WRITTEN PART: steps 3 to 5 ------------------------------------------------------------
# Check your work:  uv run pytest tests/db/test_transactions.py -v -k create     (then: -k update, -k delete)


async def create(session: AsyncSession, user_id: uuid.UUID, entry: TransactionIn) -> Transaction:
    """Adds one entry, typed by hand."""
    # 1. Read the user's settings:     repository.read_settings(session, user_id)
    # 2. Check the date:               check_date(entry.txn_date, settings.today)
    # 3. Get the category, checked:    _usable_category(session, entry.category_id, entry.type)
    # 4. Put the columns in one dict:  **entry.model_dump(),
    #                                  **_computed(user_id, entry, settings.base_currency),
    #                                  "user_id", "category_id" (category.id) and "source": "manual"
    # 5. Save it:                      repository.insert_transaction(session, values)
    # 6. Announce it:                  _announce(session, user_id, {_pair(row)})
    # 7. Return the row

    # CHECK
    settings = await repository.read_settings(session, user_id)
    check_date(entry.txn_date, settings.today)
    category = await _usable_category(session, entry.category_id, entry.type)

    # SAVE
    values = {
        **entry.model_dump(),
        **_computed(user_id, entry, settings.base_currency),
        "user_id": user_id,
        "category_id": category.id,
        "source": "manual",
    }
    row = await repository.insert_transaction(session, values)

    # ANNOUNCE
    await _announce(session, user_id, {_pair(row)})
    return row


async def update(
    session: AsyncSession,
    user_id: uuid.UUID,
    transaction_id: uuid.UUID,
    version: int,
    patch: TransactionPatch,
) -> Transaction:
    """Changes the sent fields. `version` is the row version the user's screen had (If-Match)."""
    # 1. Read the saved row:           current = repository.read_transaction(session, transaction_id)
    #    If it is None:                raise ProblemError(404, detail=NOT_FOUND_DETAIL)
    # 2. The entry after the edit:     entry = _merge(current, patch)
    # 3. Check the date and get the category, as in create. Give _usable_category one more argument:
    #                                  keep=current.category_id
    # 4. Put the columns in one dict:  **entry.model_dump(),
    #                                  **_computed(user_id, entry, current.original_currency),
    #                                  "category_id" and "updated_at": func.now()
    # 5. An imported row keeps its fingerprint (BR-C8):
    #                                  if current.source != "manual", del values["fingerprint"]
    # 6. Remember the old pair NOW:    old = _pair(current)     (saving overwrites `current`)
    # 7. Save it:                      update_if_version(session, Transaction, transaction_id,
    #                                                    version, values)
    # 8. Announce both pairs:          {old, _pair(row)}, then return the row
    # READ
    current = await repository.read_transaction(session, transaction_id)
    if current is None:
        raise ProblemError(404, detail=NOT_FOUND_DETAIL)
    entry = _merge(current, patch)

    # CHECK
    settings = await repository.read_settings(session, user_id)
    check_date(entry.txn_date, settings.today)
    category = await _usable_category(session, entry.category_id, entry.type, keep=current.category_id)

    # SAVE
    values = {
        **entry.model_dump(),
        **_computed(user_id, entry, current.original_currency),
        "category_id": category.id,
        "updated_at": func.now(),
    }
    if current.source != "manual":
        del values["fingerprint"]
    old = _pair(current)
    row = await update_if_version(session, Transaction, transaction_id, version, values)

    # ANNOUNCE
    await _announce(session, user_id, {old, _pair(row)})
    return row


async def delete(session: AsyncSession, user_id: uuid.UUID, transaction_id: uuid.UUID, version: int) -> None:
    """Removes the entry for good (BR-C10)."""
    # 1. Read the saved row, or answer 404, as in update
    # 2. Delete it:                    delete_if_version(session, Transaction, transaction_id, version)
    # 3. Remember its fingerprint:     repository.remember_deleted(session, user_id, current.fingerprint)
    # 4. Announce its pair
    # READ
    current = await repository.read_transaction(session, transaction_id)
    if current is None:
        raise ProblemError(404, detail=NOT_FOUND_DETAIL)

    # DELETE
    await delete_if_version(session, Transaction, transaction_id, version)

    # REMEMBER
    await repository.remember_deleted(session, user_id, current.fingerprint)

    # ANNOUNCE
    await _announce(session, user_id, {_pair(current)})
