# Crimson — Architecture & Implementation Plan

> **Crimson** is a clean-room, single-binary observability, telemetry, uptime monitoring, and alerting engine written in **Blood** (`0.0.26+`) and powered by **Turso DB** (libSQL / Turso Engine).

---

## 1. Vision & Clean-Room Philosophy

Crimson is built **from scratch** with a clean Rust-style `src/` module architecture, taking inspiration from the lightweight single-binary observability problem space while re-engineering the storage layer, indexing model, memory governor, alerting engine, and multi-interface experience to be **more robust, faster, cross-platform, and cloud/edge-ready**.

### Core Engineering Principles

1. **Zero Copy-Paste / Clean-Room Design:** All modules, schemas, protocols, state machines, and tests are designed and authored originally for Crimson.
2. **Turso DB First (No Plain SQLite Single-Writer Bottleneck):** Built around a unified `crimson.db.Store` effect boundary supporting:
   - **Local Turso / libSQL (Native MVCC):** Concurrent writers, async I/O, optional local encryption, and microsecond local reads.
   - **Remote Turso Cloud / `sqld` (Pure-Blood Hrana v2/v3 HTTP Pipeline & WebSocket):** Zero C FFI dependency, works on Windows, Linux, and macOS out of the box, supports pipelined batch transactions and remote multi-host aggregation.
   - **Embedded Replica Mode (Local + Async CDC Sync):** Local-first microsecond ingest/query latency with asynchronous logical CDC synchronization to Turso Cloud.
   - **In-Memory Deterministic Store (`Store.Memory`):** Pure Blood test backend with deterministic fault injection (latency, disconnects, partial failures, disk-full) for simulation testing.
3. **Pure Core & Effect Isolation:** `src/core/` performs zero I/O (no clock, filesystem, network, env, or randomness). Every external side effect passes through Blood's `service` / `needs` / `provide` effect system.
4. **Strict Memory & Allocation Discipline:** A single **Unified Memory Governor** bounds total telemetry memory across in-flight HTTP/gRPC bodies, queues, compression scratch pools, query caches, and Turso write buffers—backed by `@budget(max_heap_allocs: 0)` hot-path verification tests.
5. **Leverage First-Party Blood Packages:** Reuse audited/official Blood ecosystem packages (`http`, `http.tls`, `grpc`, `proto`, `snappy`, `std.compress`, `cache`, `sketch`, `bitmap`, `pool`, `ratelimit`, `schedule`, `config`, `toml`, `mcp`, `graph`, `watch`, `verify`) instead of hand-rolling fragile primitives.

---

## 2. Key Architectural Improvements

| Capability | Conventional Single-Node SQLite Approach | Crimson (Turso-Backed Clean-Room Design) |
|---|---|---|
| **Database Engine** | Local SQLite (`bsqlite`), single-writer WAL lock, 64 MiB blob limit, 2x INSERT copy, single-host only | **Turso DB** (`Local` MVCC concurrent writers, `Remote` Hrana HTTP/WS pipeline, `EmbeddedReplica` with logical CDC sync for multi-host & edge-to-cloud) |
| **Compression** | Raw DEFLATE level 1 only | **Zstd** (`std.compress`) with adaptive incompressible bypass + thread-local reusable scratch buffers |
| **Full-Text & Attribute Search** | Linear scan over compressed batches for rare text | **Inverted Token/Trigram Index + Roaring Bitmaps (`bitmap`) + Turso FTS5** + Bloom/Cuckoo trace filters (`sketch`) |
| **Metrics & Percentiles** | Fixed upper-bound histogram buckets, no cross-label aggregation, no exemplars | **KLL Quantile Sketches (`sketch`)**, cross-label aggregation, and **exemplar-to-trace** links |
| **Memory Bounds** | Bounds queue only (large body floods spike RSS) | **Unified Memory Governor** covering in-flight bodies, queue, scratch pools, query cache (`cache`), and writer buffers |
| **Secret Redaction** | Key-name + fixed token prefix matching | **In-place Streaming Redactor** + structured field rules + **optional Shannon entropy secret detector** + custom regex/word rules |
| **Log Clustering** | Basic regex substitution on first line | **Streaming Drain-inspired Log Template Miner** with bounded tree depth and cardinality caps |
| **Tracing Analytics** | Trace lookup + critical path | **Automatic Critical Path + Dynamic Service Dependency Graph (`graph`)** with latency & error edges |
| **Config & Alerting** | Startup-only static config, wall-clock pauses, global UTC quiet hours | **Hot-reloadable TOML/Env config (`config`, `watch`)**, **monotonic pauses**, **per-rule & per-channel quiet hours**, **SLO multi-window burn-rate**, and **seasonal baseline anomaly alerts** |
| **Host Metrics & OS Support** | Linux `/proc`-only host metrics | **Cross-platform host metrics** (Linux `/proc`, Windows Win32/PDH, macOS sysctl/Mach) + container/filesystem stats |
| **Live UI, API & AI Agents** | Long-polling JSON API, unframed logs in MCP | **SSE / WebSocket live streams (`http`)**, OpenAPI, optional **Auth/RBAC**, built-in **Status Page**, **prompt-injection-safe MCP (`mcp`)**, and **Grafana-compatible query endpoints** |

