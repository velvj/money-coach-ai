"""CloudEvents 1.0 attributes for Kafka binary mode (ADR-0007; ARCHITECTURE 6).

The event data is the Kafka value; the attributes travel as `ce_` headers. They are saved in
`ops.outbox.headers` at write time. `ce_id` is the outbox row ID, which exists only after the insert, so the
relay adds it when it publishes. Brick 3.2 stores W3C `traceparent` beside them (ADR-0006).
"""

from datetime import UTC, datetime
from typing import Literal, get_args

SPECVERSION = "1.0"

# ARCHITECTURE 6: every topic a producer may write (the `.dlq` topics are written by consumers, not here)
type Topic = Literal[
    "transactions.import_requested",
    "transactions.recategorise_requested",
    "transactions.changed",
    "exports.requested",
    "documents.uploaded",
]
TOPICS: frozenset[str] = frozenset(get_args(Topic.__value__))

# The process that wrote the event; ADR-0007 gives `/moneycoach/api` as the example
type Producer = Literal["api", "worker", "mcp"]


def ce_type(topic: str) -> str:
    return f"moneycoach.{topic}.v1"


def ce_headers(topic: str, subject: str, producer: Producer, time: datetime | None = None) -> dict[str, str]:
    """All CloudEvents attributes except `ce_id`. `ce_subject` follows the Kafka key (ARCHITECTURE 6)."""
    if topic not in TOPICS:
        raise ValueError(f"unknown topic {topic!r}")
    return {
        "ce_specversion": SPECVERSION,
        "ce_source": f"/moneycoach/{producer}",
        "ce_type": ce_type(topic),
        "ce_time": (time or datetime.now(UTC)).isoformat(),
        "ce_subject": subject,
        "ce_dataschema": f"/schemas/{topic}.v1.json",
    }
