# Crimson Behavioral Specification & Invariants

This document defines the formal behavioral invariants for Crimson. Every invariant has a stable ID referenced by unit tests, property tests, model checks, and future simulation suites.

## 1. Storage (`STR`)

- **STR-01 (Idempotent Batch Writes):** Each telemetry batch is uniquely identified by `(node_instance_id, batch_seq)` where `batch_seq` is strictly monotonic within a process instance. Retrying the same batch MUST NOT duplicate records.
- **STR-02 (Schema Version Safety):** Readers and writers MUST reject unknown schema versions higher than the binary supports rather than silently misinterpreting data.
- **STR-03 (Atomic Rollups):** Batch payload blobs and their corresponding rollup/index notes MUST be committed within the same database transaction.
- **STR-04 (Lossless Compression Bypass):** Compressed blobs are stored only when `compressed_len < raw_len`; otherwise raw uncompressed bytes are stored to avoid expansion and wasted CPU.
- **STR-05 (Partition Key Validity):** Every UTC day partition key `DayKey { year, month, day }` satisfies `1970 <= year <= 9999`, `1 <= month <= 12`, and `1 <= day <= days_in_month(year, month)` including leap-year rules.

## 2. Unified Memory Governor (`MEM`)

- **MEM-01 (Hard Global Bound):** At all times, `total_used == sum(pool_used[p] for all p) <= global_limit`.
- **MEM-02 (Per-Pool Bound):** For every pool `p` with a configured hard cap `pool_cap[p]`, `pool_used[p] <= pool_cap[p]`.
- **MEM-03 (No Underflow / Over-Release):** Releasing more bytes than currently reserved in a pool MUST fail with an explicit error and leave all counters unchanged.
- **MEM-04 (No Overflow):** Adding reservation bytes uses overflow-safe arithmetic; requests that would overflow `u64` or exceed global/pool limits fail cleanly without partial state mutation.
- **MEM-05 (Atomic Transfer):** Transferring bytes between pools preserves `total_used` exactly and either succeeds completely (checking destination cap) or leaves both pools unchanged.

## 3. Bounded Ingestion Queue (`QUE`)

- **QUE-01 (Exact Conservation):** At every state transition (enqueue, reject, evict, drain, ack, requeue), `accepted == flushed + dropped + queued`.
- **QUE-02 (Byte & Item Capacity):** `queued_items <= max_items` and `queued_bytes <= max_bytes` always hold.
- **QUE-03 (Writer Half-Limit Protection):** A single item may only be admitted if `item_bytes <= max_bytes / 2`, preventing a single oversized payload from starving or deadlocking the batch writer.
- **QUE-04 (Strict FIFO Order):** Items are drained in strict enqueue order. Requeuing an unacknowledged in-flight batch restores it to the front in original order without reordering behind newer items.
- **QUE-05 (Policy Determinism):**
  - `OverflowPolicy.Reject`: rejects the incoming item without evicting any queued item; increments `rejected` and leaves `accepted`, `dropped`, `queued` consistent.
  - `OverflowPolicy.DropOldest`: evicts the minimum number of oldest queued items required to fit the incoming item (recording each eviction in `dropped`), then admits the incoming item.
- **QUE-06 (In-Flight Conservation):** While a batch is drained for flushing (`in_flight`), it remains counted as `queued` until explicitly acknowledged (`ack` moves it from `queued` to `flushed`) or abandoned (`drop_in_flight` moves it from `queued` to `dropped`).

## 4. Incident & Health State Machine (`INC`)

- **INC-01 (Monotonic Timestamp Guard):** Observations with `timestamp_ms < last_ts_ms` are rejected/ignored as stale without mutating state, counters, or emitting events.
- **INC-02 (Alternating Incident Lifecycle):** Emitted `Opened` and `Recovered` events strictly alternate: `Opened` may only occur when no incident is open; `Recovered` may only occur when an incident is open.
- **INC-03 (Threshold Discipline):**
  - Transitioning to `Down` (and emitting `Opened`) requires `fail_threshold` consecutive failures.
  - Transitioning from `Down` to `Recovered` (and emitting `Recovered`) requires `recover_threshold` consecutive successes.
- **INC-04 (Healthy Reset):** Any failure resets the recovery counter; any success resets the failure counter (unless already in `Unknown` -> `Healthy` transition).
- **INC-05 (Positive Thresholds):** `fail_threshold >= 1` and `recover_threshold >= 1`.

## 5. Retention Planner (`RET`)

- **RET-01 (Today & Future Protection):** Partitions with `day >= today` are NEVER selected for deletion, even when `retention_days` is small or the wall clock jumps backward.
- **RET-02 (Non-Partition Protection):** Non-partition entries (metadata, configs, auxiliary files) are NEVER selected for deletion.
- **RET-03 (Data-Bearing Day Counting):** Retention keeps the most recent `retention_days` distinct UTC days that actually contain data (`batch_count > 0` and `day <= today`). Empty days do not consume retention budget.
- **RET-04 (Minimum Day Floor):** `retention_days >= 1`.
- **RET-05 (Deterministic Ordering):** Deleted and kept partition lists are ordered deterministically by `DayKey` ascending.

## 6. Alerts & Notification Safety (`ALR`)

- **ALR-01 (Monotonic Pauses):** Silence/pause windows are evaluated against monotonic clocks where possible so wall-clock jumps cannot skip or prematurely expire a pause.
- **ALR-02 (Quiet Hours Wrap-Around):** Recurring quiet-hour windows support midnight wrap-around (e.g., `22:00` to `06:00`) cleanly.
- **ALR-03 (At-Least-Once Deduplication):** Notifications carry a stable incident identifier for downstream deduplication.

## 7. Security & Configuration (`SEC`)

- **SEC-01 (Strict Config Parsing):** Unknown keys in TOML configuration are rejected with actionable key-path errors so typos never silently revert to insecure defaults.
- **SEC-02 (Secret Redaction):** Tokens, passwords, and authenticated URLs are wrapped in `std.Redacted` and MUST NOT appear in `Show`, logs, config validation errors, or hot-reload diffs.
- **SEC-03 (Hot-Reload Atomicity):** Hot-reload config diffs are computed only after the candidate configuration passes full validation. Invalid reloads leave the active configuration unchanged.
- **SEC-04 (Safe Defaults):** Pipeline memory budget satisfies `memory_budget_bytes >= 2 * max_body_bytes`, `max_body_bytes > 0`, `request_timeout_ms > 0`, and non-loopback binds default to requiring authentication.

## 8. Identifiers & Performance Budgets (`BUD`)

- **BUD-01 (Fixed-Width IDs):** `TraceId` is always 16 bytes (128-bit) and `SpanId` is always 8 bytes (64-bit). All-zero IDs are explicitly distinguished via `is_valid()` / `is_zero()`.
- **BUD-02 (Canonical Keys):** `ServiceKey`, `EnvKey`, and `VersionKey` reject empty strings, ASCII control characters, and lengths exceeding their configured maximum.
- **BUD-03 (Bounded Analytics Windows):** `TimeRange` enforces `start <= end`, and day/range bisection covers all intersecting UTC days without gaps or duplicates.
