# Verification & Deterministic Simulation

Crimson verifies its core invariants using Blood's `verify` package across four layers: property-based testing, exhaustive BFS model checking, planted-bug mutation testing, and a deterministic full-pipeline simulation against an independent shadow model.

Formal invariant IDs live in [docs/SPEC.md](docs/SPEC.md).

## 1. Property-Based Testing (`verify.check`)

Source: [src/core/verify_tests.blood](src/core/verify_tests.blood)

| Test | Trials | Invariants Checked |
| --- | --- | --- |
| `queue_reject` | 200 | `QUE-01`..`QUE-06`: conservation (`accepted == flushed + dropped + queued`), byte/item caps, writer half-limit protection, FIFO/requeue order under `.Reject` |
| `queue_drop_oldest` | 200 | `QUE-01`..`QUE-06`: exact eviction accounting and conservation under `.DropOldest` |
| `memory_governor` | 250 | `MEM-01`..`MEM-05`: global cap, per-pool caps, overflow/over-release rejection, atomic cross-pool transfers |
| `daykey_bisection` | 200 | `STR-05`, `BUD-03`: Gregorian/leap-year `DayKey` round-trip and binary-search bounds matching linear scan |
| `retention_invariants` | 200 | `RET-01`..`RET-05`: protects `today`, future partitions, and non-partition entries; preserves entry/byte conservation |

## 2. Exhaustive Model Checking (`verify.Model` BFS)

Source: [src/core/verify_tests.blood](src/core/verify_tests.blood)

- **Target:** `IncidentMachine` (`IncModel` with `fail_threshold = 2`, `recover_threshold = 2`, `max_ts = 8`, `max_states = 5000`).
- **Actions explored:** `ProbeOk`, `ProbeFail`, `ProbeStaleFail` (timestamp strictly earlier than `last_ts_ms`).
- **Properties proved across reachable state space:**
  - `INC-01`: stale observations return `IgnoredStale` without mutating state.
  - `INC-02`: `Opened` and `Recovered` events strictly alternate with zero duplicate transitions.
  - `INC-03`..`INC-05`: threshold discipline and positive thresholds hold on every state.

## 3. Planted-Bug Mutation Gate (`verify.breaks`)

Source: [src/core/verify_tests.blood](src/core/verify_tests.blood)

Every major checker is verified to actually **catch** injected defects via `verify.assert_all_break`:

1. `queue drops without accounting` — decrements `dropped` by 1 after eviction; caught by `QUE-01`.
2. `budget exceeds global limit` — forces `total_used` to `global_limit + 1` while keeping pool sum consistent; caught by `MEM-01`.
3. `incident emits duplicate Opened` — sets duplicate-open flag on repeated failures while open; caught by `INC-02` BFS model check.
4. `retention deletes today partition` — attempts to delete `today`; caught by `RET-01`.

## 4. Deterministic Full-Pipeline Simulation

Source: [src/sim_tests.blood](src/sim_tests.blood)

- **Configuration:** 200 randomized trials (`crimson_full_sim`), each executing 5–35 random steps across randomized `DayKey` bases and queue overflow policies (`.Reject` or `.DropOldest`).
- **Randomized Operations:**
  - **Ingest (`op == 0`):** Sends OTLP JSON containing secret `TOPSECRET99`, asserts HTTP `200` and zero secret leakage after redaction, reserves `IngestBody` bytes in `MemoryGovernor`, enqueues into `BoundedQueue`, and transfers/releases memory reservations.
  - **Fault Injection (`op == 1`):** Injects transient write failures (`fail_next_writes = 1`), ambiguous commits (`ambiguous_commit_next = true`, committing data while returning a transport error), and `disk_full` toggles against `MemoryStore`.
  - **Writer Flush (`op == 2`):** Runs `flush_one_batch_memory` with retry-same-batch semantics and idempotency verification, mirrors keys into an independent `shadow_committed` set, and re-scans every stored payload for unredacted secrets.
  - **Retention Under Clock Jumps (`op == 3`):** Executes `run_retention_pass_memory` with random clock jumps of `-5..+5` days and checks strict `DayKey` validity for every surviving batch.
  - **Incident Lifecycle & Outbox (`op == 4`/`5`):** Advances `IncidentMachine` with monotonic timestamps, asserts strict alternation against an independent shadow boolean/counter pair, enqueues alerts into `OutboxQueue`, and prunes expired outbox entries.
- **Step-by-Step Shadow Invariants:** After **every** single step, the simulation asserts `gov.invariants_hold()`, `queue.stats().invariants_hold()`, `incident.invariants_hold()`, exact parity between shadow and machine `opened_count` / `recovered_count`, and `store.batch_order.len() == store.batches.len()`.

