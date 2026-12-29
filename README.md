# Crimson

**Single-binary observability, telemetry, uptime monitoring, and alerting engine.**

No external database server, no JVM, no container stack, and no Turso Cloud / `libsql` / `sqld` dependency, just one self-contained executable written in [Blood](https://github.com/anomalyco/blood) (`0.0.26`) backed by pure-Blood **`bsqlite`** (SQLite 3, WAL) by default, with an optional native **TursoDB** (`tursodatabase/turso`, MVCC) driver isolated under [turso/](turso/). On Linux (`--opt 3 --lto full`, `io_uring`), it ships as a **6.59 MiB** static x86-64 musl binary (**5.73 MiB** ARM64) ingesting **740k–1.51M spans/s** on GitHub Actions CI runners (see [benchmarks](docs/benchmark.md)).

[Releases](https://github.com/knevan/crimson/releases) · [Benchmarks](docs/benchmark.md) · [Limitations](docs/limitation.md)

## Features

- **Pure-Blood SQLite Default (`bsqlite`) + Optional TursoDB:** Default builds store telemetry in SQLite 3 (WAL mode) via `bsqlite` with zero native database dependencies, schema migrations on open, idempotent `(node_instance_id, batch_seq)` batch writes, and a background periodic flusher (`250 ms` interval or `64`-batch threshold). An optional native TursoDB (`tursodatabase/turso`, MVCC) driver lives in [turso/](turso/).
- **Multi-Protocol Ingestion:** OTLP/HTTP (`/v1/traces`, `/v1/logs`, `/v1/metrics` — JSON & protobuf), OTLP/gRPC decoding, Prometheus Remote Write (`/api/v1/write`, Snappy), and Loki Push (`/loki/api/v1/push`, JSON & protobuf).
- **In-Place Secret Redaction:** Zero-allocation redaction before queuing/persistence covering auth headers, URL credentials, common secret key patterns, JWTs, PEM blocks, Luhn-validated payment cards, and optional entropy rules.
- **Bounded Resources & Safety:** 5-pool `MemoryGovernor`, bounded FIFO `BoundedQueue` (`Reject` / `DropOldest` + half-limit writer protection), SHA-256 constant-time ingest token auth, and GCRA per-key rate limiting.
- **Analytics & Indexing:** Adaptive Zstd compression (raw bypass when incompressible), KLL latency sketches, Bloom trace filters, Roaring64 posting bitmaps, critical-path trace analysis, service dependency graphs, Drain-inspired log pattern mining, error fingerprinting, and retention planning.
- **Uptime Probes & Host Metrics:** Monotonic probe scheduler with IPv4/IPv6 SSRF guard, HTTP/DNS/TLS/heartbeat checks, Prometheus scrape parser, and Linux `/proc` + cgroups v2 host metrics collection.
- **Alerting & Routing:** Log count, metric threshold (with missing-data handling), seasonal anomaly, SLI, error regression, and multi-window SLO burn-rate evaluators; quiet hours with midnight wrap-around; bounded deduplicating outbox across 7 channel formatters.
- **HTTP API, SSE, CLI & MCP:** Live `/api/health`, `/api/status`, `/api/patterns`, `/api/v1/query`, `/api/stream` (SSE), `/openapi.json`, `db-info`, scriptable CLI subcommands, and read-only JSON-RPC 2.0 MCP stdio server (`crimson mcp`) with `<untrusted_telemetry>` framing.
- **Verification-First Core:** Property tests, exhaustive BFS model checking, planted-bug mutation gates, deterministic full-pipeline simulation, and live `SIGKILL`/secret-leak/fuzz/soak suites ([docs/simulation.md](docs/simulation.md)).

## Quick Start

Download a prebuilt binary for your platform from [GitHub Releases](https://github.com/knevan/crimson/releases) (no compiler or external database required):

| Platform | Portable Binary | Native Binary (`BLOOD_CPU=native`) |
|---|---|---|
| Windows x86-64 | `crimson-windows-x86_64.exe` | `crimson-windows-x86_64-native.exe` |
| Linux x86-64 (static musl) | `crimson-linux-x86_64-musl` | `crimson-linux-x86_64-musl-native` |
| Linux x86-64 (glibc) | `crimson-linux-x86_64-gnu` | `crimson-linux-x86_64-gnu-native` |
| Linux ARM64 | `crimson-linux-arm64` | `crimson-linux-arm64-native` |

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
blood build --release --opt 3 --lto full --strip-blame

# Non-portable native build tuned for the current CPU
BLOOD_CPU=native blood build --release --opt 3 --lto full --strip-blame
```

3. Optional — cross-compile a static Linux x86-64 musl binary from Windows:

```powershell
$env:BLOOD_MUSL_SYSROOT = "path\to\musl-sysroot"
blood build --release --opt 3 --lto full --strip-blame --target x86_64-unknown-linux-musl -o crimson
```

4. Optional — build the minimal-size **TursoDB** static library (`turso/vendor/lib/`) for the optional `crimson.turso` driver (see [turso/README.md](turso/README.md)):

```sh
git clone --depth 1 --branch v0.9.0-pre.11 https://github.com/tursodatabase/turso.git /tmp/turso-src
CARGO_PROFILE_RELEASE_OPT_LEVEL=z \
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
- **Rust stable toolchain (`cargo`)** — *optional*, only needed when rebuilding the optional `turso_sqlite3` static library in [turso/](turso/)
- **musl toolchain** *(optional, for static Linux builds)* — `musl-tools` on Ubuntu/Debian, or `BLOOD_MUSL_SYSROOT` when cross-compiling from Windows
- **Python 3** *(optional)* — used by the end-to-end ingest benchmark workflow

Common development commands:

```sh
blood check   # Type-check and verify modules
blood lint    # Static lint checks (blood-lint.json)
blood test    # Unit, property, model-check, and simulation tests
blood bench   # Kernel benchmarks
```

## Honest Limitations

Crimson is early-stage (`0.1.0`) software built on a pre-alpha language toolchain (`blood 0.0.26`). Notable current limitations:

- **Single-process MVCC file lock:** TursoDB MVCC allows concurrent multi-connection read/write *within one process*, but a second OS process opening the same `.db-log` file fails with `SQLITE_CANTOPEN` (`rc=14`).
- **Pre-production toolchain & crypto warning:** Blood `0.0.26` marks `std.crypto`, `std.hash`, and TLS packages as unaudited and pre-1.0.
- **No `macOS` builds:** Supported targets are Windows x86-64, Linux x86-64, and Linux ARM64.
- **Periodic flush window:** Telemetry sits in a bounded in-memory channel (`cap = 1024`) for up to `250 ms` (or `64` batches) before committing to TursoDB; a hard `SIGKILL` can lose that window, and extreme bursts can increment `flush_dropped`.
- **Self-hosted CDC sync & several CLI subcommands are still partial:** Local MVCC storage, live HTTP ingest, redaction, pattern mining, MCP stdio, and `db-info` are wired end-to-end; `--sync-server` CDC transport and full historical query wiring across every CLI verb are not yet complete.

Read the full breakdown in [docs/limitation.md](docs/limitation.md).

## License

Licensed under the **Apache License, Version 2.0**.