---

## 3. Repository Structure (Rust-Style `src/` Layout)

```text
crimson/
├── package.blood                 # Package manifest (src: "src", entry: "crimson.main")
├── blood-lint.json               # Idiomatic Blood lexicon & lint rules
├── plan.md                       # This phased roadmap
├── AGENTS.md                     # Toolchain & repository workflow rules
└── src/
    ├── main.blood                # Binary entry point (thin wrapper -> crimson.cli.run)
    ├── lib.blood                 # Package metadata & public root API
    ├── core/                     # Pure domain model (zero I/O): types, errors, state machines
    │   ├── mod.blood             # TimestampNs, Millis, DayKey, SignalKind, Severity, ByteBudget
    │   └── error.blood           # Typed Error & Error.Kind
    ├── config/                   # TOML/Env configuration schema, strict validation, hot-reload diffing
    │   └── mod.blood
    ├── db/                       # Database effect boundary, partitioning, compression, indexing
    │   ├── mod.blood             # Store service trait, PartitionMeta, Compression
    │   └── turso/                # Turso DB adapters (Hrana HTTP v2/v3, WebSocket, Native FFI, Memory)
    │       └── mod.blood
    ├── pipeline/                 # OTLP HTTP/gRPC, Prometheus remote_write, Loki, redaction, sampling, queue
    │   └── mod.blood
    ├── analytics/                # Search engine, inverted index, critical path, service map, patterns, errors
    │   └── mod.blood
    ├── probe/                    # Active probes (HTTP/TCP/DNS/TLS/Heartbeat), scraper, cross-platform host metrics
    │   └── mod.blood
    ├── rules/                    # Rule evaluators, SLO burn-rate, anomaly detection, quiet hours, notifiers
    │   └── mod.blood
    ├── server/                   # HTTP JSON API, SSE/WS live streams, OpenAPI, status page, auth/RBAC, Grafana compat
    │   └── mod.blood
    ├── mcp/                      # Read-only AI agent MCP server (stdio + Streamable HTTP) with safe framing
    │   └── mod.blood
    └── cli/                      # CLI argument parsing, subcommands, text & JSON output formatters
        └── mod.blood
```

> **Future Workspace Evolution:** When Phase 2 introduces the optional native C ABI FFI binding (`libturso` / `libsql.h`), the FFI wrapper will be isolated into a dedicated sub-package (e.g., `crates/turso-native/` or `pkg/turso.native/` via `workspace.blood`) so the core binary remains 100% safe, pure Blood without `unsafe` when built in pure-Hrana mode.

---

## 4. Phased Implementation Roadmap

### Phase 0 — Foundation, Rust-Style `src/` Layout & Tooling
*Establish a clean, compiling, lint-clean repository structure and engineering baseline.*

