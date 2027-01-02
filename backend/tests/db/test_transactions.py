"""The specification for the OWNER'S hand-written repository and service (Brick 2.2, steps 2 to 5; PRD F5:
BR-C1, BR-C7 to BR-C10; MM1, MM3 to MM5a). Needs Postgres (Docker). Run one step at a time:

    uv run pytest tests/db/test_transactions.py -v -k repository      (then: -k create, -k update, -k delete)
"""

import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import Actor
from app.core.errors import ProblemError, ProblemType
from app.events.models import Outbox
from app.modules.transactions import repository, service
from app.modules.transactions.fingerprint import fingerprint
from app.modules.transactions.models import DeletedFingerprint, Transaction
from app.modules.transactions.schemas import TransactionIn, TransactionPatch
from app.modules.users.models import DataVersion
from tests.db.conftest import Book, new_book, rolled_back

type Maker = async_sessionmaker[AsyncSession]

LAST_MONTH = date(2026, 11, 20)
MONTH_BEFORE = date(2026, 10, 5)


@pytest.fixture(scope="module")
def book() -> Iterator[Book]:
    with new_book() as made:
        yield made


@pytest.fixture(scope="module")
def other_book() -> Iterator[Book]:
    with new_book() as made:
        yield made


@pytest.fixture
async def session(maker: Maker, book: Book) -> AsyncIterator[AsyncSession]:
    """A transaction as the book's owner; everything a test saves is undone at its end."""
    async with rolled_back(maker, Actor(book.user_id)) as s:
        yield s


def entry(book: Book, category: str = "Food", **changes: Any) -> TransactionIn:
    values: dict[str, Any] = {
        "type": "expense",
        "category_id": book.categories[category],
        "txn_date": LAST_MONTH,
        "original_amount": Decimal("499.00"),
        "description": "Swiggy dinner",
    }
    return TransactionIn(**{**values, **changes})


def row_values(book: Book, **changes: Any) -> dict[str, Any]:
    """A complete row for the repository, as a bank import or an earlier entry would have saved it."""
    values: dict[str, Any] = {
        "user_id": book.user_id,
        "category_id": book.categories["Food"],
        "type": "expense",
        "txn_date": LAST_MONTH,
        "description": "Swiggy dinner",
        "merchant_key": "SWIGGY",
        "original_amount": Decimal("499.00"),
        "original_currency": "INR",
        "fx_rate": Decimal(1),
        "fx_rate_date": LAST_MONTH,
        "base_amount": Decimal("499.00"),
        "source": "manual",
        "fingerprint": bytes(32),
    }
    return {**values, **changes}


async def saved(session: AsyncSession, transaction_id: uuid.UUID) -> dict[str, Any] | None:
    """The row as it is in the database now, read around the ORM."""
    query = text("SELECT * FROM money.transactions WHERE id = :id")
    row = (await session.execute(query, {"id": transaction_id})).mappings().first()
    return dict(row) if row else None


async def data_version(session: AsyncSession, book: Book) -> int:
    version = await session.scalar(select(DataVersion.version).where(DataVersion.user_id == book.user_id))
    assert version is not None
    return version


async def events(session: AsyncSession, book: Book) -> list[Outbox]:
    query = select(Outbox).where(Outbox.msg_key == str(book.user_id)).order_by(Outbox.id)
    return list(await session.scalars(query))


def event_data(book: Book, *pairs: tuple[str, str]) -> dict[str, Any]:
    wanted = sorted([str(book.categories[name]), month] for name, month in pairs)
    return {"user_id": str(book.user_id), "source": "manual", "pairs": wanted}


def expected_fingerprint(book: Book, **changes: Any) -> bytes:
    values: dict[str, Any] = {
        "user_id": book.user_id,
        "txn_date": LAST_MONTH,
        "amount": Decimal("499.00"),
        "currency": "INR",
        "direction": "out",
        "merchant_key": "SWIGGY",
    }
    return fingerprint(**{**values, **changes})


def refused_field(error: ProblemError) -> str:
    assert error.status == 422
    return str(error.extra["errors"][0]["loc"][-1])


# --- step 2: the repository ------------------------------------------------------------------------------


