# Limitations

This document records Crimson's current real-world limitations, measured caveats, and incomplete surfaces as of `0.1.0` (`blood 0.0.26`, default pure-Blood `bsqlite`, optional embedded TursoDB `v0.9.0-pre.11` / `3.50.4`).

## 1. Storage (`bsqlite` Default & Optional TursoDB)

- **`bsqlite` single-value limit:** Pure-Blood `bsqlite` caps a single stored batch/value at `64 MiB` (`67,107,840` bytes). Default Crimson request limits (`4 MiB` on `serve`, `1 MiB` on `web`) stay well below this bound.
- **Single-process file lock for optional TursoDB MVCC:** Verified live on Alpine Linux (`kiri`): while a TursoDB-backed `crimson serve` holds `crimson.db` / `crimson.db-log` open in MVCC mode, running a second OS process such as `crimson db-info --data-dir <same_dir>` fails with `rc=14` (`SQLITE_CANTOPEN`). Concurrent read/write MVCC works across multiple connections inside a **single process**, not across separate OS processes sharing one file.
- **Storage formats are not interchangeable in-place:** Switching between default `bsqlite` (SQLite 3 WAL) and optional TursoDB (`.db-log` MVCC) requires separate `--data-dir` paths or an export/import step.
- **No Turso Cloud / `libsql` / `sqld` / Hrana:** By design, optional TursoDB support in `turso/` targets pure TursoDB (`tursodatabase/turso`) only.
- **Self-hosted CDC sync transport not yet wired:** `ConnectionConfig.local_with_sync_server` and `NativeOptions.with_sync_server` validate configuration, but `NativeDriver.sync_cdc` currently returns a placeholder `SyncResult { synced_frames: 0, remote_lag_ms: 0 }` and does not yet perform live HTTP/CDC `push`/`pull` against a remote `--sync-server`.
- **Local at-rest encryption not yet wired:** `NativeOptions.encryption_key` is validated and wrapped in `std.Redacted<str>`, but key forwarding into TursoDB's C API is not yet wired.
- **Optional TursoDB staticlib build prerequisite:** Default Crimson builds require zero native DB libraries (`bsqlite` is pure Blood). Developers opting into `turso/` (`crimson.turso`) must supply `turso/vendor/lib/turso_sqlite3.lib` (Windows) or `turso/vendor/lib/libturso_sqlite3.a` (Linux); CI builds and caches minimal-size (`opt-level = "z"`, `lto = "fat"`) staticlibs automatically.

## 2. Durability & Flush Window

- **Bounded crash-loss window:** `crimson serve` buffers ingested batches in a bounded `std.sync.Channel` (`cap = 1024`) and flushes them on a background periodic loop every `250 ms` or at `64` batches. Graceful `SIGINT`/`SIGTERM` drains all queued batches before closing TursoDB, and a forced kill after the `250 ms` window preserves committed batches (verified on Windows with `Stop-Process -Force`). However, data still in memory during an abrupt `SIGKILL` within that `250 ms` window is lost.
- **Overflow drops under extreme burst:** If producers fill the `1024`-batch flush channel faster than TursoDB commits, `try_send` drops the excess batch non-blockingly and increments `flush_dropped` instead of blocking the HTTP reactor.
- **Windows signal handling:** On Linux, `std.sys.Signals` catches `SIGINT`/`SIGTERM` for graceful drain. On Windows, `Stop-Process -Force` terminates immediately without giving the process a drain hook.
- **No runtime reload for flush knobs yet:** `DEFAULT_FLUSH_INTERVAL_MS` (`250`) and `DEFAULT_FLUSH_BATCH_SIZE` (`64`) are configurable in `ServerOptions`, but not yet exposed as CLI flags on `crimson serve`.

## 3. Runtime & Feature Completeness

