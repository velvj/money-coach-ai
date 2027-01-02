"""The entry rules without a database (PRD F5: BR-C6, BR-C7; MM1, MM3). The first two groups are the
specification for the OWNER'S hand-written step 1, app/modules/transactions/rules.py.

    uv run pytest tests/unit/test_transaction_rules.py -v
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from app.core.errors import ProblemError
from app.modules.fx.money import has_valid_decimals, to_base
from app.modules.templates.models import Category
from app.modules.transactions.fingerprint import TransactionType
from app.modules.transactions.rules import check_category, check_date
from app.modules.transactions.schemas import TransactionIn, TransactionPatch

TODAY = date(2026, 12, 28)

CATEGORIES = {
    "Salary": Category(name="Salary", grp="income"),
    "Food": Category(name="Food", grp="expenses"),
    "SIP": Category(name="SIP", grp="savings"),
    "Uncategorised": Category(name="Uncategorised", grp="system", system_kind="uncategorised"),
    "Transfer": Category(name="Transfer", grp="system", system_kind="transfer"),
}

# PRD MM1, the whole table: which categories each type may use
ALLOWED: dict[TransactionType, set[str]] = {
    "income": {"Salary", "Uncategorised"},
    "expense": {"Food", "Uncategorised"},
    "refund": {"Food", "Uncategorised"},
    "savings": {"SIP", "Uncategorised"},
    "transfer": {"Transfer"},
}


def refused_field(error: ProblemError) -> str:
    assert error.status == 422
    return str(error.extra["errors"][0]["loc"][-1])


# --- step 1: check_date (MM3) ----------------------------------------------------------------------------


@pytest.mark.parametrize("day", [date(2026, 12, 28), date(2026, 12, 27), date(2019, 1, 1)])
def test_date_today_or_earlier_is_fine(day: date) -> None:
    check_date(day, TODAY)


@pytest.mark.parametrize("day", [date(2026, 12, 29), date(2027, 1, 1)])
def test_date_in_the_future_is_refused(day: date) -> None:
    with pytest.raises(ProblemError) as caught:
        check_date(day, TODAY)
    assert refused_field(caught.value) == "txn_date"


# --- step 1: check_category (MM1) ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("txn_type", "name"), [(t, n) for t, names in ALLOWED.items() for n in sorted(names)]
)
def test_category_that_fits(txn_type: TransactionType, name: str) -> None:
    check_category(txn_type, CATEGORIES[name])


@pytest.mark.parametrize(
    ("txn_type", "name"), [(t, n) for t, names in ALLOWED.items() for n in CATEGORIES if n not in names]
)
def test_category_that_does_not_fit(txn_type: TransactionType, name: str) -> None:
    with pytest.raises(ProblemError) as caught:
        check_category(txn_type, CATEGORIES[name])
    assert refused_field(caught.value) == "category_id"


# --- ready-made parts: request bodies --------------------------------------------------------------------

GOOD: dict[str, Any] = {
    "type": "expense",
    "category_id": str(uuid.uuid7()),
    "txn_date": "2026-12-28",
    "original_amount": "499.00",
}


@pytest.mark.parametrize("amount", ["0", "-5", "10.555", "1000000000000", "NaN", "Infinity", "abc"])
def test_body_refuses_a_bad_amount(amount: str) -> None:
    with pytest.raises(ValidationError):
        TransactionIn.model_validate({**GOOD, "original_amount": amount})


def test_body_takes_the_largest_and_smallest_amount() -> None:
    for amount in ("0.01", "999999999999.99"):
        assert TransactionIn.model_validate({**GOOD, "original_amount": amount}).original_amount == Decimal(
            amount
        )


@pytest.mark.parametrize("extra", [{"type": "gift"}, {"user_id": str(uuid.uuid7())}, {"base_amount": "1"}])
def test_body_refuses_unknown_types_and_fields(extra: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        TransactionIn.model_validate({**GOOD, **extra})


def test_body_cleans_and_limits_the_description() -> None:
    assert TransactionIn.model_validate({**GOOD, "description": "  Swiggy  "}).description == "Swiggy"
    assert TransactionIn.model_validate(GOOD).description == ""
    for bad in ("x" * 501, "two\nlines", "nul\x00"):
        with pytest.raises(ValidationError):
            TransactionIn.model_validate({**GOOD, "description": bad})


def test_edit_body_needs_a_value_to_change() -> None:
    assert TransactionPatch.model_validate({"description": ""}).model_fields_set == {"description"}
    for bad in ({}, {"description": None}, {"source": "import"}):
        with pytest.raises(ValidationError):
            TransactionPatch.model_validate(bad)


# --- ready-made parts: currencies (DB_DESIGN 9) ----------------------------------------------------------


def test_decimals_per_currency() -> None:
    assert has_valid_decimals(Decimal("10.50"), "INR")
    assert has_valid_decimals(Decimal("10.00"), "JPY")
    assert not has_valid_decimals(Decimal("10.50"), "JPY")


def test_to_base_rounds_half_up() -> None:
    assert to_base(Decimal("20.00"), Decimal("83.12345678"), "INR") == Decimal("1662.47")
    assert to_base(Decimal("0.50"), Decimal("0.01"), "INR") == Decimal("0.01")  # 0.005 goes up
    assert str(to_base(Decimal("2.50"), Decimal(1), "JPY")) == "3"
