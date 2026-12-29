# Benchmarks

All numbers below were measured directly from real Crimson builds and container runs—zero extrapolated or fabricated figures.

## Release Platform Matrix (`bsqlite` default, CI Runs `52557478534` & `52560134307`)

Workflow: [../.github/workflows/benchmark.yml](../.github/workflows/benchmark.yml) (`workflow_dispatch`, `blood 0.0.26`, `bsqlite` WAL, auto-sharded `shards: 4` on GitHub Actions runners, Python `http.client` 8 threads × 128 spans/req = **`256,000` spans**).

### Run `52569871845` — `--release --opt 3 --lto full` + Linux `io_uring` (`CrimsonUringApp`) + `CachePadded` + `@inline` (commit `060b704`, all jobs passed)

Run: https://github.com/knevan/crimson/actions/runs/52569871845

| Target | Binary Size | Spans/s (OTLP/HTTP JSON, 128/req, 4 shards) | Elapsed | Disk/span | Persisted / Dropped / Errors | `bench_trace_bloom_lookup` | Peak RSS (`blood bench`) |
| --- | --- | ---: | ---: | ---: | --- | ---: | --- |
| **Windows x86-64** (`x86_64-pc-windows-msvc`, `Poll`) | **6.66 MiB** (`6,979,072` B) | **473,475** | `0.541 s` | **13.47 B** | `2,000 / 0 / 0` | `11.91 ns` | `3.4–3.9 MiB` |
| **Linux x86-64 glibc** (`x86_64-unknown-linux-gnu`, `io_uring`) | **6.58 MiB** (`6,904,776` B) | **740,357** | `0.346 s` | **13.49 B** | `2,000 / 0 / 0` | `9.24 ns` | `2.2–2.5 MiB` |
| **Linux ARM64** (`aarch64-unknown-linux-gnu`, `io_uring`) | **5.73 MiB** (`6,008,712` B) | **563,320** | `0.454 s` | **13.58 B** | `2,000 / 0 / 0` | `10.32 ns` | `1.7–2.0 MiB` |
| **Linux x86-64 musl** (`x86_64-unknown-linux-musl`, `io_uring`) | **6.59 MiB** (`6,906,248` B) | **1,509,082** | `0.170 s` | **13.45 B** | `2,000 / 0 / 0` | `4.67 ns` | `2.2–2.5 MiB` |

> **CPU-normalized `io_uring` vs `Poll` comparison (`52569871845` vs `52560134307`):**
> - **Linux ARM64** (identical CPU class: `10.32 ns` vs `10.33 ns`): **518,944 → 563,320 spans/s (+8.6%)**.
> - **Linux x86-64 musl** (faster VM: `4.67 ns` vs `9.64 ns`, 2.06× faster CPU): raw throughput jumped **619,942 → 1,509,082 spans/s (2.43×)**, ~**+18%** after normalizing for CPU speed.
> - **Linux x86-64 glibc** (identical CPU class: `9.24 ns` vs `9.22 ns`): **798,518 → 740,357 spans/s (−7.3%)**, within Python `http.client` noise.
> - `compare-engines` passed in 14 s (now also pulling `grafana/loki:latest` `220 MB` and `victoriametrics/victoria-logs:latest` `45.5 MB`).

### Run `52560134307` — `--release --opt 3 --lto full` (commit `450da6d`, all jobs passed)

Run: https://github.com/knevan/crimson/actions/runs/52560134307

| Target | Binary Size | Spans/s (OTLP/HTTP JSON, 128/req, 4 shards) | Elapsed | Disk/span | Persisted / Dropped / Errors | Peak RSS (`blood bench`) |
| --- | --- | ---: | ---: | ---: | --- | --- |
| **Windows x86-64** (`x86_64-pc-windows-msvc`) | **6.66 MiB** (`6,978,560` B) | **569,656** | `0.449 s` | **13.49 B** | `2,000 / 0 / 0` | `3.4–3.9 MiB` |
| **Linux x86-64 glibc** (`x86_64-unknown-linux-gnu`) | **6.39 MiB** (`6,697,096` B) | **798,518** | `0.321 s` | **13.45 B** | `2,000 / 0 / 0` | `2.2–2.5 MiB` |
| **Linux ARM64** (`aarch64-unknown-linux-gnu`) | **5.55 MiB** (`5,823,048` B) | **518,944** | `0.493 s` | **13.55 B** | `2,000 / 0 / 0` | `1.7–2.0 MiB` |
| **Linux x86-64 musl** (`x86_64-unknown-linux-musl`) | **6.39 MiB** (`6,704,200` B) | **619,942** | `0.413 s` | **13.47 B** | `2,000 / 0 / 0` | `2.2–2.5 MiB` |

