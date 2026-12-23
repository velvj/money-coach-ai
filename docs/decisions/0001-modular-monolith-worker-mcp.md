# ADR-0001: Modular monolith with a worker and an internal MCP server

- Status: Accepted (follows PRD v1.2 sections 6, F1, F13)
- Date: 2026-12-15
- Deciders: project owner

## Context and problem statement
Money Coach needs a web API, slow background work (imports, exports, embeddings, alerts) and a tool server for the agents. It is built by one developer in about 88.5 hours (73.5 h PRD + 9.5 h from the architecture gap review + 5.5 h database design), on a laptop with a 3 GB Docker memory limit, at ₹0. The owner must be able to explain the structure and change it live in interviews.

## Decision drivers
- Fit in 3 GB Docker RAM and one developer's time
- Clear module boundaries that can be explained and later split
- BR-M2: the MCP server must be reachable only inside the Docker network

## Options considered

### Option A: Microservices (one service per domain)
| Dimension | Assessment |
|---|---|
| Complexity | High: many deploys, network calls, data consistency |
| Cost (₹ / hours / RAM) | ₹0 / +15–20 h / one process per service, which exceeds 3 GB |
| Scalability | Independent scaling (not needed in Phase 1) |
| Team familiarity | Low |
| Interview value | High in theory, weak if under-built |
- Good, because each service scales and deploys alone.
- Bad, because it adds distributed-systems problems with no Phase 1 benefit.

### Option B: Single process (API does everything)
| Dimension | Assessment |
|---|---|
| Complexity | Lowest |
| Cost (₹ / hours / RAM) | ₹0 / least / one process |
| Scalability | Poor: slow jobs block requests |
| Team familiarity | High |
| Interview value | Low: no async or event story |
- Good, because it is simple.
- Bad, because it breaks the async requirement (PRD section 12) and BR-M2.

### Option C: Modular monolith, three processes from one codebase (`api`, `worker`, `mcp`)
| Dimension | Assessment |
|---|---|
| Complexity | Medium |
| Cost (₹ / hours / RAM) | ₹0 / planned in PRD / ~1 GB for the three processes (estimate) |
| Scalability | api and worker scale separately; modules can be split later |
| Team familiarity | Medium (mirrors Express layering) |
| Interview value | High: boundaries + async + "when I would split" |
- Good, because it gives real async and isolation with one codebase.
- Bad, because module discipline must be enforced by convention.

## Trade-off analysis
Option C keeps the event-driven and tool-isolation stories that the PRD needs, without the cost of microservices. It gives up independent deploys, which Phase 1 does not need.

## Decision
We will use one Python codebase run as three processes: `api` (FastAPI), `worker` (outbox relay, Kafka consumers, schedulers) and `mcp` (MCP server, no published port). Modules talk only through service functions.

## Consequences
- Easier: one repo, one image, shared models and tests.
- Harder: preventing modules from reaching into each other's tables (enforced in review).
- Neutral: three containers to watch in `docker stats`.
- Revisit when: one module needs its own scaling or release cadence (first candidate: `imports`).

## Confirmation
`docker compose up` starts all three; the `mcp` port is not reachable from the host; module import rules checked in code review.

## Action items
- [ ] Create `app/`, `worker/`, `mcp_server/` entry points in F1
- [ ] Add a compose service per process with `mem_limit`
