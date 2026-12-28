"""The schema the frontend hooks are generated from (ARCHITECTURE 9 `api/generated/`)."""

from collections import Counter

from app.main import app
from tasks import OPENAPI_FILE, openapi_text


def test_committed_schema_is_current() -> None:
    """If this fails: `uv run task openapi`, then `npm run codegen` in frontend/, and commit both."""
    assert OPENAPI_FILE.read_text(encoding="utf-8") == openapi_text()


def test_operation_ids_are_unique() -> None:
    ids = Counter(op["operationId"] for path in app.openapi()["paths"].values() for op in path.values())
    assert [name for name, n in ids.items() if n > 1] == []
