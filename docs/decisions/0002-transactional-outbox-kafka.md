# ADR-0002: Transactional outbox with a polling relay to Kafka

- Status: Accepted (PRD v1.2, MM5a, decided 2026-12-15)
- Date: 2026-12-15
- Deciders: project owner

## Context and problem statement
Saving data and publishing a Kafka event are two separate writes. If the process crashes between them, the event is lost: the data is saved but the dashboard cache never refreshes and budget alerts never fire (the dual-write problem).

## Decision drivers
- No lost events (PRD section 12)
- Simple enough for one developer to build and explain
- Works with at-least-once delivery and idempotent consumers

## Options considered

### Option A: Publish directly after commit
| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost (₹ / hours / RAM) | ₹0 / 0 h / none |
| Scalability | Fine |
| Team familiarity | High |
| Interview value | Low: fails the "what if it crashes?" question |
- Good, because it is simple.
- Bad, because a crash loses the event.

### Option B: Transactional outbox + polling relay
| Dimension | Assessment |
|---|---|
| Complexity | Medium |
| Cost (₹ / hours / RAM) | ₹0 / +2 h (PRD) / none extra (runs in the worker) |
| Scalability | One relay instance (Postgres advisory lock) keeps per-user order; more relays with `SKIP LOCKED` would add throughput but break ordering. The single relay reads without row locks, produces, then marks rows published in a short transaction, so no lock is held during the Kafka call (DB_DESIGN §7) |
| Team familiarity | New, well documented |
| Interview value | High |
- Good, because the data and the event commit together.
- Bad, because there is 1–2 s of delay and possible duplicates (handled by idempotent consumers).

### Option C: Change data capture (Debezium)
| Dimension | Assessment |
|---|---|
| Complexity | High |
| Cost (₹ / hours / RAM) | ₹0 / many hours / Kafka Connect JVM, which exceeds the RAM budget |
| Scalability | High |
| Team familiarity | Low |
| Interview value | High |
- Good, because there is no polling.
- Bad, because the setup and memory are too heavy for Phase 1 (PRD MM5a).

## Trade-off analysis
Option B fixes the dual-write problem at low cost; it accepts small latency and duplicates, which the consumers already handle.

## Decision
We will write every event into an `outbox` table in the same transaction as the data, and a relay in the worker will publish unpublished rows in order every 1–2 seconds, then mark them published. **A single relay instance runs**, guarded by a Postgres advisory lock, so messages leave in the order they were written, as the pattern requires ([microservices.io](https://microservices.io/patterns/data/transactional-outbox.html)). Consumers are also order-insensitive (they recompute from the current database state), which covers transactions that commit slightly out of ID order.

## Consequences
- Easier: crash recovery is automatic; `/ready` can report the backlog.
- Harder: every consumer must be idempotent (`processed_messages` or natural unique keys).
- Neutral: published rows are deleted after 7 days.
- Revisit when: event volume makes polling costly, at which point CDC becomes worth considering.

## Confirmation
PRD F7 acceptance: killing the API right after an upload still gets the job processed after restart; processing the same message twice changes nothing.

## Action items
- [ ] `outbox` table + write helper in `app/events/outbox.py`
- [ ] Relay loop in `worker/relay.py` (hand-written by the owner)
