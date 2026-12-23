# ADR-0007: Versioned event contracts using CloudEvents attributes (Kafka binary mode)

- Status: Accepted (2026-12-15)
- Date: 2026-12-15
- Deciders: project owner

## Context and problem statement
Kafka events (`transactions.changed`, `transactions.import_requested`, `exports.requested`, `documents.uploaded`; `chat.completed` was later removed, and `transactions.recategorise_requested` added, in ARCHITECTURE v1.1) had a custom envelope `{message_id, type, occurred_at, user_id, payload}`. There was no version, no machine-readable schema, and no way to prove a producer change does not break a consumer such as `budget-alerts`. Interviewers commonly ask how you evolve an event without breaking consumers.

## Decision drivers
- Use an industry standard for event metadata
- Safe schema evolution with a clear compatible/incompatible rule
- Catch breaking changes in CI, not in production
- ₹0, no extra container in Phase 1

## Options considered

### Option A: Keep the custom envelope
| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost (₹ / hours / RAM) | ₹0 / 0 h / none |
| Scalability | Breaks silently when payloads change |
| Team familiarity | High |
| Interview value | Low |
- Good, because it is already designed.
- Bad, because it has no versioning or contract checks, and is non-standard.

### Option B: CloudEvents attributes + versioned types + Pydantic/JSON Schema contracts + CI contract tests
| Dimension | Assessment |
|---|---|
| Complexity | Low–medium |
| Cost (₹ / hours / RAM) | ₹0 / ~1.5 h / none |
| Scalability | Clear evolution rules; a schema registry can be added later |
| Team familiarity | New, small |
| Interview value | High |
- Good, because:
  - CloudEvents is a CNCF graduated project (Jan 2024) with an official Kafka protocol binding.
  - Contracts are checked in CI.
- Bad, because the official CloudEvents Python SDK documents only HTTP bindings, so the attribute names are followed by hand.

### Option C: Option B + a schema registry (Confluent, Apicurio or Karapace)
| Dimension | Assessment |
|---|---|
| Complexity | High |
| Cost (₹ / hours / RAM) | ₹0 / +3–4 h / one more service, RAM not published |
| Scalability | Best for many teams |
| Team familiarity | Low |
| Interview value | High |
- Good, because the registry enforces compatibility at publish time.
- Bad, because it does not fit the 3 GB budget alongside Kafka; one team does not need it yet.

## Trade-off analysis
Option B delivers the standard metadata and the evolution story at almost no cost. Registry-enforced compatibility (Option C) is noted for Phase 2.

## Decision
We will follow CloudEvents (`specversion` `1.0`) in **binary content mode** of the Kafka protocol binding ([binding](https://github.com/cloudevents/spec/blob/main/cloudevents/bindings/kafka-protocol-binding.md)):
- **Kafka value:** the event data as JSON (`content-type: application/json`).
- **Kafka headers (`ce_` prefix):** `ce_specversion=1.0`, `ce_id` (outbox row ID), `ce_source` (e.g. `/moneycoach/api`), `ce_type` (versioned, e.g. `moneycoach.transactions.changed.v1`), `ce_time`, `ce_subject` (the aggregate ID: user ID, or doc ID for knowledge documents), `ce_dataschema` (e.g. `/schemas/transactions.changed.v1.json`). `traceparent` sits alongside (ADR-0006).
- **Kafka key:** the aggregate ID (the record key): user ID for user events, so each user's events stay in order; doc ID for knowledge-document events, which have no user.
- **Schemas:** one Pydantic model per event type in `app/events/schemas/`, exported to JSON Schema files committed under `schemas/`. Consumers ignore unknown fields.
- **Evolution rule** (CloudEvents primer, "Versioning of CloudEvents"):
  - **Backward-compatible changes** (adding optional fields) keep the same `type`.
  - **Incompatible changes** (removing or renaming fields, changing meaning) create a new type (`.v2`). The producer publishes both v1 and v2 until every consumer has moved.
- **CI contract tests:**
  1. Regenerated JSON Schemas must match the committed files (no silent drift).
  2. Every consumer parses the producer's example messages for each type it subscribes to.

## Consequences
- Easier:
  - Consumers route on the `ce_type` header without parsing the body.
  - Breaking changes fail CI.
- Harder: hand-written header mapping (one small module).
- Neutral: the outbox stores CloudEvents attributes in `outbox.headers`.
- Revisit when: several teams or services publish events, at which point a schema registry is worth adding.

## Confirmation
The contract tests pass in CI. Renaming a field in `TransactionsChangedV1` makes CI fail.

## Action items
- [ ] `app/events/schemas/` models + export script (F7)
- [ ] `app/events/cloudevents.py` header mapping
- [ ] Contract tests in `tests/contract/`
