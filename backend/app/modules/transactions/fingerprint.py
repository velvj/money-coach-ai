"""Row fingerprints (PRD BR-I4, BR-C8): the same purchase gets the same 32 bytes, typed or imported.

A fingerprint is stored, and for imported rows it is frozen, so this recipe must never change: a new recipe
would stop matching every row saved before it. A test pins one known value.
"""

import hashlib
import json
import uuid
from datetime import date
from decimal import Decimal
from typing import Final, Literal

TransactionType = Literal["income", "expense", "refund", "savings", "transfer"]  # PRD MM1
Direction = Literal["in", "out", "transfer"]

# A ₹500 purchase and a ₹500 refund on one day are different rows. A transfer can go either way, so it has
# its own value; comparing it with both others is the caller's job (BR-I4).
DIRECTION: Final[dict[TransactionType, Direction]] = {
    "income": "in",
    "refund": "in",
    "expense": "out",
    "savings": "out",
    "transfer": "transfer",
}

_CENT = Decimal("0.01")


def fingerprint(
    *,
    user_id: uuid.UUID,
    txn_date: date,
    amount: Decimal,
    currency: str,
    direction: Direction,
    merchant_key: str,
    occurrence: int = 1,
) -> bytes:
    """SHA-256 of the row's original values. `occurrence` counts identical rows: 1 for the first, 2 for a
    second ₹40 tea on the same day."""
    if occurrence < 1:
        raise ValueError("occurrence starts at 1")
    two_decimals = amount.quantize(_CENT)  # 40, 40.0 and 40.00 are the same amount
    if two_decimals != amount:
        raise ValueError("an amount has at most 2 decimals")
    # A JSON list keeps the values apart, so no two different rows can give the same text
    values = [
        str(user_id),
        txn_date.isoformat(),
        f"{two_decimals:f}",
        currency,
        direction,
        merchant_key,
        occurrence,
    ]
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).digest()
