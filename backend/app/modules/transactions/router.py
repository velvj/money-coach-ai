"""/api/v1/transactions endpoints (ARCHITECTURE 8; PRD F5). The list, bulk edit and rules follow in Brick 2.3.

A router only translates: HTTP in, one service call in one transaction (`run_as`), HTTP out. No rules here.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, status
from pydantic.json_schema import SkipJsonSchema

from app.core.concurrency import parse_if_match
from app.core.db import run_as
from app.core.deps import SessionMakerDep, UserDep
from app.modules.transactions import service
from app.modules.transactions.schemas import TransactionIn, TransactionOut, TransactionPatch

router = APIRouter(prefix="/transactions", tags=["transactions"])

# The row version the screen had, for example "3". It may be missing (then 428), but the schema never says
# null: a header can't be null, and the generated TypeScript client would not compile.
IfMatch = Annotated[str | SkipJsonSchema[None], Header(alias="If-Match")]


# --- OWNER'S HAND-WRITTEN PART: step 6 ------------------------------------------------------------------
# Check your work:  uv run pytest tests/api/test_transactions.py -v


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_transaction(body: TransactionIn, actor: UserDep, maker: SessionMakerDep) -> TransactionOut:
    # 1. Run the service in one transaction:
    #       row = await run_as(actor, lambda s: service.create(s, actor.user_id, body), sessionmaker=maker)
    # 2. Return the row in the API's shape:  TransactionOut.model_validate(row)
    row = await run_as(actor, lambda s: service.create(s, actor.user_id, body), sessionmaker=maker)
    return TransactionOut.model_validate(row)


@router.patch("/{transaction_id}")
async def update_transaction(
    transaction_id: uuid.UUID,
    body: TransactionPatch,
    actor: UserDep,
    maker: SessionMakerDep,
    if_match: IfMatch = None,
) -> TransactionOut:
    # 1. version = parse_if_match(if_match)      (it answers 428 by itself when the header is missing)
    # 2. Run service.update(s, actor.user_id, transaction_id, version, body) with run_as, as above
    # 3. Return the row in the API's shape
    version = parse_if_match(if_match)
    row = await run_as(
        actor,
        lambda s: service.update(s, actor.user_id, transaction_id, version, body),
        sessionmaker=maker,
    )
    return TransactionOut.model_validate(row)


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_transaction(
    transaction_id: uuid.UUID, actor: UserDep, maker: SessionMakerDep, if_match: IfMatch = None
) -> None:
    # Like update, with service.delete. Return nothing: 204 means "done, no content"
    version = parse_if_match(if_match)
    await run_as(
        actor, lambda s: service.delete(s, actor.user_id, transaction_id, version), sessionmaker=maker
    )