## 5. Cancellation Safety Test

Source: [src/sim_tests.blood](src/sim_tests.blood)

Verifies that aborting mid-pipeline leaks zero memory reservations or queued items:
- Cancelling after `IngestBody` reservation leaves `gov.total_used == 0`.
- Cancelling after `drain_batch` and before ack restores items in-order via `requeue_front`, leaving `queued_items == 1`, `in_flight_items == 0`, `dropped == 0`, and `gov.total_used == 0`.

## 6. Native Embedded TursoDB Tests

Source: [src/db/turso/native.blood](src/db/turso/native.blood)

Complements the deterministic in-memory simulation with real on-disk tests against statically embedded TursoDB (`turso_sqlite3`):
- Opens a temp database file on disk and asserts `PRAGMA journal_mode` returns `"mvcc"`.
- Applies all 13 v1 schema DDL statements.
- Verifies idempotent duplicate-batch handling (`INSERT OR IGNORE` + `sqlite3_changes64`).
- Opens **two concurrent connections** inside the same process, writing on connection 2 while connection 1 stays open and reads updated counts.
- Closes and reopens from disk, asserting exact payload bytes survive restart.

## 7. Expanded Exhaustive, Differential & Redaction Tests

Source: [src/verify_extra_tests.blood](src/verify_extra_tests.blood)

- **Exhaustive retention (`1,024` subsets):** Evaluates every subset of 10 consecutive days across `retention_days = 1..=3` plus a metadata file (`RET-01`..`RET-05`).
- **10-year clock jumps:** Verifies both backward (`-3,650` days, nothing at/after clock deleted) and forward (`+3,650` days, keeps newest data-bearing day) retention jumps.
- **Wider `IncidentMachine` BFS:** `max_ts = 10`, thresholds `2/3`, `max_states = 25_000`, exercising `Ok`, `Fail`, `StaleOk`, and `StaleFail`.
- **Differential `summarize_services`:** 200 random rollup trials checked against naive manual aggregation (`requests`, `errors`, `total_duration_ns`, `max_duration_ns`).
- **Redaction corpus & idempotency:** 500 randomized trials (`Bearer`, URL creds, JSON `password`, `api_key`, combined tokens) checking zero leak and byte-identical second pass.
  - **Real bug caught:** This property test discovered that running `redact_sensitive_keys` before `redact_auth_schemes` masked `"Bearer"` to `"******"` and left the token tail unredacted in `"Authorization: Bearer <token>"`. Fixed in [src/pipeline/redact.blood](src/pipeline/redact.blood) by running `redact_auth_schemes` and `redact_known_prefixes` before `redact_sensitive_keys`.

## 8. Live Binary Verification (Linux musl static ELF)

Verified once against the compiled `x86_64-unknown-linux-musl` static binary (`17.37 MiB`) before cleanup:

| Suite | Result |
| --- | --- |
| `SIGKILL` durability (15 cycles under load, `450 ms` post-ingest) | **PASS** — `60/60` batches survived, `journal_mode = "mvcc"` intact after every crash |
| Raw DB & `/api/patterns` secret-leak scan (`250` reqs, `1,000` unique secrets) | **PASS** — `0/1,000` leaked across `crimson.db`, `crimson.db-log`, `crimson.db-wal`, and `/api/patterns` |
| Concurrent HTTP stress & fuzz | **PASS** — `120/120` valid requests (`40` workers, all `200`), `250` malformed protobuf bodies, `6` truncated sockets, `/api/health` returned `200` |
| MCP stdio fuzz | **PASS** — valid `initialize` + `300` malformed/unknown/empty lines (`exit = 0`) |
| Live soak (`15 s`, `20,767` ingests + `1,038` concurrent reads) | **PASS** — FDs flat (`10 -> max 11 -> 10`), RSS `15.34 -> 32.78 MiB` |

## Scope & What Is Not Simulated

- The deterministic simulation runs against `MemoryStore` + `FaultPlan`, not against TursoDB's C storage layer under `dm-flakey` power-loss or `strace` `fsync`-order auditing.
- Live testing against real external collectors (OTel Collector, Prometheus, Grafana Alloy), `openssl s_server` TLS/certificate matrices, and full-disk (`ENOSPC`) fault injection are not yet automated.
- All **81** unit, property, model-check, mutation, interop, simulation, differential, and native TursoDB tests run via `blood test`.

## Reproduce

```sh
blood test
```
