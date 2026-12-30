# Crimson

**Single-binary observability, telemetry, uptime monitoring, and alerting engine.**

No external database server, no JVM, and no container stack. Crimson ships as one self-contained executable written in [Blood](https://github.com/anomalyco/blood) that unifies telemetry ingestion, in-place secret redaction, analytics, uptime checks, alerting, and a read-only MCP server in a single process. Default builds are backed by pure-Blood **`bsqlite`** (zero native database dependencies), alongside prebuilt **TursoDB (`crimson-turso-*`, MVCC)** binaries isolated under [turso/](turso/). On Linux (Run `52668736415`, `--release --opt 3 --lto full`), default `bsqlite` binaries measure **7.7M** (ARM64) and **8.7M** (x86-64 glibc & static musl).

[Releases](https://github.com/knevan/crimson/releases) · [Benchmarks](docs/benchmark.md) · [Limitations](docs/limitation.md)

## Features

- **Pure-Blood SQLite Default (`bsqlite`) + Optional TursoDB:** Default builds store telemetry in SQLite 3 (WAL mode) via `bsqlite` with zero native database dependencies, schema migrations on open, idempotent `(node_instance_id, batch_seq)` batch writes, and a background periodic flusher (`250 ms` interval or `64`-batch threshold). An optional native TursoDB (`tursodatabase/turso`, MVCC) driver lives in [turso/](turso/).
- **Multi-Protocol Ingestion:** OTLP/HTTP (`/v1/traces`, `/v1/logs`, `/v1/metrics` in JSON and protobuf, with `gzip`/`zstd`), pure-Blood OTLP/gRPC over HTTP/2 (`h2c`) on `--grpc-port` (`:4317`) and auto-detected on `:4318`, Prometheus Remote Write (`/api/v1/write`, Snappy), and Loki Push (`/loki/api/v1/push`, JSON and protobuf).
- **In-Place Secret Redaction:** Zero-allocation redaction before queuing/persistence covering auth headers, URL credentials, common secret key patterns, JWTs, PEM blocks, Luhn-validated payment cards, and optional entropy rules.
- **Bounded Resources & Safety:** 5-pool `MemoryGovernor`, bounded FIFO `BoundedQueue` (`Reject` / `DropOldest` + half-limit writer protection), SHA-256 constant-time ingest token auth, and GCRA per-key rate limiting.
- **Analytics & Indexing:** Adaptive Zstd compression (raw bypass when incompressible), KLL latency sketches, Bloom trace filters, Roaring64 posting bitmaps, critical-path trace analysis, service dependency graphs, Drain-inspired log pattern mining, error fingerprinting, and retention planning.
- **Uptime Probes & Host Metrics:** Monotonic probe scheduler with IPv4/IPv6 SSRF guard, HTTP/DNS/TLS/heartbeat checks, Prometheus scrape parser, and Linux `/proc` + cgroups v2 host metrics collection.
- **Alerting & Routing:** Log count, metric threshold (with missing-data handling), seasonal anomaly, SLI, error regression, and multi-window SLO burn-rate evaluators; quiet hours with midnight wrap-around; bounded deduplicating outbox across 7 channel formatters.
- **HTTP API, SSE, CLI, TUI & MCP:** Live `/api/health`, `/api/status`, `/api/patterns`, `/api/stream` (SSE), `/openapi.json`, Grafana-compatible Prometheus, Loki, and Tempo endpoints (`/api/v1/query`, `/api/v1/query_range`, `/api/v1/labels`, `/api/v1/status/buildinfo`, `/loki/api/v1/query`, `/loki/api/v1/query_range`, `/api/traces/{id}`, `/ready`), pure-Blood live dashboard (`crimson tui`), full SQL-backed CLI subcommands, and read-only JSON-RPC 2.0 MCP stdio server (`crimson mcp`, 13 tools) with `<untrusted_telemetry>` framing.
- **Verification-First Core:** Property tests, exhaustive BFS model checking, planted-bug mutation gates, deterministic full-pipeline simulation, and live `SIGKILL`/secret-leak/fuzz/soak suites ([docs/simulation.md](docs/simulation.md)).

## Quick Start

Download a prebuilt binary for your platform from [GitHub Releases](https://github.com/knevan/crimson/releases) (no compiler or external database required):

| Platform | Default `bsqlite` (Portable / Native) | Embedded TursoDB `MVCC` (Portable / Native) |
|---|---|---|
| Windows x86-64 | `crimson-windows-x86_64.exe` (`8.8M`) / `crimson-windows-x86_64-native.exe` (`8.9M`) | `crimson-turso-windows-x86_64.exe` (`17M`) / `crimson-turso-windows-x86_64-native.exe` (`17M`) |
| Linux x86-64 (static musl) | `crimson-linux-x86_64-musl` (`8.7M`) / `crimson-linux-x86_64-musl-native` (`8.7M`) | `crimson-turso-linux-x86_64-musl` (`18M`) / `crimson-turso-linux-x86_64-musl-native` (`18M`) |
| Linux x86-64 (glibc) | `crimson-linux-x86_64-gnu` (`8.7M`) / `crimson-linux-x86_64-gnu-native` (`8.8M`) | `crimson-turso-linux-x86_64-gnu` (`18M`) / `crimson-turso-linux-x86_64-gnu-native` (`18M`) |
| Linux ARM64 | `crimson-linux-arm64` (`7.7M`) / `crimson-linux-arm64-native` (`7.7M`) | `crimson-turso-linux-arm64` (`16M`) / `crimson-turso-linux-arm64-native` (`16M`) |

Checksums are published alongside each release in `SHA256SUMS.txt`. Use the **portable** binary unless you know your CPU matches the CI runner architecture (`*-native` binaries are built with `BLOOD_CPU=native` and are not guaranteed to run on older CPUs).

Rename the binary to `crimson` (or `crimson.exe` on Windows) and start the live server (creates the SQLite database under `./data`):

```sh
# Make executable on Linux and put it on your PATH (optional)
chmod +x crimson

# Start live ingestion + query server (default: 127.0.0.1:4318)
crimson serve --host 127.0.0.1 --port 4318 --data-dir ./data
```

Verify the server is running and send a sample log event:

```sh
curl -s http://127.0.0.1:4318/api/health

curl -s -X POST http://127.0.0.1:4318/v1/logs \
  -H "Content-Type: application/json" \
  -d '{"resourceLogs":[{"logRecords":[{"body":{"stringValue":"password=secret123 login ok"}}]}]}'

curl -s http://127.0.0.1:4318/api/status
```

Other runtime modes:

```sh
# Read-only web/query server (default: 127.0.0.1:8080)
crimson web --host 127.0.0.1 --port 8080 --data-dir ./data

# Inspect SQLite database metadata
crimson db-info --data-dir ./data

# Read-only MCP stdio server
crimson mcp --data-dir ./data

# Live terminal dashboard (pure Blood, cross-platform)
crimson tui --data-dir ./data --view overview
```

> Want to compile Crimson yourself? See [Build from Source](#build-from-source) and [Development Requirements](#development-requirements) below.

## Build from Source

<details>
<summary>Compile Crimson from source (pure Blood, no native database library required)</summary>

1. Clone the repository and fetch Blood packages:

```sh
git clone https://github.com/knevan/crimson.git
cd crimson
blood pkg fetch
```

2. Build the default `bsqlite` release binary:

```sh
# Portable release build (max speed)
blood build --release --opt 3 --lto full

# Non-portable native build tuned for the current CPU
BLOOD_CPU=native blood build --release --opt 3 --lto full
```

3. Optional: cross-compile a static Linux x86-64 musl binary from Windows:

```powershell
$env:BLOOD_MUSL_SYSROOT = "path\to\musl-sysroot"
blood build --release --opt 3 --lto full --target x86_64-unknown-linux-musl -o crimson
```

4. Optional: provide the **TursoDB** static library (`turso/vendor/lib/`) for the isolated `crimson.turso` driver (see [turso/README.md](turso/README.md) for linking via `workspace.blood`).

   **Option A (recommended): download the prebuilt static library from [GitHub Releases](https://github.com/knevan/crimson/releases)** (no Rust/Cargo required):

   | Target | Release Asset | Save As |
   |---|---|---|
   | Windows x86-64 | `turso_sqlite3-windows-x86_64.lib` | `turso/vendor/lib/turso_sqlite3.lib` |
   | Linux x86-64 (glibc) | `libturso_sqlite3-linux-x86_64-gnu.a` | `turso/vendor/lib/libturso_sqlite3.a` |
   | Linux ARM64 | `libturso_sqlite3-linux-arm64.a` | `turso/vendor/lib/libturso_sqlite3.a` |
   | Linux x86-64 (musl) | `libturso_sqlite3-linux-x86_64-musl.a` | `turso/vendor/lib/libturso_sqlite3.a` |

   ```sh
   mkdir -p turso/vendor/lib
   # Example (Linux x86-64 glibc):
   curl -fsSL https://github.com/knevan/crimson/releases/download/v0.2.0/libturso_sqlite3-linux-x86_64-gnu.a \
     -o turso/vendor/lib/libturso_sqlite3.a
   ```

   **Option B: compile `turso_sqlite3` from source** (requires Rust/Cargo):

   ```sh
   git clone --depth 1 --branch v0.9.0-pre.11 https://github.com/tursodatabase/turso.git /tmp/turso-src
   CARGO_PROFILE_RELEASE_OPT_LEVEL=3 \
   CARGO_PROFILE_RELEASE_LTO=fat \
   CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1 \
   CARGO_PROFILE_RELEASE_DEBUG=0 \
   CARGO_PROFILE_RELEASE_STRIP=symbols \
   cargo build --manifest-path /tmp/turso-src/Cargo.toml -p turso_sqlite3 --release --lib
   mkdir -p turso/vendor/lib
   # Linux:
   cp /tmp/turso-src/target/release/libturso_sqlite3.a turso/vendor/lib/
   # Windows (PowerShell):
   # Copy-Item /tmp/turso-src/target/release/turso_sqlite3.lib turso/vendor/lib/
   ```

</details>

## Development Requirements

To modify, check, test, or benchmark Crimson locally:

- **Blood `0.0.26`** with **Clang 16+** and the platform linker
- **Rust stable toolchain (`cargo`)**: *optional*, only needed when rebuilding the optional `turso_sqlite3` static library in [turso/](turso/)
- **musl toolchain** *(optional, for static Linux builds)*: `musl-tools` on Ubuntu/Debian, or `BLOOD_MUSL_SYSROOT` when cross-compiling from Windows
- **Python 3** *(optional)*: used by the end-to-end ingest benchmark workflow

Common development commands:

```sh
blood check   # Type-check and verify modules
blood lint    # Static lint checks (blood-lint.json)
blood test    # Unit, property, model-check, and simulation tests
blood bench   # Kernel benchmarks
```

## Honest Limitations

Crimson is early-stage (`0.2.0`) software built on a pre-alpha language toolchain (`blood 0.0.26`). Notable current limitations:

- **Single-process MVCC file lock:** TursoDB MVCC allows concurrent multi-connection read/write *within one process*, but a second OS process opening the same `.db-log` file fails with `SQLITE_CANTOPEN` (`rc=14`).
- **Pre-production toolchain & crypto warning:** Blood `0.0.26` marks `std.crypto`, `std.hash`, and TLS packages as unaudited and pre-1.0.
- **No `macOS` builds:** Supported targets are Windows x86-64, Linux x86-64, and Linux ARM64.
- **Periodic flush window:** Telemetry sits in a bounded in-memory channel (`cap = 1024`) for up to `250 ms` (or `64` batches) before committing to SQLite; a hard `SIGKILL` can lose that window, and extreme bursts can increment `flush_dropped`.
- **TLS scope:** Server-side TLS termination is delegated to a reverse proxy, and the pure-Blood probe/webhook HTTP client supports TLS 1.3 only (`tls.openssl` remains optional and deferred).
- **TursoDB & deferred integrations:** Prebuilt `crimson-turso-*` binaries are published alongside default `bsqlite` binaries (and `libturso_sqlite3` staticlibs are provided if building `crimson.turso` from source via `workspace.blood`). `--sync-server` CDC transport, local at-rest encryption forwarding, active `tcp`/`dns`/`tls` certificate-expiry probes, SMTP socket delivery, and Windows/macOS native host metric bindings remain deferred.

Read the full breakdown in [docs/limitation.md](docs/limitation.md).

## License

Licensed under the **Apache License, Version 2.0**.
