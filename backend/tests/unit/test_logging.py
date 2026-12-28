"""Log redaction and trace IDs in log lines (ARCHITECTURE 3.2 and 11; ADR-0006)."""

import pytest
from opentelemetry.sdk.trace import TracerProvider

from app.core.logging import REDACTED, add_trace_ids, is_sensitive, redact


@pytest.mark.parametrize(
    "key",
    ["password", "new_password", "password_hash", "token", "access_token", "refresh-token", "Cookie",
     "Set-Cookie", "authorization", "Authorization", "client_secret"],
)  # fmt: skip
def test_sensitive_names(key: str) -> None:
    assert is_sensitive(key)


@pytest.mark.parametrize("key", ["input_tokens", "tokens_used", "email_domain", "event", "user_id", 3])
def test_ordinary_names_are_kept(key: object) -> None:
    assert not is_sensitive(key)


def test_redact_reaches_nested_values() -> None:
    event = {
        "event": "auth.login",
        "password": "hunter2",
        "headers": {"Authorization": "Bearer abc", "accept": "json"},
        "attempts": [{"token": "t1", "ok": False}],
        "input_tokens": 120,
    }
    out = redact(None, "info", event)
    assert out == {
        "event": "auth.login",
        "password": REDACTED,
        "headers": {"Authorization": REDACTED, "accept": "json"},
        "attempts": [{"token": REDACTED, "ok": False}],
        "input_tokens": 120,
    }


def test_trace_ids_added_inside_a_span_only() -> None:
    assert add_trace_ids(None, "info", {"event": "x"}) == {"event": "x"}
    tracer = TracerProvider().get_tracer("test")
    with tracer.start_as_current_span("work") as span:
        out = add_trace_ids(None, "info", {"event": "x"})
    ctx = span.get_span_context()
    assert out["trace_id"] == format(ctx.trace_id, "032x")
    assert out["span_id"] == format(ctx.span_id, "016x")
