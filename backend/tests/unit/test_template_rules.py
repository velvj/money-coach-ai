"""Template limits (PRD BR-T7, BR-T11, BR-T13) and the 3 defaults (PRD F4)."""

import uuid
from typing import Any

import pytest
from pydantic import ValidationError

from app.modules.seed.templates import SEED_TEMPLATES
from app.modules.templates.schemas import DefaultTemplate

FIELD: dict[str, Any] = {"key": uuid.uuid7(), "label": "Paid with", "type": "dropdown", "options": ["UPI"]}


def build(**change: Any) -> DefaultTemplate:
    values: dict[str, Any] = {
        "id": uuid.uuid7(),
        "kind": "custom",
        "name": "Mine",
        "fields": [FIELD],
        "categories": [{"name": "Food", "grp": "expenses"}],
    }
    return DefaultTemplate.model_validate(values | change)


@pytest.mark.parametrize(
    "change",
    [
        {"name": "x" * 80},
        {"categories": [{"name": "x" * 60, "grp": "income"}]},
        {"fields": [FIELD | {"label": "x" * 60, "options": [f"{i:02}" + "x" * 38 for i in range(20)]}]},
        {"fields": [FIELD | {"type": "text", "options": []}]},
    ],
)
def test_the_limits_themselves_are_allowed(change: dict[str, Any]) -> None:
    build(**change)


@pytest.mark.parametrize(
    "change",
    [
        {"name": "x" * 81},
        {"name": "   "},
        {"kind": "retired"},
        {"categories": [{"name": "x" * 61, "grp": "income"}]},
        {"categories": [{"name": "Food", "grp": "system"}]},
        {"categories": [{"name": "Food", "grp": "expenses"}, {"name": " food ", "grp": "income"}]},
        {"categories": [{"name": "transfer", "grp": "expenses"}]},  # every copy gets its own Transfer
        {"fields": [FIELD | {"label": "x" * 61}]},
        {"fields": [FIELD, FIELD | {"key": uuid.uuid7(), "label": "PAID WITH"}]},
        {"fields": [FIELD | {"options": [str(i) for i in range(21)]}]},
        {"fields": [FIELD | {"options": ["x" * 41]}]},
        {"fields": [FIELD | {"options": ["UPI", "upi"]}]},
        {"fields": [FIELD | {"type": "number"}]},  # options without a dropdown
    ],
)
def test_anything_over_the_limits_is_refused(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        build(**change)


def test_the_three_defaults() -> None:
    assert [(str(t.id)[-2:], t.kind, t.name) for t in SEED_TEMPLATES] == [
        ("11", "salaried", "Salaried professional"),
        ("12", "student", "Student"),
        ("13", "freelancer", "Freelancer"),
    ]
    counts = [
        [sum(c.grp == g for c in t.categories) for g in ("income", "expenses", "savings")]
        for t in SEED_TEMPLATES
    ]
    assert counts == [[2, 13, 1], [3, 7, 1], [2, 8, 1]]
    for template in SEED_TEMPLATES:
        assert [(f.label, f.options) for f in template.fields] == [
            ("Payment method", ["UPI", "Card", "Cash", "Net banking"])
        ]
