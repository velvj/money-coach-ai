"""Currencies and rounding (DB_DESIGN 9, D7). `to_base` is the only code that computes a base amount."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Final

# Decimals each currency uses (ISO 4217). The keys are the supported currencies (PRD BR-C6).
MINOR_UNITS: Final[dict[str, int]] = {
    "INR": 2,
    "USD": 2,
    "EUR": 2,
    "GBP": 2,
    "SGD": 2,
    "AUD": 2,
    "CAD": 2,
    "JPY": 0,
}


def has_valid_decimals(amount: Decimal, currency: str) -> bool:
    """₹10.50 is fine; ¥10.50 is not, because the yen has no decimals."""
    return amount == round(amount, MINOR_UNITS[currency])


def to_base(amount: Decimal, rate: Decimal, base_currency: str) -> Decimal:
    smallest = Decimal(1).scaleb(-MINOR_UNITS[base_currency])  # 0.01, or 1 for JPY
    return (amount * rate).quantize(smallest, rounding=ROUND_HALF_UP)