async def test_repository_insert_returns_the_saved_row(session: AsyncSession, book: Book) -> None:
    row = await repository.insert_transaction(session, row_values(book))
    assert isinstance(row, Transaction)
    assert (row.row_version, row.status) == (1, "posted")  # filled in by the database
    in_db = await saved(session, row.id)
    assert in_db is not None and in_db["description"] == "Swiggy dinner"


async def test_repository_read_finds_the_row(session: AsyncSession, book: Book) -> None:
    row = await repository.insert_transaction(session, row_values(book))
    found = await repository.read_transaction(session, row.id)
    assert found is not None and found.id == row.id


async def test_repository_read_gives_none_for_an_unknown_id(session: AsyncSession) -> None:
    assert await repository.read_transaction(session, uuid.uuid7()) is None


# --- step 3: create --------------------------------------------------------------------------------------


async def test_create_saves_every_column(session: AsyncSession, book: Book) -> None:
    row = await service.create(session, book.user_id, entry(book))
    in_db = await saved(session, row.id)
    assert in_db is not None
    expected = {
        "user_id": book.user_id,
        "category_id": book.categories["Food"],
        "type": "expense",
        "txn_date": LAST_MONTH,
        "description": "Swiggy dinner",
        "merchant_key": "SWIGGY",
        "original_amount": Decimal("499.00"),
        "original_currency": "INR",
        "fx_rate": Decimal(1),
        "fx_rate_date": LAST_MONTH,
        "base_amount": Decimal("499.00"),
        "status": "posted",
        "source": "manual",
        "import_job_id": None,
        "fingerprint": expected_fingerprint(book),
        "row_version": 1,
    }
    assert {name: in_db[name] for name in expected} == expected


async def test_create_announces_the_change_once(session: AsyncSession, book: Book) -> None:
    before = await data_version(session, book)
    await service.create(session, book.user_id, entry(book))
    [event] = await events(session, book)
    assert event.topic == "transactions.changed"
    assert event.payload == event_data(book, ("Food", "2026-11-01"))
    assert await data_version(session, book) == before + 1


async def test_create_refuses_a_future_date(session: AsyncSession, book: Book) -> None:
    before = await data_version(session, book)
    with pytest.raises(ProblemError) as caught:
        await service.create(session, book.user_id, entry(book, txn_date=date.today() + timedelta(days=2)))
    assert refused_field(caught.value) == "txn_date"
    assert await events(session, book) == [] and await data_version(session, book) == before


async def test_create_uses_the_users_own_today(maker: Maker) -> None:
    """These two time zones are 26 hours apart, so they never have the same date."""
    query = text("SELECT (now() AT TIME ZONE 'Pacific/Kiritimati')::date")
    with new_book(timezone="Pacific/Kiritimati") as early, new_book(timezone="Etc/GMT+12") as late:
        async with rolled_back(maker, Actor(early.user_id)) as s:
            today = await s.scalar(query)
            await service.create(s, early.user_id, entry(early, txn_date=today))  # already today there
        async with rolled_back(maker, Actor(late.user_id)) as s:
            with pytest.raises(ProblemError) as caught:
                await service.create(s, late.user_id, entry(late, txn_date=today))  # still tomorrow there
            assert refused_field(caught.value) == "txn_date"


@pytest.mark.parametrize(
    ("txn_type", "category"), [("income", "Food"), ("transfer", "Uncategorised"), ("expense", "Old")]
)
async def test_create_refuses_a_wrong_or_archived_category(
    session: AsyncSession, book: Book, txn_type: str, category: str
) -> None:
    with pytest.raises(ProblemError) as caught:
        await service.create(session, book.user_id, entry(book, category, type=txn_type))
    assert refused_field(caught.value) == "category_id"


async def test_create_refuses_another_users_category(
    session: AsyncSession, book: Book, other_book: Book
) -> None:
    with pytest.raises(ProblemError) as caught:
        await service.create(session, book.user_id, entry(other_book))
    assert refused_field(caught.value) == "category_id"


async def test_create_follows_a_merged_category(session: AsyncSession, book: Book) -> None:
    row = await service.create(session, book.user_id, entry(book, "Clothes"))
    assert row.category_id == book.categories["Shopping"]
    [event] = await events(session, book)
    assert event.payload == event_data(book, ("Shopping", "2026-11-01"))