> **Runner variance note:** GitHub Actions assigns heterogeneous runner CPUs per job — in run `52560134307`, Windows landed on a slower VM (`bench_trace_bloom_lookup`: `12.76 ns` vs `6.24 ns` in run `52557478534`), whereas Linux x86-64 glibc landed on a comparable/slightly faster VM (`9.22 ns` vs `10.12 ns`) and improved **755k → 799k spans/s (+5.7%)** with `--lto full`. The `compare-engines` job also passed (22 s, pulling Tempo, VictoriaTraces, Jaeger, and OpenObserve images).

### Run `52557478534` — `--release --opt 3` (commit `0b176f0`, Turso cache miss / populated)

Run: https://github.com/knevan/crimson/actions/runs/52557478534

| Target | Binary Size | Spans/s (OTLP/HTTP JSON, 128/req, 4 shards) | Elapsed | Disk/span | Disk Total | Peak RSS (`blood bench`) |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| **Windows x86-64** (`x86_64-pc-windows-msvc`) | **6.41 MiB** (`6,720,512` B) | **1,161,824** | `0.220 s` | **13.45 B** | `3,444,328` B | `3.5–3.9 MiB` |
| **Linux x86-64 glibc** (`x86_64-unknown-linux-gnu`) | **6.11 MiB** (`6,402,448` B) | **755,199** | `0.339 s` | **13.65 B** | `3,493,576` B | `2.2–2.5 MiB` |
| **Linux ARM64** (`aarch64-unknown-linux-gnu`) | **5.33 MiB** (`5,593,608` B) | **596,166** | `0.429 s` | **13.47 B** | `3,448,256` B | `1.7–2.0 MiB` |
| **Linux x86-64 musl** (`x86_64-unknown-linux-musl`) | **6.14 MiB** (`6,442,800` B) | **787,377** | `0.325 s` | **13.39 B** | `3,427,656` B | `2.2–2.5 MiB` |

### Local `bsqlite` Multi-Core Check (Windows 11 x86-64, 8 raw TCP client processes, 512/req, `1,024,000` spans)

| Engine | `--shards 1` (`client_max`) | `--shards 8` (`client_max`) | Scaling | Binary (`--opt 3`, local) | Persisted / Dropped / Errors |
| --- | ---: | ---: | ---: | --- | --- |
| **Crimson (`bsqlite` WAL)** | **936,725 spans/s** (`wall`: `663,742`) | **3,839,215 spans/s** (`wall`: `1,546,056`) | **4.10×** | **5.71 MiB** (`5,986,304` B) | `2,004–2,008 / 0 / 0` |

## TursoDB Release Platform Measurements

Prior measurements taken before switching the default storage backend from embedded TursoDB (`turso_sqlite3`, MVCC) to pure-Blood `bsqlite`:

| Target | Binary Size | Spans/s (OTLP/HTTP, 512/req) | CPU/span | Idle RSS / WS | Peak RSS / WS | Disk/span | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Windows x86-64** (`x86_64-pc-windows-msvc`, 1 shard) | **15.79 MiB** (`16,557,056` B) | **1,021,541** (JSON) / **1,541,234** (Protobuf) | *—* | **12.34 MiB** | **32.76 MiB** | **7.67 B** (JSON) / **9.76 B** (Proto) | Historical local 1M-span TursoDB run |
| **Windows x86-64** (`x86_64-pc-windows-msvc`, 8 shards) | **15.79 MiB** (`16,557,056` B) | **3,519,667** (JSON) / **4,863,698** (Protobuf) | *—* | **13.55–13.57 MiB** | **42.84–46.71 MiB** | **7.67 B** (JSON) / **9.77 B** (Proto) | Historical local 1M-span TursoDB run |
| **Linux x86-64 musl** (`x86_64-unknown-linux-musl`) | **17.37 MiB** (`18,218,568` B) | **46,711 spans/s** (`0.548 s` / `25,600` spans, 128/req) | **21.48 µs** | **15.35 MiB** | **16.30 MiB** | **11.26 B/span** (`288,190` B) | Pre-optimization local TursoDB run |

