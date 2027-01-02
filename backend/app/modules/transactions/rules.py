"""The entry rules that need no database (PRD MM1, MM3). OWNER'S HAND-WRITTEN PART: step 1.

Each check returns nothing when all is well, and raises when it is not:  raise refuse("field", "message")

Check your work:  uv run pytest tests/unit/test_transaction_rules.py -v
"""

from datetime import date
from typing import Final

from app.core.errors import ProblemError
from app.modules.templates.models import Category
from app.modules.transactions.fingerprint import TransactionType

# PRD MM1: the category group each type belongs to. A transfer uses the system category Transfer instead.
GROUP_FOR_TYPE: Final[dict[TransactionType, str]] = {
    "income": "income",
    "expense": "expenses",
    "refund": "expenses",
    "savings": "savings",
}


def refuse(field: str, message: str) -> ProblemError:
    """A 422 in the same shape as Pydantic's own errors, so the form shows the message next to the field."""
    errors = [{"loc": ["body", field], "msg": message, "type": "value_error"}]
    return ProblemError(422, detail=message, errors=errors)


def check_date(txn_date: date, today: date) -> None:
    """MM3: no future dates. `today` is the user's own today; today itself is fine."""
    # If txn_date is later than today, refuse the field "txn_date": "The date can't be in the future."
    if txn_date > today:
        raise refuse("txn_date", "The date can't be in the future.")


def check_category(txn_type: TransactionType, category: Category) -> None:
    """MM1: the category must fit the type."""
    # 1. A transfer fits only the system category Transfer:   category.system_kind == "transfer"
    # 2. Every other type fits
    #       Uncategorised:                                    category.system_kind == "uncategorised"
    #       or a category of its own group:                   category.grp == GROUP_FOR_TYPE[txn_type]
    # 3. If it does not fit, refuse the field "category_id": "This category doesn't fit the type."
    if txn_type == "transfer":
        fits = category.system_kind == "transfer"
    else:
        fits = category.system_kind == "uncategorised" or category.grp == GROUP_FOR_TYPE[txn_type]
    if not fits:
        raise refuse("category_id", "This category doesn't fit the type.")