async def test_create_in_yen_has_no_decimals(maker: Maker) -> None:
    with new_book(currency="JPY") as yen:
        async with rolled_back(maker, Actor(yen.user_id)) as s:
            row = await service.create(s, yen.user_id, entry(yen, original_amount=Decimal(1200)))
            assert (row.original_currency, row.base_amount) == ("JPY", Decimal(1200))
            with pytest.raises(ProblemError) as caught:
                await service.create(s, yen.user_id, entry(yen, original_amount=Decimal("10.50")))
            assert refused_field(caught.value) == "original_amount"


# --- step 4: update --------------------------------------------------------------------------------------


async def existing(session: AsyncSession, book: Book, **changes: Any) -> Transaction:
    """A row saved earlier, without an event, so each test sees only its own events."""
    values = {"fingerprint": expected_fingerprint(book), **changes}
    row = (
        await session.scalars(
            text(
                "INSERT INTO money.transactions (user_id, category_id, type, txn_date, description,"
                " merchant_key, original_amount, original_currency, fx_rate, fx_rate_date, base_amount,"
                " source, import_job_id, fingerprint, updated_at) VALUES (:user_id, :category_id, :type,"
                " :txn_date, :description, :merchant_key, :original_amount, :original_currency, :fx_rate,"
                " :fx_rate_date, :base_amount, :source, :import_job_id, :fingerprint, '2026-01-01')"
                " RETURNING id"
            ),
            {"import_job_id": None, **row_values(book, **values)},
        )
    ).one()
    found = await session.scalar(select(Transaction).where(Transaction.id == row))
    assert found is not None
    return found


async def test_update_changes_only_the_sent_fields(session: AsyncSession, book: Book) -> None:
    old = await existing(session, book)
    patch = TransactionPatch(original_amount=Decimal("650.50"))
    row = await service.update(session, book.user_id, old.id, 1, patch)
    in_db = await saved(session, old.id)
    assert in_db is not None
    assert (in_db["original_amount"], in_db["base_amount"]) == (Decimal("650.50"), Decimal("650.50"))
    assert (in_db["description"], in_db["txn_date"], in_db["type"]) == (
        "Swiggy dinner",
        LAST_MONTH,
        "expense",
    )
    assert in_db["fingerprint"] == expected_fingerprint(book, amount=Decimal("650.50"))
    assert in_db["updated_at"] == in_db["created_at"]  # both now: `existing` had set it to January
    assert (row.original_amount, row.row_version, in_db["row_version"]) == (Decimal("650.50"), 2, 2)


async def test_update_works_out_the_computed_columns_again(session: AsyncSession, book: Book) -> None:
    old = await existing(session, book)
    patch = TransactionPatch(description="UPI/ZOMATO/4031XXXX/Payment", txn_date=MONTH_BEFORE)
    await service.update(session, book.user_id, old.id, 1, patch)
    in_db = await saved(session, old.id)
    assert in_db is not None
    assert (in_db["merchant_key"], in_db["fx_rate_date"]) == ("ZOMATO", MONTH_BEFORE)
    assert in_db["fingerprint"] == expected_fingerprint(book, merchant_key="ZOMATO", txn_date=MONTH_BEFORE)


async def test_update_announces_the_old_and_the_new_pair(session: AsyncSession, book: Book) -> None:
    old = await existing(session, book)
    before = await data_version(session, book)
    patch = TransactionPatch(category_id=book.categories["Shopping"], txn_date=MONTH_BEFORE)
    await service.update(session, book.user_id, old.id, 1, patch)
    [event] = await events(session, book)
    assert event.payload == event_data(book, ("Food", "2026-11-01"), ("Shopping", "2026-10-01"))
    assert await data_version(session, book) == before + 1


async def test_update_in_the_same_category_and_month_has_one_pair(session: AsyncSession, book: Book) -> None:
    old = await existing(session, book)
    await service.update(session, book.user_id, old.id, 1, TransactionPatch(description="Lunch"))
    [event] = await events(session, book)
    assert event.payload == event_data(book, ("Food", "2026-11-01"))


async def test_update_with_an_old_version_is_412(session: AsyncSession, book: Book) -> None:
    old = await existing(session, book)
    with pytest.raises(ProblemError) as caught:
        await service.update(session, book.user_id, old.id, 7, TransactionPatch(description="Second tab"))
    assert (caught.value.status, caught.value.type_) == (412, ProblemType.VERSION_CONFLICT)
    assert await events(session, book) == []


