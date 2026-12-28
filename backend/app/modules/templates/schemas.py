"""The shape of a template (PRD F4, BR-T11, BR-T13; DB_DESIGN 4.2 "Custom fields"). Checked on every write:
the database only checks that the outer JSON is a list."""

import uuid
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

TemplateKind = Literal["salaried", "student", "freelancer", "custom"]
CategoryGroup = Literal[
    "income", "expenses", "savings"
]  # the fourth, `system`, is never the user's to choose
FieldType = Literal["text", "number", "date", "checkbox", "dropdown"]

# Every template keeps these two (BR-T7). (name, system_kind)
SYSTEM_CATEGORIES = (("Uncategorised", "uncategorised"), ("Transfer", "transfer"))

TemplateName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
CategoryName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
FieldLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Option = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


def _repeated(names: list[str]) -> bool:
    return len({name.lower() for name in names}) < len(names)


class TemplateField(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: uuid.UUID  # never changes: transactions store their values under it, so a rename keeps them (BR-T4)
    label: FieldLabel
    type: FieldType
    options: Annotated[list[Option], Field(max_length=20)] = []
    hidden: bool = False
    sort_order: int = 0

    @model_validator(mode="after")
    def check_options(self) -> Self:
        if self.options and self.type != "dropdown":
            raise ValueError("only a dropdown has options")
        if _repeated(self.options):
            raise ValueError("each option can be used once")
        return self


class DefaultCategory(BaseModel):
    """One entry of `templates.default_categories`. The list's order is the order in the editor (LR4)."""

    model_config = ConfigDict(extra="forbid")

    name: CategoryName
    grp: CategoryGroup


class DefaultTemplate(BaseModel):
    """A ready-made template that new users copy (BR-T1)."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    kind: TemplateKind
    name: TemplateName
    fields: list[TemplateField]
    categories: list[DefaultCategory]

    @model_validator(mode="after")
    def check_names(self) -> Self:
        if _repeated([field.label for field in self.fields]):
            raise ValueError("each field label can be used once")
        # the two system names count too: a second "Transfer" would make every copy of this template fail
        if _repeated([c.name for c in self.categories] + [name for name, _ in SYSTEM_CATEGORIES]):
            raise ValueError("each category name can be used once")
        return self
