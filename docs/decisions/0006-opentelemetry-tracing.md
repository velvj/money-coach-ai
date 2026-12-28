# ADR-0006: OpenTelemetry tracing with Jaeger, replacing the custom request ID

- Status: Accepted (2026-12-15)
- Date: 2026-12-15
- Deciders: project owner

> **Amendment (2026-12-24): gRPC export on Azure.** Phase 2 sends traces to Application Insights through the Container Apps managed OpenTelemetry agent, which "only supports the gRPC transport protocol" ([docs](https://learn.microsoft.com/en-us/azure/container-apps/opentelemetry-agents)). The app exports over OTLP/HTTP, so Phase 2 also adds the gRPC exporter package and a setting that picks it; changing the endpoint alone is not enough. Phase 1 (OTLP/HTTP to Jaeger) and the instrumentation don't change. See `ARCHITECTURE.md` section 12.5.

## Context and problem statement
A request in Money Coach crosses several processes: api → outbox table → relay → Kafka → worker, and api → MCP server → Gemini. The design only carried a hand-rolled `request_id` through logs and Kafka headers. That links log lines, but gives no timings per step and is not the tool industry teams use. The owner wants industry-standard tools for interviews and learning, at ₹0 and within the 3 GB Docker limit.

## Decision drivers
- See where time goes across the async path
- Use the industry standard, not a custom scheme
- ₹0 and small RAM
- Works with LangSmith, which is already in the stack

## Options considered

### Option A: Keep the custom request ID in logs and Kafka headers
| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost (₹ / hours / RAM) | ₹0 / already planned (~0.5 h) / none |
| Scalability | Logs only; no timings |
| Team familiarity | High |
| Interview value | Low: "we grep logs by ID" |
- Good, because it is simple.
- Bad, because it gives no spans or latency breakdown, and it is non-standard.

### Option B: OpenTelemetry SDK + auto-instrumentation + Jaeger (local)
| Dimension | Assessment |
|---|---|
| Complexity | Medium |
| Cost (₹ / hours / RAM) | ₹0 / ~3 h net / Jaeger in-memory, capped at 256 MB (its RAM is not published; measure with `docker stats`) |
| Scalability | Same instrumentation exports to any OTLP backend in Phase 2 |
| Team familiarity | New |
| Interview value | High |
- Good, because:
  - It is the industry standard: OpenTelemetry is the second-largest CNCF project ([CNCF](https://www.cncf.io/blog/2026/02/09/what-cncf-project-velocity-in-2025-reveals-about-cloud-natives-future/)), and 41% of Grafana's 2026 survey respondents use it in production ([Grafana](https://grafana.com/blog/observability-survey-OSS-open-standards-2026)).
  - Ready-made instrumentation exists for FastAPI, psycopg, redis, httpx and aiokafka.
  - LangSmith accepts OTLP ([docs](https://docs.langchain.com/langsmith/trace-with-opentelemetry)).
- Bad, because:
  - It needs one more container.
  - The Kafka semantic conventions are still "Development" status ([spec](https://opentelemetry.io/docs/specs/semconv/messaging/kafka/)).
  - The instrumentation packages are labelled beta (0.67b1).

### Option C: Grafana LGTM all-in-one (`grafana/otel-lgtm`)
| Dimension | Assessment |
|---|---|
| Complexity | Low to run |
| Cost (₹ / hours / RAM) | ₹0 / ~3 h / Grafana alone recommends ≥ 512 MB, too much for the 3 GB budget |
| Scalability | Good |
| Team familiarity | New |
| Interview value | High |
- Good, because traces, metrics and logs are in one UI.
- Bad, because it does not fit next to Kafka and Postgres in 3 GB.

## Trade-off analysis
Option B gives the industry-standard story with the smallest memory cost. Metrics and Grafana come in Phase 2 on the same instrumentation.

## Decision
We will instrument api, worker and mcp with OpenTelemetry (API/SDK 1.46.1; instrumentation 0.67b1 for FastAPI, psycopg, redis, httpx, aiokafka), export over OTLP/HTTP to Jaeger 2.23.0 (in-memory) locally, and propagate W3C `traceparent`:
- api → MCP through HTTP headers (automatic with httpx instrumentation)
- api → outbox: **the `traceparent` is saved in `outbox.headers` when the row is written** (hand-written by the owner), and the relay injects it into the Kafka message headers, so the worker's span continues the same trace
- structlog adds `trace_id` and `span_id` to every log line; RFC 9457 errors expose `request_id` = trace ID
The custom request-ID plumbing is removed.
- **Privacy (BR-SG2):** span attributes never contain prompt, chat or transaction-description text, and database spans record statements without parameter values.

## Consequences
- Easier: one trace shows the full import path with timings; Phase 2 only changes the exporter (endpoint and, on Azure, the protocol; see the amendment).
- Harder: one more container; the outbox needs manual context propagation.
- Neutral: the browser is not instrumented in Phase 1 (the trace starts at the API).
- Revisit when: Kafka conventions become stable (rename attributes), or metrics are added (Phase 2: Prometheus).

## Confirmation
An integration test uploads a CSV and asserts that the worker's consume span has the same trace ID as the API request span, across the outbox and Kafka. Jaeger's UI (`:16686`) shows the full trace.

## Action items
- [ ] `core/telemetry.py` setup in F1; Jaeger service in Compose with `mem_limit: 256m`
- [ ] Outbox `traceparent` save + relay inject (owner, F7)
- [ ] structlog processor for `trace_id`
- [ ] Measure Jaeger RAM with `docker stats`
