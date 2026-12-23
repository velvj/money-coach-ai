# ADR-0004: aiokafka as the Kafka client, confirmed by a day-1 compatibility test

- Status: Accepted (2026-12-15), conditional on the day-1 smoke test passing
- Date: 2026-12-15
- Deciders: project owner

## Context and problem statement
The backend is async and needs per-message Kafka headers (CloudEvents `ce_` attributes, ADR-0007, and W3C `traceparent`, ADR-0006). The broker is Apache Kafka 4.4.0. Kafka 4.0 removed old client protocol versions (KIP-896). Neither candidate client states Kafka 4 support in its release notes.

## Decision drivers
- Native asyncio
- Per-message headers on produce
- Works with a Kafka 4.4 broker
- Small, understandable code

## Options considered

### Option A: aiokafka 0.15.0
| Dimension | Assessment |
|---|---|
| Complexity | Low: pure asyncio API |
| Cost (₹ / hours / RAM) | ₹0 / 0 h / small |
| Scalability | Fine for Phase 1 |
| Team familiarity | New, simple |
| Interview value | Good |
- Good, because 0.13.0 added "Resolve API versions at connection with brokers" ([CHANGES](https://github.com/aio-libs/aiokafka/blob/master/CHANGES.rst)), the fix for KIP-896. A contributor wrote on 2026-03-02 that it "should work fine with Kafka 4.x" ([issue #1085](https://github.com/aio-libs/aiokafka/issues/1085)).
- Bad, because issue #1085 is still open, and an open issue (#1172) reports an error with Kafka 4 Eligible Leader Replicas enabled. Support is not confirmed by a release note.

### Option B: confluent-kafka 2.16.2 (AIOProducer / AIOConsumer)
| Dimension | Assessment |
|---|---|
| Complexity | Medium: librdkafka configuration |
| Cost (₹ / hours / RAM) | ₹0 / +1 h / small |
| Scalability | High |
| Team familiarity | New |
| Interview value | Good |
- Good, because it is backed by Confluent, and the async classes are no longer experimental since 2.13.0 ([CHANGELOG](https://github.com/confluentinc/confluent-kafka-python/blob/master/CHANGELOG.md)).
- Bad, because the changelog says "Per-message headers are not supported in the current batched async produce path" (2.12.0), and `ce_` headers and `traceparent` need per-message headers. Kafka 4 support is not stated either.

## Trade-off analysis
Headers are a hard need, which favours aiokafka. Its Kafka 4 risk is testable in 30 minutes, so the risk can be removed with evidence instead of argued.

## Decision
We will use aiokafka 0.15.0, confirmed by a day-1 smoke test against `apache/kafka-native:4.4.0`: create topics, produce with headers, consume in a consumer group, commit, restart, resume. If it fails, switch to confluent-kafka behind the same `EventBus` interface, using a produce path that keeps per-message headers (the non-batched producer). If that is not possible, switch to CloudEvents **structured mode** (attributes and `traceparent` inside the JSON value).

## Consequences
- Easier: idiomatic async code.
- Harder: tracking the open Kafka 4 issues.
- Neutral: `EventBus` hides the client.
- Revisit when: the smoke test fails, or aiokafka issues block us.

## Confirmation
The smoke test passes locally on day 1, and in the CI integration job that runs Kafka as a GitHub Actions service container (ARCHITECTURE section 13).

## Action items
- [ ] Write the smoke test in F1
- [x] Owner accepted (2026-12-15)