async def test_update_of_an_unknown_row_is_404(session: AsyncSession, book: Book) -> None:
    with pytest.raises(ProblemError) as caught:
        await service.update(session, book.user_id, uuid.uuid7(), 1, TransactionPatch(description="x"))
    assert caught.value.status == 404


async def test_update_refuses_a_future_date(session: AsyncSession, book: Book) -> None:
    old = await existing(session, book)
    patch = TransactionPatch(txn_date=date.today() + timedelta(days=2))
    with pytest.raises(ProblemError) as caught:
        await service.update(session, book.user_id, old.id, 1, patch)
    assert refused_field(caught.value) == "txn_date"


async def test_update_refuses_a_type_that_no_longer_fits(session: AsyncSession, book: Book) -> None:
    old = await existing(session, book)  # in Food
    with pytest.raises(ProblemError) as caught:
        await service.update(session, book.user_id, old.id, 1, TransactionPatch(type="income"))
    assert refused_field(caught.value) == "category_id"


async def test_update_keeps_the_archived_category_it_has(session: AsyncSession, book: Book) -> None:
    in_old = await existing(session, book, category_id=book.categories["Old"])
    row = await service.update(session, book.user_id, in_old.id, 1, TransactionPatch(description="Fixed"))
    assert (row.category_id, row.description) == (book.categories["Old"], "Fixed")


async def test_update_refuses_to_move_into_an_archived_category(session: AsyncSession, book: Book) -> None:
    old = await existing(session, book)
    with pytest.raises(ProblemError) as caught:
        await service.update(
            session, book.user_id, old.id, 1, TransactionPatch(category_id=book.categories["Old"])
        )
    assert refused_field(caught.value) == "category_id"


async def test_update_keeps_the_fingerprint_of_an_imported_row(session: AsyncSession, book: Book) -> None:
    job = uuid.uuid7()
    await session.execute(
        text(
            "INSERT INTO money.import_jobs (id, user_id, file_name, file_sha256, storage_key)"
            " VALUES (:id, :uid, 'a.csv', :sha, 'users/x/imports/a.csv')"
        ),
        {"id": job, "uid": book.user_id, "sha": bytes(32)},
    )
    frozen = expected_fingerprint(book)
    old = await existing(session, book, source="import", import_job_id=job)
    patch = TransactionPatch(description="Zomato", original_amount=Decimal(100))
    await service.update(session, book.user_id, old.id, 1, patch)
    in_db = await saved(session, old.id)
    assert in_db is not None
    assert (in_db["fingerprint"], in_db["merchant_key"], in_db["source"]) == (frozen, "ZOMATO", "import")


# --- step 5: delete --------------------------------------------------------------------------------------


async def test_delete_removes_the_row_and_announces_it(session: AsyncSession, book: Book) -> None:
    old = await existing(session, book)
    before = await data_version(session, book)
    await service.delete(session, book.user_id, old.id, 1)
    assert await saved(session, old.id) is None
    [event] = await events(session, book)
    assert event.payload == event_data(book, ("Food", "2026-11-01"))
    assert await data_version(session, book) == before + 1


async def test_delete_remembers_the_fingerprint(session: AsyncSession, book: Book) -> None:
    old = await existing(session, book)
    await service.delete(session, book.user_id, old.id, 1)
    kept = list(await session.scalars(select(DeletedFingerprint.fingerprint)))
    assert kept == [expected_fingerprint(book)]


async def test_delete_of_a_second_identical_row_is_fine(session: AsyncSession, book: Book) -> None:
    old = await existing(session, book)
    await repository.remember_deleted(session, book.user_id, old.fingerprint)  # from an earlier delete
    await service.delete(session, book.user_id, old.id, 1)
    assert len(list(await session.scalars(select(DeletedFingerprint.fingerprint)))) == 1


async def test_delete_with_an_old_version_is_412(session: AsyncSession, book: Book) -> None:
    old = await existing(session, book)
    with pytest.raises(ProblemError) as caught:
        await service.delete(session, book.user_id, old.id, 7)
    assert caught.value.status == 412
    assert await saved(session, old.id) is not None and await events(session, book) == []


async def test_delete_of_an_unknown_row_is_404(session: AsyncSession, book: Book) -> None:
    with pytest.raises(ProblemError) as caught:
        await service.delete(session, book.user_id, uuid.uuid7(), 1)
    assert caught.value.status == 404
