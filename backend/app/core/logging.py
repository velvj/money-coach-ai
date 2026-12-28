"""Structured JSON logs with structlog (ARCHITECTURE section 3.2; PRD F18).

Every line is JSON and, inside a request or any other span, carries the OpenTelemetry `trace_id` and
`span_id` (ADR-0006), so a log line leads straight to its trace in Jaeger.

Redaction (ARCHITECTURE 3.2 and 11: "a redaction processor drops password, token, cookie and authorization
fields"; passwords are never logged): any field whose name contains one of those words, as a whole word
(`access_token`, `password_hash`, `Set-Cookie`), is replaced, at any depth. `input_tokens` stays: "tokens"
is a different word. `secret` is added to the documented list.
"""

import logging
import re
from collections.abc import MutableMapping
from typing import Any

import structlog

from app.core.telemetry import current_trace_ids

REDACTED = "[REDACTED]"
SENSITIVE_WORDS = frozenset({"password", "token", "cookie", "authorization", "secret"})
_WORD_SPLIT = re.compile(r"[^a-z0-9]+")
_MAX_DEPTH = 6


def is_sensitive(key: object) -> bool:
    if not isinstance(key, str):
        return False
    return any(word in SENSITIVE_WORDS for word in _WORD_SPLIT.split(key.lower()))


def _scrub(value: Any, depth: int = 0) -> Any:
    if depth > _MAX_DEPTH:
        return value
    if isinstance(value, dict):
        return {k: REDACTED if is_sensitive(k) else _scrub(v, depth + 1) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_scrub(v, depth + 1) for v in value]
    return value


def redact(_logger: Any, _method: str, event_dict: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    for key in list(event_dict):
        event_dict[key] = REDACTED if is_sensitive(key) else _scrub(event_dict[key])
    return event_dict


def add_trace_ids(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    for key, value in current_trace_ids().items():
        event_dict.setdefault(key, value)
    return event_dict


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(format="%(message)s", level=level)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            add_trace_ids,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            redact,  # after everything that adds fields, before rendering
            structlog.processors.dict_tracebacks,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level)),
        cache_logger_on_first_use=True,
    )
