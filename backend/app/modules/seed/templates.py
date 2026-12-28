"""Seed step 2a (PRD F4, F17): the 3 default templates, with fixed IDs."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import Actor, user_transaction
from app.modules.templates import repository
from app.modules.templates.schemas import CategoryGroup, DefaultCategory, DefaultTemplate, TemplateField

PAYMENT_METHOD = TemplateField(
    key=uuid.UUID("00000000-0000-7000-8000-000000000021"),
    label="Payment method",
    type="dropdown",
    options=["UPI", "Card", "Cash", "Net banking"],
)


def _categories(income: str, expenses: str, savings: str) -> list[DefaultCategory]:
    groups: list[tuple[CategoryGroup, str]] = [
        ("income", income),
        ("expenses", expenses),
        ("savings", savings),
    ]
    return [DefaultCategory(name=name, grp=grp) for grp, names in groups for name in names.split(" | ")]


SALARIED = DefaultTemplate(
    id=uuid.UUID("00000000-0000-7000-8000-000000000011"),
    kind="salaried",
    name="Salaried professional",
    fields=[PAYMENT_METHOD],
    categories=_categories(
        income="Salary | Other income",
        expenses="Rent | EMI | Groceries | Food delivery | Dining out | Transport | Fuel | Utilities"
        " | Mobile and internet | Subscriptions | Shopping | Health | Family support",
        savings="Savings / SIP",
    ),
)
STUDENT = DefaultTemplate(
    id=uuid.UUID("00000000-0000-7000-8000-000000000012"),
    kind="student",
    name="Student",
    fields=[PAYMENT_METHOD],
    categories=_categories(
        income="Stipend | Pocket money | Part-time",
        expenses="Fees | Hostel / rent | Food | Travel | Books | Mobile | Entertainment",
        savings="Savings",
    ),
)
FREELANCER = DefaultTemplate(
    id=uuid.UUID("00000000-0000-7000-8000-000000000013"),
    kind="freelancer",
    name="Freelancer",
    fields=[PAYMENT_METHOD],
    categories=_categories(
        income="Client income (INR) | Client income (foreign)",
        expenses="Software and tools | Internet | Coworking | Rent | Food | Transport | Tax set-aside"
        " | Health",
        savings="Emergency fund",
    ),
)
SEED_TEMPLATES = (SALARIED, STUDENT, FREELANCER)


async def seed_templates(
    maker: async_sessionmaker[AsyncSession], admin_id: uuid.UUID, templates: tuple[DefaultTemplate, ...]
) -> list[DefaultTemplate]:
    """Adds the missing ones and returns them. A default that exists stays as the admin left it."""
    async with user_transaction(Actor(admin_id, "admin"), sessionmaker=maker) as session:
        return [t for t in templates if await repository.insert_default(session, t)]
