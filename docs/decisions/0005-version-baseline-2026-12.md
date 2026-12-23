# ADR-0005: Version baseline (Python 3.14.11, PostgreSQL 19, TypeScript 6.0.3)

- Status: **Accepted (2026-12-15)**. Python 3.14.11 (amended from 3.15.3 after the industry-standard gap review), PostgreSQL 19.0 + pgvector 1.0.0 (fallback `1.0.0-pg18`), TypeScript 6.0.3. Node.js amended from 26.15.0 to **26.15.1** on 2026-12-23 (critical `JSON.parse` bug CVE-2026-143945 in 26.15.0 and older; a patch update inside the same decision, see ARCHITECTURE section 3.4).
- Date: 2026-12-15
- Deciders: project owner

> **Amendment (2026-12-23): PostgreSQL 19.0 → 18.7.** The project now runs **PostgreSQL 18.7 + pgvector 1.0.0** (`pgvector/pgvector:1.0.0-pg18`, this ADR's own named fallback) on the laptop and in CI. Reason: Azure Database for PostgreSQL Flexible Server, the Phase 2 target, documents PostgreSQL 18 (GA November 2025) and no 19 ([supported versions](https://learn.microsoft.com/azure/postgresql/flexible-server/concepts-supported-versions), [release notes](https://learn.microsoft.com/azure/postgresql/flexible-server/release-notes), read 2026-12-23), so laptop, CI and Azure stay the same. Owner's choice (BUILD_PLAN Q2). Verified the same day on 18.7: bootstrap (roles, `ext`/`ops`, `CREATE EXTENSION vector` 1.0.0), `uuidv7()`, and the migration round-trip `upgrade head` → `downgrade base` → `upgrade head`. Revisit 19 when Azure Flexible Server documents it. Text below is kept as written, for history.

> **Amendment (2026-12-15):** Python 3.15.3 was replaced by **3.14.11**. Evidence from PyPI: onnxruntime 1.32.0 ships Linux wheels only up to cp314, and presidio-analyzer declares `requires_python <3.15`. Python 3.15 would block standard AI tooling (local rerankers, PII detection). All 22 compiled dependencies checked have cp314 Linux wheels, and the `python:3.14.11-slim` image exists. Option text below is kept as written, for history.

## Context and problem statement
The owner wants the latest stable versions only, backed by evidence. Three choices are not obvious: the newest Python, the newest PostgreSQL major release, and TypeScript, where the newest version is not supported by the linter.

## Decision drivers
- Latest stable versions where the ecosystem supports them
- Every dependency must install and lint without workarounds
- Evidence from official registries (read 2026-12-15)

## Options considered

### Option A: Newest everything (Python 3.15.3, PostgreSQL 19.0, TypeScript 7.0.2)
| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost (₹ / hours / RAM) | ₹0 / blocked lint setup / none |
| Scalability | n/a |
| Team familiarity | n/a |
| Interview value | n/a |
- Good, because it is all latest.
- Bad, because typescript-eslint 8.76.0 declares `typescript >=4.8.4 <6.1.0`, so TypeScript 7 cannot be linted.

### Option B: Newest where supported (Python 3.15.3, PostgreSQL 19.0, TypeScript 6.0.3)
| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost (₹ / hours / RAM) | ₹0 / none / none |
| Scalability | n/a |
| Team familiarity | n/a |
| Interview value | Good: "I checked peer dependencies before upgrading" |
- Good, because every compiled Python dependency checked has a Python 3.15 Linux wheel (or an abi3 wheel), `pgvector/pgvector:1.0.0-pg19` exists, and TypeScript 6.0.3 satisfies typescript-eslint and msw.
- Bad, because PostgreSQL 19.0 is less than a month old (released 2026-11-19).

### Option C: One step back everywhere (Python 3.14, PostgreSQL 18, TypeScript 6)
| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost (₹ / hours / RAM) | ₹0 / none / none |
| Scalability | n/a |
| Team familiarity | n/a |
| Interview value | Neutral |
- Good, because these releases have had more time in the field.
- Bad, because it does not meet "latest stable" when the newer versions are supported.

## Trade-off analysis
Option B follows the latest-stable rule except where evidence (a peer-dependency range) forbids it. The PostgreSQL 19 risk is limited by a ready fallback image (`pgvector/pgvector:1.0.0-pg18`) and is checked on day 1. **Final decision = Option B, with Python taken from Option C (3.14.11)**, per the amendment above.

## Decision
Accepted: Python **3.14.11**, Node.js **26.15.1** LTS, PostgreSQL **18.7** + pgvector 1.0.0 (amended 2026-12-23; was 19.0), Redis 8.12.2, Kafka 4.4.0, TypeScript 6.0.3, and the library versions listed in ARCHITECTURE section 3, pinned in lock files.

## Consequences
- Easier: current docs match the code.
- Harder: very new releases may have early bugs.
- Neutral: re-check versions before each milestone.
- Revisit when: typescript-eslint supports TypeScript 7, or a PostgreSQL 19 issue appears (fall back to 18.7).

## Confirmation
F1: `uv sync` and `npm ci` succeed; `alembic upgrade head`, `CREATE EXTENSION vector` and `AsyncPostgresSaver.setup()` succeed on PostgreSQL 19; `npm run lint` passes.

## Action items
- [x] Owner accepted (2026-12-15)
- [ ] Record exact versions in lock files during F1