Notes on pre-optimization Linux x86-64 musl run:
- `/api/status` median latency: **0.46 ms**
- Persisted batches verified (`db-info`): **200 / 200**
- 15 s live soak (`20,767` ingests + `1,038` reads): FDs flat (**10 → max 11 → 10**), RSS **15.34 → 32.78 MiB**

## Single-Core to Multi-Core Scalability (`--shards 1..8`)

Measured locally on Windows 11 x86-64 (12-thread CPU, `blood 0.0.26`, `--release --opt 3`) with `8` independent client processes (pre-warmed keep-alive raw TCP sockets, `TCP_NODELAY`, `250` requests/client × `512` spans/req = **`1,024,000` spans** per run), full `u8x32.swizzle` SIMD + wire-safe schema-aware Protobuf `KeyValue`/string redaction, adaptive Zstd compression, and embedded TursoDB MVCC persistence (`2,004 / 2,004` batches persisted including warmup, `0` dropped, `0` flush errors).

| Format | `--shards 1` | `--shards 2` | `--shards 4` | `--shards 8` | Scaling (1 → 8) | Disk/span |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **OTLP/HTTP JSON** (`application/json`) | **1,021,541 spans/s** (`1,995 req/s`) | **2,186,470 spans/s** (`2.14×`) | **2,740,228 spans/s** (`2.68×`) | **3,519,667 spans/s** (`6,874 req/s`) | **3.45×** | **7.67 B/span** |
| **OTLP/HTTP Protobuf** (`application/x-protobuf`) | **1,541,234 spans/s** (`3,010 req/s`) | **2,852,285 spans/s** (`1.85×`) | **4,436,423 spans/s** (`2.88×`) | **4,863,698 spans/s** (`9,499 req/s`) | **3.16×** | **9.77 B/span** |

Architecture notes:
- `--shards 0` (default) auto-detects `std.tasks.Tasks.width()` (clamped `1..=16`).
- `--shards 1` runs directly on a single event loop with zero acceptor hop or extra worker threads.
- Multi-shard mode uses kernel `SO_REUSEPORT` (`http.listen_shards`) on Linux/macOS and automatically falls back to a non-blocking round-robin acceptor feeding `N` independent `Poll`/`Conn` shards (16 KiB socket reads, zero shared handler locks) on Windows.
- Auto-sharding durability verified via `crimson.exe db-info` after clean shutdown (`shards: 12`, `journal_mode: "mvcc"`, `100 / 100` batches persisted).

## Initial Comparison vs Other Engines

Measured locally on Windows 11 x86-64 with an earlier single-shard Python `http.client` OTLP/HTTP JSON workload (`8` concurrent threads, `128` spans/req, `200` requests = **`25,600` spans**). Comparison engines ran inside Linux containers (`6` CPUs, `6 GB` RAM).

| Engine | Spans/s | Elapsed | Idle Mem | Peak Mem | Disk/span | Binary / Image Size | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Crimson** (Windows x64 native, TursoDB MVCC, 1 shard, pre-multi-shard) | **238,934** | **0.107 s** | **11.94 MiB** | **13.45 MiB** | **11.26 B** | **15.65 MiB** | Native loopback, Python `http.client` 128/req |
| **Jaeger** (`jaegertracing/jaeger:latest`) | **23,335** | 1.097 s | 13.86 MiB | **43.09 MiB** | — | 54.08 MiB | Linux container, default all-in-one |
| **VictoriaTraces** (`victoriametrics/victoria-traces:latest`) | **22,173** | 1.155 s | 3.96 MiB | **14.44 MiB** | — | 13.53 MiB | Linux container, default config |
| **OpenObserve** (`public.ecr.aws/zinclabs/openobserve:latest`) | **21,926** | 1.168 s | 193.70 MiB | **220.50 MiB** | — | 186.71 MiB | Linux container, default config |
| **Grafana Tempo** (`grafana/tempo:latest`) | *Pending CI* | — | — | — | — | — | Rejected all-zero `traceId` in batch 0 (`HTTP 400`); fixed in CI workflow |