- [x] Reorganize project root into Rust-style `src/` directory layout (`src/main.blood`, `src/lib.blood`, domain submodules)
- [x] Configure `package.blood` with `src: "src"` and `entry: "crimson.main"`
- [x] Enable Blood lexicon linter via `blood-lint.json` (`{"lexicon": true}`)
- [x] Define foundational domain types (`TimestampNs`, `Millis`, `DayKey`, `SignalKind`, `Severity`, `ByteBudget`, `Error`)
- [x] Define Turso DB topology configuration (`Mode`: `Local`, `Remote`, `EmbeddedReplica`; `WireProtocol`: `HranaHttpV2`, `HranaHttpV3`, `HranaWebSocket`)
- [x] Wire baseline CLI entrypoint (`version`, `help`, `check-config`) with zero `blood check`, `blood lint`, and `blood test` errors
- [x] Add core Blood first-party dependencies incrementally as each phase starts (`verify`, `config`, `toml` added for Phase 0-1; remaining deps added in later phases)
- [x] Write `docs/SPEC.md` defining formal behavioral invariants (IDs for storage, queue, alerts, uptime, retention, security, and budgets)

---

### Phase 1 — Pure Core Domain Engine (`src/core/`, `src/config/`)
*Build all pure, zero-I/O state machines, memory governors, and strict configuration parsers with exhaustive tests.*

- [x] **Typed Identifiers & Primitives (`src/core/types.blood`):** `TraceId` (16-byte fixed), `SpanId` (8-byte fixed), `BatchSeq` (process-scoped monotonic idempotency ID), `ServiceKey`, `EnvKey`, `VersionKey`
- [x] **Unified Memory Governor (`src/core/budget.blood`):** Lock-free/bounded byte reservation across in-flight ingest, queue, scratch pools, query cache, and writer buffers with hard invariants (`used <= limit`)
- [x] **Bounded Ingestion Queue (`src/core/queue.blood`):** Strict FIFO ring buffer supporting both `OverflowPolicy.Reject` (429/backpressure) and `OverflowPolicy.DropOldest`, with exact conservation invariant (`accepted == flushed + dropped + queued`) and writer half-limit protection
- [x] **Incident & Health State Machine (`src/core/incident.blood`):** Pure state transitions (`Unknown -> Healthy -> Degraded -> Down -> Recovered`), monotonic timestamp ordering guard, fail/recover thresholds, and alternating `Down`/`Recovered` guarantees
- [x] **Retention Planner (`src/core/retention.blood`):** Data-bearing day counting (never deletes today, future partitions, or non-partition files; safe against clock jumps)
- [x] **Configuration & Hot-Reload Engine (`src/config/`):**
  - [x] TOML + `.env` loader (`config` + `toml` packages) with strict unknown-key rejection and actionable error paths
  - [x] Secret fields wrapped in `std.Redacted` so tokens/passwords/URLs never leak into logs or error diagnostics
  - [x] Atomic configuration diffing for live hot-reload of uptime checks, alert rules, scrape targets, and quiet hours without restarting ingestion
- [x] **Phase 1 Verification (`verify`):**
  - [x] Property tests for queue conservation, byte budget non-overflow, and DayKey/TimeRange bisection
  - [x] Exhaustive model checking of incident transitions and retention edge cases
  - [x] Planted-bug mutation tests proving every invariant checker actually catches regressions

---

### Phase 2 — Turso DB Storage Engine (`src/db/`, `src/db/turso/`)
*Replace plain SQLite with a robust, high-throughput, multi-mode Turso DB storage architecture.*

- [x] **Storage Service Contract (`src/db/mod.blood`):**
  - [x] Define `Store` effect service (`write_batches`, `query_batches`, `read_partition_meta`, `upsert_index_segment`, `exec_retention`, `checkpoint_sync`, `health_check`)
  - [x] Versioned schema migrations with forward-compatibility rejection for unknown schema versions
  - [x] Idempotent batch writes keyed by `(node_instance_id, batch_seq)` so retries after transient errors never duplicate telemetry
