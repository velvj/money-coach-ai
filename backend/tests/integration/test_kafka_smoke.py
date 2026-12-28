"""ADR-0004 day-1 smoke test: aiokafka 0.15.0 against apache/kafka-native:4.4.0.

Steps from the ADR: create topics, produce with headers, consume in a consumer group, commit,
restart, resume. Consumer settings follow ARCHITECTURE section 6 (earliest, manual commit).

Run with the Kafka container up:  uv run pytest -m integration tests/integration/test_kafka_smoke.py
"""

import os
import uuid

import pytest
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from aiokafka.admin import AIOKafkaAdminClient, NewTopic

from app.core.readiness import ping_kafka
from app.core.settings import get_settings

pytestmark = pytest.mark.integration

BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
PARTITIONS = 3  # ARCHITECTURE section 6: 3 partitions per topic, replication factor 1


async def _consume(topic: str, group: str, expected: int) -> list[tuple[bytes, bytes, dict[str, bytes]]]:
    """Read `expected` messages in `group`, commit after processing, then stop (a 'restart' point)."""
    consumer = AIOKafkaConsumer(
        topic,
        bootstrap_servers=BOOTSTRAP,
        group_id=group,
        auto_offset_reset="earliest",  # aiokafka's default "latest" would skip earlier events
        enable_auto_commit=False,  # commit only after processing
    )
    await consumer.start()
    got: list[tuple[bytes, bytes, dict[str, bytes]]] = []
    try:
        while len(got) < expected:
            batch = await consumer.getmany(timeout_ms=10_000)
            if not batch:
                break
            for records in batch.values():
                for r in records:
                    assert r.key is not None and r.value is not None
                    got.append((r.key, r.value, dict(r.headers)))
        await consumer.commit()
    finally:
        await consumer.stop()
    return got


async def _produce(topic: str, start: int, count: int) -> None:
    producer = AIOKafkaProducer(bootstrap_servers=BOOTSTRAP, acks="all", enable_idempotence=True)
    await producer.start()
    try:
        for i in range(start, start + count):
            await producer.send_and_wait(
                topic,
                key=f"user-{i % 2}".encode(),
                value=f'{{"n": {i}}}'.encode(),
                headers=[
                    ("ce_id", str(i).encode()),
                    ("ce_type", b"moneycoach.smoke.v1"),
                    ("traceparent", b"00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"),
                ],
            )
    finally:
        await producer.stop()


async def test_aiokafka_with_kafka_4_4() -> None:
    topic = f"smoke.{uuid.uuid4().hex[:8]}"
    group = f"smoke-group-{uuid.uuid4().hex[:8]}"

    # 1. Create the topic explicitly (the worker creates all topics before consumers start).
    admin = AIOKafkaAdminClient(bootstrap_servers=BOOTSTRAP)
    await admin.start()
    try:
        await admin.create_topics([NewTopic(topic, num_partitions=PARTITIONS, replication_factor=1)])
        described = await admin.describe_topics([topic])
        assert len(described[0]["partitions"]) == PARTITIONS
    finally:
        await admin.close()

    # 2. Produce with per-message headers (CloudEvents binary mode + W3C traceparent need them).
    await _produce(topic, start=0, count=4)

    # 3. Consume in a consumer group and commit.
    first = await _consume(topic, group, expected=4)
    assert sorted(int(h["ce_id"]) for _, _, h in first) == [0, 1, 2, 3]
    assert all(h["ce_type"] == b"moneycoach.smoke.v1" for _, _, h in first)
    assert all(h["traceparent"].startswith(b"00-") for _, _, h in first)
    assert {k for k, _, _ in first} == {b"user-0", b"user-1"}

    # 4. Restart: the consumer above has stopped. Produce more, start a new consumer in the same group.
    await _produce(topic, start=4, count=2)

    # 5. Resume: only the new messages arrive, because the group's committed offsets were kept.
    resumed = await _consume(topic, group, expected=2)
    assert sorted(int(h["ce_id"]) for _, _, h in resumed) == [4, 5]


async def test_ready_check_reaches_the_broker() -> None:
    """The Kafka part of `GET /ready` (PRD F18) against the real broker."""
    assert await ping_kafka(get_settings().kafka_bootstrap)