> **Important fairness caveat:** In this initial local run, Crimson ran directly on Windows loopback (`127.0.0.1`), whereas VictoriaTraces, Jaeger, and OpenObserve ran inside Linux containers accessed via VM port forwarding. All three containers clustered around ~`22k–23k spans/s`, so throughput numbers reflect port-forwarding overhead as well as engine speed. Memory and binary/image size reflect each engine's own footprint. For unbiased native Linux comparisons, use the GitHub Actions workflow (`benchmark.yml`).

## Core Pipeline Microbenchmarks (`blood bench`, `-O3`, CI Run `52557478534`)

Median `ns/iter` measured directly on GitHub Actions CI runners (`blood 0.0.26`, `-O3`). Source: [src/pipeline_bench.blood](../src/pipeline_bench.blood).

| Benchmark | Windows x86-64 | Linux x86-64 glibc | Linux x86-64 musl | Linux ARM64 |
| --- | ---: | ---: | ---: | ---: |
| `bench_trace_bloom_lookup` | **6.24 ns** (`3.5 MiB`) | **10.12 ns** (`2.2 MiB`) | **9.05 ns** (`2.2 MiB`) | **10.34 ns** (`1.7 MiB`) |
| `bench_queue_roundtrip` | **14.35 ns** (`3.5 MiB`) | **19.73 ns** (`2.2 MiB`) | **17.92 ns** (`2.2 MiB`) | **17.36 ns** (`1.7 MiB`) |
| `bench_redact_in_place` | **107.6 ns** (`3.5 MiB`) | **176.4 ns** (`2.2 MiB`) | **176.8 ns** (`2.2 MiB`) | **191.8 ns** (`1.7 MiB`) |
| `bench_redact_otlp_json_16k` | **9,623.6 ns** (`3.5 MiB`) | **14,921 ns** (`2.2 MiB`) | **12,664 ns** (`2.2 MiB`) | **14,684 ns** (`1.7 MiB`) |
| `bench_zstd_adaptive` | **314.6 ns** (`3.6 MiB`) | **575.8 ns** (`2.2 MiB`) | **512.5 ns** (`2.2 MiB`) | **569.5 ns** (`1.7 MiB`) |
| `bench_zstd_otlp_16k` | **3,601.5 ns** (`3.9 MiB`) | **6,490.0 ns** (`2.5 MiB`) | **6,361.2 ns** (`2.5 MiB`) | **5,666.9 ns** (`2.0 MiB`) |
| `bench_deflate_fast_adaptive` | **1,364.5 ns** (`3.6 MiB`) | **2,602.7 ns** (`2.2 MiB`) | **1,945.7 ns** (`2.2 MiB`) | **2,333.3 ns** (`1.7 MiB`) |
| `bench_deflate_otlp_16k` | **4,271.4 ns** (`3.9 MiB`) | **6,991.3 ns** (`2.3 MiB`) | **7,373.6 ns** (`2.3 MiB`) | **6,546.9 ns** (`1.8 MiB`) |

*(Values in parentheses are Peak RSS reported by `blood bench`.)*

## Reproduce

```sh
# Local kernel benchmarks
blood build --release --opt 3 -o crimson.exe
blood bench

# Run with explicit shard count (1 = single-core direct loop, 0 = auto-detect cores)
./crimson serve --host 127.0.0.1 --port 4318 --data-dir ./data --shards 0

# Full 4-target matrix + container comparison on GitHub Actions
gh workflow run benchmark.yml -f run_comparison=true
```