- [x] **Deterministic In-Memory Backend (`src/db/memory.blood`):**
  - [x] Full in-memory `Store.Memory` implementation for unit tests and deterministic simulations
  - [x] Programmable fault injector (latency spikes, transient 5xx/disconnects, partial commit ambiguity, disk/quota full)
- [x] **Local TursoDB Engine Configuration (`src/db/turso/mod.blood`):**
  - [x] `Mode.Local` (embedded TursoDB file with native MVCC concurrent reads & writes)
  - [x] `Mode.LocalWithSyncServer` (local-first TursoDB syncing via logical CDC `push`/`pull` with TursoDB's own self-hosted `--sync-server`; no Turso Cloud SaaS, no `libsql`/`sqld`/Hrana)
- [ ] **Native TursoDB Embedded & Sync Driver (`src/db/turso/native.blood` — isolated FFI boundary):**
  - [x] Safe configuration, validation & lifecycle boundary for TursoDB's SQLite-compatible C API (`NativeOptions`, `NativeDriver`, `sync_cdc` seam; returns explicit error when unlinked)
  - [ ] Link live TursoDB C API runtime for local MVCC concurrent reads/writes & optional `--sync-server` CDC sync *(deferred until native library build/distribution step)*
  - [x] Optional at-rest local encryption key support in `NativeOptions` (`std.Redacted`)
- [x] **Schema, Partitioning & High-Efficiency Encoding (`src/db/schema.blood`, `src/db/codec.blood`):**
  - [x] UTC daily logical partitions (`telemetry_batches`, `batch_rollups`, `trace_index`, `token_index`, `error_groups`, `uptime_state`, `uptime_hourly`, `incidents`, `alert_state`, `audit_meta`)
  - [x] Adaptive **Zstd** payload compression (`std.compress`) with uncompressed bypass when compressed size >= raw size, using pooled scratch buffers
  - [x] Compact **Batch Rollup Notes** written in the same transaction: received timestamp range, max severity, max span duration, exact RED counts per `(service, environment, version)`, and KLL latency sketch bytes
  - [x] **Trace Index:** Raw 16-byte `trace_id` bloom/cuckoo filter (`sketch`) + direct lookup index for sub-2ms trace retrieval
  - [x] **Full-Text & Attribute Inverted Index:** Bounded token/trigram posting lists encoded with **Roaring Bitmaps (`bitmap`)** (plus optional Turso FTS5 table) to make rare-text searches milliseconds instead of full scans
- [x] **Writer Pipeline & Retention Worker (`src/db/writer.blood`):**
  - [x] Single/parallel batched transaction flusher draining the bounded queue with retry-same-batch semantics (never silently drops on transient Turso failure)
  - [x] Safe retention worker pruning expired partitions between transactions without interrupting readers

---

### Phase 3 — High-Throughput Telemetry Pipeline (`src/pipeline/`)
*Zero-allocation, backpressure-safe telemetry ingestion across OpenTelemetry, Prometheus, and Loki.*

- [x] **Worker Pool & Zero-Alloc Scratch Buffers (`src/pipeline/scratch.blood`):**
  - [x] Reusable per-worker `Bytes` buffers for decompression, validation, secret redaction, and Zstd recompression
  - [x] Enforce `@budget(max_heap_allocs: 0)` on hot-path scanning/redaction kernels via private test wrappers
- [x] **OTLP/HTTP Receiver (`src/pipeline/otlp_http.blood`):**
  - [x] `POST /v1/traces`, `/v1/logs`, `/v1/metrics` supporting `application/x-protobuf` and `application/json`
  - [x] `Content-Encoding: gzip` and `zstd` with strict pre- and post-decompression body size caps (413)
  - [x] Zero-alloc schema validation (400 on malformed payloads; skip unknown Protobuf/JSON fields)
  - [x] Strict per-phase socket deadlines (header, body 408, response write) and bounded connection count
- [x] **OTLP/gRPC Receiver (`src/pipeline/otlp_grpc.blood`):**
  - [x] Built on Blood's `grpc` + `proto` packages (`TraceService`, `LogsService`, `MetricsService` `Export`)
  - [x] HTTP/2 flow control bounding concurrent streams and in-flight bytes per connection; proper gRPC status codes (`INVALID_ARGUMENT`, `RESOURCE_EXHAUSTED`, `UNAUTHENTICATED`, `DEADLINE_EXCEEDED`, `UNAVAILABLE`) + `GOAWAY` graceful shutdown
- [x] **Prometheus Remote Write & Loki Push (`src/pipeline/prom.blood`, `src/pipeline/loki.blood`):**
  - [x] `POST /api/v1/write`: Prometheus remote_write 1.0 & 2.0 (Protobuf + `snappy`), native histogram & exemplar preservation
  - [x] `POST /loki/api/v1/push`: JSON & Snappy-Protobuf with automatic service/level/trace_id extraction into canonical OTLP records
- [x] **In-Place Streaming Secret Redaction (`src/pipeline/redact.blood`):**
  - [x] Overwrite secrets in place before entering the queue (original secret bytes never hit Turso disk or network)
  - [x] Cover sensitive attribute keys (password, token, api_key, authorization, cookie, cvv, ssn, custom rules), URL credentials, Bearer/Basic headers, known token prefixes (AWS, GitHub, GitLab, Slack, Stripe, Google, OpenAI/Anthropic, npm), JWTs, PEM blocks, and Luhn-valid card numbers
  - [x] Optional Shannon high-entropy token detector with allowlist to catch unknown secret formats
  - [x] Preserves Protobuf/JSON wire validity and idempotency (`redact(redact(x)) == redact(x)`)
- [x] **Filtering & Tail-Aware Sampling (`src/pipeline/filter.blood`):**
  - [x] Log severity & service/pattern drop rules
  - [x] Rule-based tail-aware trace sampling (always retain errors, slow spans above configurable latency threshold, or tagged attributes; deterministic hash sampling for normal traces)
- [x] **Pipeline Security & Rate Limiting (`src/pipeline/auth.blood`):**
  - [x] Constant-time SHA-256 Bearer/Basic ingest key verification before reading body (refuse non-loopback bind without auth unless explicitly overridden)
  - [x] Per-key / per-IP GCRA rate limiting (`ratelimit` package)

---

### Phase 4 — Indexing, Search & Analytics Engine (`src/analytics/`)
*Fast, bounded-memory search and actionable observability analytics.*

- [x] **Time-Range & Partition Planner (`src/analytics/planner.blood`):**
  - [x] Bisection over partition/batch timestamps + rollup pre-filtering + Roaring Bitmap inverted index lookup
  - [x] Bounded-memory streaming iterator (decodes one batch at a time; skips retention-deleted partitions cleanly)
  - [x] Bounded LRU/TinyLFU query & trace cache (`cache` package with single-flight dedup)
- [x] **Trace Search, Waterfall & Critical Path (`src/analytics/traces.blood`):**
  - [x] Fast lookup by `trace_id`, service, environment, status, duration, attributes, and child-span predicates
  - [x] Automatic **Critical Path** computation identifying blocking spans along the root span's duration
- [x] **Service Catalog, RED Metrics & Dependency Graph (`src/analytics/services.blood`):**
  - [x] Sub-10ms service overview from batch rollup notes (RPS, error rate, p50/p95/p99 via KLL sketches, active environments, newest version)
  - [x] Detailed per-service operations (`http.route` / span name) and downstream calls (DB, queue, RPC, HTTP peer)
  - [x] Dynamic **Service Dependency Map** (`graph` package) modeling edges, call volume, latency, and error propagation
- [x] **Log Search & Streaming Pattern Mining (`src/analytics/logs.blood`, `src/analytics/patterns.blood`):**
  - [x] Structured & full-text log search accelerated by inverted token/trigram bitmaps
  - [x] **Drain-inspired Streaming Log Template Miner** with bounded cluster cap (default 500 templates + overflow bucket), sample tracking, and first/last seen timestamps
- [x] **Cascading Error Grouping & Lifecycle (`src/analytics/errors.blood`):**
  - [x] Incremental background/on-ingest error grouper with exactly-once Turso transaction checkpoints
  - [x] Smart message fingerprinting (normalizing UUIDs, hex, timestamps, emails, quoted values while preserving error codes; custom `crimson.fingerprint` attribute override)
  - [x] **Cross-Service Root-Cause Correlation:** Collapse errors propagated across spans/services in the same trace into one primary incident with `propagated_to` chain
  - [x] Durable lifecycle triage (`new`, `open`, `resolved`, `regressed`, `ignored`)
- [x] **Metrics Aggregation, Exemplars & Deploys (`src/analytics/metrics.blood`, `src/analytics/deploys.blood`):**
  - [x] Cross-label metric aggregation (`sum`, `avg`, `min`, `max`, `rate`, `p50/p95/p99` over KLL/histograms), restart-safe cumulative rate calculation, and exemplar-to-trace links
  - [x] Automatic **Deploy Detection & Regression Analysis** comparing pre-deploy vs post-deploy error rates and p95 latency
- [x] **Streaming Export (`src/analytics/export.blood`):**
  - [x] Streaming NDJSON and OTLP export by time range / partition for DuckDB, Parquet, or S3 pipelines

---

### Phase 5 — Active Probes, Scraping & Cross-Platform Host Metrics (`src/probe/`)
*Active probes, passive cron heartbeats, Prometheus scraping, and OS-agnostic host telemetry.*

- [x] **Independent Probe Scheduler (`src/probe/scheduler.blood`):**
  - [x] Monotonic scheduling (never backfills missed ticks; one slow target never blocks another; at most one in-flight attempt per check)
  - [x] SSRF protection verifying the **resolved remote IP** (blocking loopback/private/link-local unless explicitly permitted) on every redirect hop
- [x] **Uptime Probes (`src/probe/checks.blood`):**
  - [x] **HTTP/HTTPS:** Up to 5 redirects within a shared timeout, custom status/body/header assertions, pluggable TLS (`tls` + `tls.openssl` on Linux for full TLS 1.2 + 1.3 compatibility)
  - [x] **TCP:** IPv4 & IPv6 Happy-Eyeballs / sequential address probing with shared deadline
  - [x] **DNS:** Record resolution & expected address/record validation
  - [x] **TLS Certificate:** Handshake, chain/hostname validation, and configurable `days_left` expiry warning
  - [x] **Cron Heartbeats:** `POST /heartbeat/<id>` and `/heartbeat/<id>/fail` with monotonic deadlines (`every_seconds + grace_seconds`) and restart recovery
- [x] **Prometheus `/metrics` Scraper (`src/probe/scrape.blood`):**
  - [x] Periodic scraping of target endpoints in Prometheus text format with `up` and `scrape_duration_seconds` synthetic metrics, size caps, and failure/recovery logging
- [x] **Cross-Platform Host & Container Metrics (`src/probe/host/`):**
  - [x] Clean `HostMetricsProvider` service with platform backends:
    - [x] Linux (`/proc/stat`, `/proc/meminfo`, `/proc/loadavg`, `/proc/diskstats`, `/proc/net/dev`, cgroups v2, filesystem usage) *(meminfo/loadavg parsers implemented; full live OS bindings deferred to runtime wiring)*
    - [ ] Windows (CPU, memory, disk I/O, network counters via native Win32/PDH bindings) *(contract ready; native FFI bindings deferred)*
    - [ ] macOS (sysctl / Mach host stats) *(contract ready; native FFI bindings deferred)*

---

### Phase 6 — Rules, SLO Burn-Rate & Notification Dispatch (`src/rules/`)
*Reliable, noise-controlled alerting with guaranteed delivery semantics.*

- [x] **Alert Rule Evaluators (`src/rules/eval.blood`):**
  - [x] **Log Count Rules:** Sliding window count by service, environment, severity, and text/attribute match
  - [x] **Metric Threshold & Label-Grouped Rules:** Rate, gauge, histogram percentile, and cross-label grouped series with bounded cardinality & `alert_without_data`
  - [x] **Seasonal Baseline Anomaly Rules:** Compare current metric/latency window against same hour & weekday historical rollups
  - [x] **Request SLI Rules:** `p50`, `p95`, `p99`, `error_rate`, `rps` evaluated from rollup notes with minimum request count guard
  - [x] **Error Regression Rules:** Fire on newly seen or post-resolution regressed error groups
  - [x] **Multi-Window SLO Burn-Rate Rules:** Fast-burn (e.g., 1h/5m) and slow-burn (e.g., 6h/30m) error-budget alerts
- [x] **Noise Suppression & Maintenance (`src/rules/schedule.blood`):**
  - [x] **Monotonic-Clock Pauses:** Per-check, per-rule, per-destination, or global pauses that survive restarts and cannot be bypassed by wall-clock jumps
  - [x] **Per-Rule & Per-Destination Quiet Hours:** Recurring timezone/UTC quiet windows (supporting midnight wrap-around); incidents that both open and resolve inside quiet hours are suppressed cleanly
- [x] **Reliable Notification Dispatcher (`src/rules/dispatch.blood`):**
  - [x] Per-destination bounded outbox persisted in Turso (`at-least-once` delivery with stable incident `id` deduplication)
  - [x] Independent per-destination workers with exponential backoff + jitter (`schedule`), max-age dead-letter pruning, and strict timeouts
  - [x] Strict outbound payload sanitization (preventing `@everyone`/`@here` mentions, Markdown/webhook injection, and SMTP header injection; never leaking raw log bodies or config secrets)
  - [x] Channel adapters: **Webhook JSON**, **Slack**, **Discord**, **Microsoft Teams**, **Telegram**, **PagerDuty Events v2**, and **Email/SMTP** (implicit TLS & STARTTLS)

---

### Phase 7 — Interfaces: CLI, HTTP/SSE Server, MCP & Grafana Compatibility (`src/cli/`, `src/server/`, `src/mcp/`)
*First-class ergonomics for humans, scripts, dashboards, and AI agents.*

- [x] **Scriptable CLI (`src/cli/`):**
  - [x] Full subcommand suite: `serve`, `web`, `mcp`, `logs`, `spans`, `metrics`, `services`, `service <name>`, `patterns`, `errors`, `deploys`, `uptime`, `slo`, `export`, `check-config`
  - [x] Consistent `--json` mode, terminal control-character / BiDi escape protection in text mode, and explicit truncation/partial-result metadata
- [x] **HTTP JSON API & Real-Time SSE Streams (`src/server/`):**
  - [x] Concurrent read-only (and RBAC-guarded operator) API on Blood's `http` router with generated OpenAPI spec
  - [x] Real-time **Server-Sent Events (`GET /api/stream`)** replacing inefficient long-polling for live tail logs, spans, incidents, and status updates
  - [x] Optional API key / role-based auth (`ReadOnly`, `Operator`, `Admin`) and built-in **Public Status Page** (`GET /status`, `GET /api/status`)
  - [x] **Grafana-Compatible Query Endpoints:** Subset of Prometheus HTTP API (`/api/v1/query`, `/api/v1/query_range`), Loki query API, and Tempo trace API for seamless Grafana datasource integration
- [x] **AI-Agent MCP Server (`src/mcp/`):**
  - [x] Built on Blood's `mcp` + `mcp.stdio` packages (stdio & Streamable HTTP)
  - [x] Read-only diagnostic tools (`search_logs`, `list_log_patterns`, `search_spans`, `get_trace`, `list_services`, `get_service_detail`, `get_service_map`, `list_errors`, `list_deploys`, `query_metrics`, `get_uptime`, `get_slo_status`, `get_health`)
  - [x] **Prompt-Injection Defense:** Explicit untrusted-data envelope framing, payload size caps, and guaranteed secret redaction on every tool response

---

### Phase 8 — Hardening, Deterministic Simulation, Benchmarks & Release Engineering
*Prove reliability, performance, and cross-platform readiness before v1.0.*

- [x] **Deterministic Simulation Suite (`src/sim_tests.blood`):**
  - [x] Seeded simulation harness (`verify.check`, 200 trials) exercising ingest, queue, Turso writer, retention, alerts, and uptime checks under injected network failures, Turso disconnects, clock jumps, full disks, and mid-transaction crashes
  - [x] Independent shadow-model invariant checkers verifying every step of every simulation
  - [x] Cancellation tests aborting in-flight stages at reservation/drain boundaries and verifying zero resource/memory leaks
- [x] **Performance & Memory Regression Gates (`src/pipeline_bench.blood`):**
  - [x] Automated `blood bench` baseline (`-O3`, peak RSS `3.7–3.8 MiB`; queue roundtrip `34.83 ns`, bloom lookup `29.06 ns`, adaptive Zstd `762.7 ns`, redact in-place `6.82 µs`)
  - [ ] Target performance envelope (single node, local Turso / MVCC — pending live Turso MVCC runtime wiring):
    - [ ] **Ingest throughput:** >= 700,000 Protobuf spans/s (with secret redaction enabled)
    - [ ] **Steady-state RSS (1k spans/s):** <= 15 MiB
    - [ ] **Disk footprint:** <= 40 bytes/span (Zstd + compact rollups)
    - [ ] **Single trace lookup:** <= 2 ms (warm cache) / <= 8 ms (cold)
    - [ ] **Rare-text log search (1M events):** <= 15 ms (via inverted Roaring Bitmap index)
- [ ] **Real-World Interoperability Suite (`src/interop_tests.blood`):**
  - [x] Wire-format interoperability tests covering OTLP/HTTP (gzip protobuf), Prometheus remote_write (Snappy protobuf + native histograms + exemplars), Loki JSON push, Grafana query API, and MCP prompt-injection framing
  - [ ] Live end-to-end verification against OpenTelemetry Collector, Prometheus, Grafana Alloy, and local **TursoDB** engine *(requires running external daemons / local TursoDB runtime)*
- [x] **Cross-Platform Release Pipeline (`.github/workflows/release.yml`):**
  - [x] Reproducible release build workflow (`--release --opt 3 --strip-blame`) for Windows x86-64, Linux x86-64 (glibc), and Linux arm64
  - [x] Checksum verification (`SHA256SUMS.txt`) and GitHub Release publishing job

---

## 5. Future / Post-v1 (Deferred)

Items intentionally kept out of the core v1 roadmap until storage, ingestion, query, monitoring, alerting, API, and MCP are rock-solid:

- [ ] **Interactive Terminal UI (`src/tui/`):** Optional terminal dashboard (`tui` / `terminal` packages) for live logs, trace waterfall, service map, and error triage

---

## 6. Quality Gate Checklist (Per PR / Per Phase)

Every completed feature or phase must satisfy:
- [x] `blood check` passes with zero errors
- [ ] `blood lint` passes with zero warnings (`lexicon: true`) *(0 errors; remaining: `unwired_export` awaiting runtime CLI wiring + 2 `empty_catch_swallow` in `cli/mod.blood` & `pipeline_bench.blood` + minor advice)*
- [x] `blood test` passes (76/76 unit + property + model + mutation + simulation + wire-interop tests)
- [x] No unbounded buffers or per-event hot-path heap allocations (`@budget(max_heap_allocs: 0)` verified on scan & redaction kernels)
- [x] Every external I/O call has an explicit timeout and a test verifying timeout behavior *(Turso Hrana HTTP `ClientTimeout` + OTLP HTTP/gRPC deadline configs & probe timeouts)*
- [x] No secrets, tokens, or raw credentials logged, persisted unredacted, or leaked in error strings *(`std.Redacted` + `redacted_url` + in-place `redact_in_place` + MCP envelope framing)*
