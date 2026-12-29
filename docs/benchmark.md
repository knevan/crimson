# Benchmarks

All numbers below were measured directly from real Crimson builds and container runs—zero extrapolated or fabricated figures.

## Release Platform Matrix

Workflow: [../.github/workflows/benchmark.yml](../.github/workflows/benchmark.yml) (`workflow_dispatch`, covering Windows x86-64, Linux x86-64 glibc, Linux ARM64, and Linux x86-64 musl).

| Target | Binary Size | Spans/s (OTLP/HTTP, 512/req) | CPU/span | Idle RSS / WS | Peak RSS / WS | Disk/span | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Windows x86-64** (`x86_64-pc-windows-msvc`, 1 shard) | **15.79 MiB** (`16,557,056` B) | **1,021,541** (JSON) / **1,541,234** (Protobuf) | *Pending CI* | **12.34 MiB** | **32.76 MiB** | **7.67 B** (JSON) / **9.76 B** (Proto) | Local 1M-span steady-state run |
| **Windows x86-64** (`x86_64-pc-windows-msvc`, 8 shards) | **15.79 MiB** (`16,557,056` B) | **3,519,667** (JSON) / **4,863,698** (Protobuf) | *Pending CI* | **13.55–13.57 MiB** | **42.84–46.71 MiB** | **7.67 B** (JSON) / **9.77 B** (Proto) | Local 1M-span steady-state run |
| **Linux x86-64 glibc** (`x86_64-unknown-linux-gnu`) | *Pending CI* | *Pending CI* | *Pending CI* | *Pending CI* | *Pending CI* | *Pending CI* | Via GitHub Actions |
| **Linux ARM64** (`aarch64-unknown-linux-gnu`) | *Pending CI* | *Pending CI* | *Pending CI* | *Pending CI* | *Pending CI* | *Pending CI* | Via GitHub Actions |
| **Linux x86-64 musl** (`x86_64-unknown-linux-musl`) | **17.37 MiB** (`18,218,568` B) | **46,711 spans/s** (`0.548 s` / `25,600` spans, 128/req) | **21.48 µs** | **15.35 MiB** | **16.30 MiB** | **11.26 B/span** (`288,190` B) | Pre-optimization local run (CI queued) |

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

## Initial Comparison vs Other Engines (Local Windows + Kiri Containers)

Measured locally on Windows 11 x86-64 with an earlier single-shard Python `http.client` OTLP/HTTP JSON workload (`8` concurrent threads, `128` spans/req, `200` requests = **`25,600` spans**). Comparison engines ran inside **Kiri** containers (`6` CPUs, `6.2 GB` RAM) and were removed after the run.

| Engine | Spans/s | Elapsed | Idle Mem | Peak Mem | Disk/span | Binary / Image Size | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Crimson** (Windows x64 native, TursoDB MVCC, 1 shard, pre-multi-shard) | **238,934** | **0.107 s** | **11.94 MiB** | **13.45 MiB** | **11.26 B** | **15.65 MiB** | Native loopback, Python `http.client` 128/req |
| **Jaeger** (`jaegertracing/jaeger:latest`) | **23,335** | 1.097 s | 13.86 MiB | **43.09 MiB** | — | 54.08 MiB | Kiri container, default all-in-one |
| **VictoriaTraces** (`victoriametrics/victoria-traces:latest`) | **22,173** | 1.155 s | 3.96 MiB | **14.44 MiB** | — | 13.53 MiB | Kiri container, default config |
| **OpenObserve** (`public.ecr.aws/zinclabs/openobserve:latest`) | **21,926** | 1.168 s | 193.70 MiB | **220.50 MiB** | — | 186.71 MiB | Kiri container, default config |
| **Grafana Tempo** (`grafana/tempo:latest`) | *Pending CI* | — | — | — | — | — | Rejected all-zero `traceId` in batch 0 (`HTTP 400`); fixed in CI workflow |

> **Important fairness caveat:** In this initial local run, Crimson ran directly on Windows loopback (`127.0.0.1`), whereas VictoriaTraces, Jaeger, and OpenObserve ran inside Kiri Linux containers accessed via Windows → VM port forwarding. All three containers clustered around ~`22k–23k spans/s`, so throughput numbers reflect port-forwarding overhead as well as engine speed. Memory and binary/image size reflect each engine's own footprint. For unbiased native Linux comparisons, use the GitHub Actions workflow (`benchmark.yml`).

## Core Pipeline Microbenchmarks (`blood bench`, `-O3`)

Measured locally on Windows x86-64 (`blood 0.0.26`, `-O3`). Source: [src/pipeline_bench.blood](../src/pipeline_bench.blood).

| Benchmark | Median | p95 | Peak RSS | What It Measures |
| --- | --- | --- | --- | --- |
| `crimson.benches.bench_trace_bloom_lookup` | **17.07 ns/iter** | 20.29 ns/iter | 3.7 MiB | 128-bit `TraceId` lookup in `TraceBloom` (256 cap, 1% FPR) |
| `crimson.benches.bench_queue_roundtrip` | **31.18 ns/iter** | 37.93 ns/iter | 3.7 MiB | `BoundedQueue` enqueue + drain batch + ack in-flight |
| `crimson.benches.bench_redact_in_place` | **287.3 ns/iter** | 315.7 ns/iter | 3.7 MiB | Hoisted `u8x32.swizzle` SIMD zero-alloc secret redaction over an 80-byte secret-dense line (down from `5,561.8 ns/iter`, **19.4× faster**) |
| `crimson.benches.bench_redact_otlp_json_16k` | **21,214 ns/iter** | 26,032 ns/iter | 3.8 MiB | Full-ruleset hoisted `u8x32.swizzle` SIMD zero-alloc redaction over ~17.5 KiB OTLP JSON (`96` spans, ~830 MB/s single-core) |
| `crimson.benches.bench_zstd_adaptive` | **787.5 ns/iter** | 887.9 ns/iter | 3.9 MiB | Adaptive Zstd compression on a 1 KiB repetitive payload (`CodecScratch` reused) |
| `crimson.benches.bench_zstd_otlp_16k` | **9,219.5 ns/iter** | 10,989 ns/iter | 4.1 MiB | Adaptive Zstd compression on ~17.5 KiB OTLP JSON (~1.9 GB/s single-core) |
| `crimson.benches.bench_deflate_fast_adaptive` | **3,866.7 ns/iter** | 5,008.6 ns/iter | 3.8 MiB | Adaptive DEFLATE level 1 on a 1 KiB repetitive payload (measured 4.9× slower than Zstd in Blood `0.0.26`) |
| `crimson.benches.bench_deflate_otlp_16k` | **9,591.2 ns/iter** | 10,416 ns/iter | 4.1 MiB | Adaptive DEFLATE level 1 on ~17.5 KiB OTLP JSON |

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
