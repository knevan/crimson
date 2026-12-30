# Limitations

This document records Crimson's current real-world limitations, measured caveats, and incomplete surfaces as of **`0.2.0`** (`blood 0.0.26`, default pure-Blood `bsqlite` WAL, optional embedded TursoDB `v0.9.0-pre.11` / SQLite compatibility `3.50.4`).

## 1. Storage (`bsqlite` Default & Embedded TursoDB)

- **`bsqlite` single-value limit:** Pure-Blood `bsqlite` caps a single stored batch/value at `64 MiB` (`67,107,840` bytes). Default Crimson request limits (`4 MiB` on `serve`, `1 MiB` on `web`) stay well below this bound.
- **`bsqlite` multi-row INSERT path:** Default `bsqlite` uses chunked 64-row `INSERT OR IGNORE` statements pending upstream `pub fn Database.prepare` and borrowed zero-copy blob binds. The optional `crimson-turso` backend already uses 5 cached `sqlite3_prepare_v2` statements.
- **Single-process file lock for TursoDB MVCC:** Concurrent multi-connection read/write MVCC works inside a **single OS process**, while opening the same `.db-log` file from a second OS process (e.g. `crimson db-info` while `crimson serve` is running) fails with `rc=14` (`SQLITE_CANTOPEN`).
- **Storage formats are not interchangeable in-place:** Switching between default `bsqlite` (SQLite 3 WAL) and `crimson-turso` (`.db-log` MVCC) requires separate `--data-dir` paths or an export/import step.
- **No Turso Cloud / `libsql` / `sqld` / Hrana:** By design, `turso/` targets pure embedded TursoDB (`tursodatabase/turso`) only.
- **Self-hosted CDC sync transport not yet wired:** `ConnectionConfig.local_with_sync_server` and `NativeOptions.with_sync_server` validate configuration, but `NativeDriver.sync_cdc` currently returns a placeholder `SyncResult { synced_frames: 0, remote_lag_ms: 0 }`.
- **Local at-rest encryption not yet wired:** `NativeOptions.encryption_key` is validated and wrapped in `std.Redacted<str>`, but key forwarding into TursoDB's C API is not yet wired.
- **Optional TursoDB staticlib build prerequisite:** Default `crimson` builds require zero native DB libraries. Prebuilt `crimson-turso-*` binaries and `opt-level=3` + `lto=fat` staticlibs are published in Releases; when building `crimson.turso` from source on a glibc host targeting `x86_64-unknown-linux-musl`, supply a musl unwind library (e.g. Rust's `self-contained/libunwind.a`, matching `.github/scripts/setup-musl-cc.sh`).

## 2. Durability & Flush Window

- **Bounded crash-loss window:** `crimson serve` buffers ingested batches in a bounded `std.sync.Channel` (`cap = 1024`) and flushes them on a background loop (default `--flush-interval-ms 250` or `--flush-batch-size 64`). Graceful `SIGINT`/`SIGTERM` drains queued batches before closing the database. Data still in memory during an abrupt `SIGKILL` within that window is lost.
- **Overflow drops under extreme burst:** If producers fill the `1024`-batch flush channel faster than SQLite commits, `try_send` drops excess batches non-blockingly and increments `flush_dropped` instead of blocking the HTTP reactor.
- **Windows signal handling:** On Linux, `std.sys.Signals` catches `SIGINT`/`SIGTERM` for graceful drain. On Windows, `Stop-Process -Force` terminates immediately without a drain hook.

## 3. Runtime & Feature Completeness

- **Active probe & notification scope:** HTTP/HTTPS uptime probes (with IPv4/IPv6 SSRF guard and per-phase timeouts), cron heartbeat endpoints, Prometheus `/metrics` scraping, alert evaluation, quiet hours, and sanitized webhook outbox delivery (`--config`, `--webhook-url`) are live. Active `tcp`/`dns`/`tls` certificate-expiry socket probes and SMTP email delivery remain deferred.
- **TLS scope:** Server-side TLS termination is delegated to a reverse proxy. The pure-Blood probe/webhook HTTP client supports **TLS 1.3 only** (`tls.openssl` remains optional and deferred); handshake mismatches against TLS 1.2-only targets emit an explicit TLS 1.3-only diagnostic.
- **Windows host metrics:** Linux `/proc` and cgroups v2 host metrics collection is live; Windows host metrics collection is currently a no-op (`host_mem_available_bytes: 0`).
- **TUI interactivity:** Pure-Blood `crimson tui` supports `--view overview|logs|spans|services|uptime|errors`, `--once`, and `--refresh-ms` across Windows/Linux/ARM64/musl with zero extra `ffi`. Keyboard-driven raw-mode actions (`r`/`i`/`u`, filter menu `f`, `Enter` detail+context), latency charts, and `passed_on` cross-service error grouping remain planned (see `plan.md` Section 8).
- **MCP transport:** `crimson mcp` exposes 13 live read-only analytical tools over stdio JSON-RPC 2.0 with `<untrusted_telemetry>` framing; Streamable HTTP MCP transport is not yet wired.
- **No `macOS` builds:** Supported release targets are Windows x86-64, Linux x86-64 (glibc & static musl), and Linux ARM64.

## 4. Toolchain, Security & Verification Caveats

- **Pre-alpha language & unaudited crypto:** Blood `0.0.26` is pre-1.0 without backwards-compatibility guarantees, and marks `std.crypto`, `std.hash`, and TLS packages as unaudited.
- **TursoDB pre-release engine:** The embedded C binding comes from `tursodatabase/turso` `v0.9.0-pre.11` (SQLite compatibility `3.50.4`). MVCC semantics and file formats may evolve upstream.
- **Benchmark parity & simulation scope:** Deterministic simulation runs against `MemoryStore` + `FaultPlan`, not real OS power-loss injection (`dm-flakey`). Live hard-kill crash recovery (`scripts/crash_recovery_test.py`) and 64-client flood (`scripts/stress_flood.py`) pass, but multi-hour soak runs and apples-to-apples single-machine cross-engine read-latency/full-server-RSS benchmarks against Devour `v0.1.3` remain planned (`plan.md` Section 8.A).
- **Binary sizes (`--release --opt 3 --lto full`, Run `52668736415`):** Default `bsqlite` binaries are `7.7M` (Linux ARM64), `8.7M` (Linux x86-64 glibc & static musl), and `8.8–8.9M` (Windows x86-64). Embedded `crimson-turso` binaries are `16M` (Linux ARM64), `17M` (Windows x86-64), and `18M` (Linux x86-64 glibc & static musl). Function names are retained in crash messages for debuggability.
- **Test verdict caching:** Default `crimson` pure-Blood tests support verdict caching; `turso/src` native FFI tests disable caching when linked against `libturso_sqlite3.a`. All `92` workspace tests run in `.github/workflows/ci.yml` (`Check & Test` with cached `linux-gnu` `libturso_sqlite3.a`).

## 5. Known Minor Gaps

- `db-info` prints `crimson.db` path joining separators as returned by `std.path.join` (which can mix `\` and `/` on Windows, though JSON escaping is valid).
- `blood lint` remains non-blocking in CI with minor advisory findings (`unwired_export`, `large_copy_struct`, and style hints).
