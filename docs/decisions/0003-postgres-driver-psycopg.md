# ADR-0003: psycopg 3 as the single Postgres driver (instead of asyncpg)

- Status: Accepted (2026-12-15; PRD section 6 updated from "asyncpg" to psycopg 3)
- Date: 2026-12-15
- Deciders: project owner

## Context and problem statement
The PRD says the backend is fully async with asyncpg. The coach's memory uses LangGraph's `AsyncPostgresSaver`, and `langgraph-checkpoint-postgres` 3.3.0 "installs `psycopg` (Psycopg 3)" ([PyPI](https://pypi.org/project/langgraph-checkpoint-postgres/)). It does not use asyncpg. Keeping asyncpg would mean two Postgres drivers and two connection pools in one process.

## Decision drivers
- One driver, one pool configuration, one set of errors to learn
- Stays fully async (PRD section 12)
- Supported by SQLAlchemy 2.1 and LangGraph

## Options considered

### Option A: asyncpg for the app + psycopg 3 for the checkpointer
| Dimension | Assessment |
|---|---|
| Complexity | Medium: two drivers, two pools |
| Cost (₹ / hours / RAM) | ₹0 / +1 h / two pools' connections |
| Scalability | Fine |
| Team familiarity | Two APIs to learn |
| Interview value | Neutral |
- Good, because it matches the PRD text, and asyncpg is fast.
- Bad, because of the duplicated configuration and debugging.

### Option B: psycopg 3 (async) for everything
| Dimension | Assessment |
|---|---|
| Complexity | Low: one driver (`postgresql+psycopg://` in SQLAlchemy) |
| Cost (₹ / hours / RAM) | ₹0 / 0 h / one pool |
| Scalability | Fine (`psycopg-pool` 3.3.4) |
| Team familiarity | One API |
| Interview value | Good: "I picked one driver because the agent memory needed it" |
- Good, because it is simpler and matches the checkpointer.
- Bad, because it differs from the PRD wording.

## Trade-off analysis
At Phase 1 load, driver speed is not the bottleneck; simplicity is worth more. Raw SQL for hybrid search works the same with either driver.

## Decision
We will use psycopg 3.3.10 (`psycopg[binary,pool]`) as the only Postgres driver, async throughout, and update PRD section 6 when accepted.

## Consequences
- Easier: one pool and one set of connection settings.
- Harder: none significant; the checkpointer needs `autocommit=True` and `row_factory=dict_row` on its own connections (PyPI README).
- Neutral: asyncpg is dropped from the dependency list.
- Revisit when: profiling shows the driver is a bottleneck.

## Confirmation
F1 spike: SQLAlchemy async engine and `AsyncPostgresSaver.setup()` both work against `pgvector/pgvector:1.0.0-pg19`.

## Action items
- [x] Owner accepted (2026-12-15)
- [x] PRD section 6 and ARCHITECTURE section 3.2 updated
