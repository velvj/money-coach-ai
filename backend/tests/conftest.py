"""Shared test setup.

psycopg's async mode cannot run on Windows' default ProactorEventLoop, so async tests on Windows get a
SelectorEventLoop (psycopg docs, "Asynchronous operations"). The containers and CI run Linux and use the
default loop. pytest-asyncio 1.x picks the loop through this hook (the `event_loop_policy` fixture is
deprecated there).
"""

import asyncio
import sys
from collections.abc import Callable, Mapping

import pytest


def pytest_asyncio_loop_factories(
    config: pytest.Config, item: pytest.Item
) -> Mapping[str, Callable[[], asyncio.AbstractEventLoop]]:
    if sys.platform == "win32":
        return {"selector": asyncio.SelectorEventLoop}
    return {"default": asyncio.new_event_loop}
