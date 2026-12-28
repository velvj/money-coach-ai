"""Copying a default template into a user's own (PRD BR-T1, BR-T7). Onboarding (brick 2.4) uses it too."""

import uuid
from collections import Counter
from collections.abc import Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.templates import repository
from app.modules.templates.schemas import SYSTEM_CATEGORIES


class DefaultTemplateNotFound(LookupError):
    """No such default, or it was retired."""


def _new_id(_name: str) -> uuid.UUID:
    return uuid.uuid7()


async def copy_default(
    session: AsyncSession,
    user_id: uuid.UUID,
    default_id: uuid.UUID,
    *,
    new_id: Callable[[str], uuid.UUID] = _new_id,
) -> uuid.UUID:
    """The user's own copy: same kind, name and fields, its categories as rows, and the two system
    categories. Later changes to the default don't reach it. Runs in the caller's transaction. `new_id` gets
    "template" or a category name; the seed uses it to make IDs that are the same on every machine."""
    source = await repository.read_default(session, default_id)
    if source is None:
        raise DefaultTemplateNotFound(default_id)
    template_id = new_id("template")
    await repository.insert_template(session, template_id, user_id, source)

    chosen: list[tuple[str, str, str | None]] = [(c["name"], c["grp"], None) for c in source.categories]
    system: list[tuple[str, str, str | None]] = [(name, "system", kind) for name, kind in SYSTEM_CATEGORIES]
    position: Counter[str] = Counter()  # sort_order counts from 0 inside each group (LR4)
    rows: list[dict[str, Any]] = []
    for name, grp, system_kind in chosen + system:
        rows.append(
            {
                "id": new_id(f"category:{name.lower()}"),
                "user_id": user_id,
                "template_id": template_id,
                "name": name,
                "grp": grp,
                "system_kind": system_kind,
                "sort_order": position[grp],
            }
        )
        position[grp] += 1
    await repository.insert_categories(session, rows)
    return template_id
