"""fingerprint() (PRD BR-I4, BR-C8)."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from app.modules.transactions.fingerprint import DIRECTION, fingerprint
from app.modules.transactions.merchant import extract_merchant

ROW: dict[str, Any] = {
    "user_id": uuid.UUID("00000000-0000-7000-8000-000000000002"),
    "txn_date": date(2026, 12, 5),
    "amount": Decimal("499.00"),
    "currency": "INR",
    "direction": "out",
    "merchant_key": "SWIGGY",
    "occurrence": 1,
}


def test_the_recipe_never_changes() -> None:
    """Fingerprints are stored for good. If this fails, old rows no longer match new ones: undo the change."""
    assert fingerprint(**ROW).hex() == "6813a87f458a6e03279dabc441c631cfff08a5c3c83fb481e5255b5a39f42878"


def test_a_typed_entry_matches_the_bank_line() -> None:
    typed = fingerprint(**ROW | {"merchant_key": extract_merchant("Swiggy dinner")})
    bank = fingerprint(**ROW | {"merchant_key": extract_merchant("UPI/SWIGGY/4031XXXX/Payment")})
    assert typed == bank


@pytest.mark.parametrize("amount", ["499", "499.0", "499.000", "4.99E+2"])
def test_the_same_amount_written_differently_matches(amount: str) -> None:
    assert fingerprint(**ROW | {"amount": Decimal(amount)}) == fingerprint(**ROW)


@pytest.mark.parametrize(
    "change",
    [
        {"user_id": uuid.UUID("00000000-0000-7000-8000-000000000003")},
        {"txn_date": date(2026, 12, 6)},
        {"amount": Decimal("499.01")},
        {"currency": "USD"},
        {"direction": "in"},
        {"direction": "transfer"},
        {"merchant_key": "ZOMATO"},
        {"merchant_key": ""},
        {"occurrence": 2},
    ],
)
def test_any_different_value_gives_another_fingerprint(change: dict[str, Any]) -> None:
    assert fingerprint(**ROW | change) != fingerprint(**ROW)


@pytest.mark.parametrize("change", [{"occurrence": 0}, {"amount": Decimal("1.005")}])
def test_impossible_values_are_refused(change: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        fingerprint(**ROW | change)


def test_direction_of_each_type() -> None:
    assert DIRECTION == {
        "income": "in",
        "refund": "in",
        "expense": "out",
        "savings": "out",
        "transfer": "transfer",
    }
