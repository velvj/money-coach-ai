"""The specification for the OWNER'S hand-written router (Brick 2.2, step 6), and the PRD F5 rules
through HTTP (ARCHITECTURE 8 and 13): 201, 204, 401, 404 for another user's row, 409 before onboarding,
412, 422, 428.

    uv run pytest tests/api/test_transactions.py -v
"""

import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi import APIRouter, FastAPI
from httpx import ASGITransport, AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import get_sessionmaker
from app.core.errors import PROBLEM_JSON, install_error_handlers
from app.core.redis import get_redis
from app.core.request_id import install_request_id
from app.core.tokens import create_access_token
from app.main import app as real_app
from app.modules.transactions.router import router
from tests.db.conftest import Book, connect, new_book

URL = "/api/v1/transactions"


@pytest.fixture
def app(maker: async_sessionmaker[AsyncSession], redis: Redis) -> FastAPI:
    application = FastAPI(telemetry={"tracing": False, "metrics": False, "logs": False})
    install_error_handlers(application)
    install_request_id(application)
    api = APIRouter(prefix="/api/v1")
    api.include_router(router)
    application.include_router(api)
    application.dependency_overrides[get_sessionmaker] = lambda: maker
    application.dependency_overrides[get_redis] = lambda: redis
    return application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def book() -> Iterator[Book]:
    with new_book() as made:
        yield made


@pytest.fixture
def other_book() -> Iterator[Book]:
    with new_book() as made:
        yield made


def login(book: Book, **headers: str) -> dict[str, str]:
    token = create_access_token(book.user_id, "user")
    return {"Authorization": f"Bearer {token}", **headers}


def body(book: Book, **changes: Any) -> dict[str, Any]:
    return {
        "type": "expense",
        "category_id": str(book.categories["Food"]),
        "txn_date": "2026-11-20",
        "original_amount": "499.00",
        "description": "Swiggy dinner",
        **changes,
    }


async def add(client: AsyncClient, book: Book, **changes: Any) -> dict[str, Any]:
    r = await client.post(URL, json=body(book, **changes), headers=login(book))
    assert r.status_code == 201, r.text
    row: dict[str, Any] = r.json()
    return row


def saved_rows(book: Book) -> int:
    with connect("mc_owner") as conn:
        found = conn.execute("SELECT count(*) FROM money.transactions WHERE user_id = %s", (book.user_id,))
        return int(found.fetchone()[0])  # type: ignore[index]


def outbox_rows(book: Book) -> int:
    with connect("mc_owner") as conn:
        found = conn.execute("SELECT count(*) FROM ops.outbox WHERE msg_key = %s", (str(book.user_id),))
        return int(found.fetchone()[0])  # type: ignore[index]


def assert_problem(r: Response, status: int, type_: str = "about:blank") -> None:
    assert r.status_code == status, r.text
    assert r.headers["content-type"] == PROBLEM_JSON
    assert r.json()["type"] == type_


# --- POST ------------------------------------------------------------------------------------------------


async def test_create_answers_201_with_the_whole_row(client: AsyncClient, book: Book) -> None:
    row = await add(client, book)
    assert row == {
        "id": row["id"],
        "txn_date": "2026-11-20",
        "description": "Swiggy dinner",
        "merchant_key": "SWIGGY",
        "type": "expense",
        "category_id": str(book.categories["Food"]),
        "original_amount": "499.00",
        "original_currency": "INR",
        "fx_rate": "1.00000000",
        "fx_rate_date": "2026-11-20",
        "base_amount": "499.00",
        "status": "posted",
        "source": "manual",
        "custom_fields": {},
        "row_version": 1,
    }
    assert (saved_rows(book), outbox_rows(book)) == (1, 1)  # really committed


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("original_amount", "0"),
        ("original_amount", "10.555"),
        ("txn_date", (date.today() + timedelta(days=2)).isoformat()),
        ("category_id", str(uuid.uuid4())),
        ("description", "x" * 501),
    ],
)
async def test_create_answers_422_and_saves_nothing(
    client: AsyncClient, book: Book, field: str, value: str
) -> None:
    r = await client.post(URL, json=body(book, **{field: value}), headers=login(book))
    assert_problem(r, 422)
    assert r.json()["errors"][0]["loc"] == ["body", field]
    assert (saved_rows(book), outbox_rows(book)) == (0, 0)


async def test_create_needs_a_login_and_onboarding(client: AsyncClient, book: Book) -> None:
    assert_problem(await client.post(URL, json=body(book)), 401)
    with connect("mc_owner") as conn:
        conn.execute("UPDATE auth.users SET onboarded_at = NULL WHERE id = %s", (book.user_id,))
    r = await client.post(URL, json=body(book), headers=login(book))
    assert_problem(r, 409, "/problems/onboarding-required")


# --- PATCH -----------------------------------------------------------------------------------------------


async def test_edit_answers_the_new_row(client: AsyncClient, book: Book) -> None:
    row = await add(client, book)
    headers = login(book, **{"If-Match": '"1"'})
    r = await client.patch(f"{URL}/{row['id']}", json={"original_amount": "650.50"}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json() == {**row, "original_amount": "650.50", "base_amount": "650.50", "row_version": 2}
    assert outbox_rows(book) == 2


async def test_edit_with_an_old_version_is_412(client: AsyncClient, book: Book) -> None:
    row = await add(client, book)
    headers = login(book, **{"If-Match": '"1"'})
    assert (await client.patch(f"{URL}/{row['id']}", json={"type": "refund"}, headers=headers)).is_success
    r = await client.patch(f"{URL}/{row['id']}", json={"type": "expense"}, headers=headers)
    assert_problem(r, 412, "/problems/version-conflict")
    assert outbox_rows(book) == 2


# --- DELETE ----------------------------------------------------------------------------------------------


async def test_delete_answers_204_then_404(client: AsyncClient, book: Book) -> None:
    row = await add(client, book)
    headers = login(book, **{"If-Match": '"1"'})
    r = await client.delete(f"{URL}/{row['id']}", headers=headers)
    assert (r.status_code, r.content) == (204, b"")
    assert (saved_rows(book), outbox_rows(book)) == (0, 2)
    assert_problem(await client.delete(f"{URL}/{row['id']}", headers=headers), 404)


# --- both ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
async def test_missing_if_match_is_428(client: AsyncClient, book: Book, method: str) -> None:
    row = await add(client, book)
    json = {"description": "x"} if method == "PATCH" else None
    r = await client.request(method, f"{URL}/{row['id']}", json=json, headers=login(book))
    assert_problem(r, 428, "/problems/precondition-required")
    assert (saved_rows(book), outbox_rows(book)) == (1, 1)


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
async def test_another_users_row_is_404(
    client: AsyncClient, book: Book, other_book: Book, method: str
) -> None:
    row = await add(client, book)
    json = {"description": "mine now"} if method == "PATCH" else None
    headers = login(other_book, **{"If-Match": '"1"'})
    assert_problem(await client.request(method, f"{URL}/{row['id']}", json=json, headers=headers), 404)
    assert (saved_rows(book), outbox_rows(book), outbox_rows(other_book)) == (1, 1, 0)


def test_the_real_app_has_the_endpoints() -> None:
    """Fails until the router is added in app/main.py."""
    paths = real_app.openapi()["paths"]
    assert "post" in paths[URL]
    assert {"patch", "delete"} <= set(paths[f"{URL}/{{transaction_id}}"])
