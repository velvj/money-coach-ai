"""Worker process: Kafka consumers, the outbox relay and schedulers arrive in M3 (ARCHITECTURE section 6).

F1: the process starts, logs, and touches a heartbeat file every few seconds. The Compose healthcheck
reads the file's age (ARCHITECTURE 12.2: "worker: a heartbeat file").
"""

import asyncio
import signal
import time
from pathlib import Path

import structlog

from app.core.logging import configure_logging
from app.core.settings import get_settings
from app.core.telemetry import setup_telemetry

HEARTBEAT = Path("/tmp/worker-heartbeat")  # noqa: S108 - inside the container only
INTERVAL_S = 5


async def run() -> None:
    configure_logging(get_settings().log_level)
    provider = setup_telemetry("worker")  # ADR-0006; consumer spans arrive with M3
    log = structlog.get_logger()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    log.info("worker.started")
    while not stop.is_set():
        await asyncio.to_thread(HEARTBEAT.write_text, str(time.time()))  # file I/O off the event loop
        try:
            await asyncio.wait_for(stop.wait(), timeout=INTERVAL_S)
        except TimeoutError:
            pass
    log.info("worker.stopped")
    if provider is not None:
        provider.shutdown()


def healthcheck(max_age_s: int = 30) -> int:
    """Exit 0 if the heartbeat is fresh. Used by `python -m worker.main healthcheck`."""
    try:
        age = time.time() - float(HEARTBEAT.read_text())
    except FileNotFoundError, ValueError:
        return 1
    return 0 if age < max_age_s else 1


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["healthcheck"]:
        raise SystemExit(healthcheck())
    asyncio.run(run())
