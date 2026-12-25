"""Shared test setup.

Tracing is off unless a test turns it on for itself (OTEL_ENABLED below).

psycopg's async mode cannot run on Windows' default ProactorEventLoop, so async tests on Windows get a
SelectorEventLoop (psycopg docs, "Asynchronous operations"). The containers and CI run Linux and use the
default loop. pytest-asyncio 1.x picks the loop through this hook (the `event_loop_policy` fixture is
deprecated there).
"""

import asyncio
import os
import sys
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest

# No global tracer during tests: importing app.main must not instrument psycopg/redis for the whole run.
# Telemetry tests build their own provider with an in-memory exporter (tests/unit/test_telemetry.py).
os.environ.setdefault("OTEL_ENABLED", "false")

# Throwaway Ed25519 keys for this test run (ADR-0008), so tests never read or need the real keys/ folder.
_TEST_KEYS = Path(tempfile.mkdtemp(prefix="moneycoach-test-keys-"))
os.environ["KEYS_DIR"] = str(_TEST_KEYS)
from app.core.security import generate_keys  # noqa: E402 - after KEYS_DIR is set

generate_keys(_TEST_KEYS)


def pytest_asyncio_loop_factories(
    config: pytest.Config, item: pytest.Item
) -> Mapping[str, Callable[[], asyncio.AbstractEventLoop]]:
    if sys.platform == "win32":
        return {"selector": asyncio.SelectorEventLoop}
    return {"default": asyncio.new_event_loop}