- **Historical query endpoints & CLI verbs:** Core analytics modules (`traces`, `services`, `logs`, `errors`, `metrics`, `deploys`, `export`, `rules`, `probe`) are implemented and unit-tested, while the live HTTP handler currently wires `/v1/traces`, `/v1/logs`, `/v1/metrics`, `/api/v1/write`, `/loki/api/v1/push`, `/api/health`, `/api/status`, `/status`, `/api/patterns`, `/api/v1/query`, `/api/stream`, `/openapi.json`, and `db-info`. Full SQL-backed historical queries across every CLI subcommand (`logs`, `spans`, `metrics`, `services`, `errors`, `deploys`, `uptime`, `slo`, `export`, `query`) are not yet connected to live TursoDB queries.
- **Windows host metrics:** Linux `/proc` and cgroups v2 host metrics collection is live and verified on Alpine Linux WSL2 (`kiri`, returning real `host_mem_available_bytes`). Windows host metrics collection is a no-op (`host_mem_available_bytes: 0`).
- **OTLP/gRPC transport:** Wire decoding and framing exist in `src/pipeline/otlp_grpc.blood`, but the live server currently listens on HTTP/1.1 only.
- **Single-listener HTTP runtime:** `crimson serve` binds IPv4 only (`parse_ipv4_host_u32`); IPv6 bind literals and built-in TLS termination are not yet wired into `run_http_server`.
- **Single-day partition stamp in live ingest:** `CrimsonHandler` currently uses a fixed `today` placeholder rather than updating the UTC `DayKey` dynamically from the wall clock on every batch.
- **MCP tool reads:** `crimson mcp` performs live JSON-RPC 2.0 `initialize` and frames tool results in `<untrusted_telemetry>`, returning live TursoDB batch/byte counters rather than executing full per-tool analytical queries yet.
- **No `macOS` support:** Release workflows and native builds target Windows x86-64, Linux x86-64, and Linux ARM64 only.

## 4. Toolchain, Security & Verification Caveats

- **Pre-alpha language & unaudited crypto:** Blood `0.0.26` explicitly notes that the language is pre-1.0 without backwards-compatibility guarantees, and that `std.crypto`, `std.hash`, and TLS packages are unaudited and not recommended for production security-critical deployments.
- **TursoDB pre-release engine:** The embedded C binding comes from `tursodatabase/turso` (`turso_sqlite3 v0.9.0-pre.11`, reporting SQLite compatibility version `3.50.4`). MVCC semantics and file formats may evolve upstream.
- **Simulation scope:** Deterministic simulation runs against `MemoryStore` + `FaultPlan`, not against the real C TursoDB storage engine under OS power-loss injection (`dm-flakey`). Live crash testing currently covers 15 `SIGKILL` cycles on Alpine Linux WSL2 (`kiri`) and forced kill on Windows, not `strace` `fsync`-order auditing or full-disk (`ENOSPC`) fault injection. See [simulation.md](simulation.md).
- **Long-horizon soak & RSS growth:** In a 15 s soak (`20,767` ingests + `1,038` reads) on Alpine Linux WSL2, FDs stayed flat (`10 -> max 11 -> 10`), while RSS grew from `15.34 MiB` to `32.78 MiB`. Multi-hour soak runs are not yet performed.
- **External collector & TLS wire testing:** Live testing against external OpenTelemetry Collector, Prometheus `remote_write`, Grafana Alloy `loki.write`, and `openssl s_server` certificate/TLS matrices is not yet automated.
- **Static Linux binary size & debug symbols:** Windows `turso_sqlite3.lib` builds with debuginfo enabled (`~271 MB` on disk before link), though dead-stripping produces a `15.65 MiB` `crimson.exe`. Linux `libturso_sqlite3.a` is built with `CARGO_PROFILE_RELEASE_DEBUG=0` (`~105 MB` before link, `17.37 MiB` static ELF after link).
- **Test cache active for default pure-Blood builds:** Default `crimson` no longer links a native staticlib, so `blood test` verdict caching is enabled (`cached=56/81` on incremental runs). The optional `turso/` FFI driver disables caching when linked natively.

## 5. Known Minor Gaps

- `db-info` prints `crimson.db` path joining directory separators as returned by `std.path.join` (which can mix `\` and `/` on Windows, though JSON escaping itself is valid via `std.json.push_str_with`).
- The repository has `blood lint` advisory findings (such as `unwired_export`, `large_copy_struct` on `HostMetricsSnapshot`, and a few style hints). None block compilation or tests.
