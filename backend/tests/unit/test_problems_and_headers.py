"""RFC 9457 problem answers, If-Match parsing, idempotency keys and CloudEvents headers (Brick 1.2)."""

from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.concurrency import etag, parse_if_match
from app.core.errors import PROBLEM_JSON, ProblemError, ProblemType, install_error_handlers
from app.core.idempotency import fingerprint, require_key
from app.events.cloudevents import TOPICS, ce_headers, ce_type

# --- problem types ---------------------------------------------------------------------------------


def test_documented_problem_types_exist() -> None:
    # the four named in ARCHITECTURE 8 / PRD; the client switches on them
    for name in ("account-disabled", "onboarding-required", "possible-duplicate", "reply-in-progress"):
        assert ProblemType(name).uri == f"/problems/{name}"


@pytest.fixture
def client() -> AsyncClient:
    app = FastAPI()
    install_error_handlers(app)

    @app.get("/disabled")
    async def disabled() -> None:
        raise ProblemError(403, ProblemType.ACCOUNT_DISABLED, "This account is disabled.")

    @app.get("/busy")
    async def busy() -> None:
        raise ProblemError(503, ProblemType.DATABASE_BUSY, "busy", headers={"Retry-After": "1"})

    @app.get("/dup")
    async def dup() -> None:
        raise ProblemError(409, ProblemType.POSSIBLE_DUPLICATE, "Looks like a duplicate.", match_id="abc")

    @app.get("/plain")
    async def plain() -> None:
        raise ProblemError(404, detail="Not found.")

    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_problem_error_renders_rfc9457(client: AsyncClient) -> None:
    r = await client.get("/disabled")
    assert r.status_code == 403
    assert r.headers["content-type"] == PROBLEM_JSON
    body = r.json()
    assert body["type"] == "/problems/account-disabled"
    assert body["title"] == "Forbidden"
    assert body["status"] == 403
    assert body["instance"] == "/disabled"
    assert body["detail"] == "This account is disabled."
    assert "request_id" in body


async def test_problem_headers_and_extension_members(client: AsyncClient) -> None:
    r = await client.get("/busy")
    assert r.status_code == 503 and r.headers["retry-after"] == "1"
    r = await client.get("/dup")
    assert r.json()["match_id"] == "abc"  # RFC 9457 3.2 extension member


async def test_untyped_problem_is_about_blank(client: AsyncClient) -> None:
    r = await client.get("/plain")
    assert r.json()["type"] == "about:blank"


# --- If-Match -------------------------------------------------------------------------------------


def test_etag_round_trip() -> None:
    assert etag(3) == '"3"'
    assert parse_if_match(etag(3)) == 3
    assert parse_if_match(' "12" ') == 12


@pytest.mark.parametrize("header", [None, "", "   ", "*"])
def test_missing_if_match_is_428(header: str | None) -> None:
    with pytest.raises(ProblemError) as caught:
        parse_if_match(header)
    assert caught.value.status == 428 and caught.value.type_ is ProblemType.PRECONDITION_REQUIRED


@pytest.mark.parametrize("header", ['W/"3"', "3", '"0"', '"-1"', '"abc"', '"3", "4"', '"' + "9" * 30 + '"'])
def test_unusable_if_match_is_412(header: str) -> None:
    with pytest.raises(ProblemError) as caught:
        parse_if_match(header)
    assert caught.value.status == 412 and caught.value.type_ is ProblemType.VERSION_CONFLICT


# --- Idempotency-Key ------------------------------------------------------------------------------


def test_missing_idempotency_key_is_400_typed() -> None:
    with pytest.raises(ProblemError) as caught:
        require_key(None)
    assert caught.value.status == 400 and caught.value.type_ is ProblemType.IDEMPOTENCY_KEY_MISSING


@pytest.mark.parametrize("key", ["short", "has space here", "a:b:c:d:e:f", "x" * 129])
def test_malformed_idempotency_key_is_400(key: str) -> None:
    with pytest.raises(ProblemError) as caught:
        require_key(key)
    assert caught.value.status == 400


def test_uuid_key_is_accepted() -> None:
    assert require_key("0190a000-0000-7000-8000-000000000000")


def test_fingerprint_is_length_prefixed() -> None:
    assert fingerprint("ab", "c") != fingerprint("a", "bc")
    assert fingerprint("POST", b"/x") == fingerprint("POST", "/x")


# --- CloudEvents headers (ADR-0007) ---------------------------------------------------------------


def test_ce_headers() -> None:
    when = datetime(2026, 12, 24, tzinfo=UTC)
    h = ce_headers("transactions.changed", "user-1", "api", when)
    assert h == {
        "ce_specversion": "1.0",
        "ce_source": "/moneycoach/api",
        "ce_type": "moneycoach.transactions.changed.v1",
        "ce_time": "2026-12-24T00:00:00+00:00",
        "ce_subject": "user-1",
        "ce_dataschema": "/schemas/transactions.changed.v1.json",
    }
    assert "ce_id" not in h  # the relay adds the outbox row ID


def test_topics_match_architecture_6() -> None:
    assert TOPICS == {
        "transactions.import_requested",
        "transactions.recategorise_requested",
        "transactions.changed",
        "exports.requested",
        "documents.uploaded",
    }
    assert ce_type("exports.requested") == "moneycoach.exports.requested.v1"
    with pytest.raises(ValueError, match="unknown topic"):
        ce_headers("transactions.deleted", "u", "api")
