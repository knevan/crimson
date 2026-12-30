---
name: blood-perf
description: Optimize Blood (.blood) code for high performance, zero-copy/zero-alloc hot paths, low memory usage, SIMD, parallelism, and compiler/runtime profiling. Use alongside the official `blood` skill when writing, reviewing, benchmarking, or tuning performance-critical Blood code.
---

# Blood Performance & Resource Efficiency

Measure first: same machine, one change at a time, old and new runs interleaved.
Grounded in Blood's official guides (`blood guide perf`, `ownership`, `bytes`, `concurrency`).

## 1. Measure & Guard Against Regressions

| Need | Command |
|---|---|
| Compiler stage cost | Add `--self-profile` (`--self-profile-json`, `--self-profile-trace FILE`) |
| CPU hotspots & callers | `blood profile ENTRY --lines` (`--callers SUBSTR`) |
| Generated assembly | `blood profile ENTRY --fn SUBSTR --asm` |
| Allocations & live heap at exit | `blood profile ENTRY --alloc`, `--heap-live` |
| Remaining traps/spills & static proof | `blood profile ENTRY --static`, `--prove` |
| PGO hot counts (counts, not time) | `blood profile --profdata PATH` |
| Regression gate | `--save TAG` then `--compare TAG` (exits `2` if instructions, allocs, or copies rise) |
| Head-to-head comparison | `--against CMD` (`--runs` even, `>= 6`) |

- `blood profile` checks stdout across runs/baselines; add `--no-checksum` if output varies.
- In code: `std.perf.now_ns()` (returns `0` on Wasm; use `std.sys.Clock.Live` on WASI), per-thread `std.perf.heap_allocs()`, `heap_bytes()`, `buffer_copies()`. Prevent DCE with `x.black_box()`.
- Benchmarks: `blood bench [-k SUBSTR] [--samples N] [--hw] [--save TAG] [--compare REF]`.
  - Functions must be `pub fn bench_*(mut b: std.perf.Bencher) -> u64` with no `needs`, `fails`, `requires`, or type params (any matched benchmark declaring `needs` exits `1` / `unsupported_service_needs` before running; wrong-signature `bench_*` taking `Bencher` are reported in `skipped` or `invalid_signature` when none are valid).
  - Warm up first, then verify `heap_allocs()` and `buffer_copies()` stay flat in hot paths (per worker in parallel code).

## 2. Hard Resource Budgets & Arithmetic

- Enforce hot-path contracts with `@budget(max_steps: .., max_heap_allocs: .., max_buffer_copies: ..)`.
  - Errors in `const`; traps at runtime (`step_budget_exceeded`, `heap_budget_exceeded`, `buffer_copy_budget_exceeded`).
  - **Budgets prevent inlining** — place `@budget` on a private test wrapper, not the production helper.
- Default arithmetic is `@overflow(trap)` (even in release builds; compare fairly against rivals with overflow checks enabled).
- Opt in to `@overflow(wrap)` per function only where wrapping math is intentional (`+`, `-`, `*`, unary `-` wrap; shifts mask counts; `MIN / -1` and `MIN % -1` still trap).
- Float `*` and `+` are never implicitly fused (`a * b + c` rounds twice); call `std.f32.fma` or `std.f64.fma` explicitly for fused multiply-add.

## 3. Zero-RC Ownership & Memory Efficiency

- 64-bit `buf<T>` (`Vec`) is 24B `{ ptr, len, cap }`; `Box<T>` is 8B (supports `linear` values via `<T: ?Discard>` and `Box.into_inner`); `str` is 24B (`<= 23B` inline SSO, free to clone).
- No hidden reference counts or CoW (only `Shared<T>`, `Channel<T>`/`Sink<T>`, and `std.sys.Waker` use atomics).
- Follow the **clone ladder**:
  1. Borrow: `view`, `v[i]`, `get_view`, `get_view_str`, `view_of` / `view_of_mut`, `std.text.split_views`.
  2. `move` into a single-caller sink (`Vec.push`, `Map.insert`, `Bytes.from_vec`, `b.into_vec`, `Bytes.into_str`).
  3. `.to_owned()` / `.to_vec()` only when you must own borrowed data; `.clone()` only to duplicate an owner.
- Watch hidden clones:
  - `std.Vec.get`, `Map.get`, and `std.json.Value.get` **clone** on hit. Use `v[i]`, `get_view`, or `std.buf.get` (borrows, traps `bounds_check`). In generic code where `.clone()` through `get_view` hits `view_escapes`, use `Vec.get_cloned(i)`.
  - `match move` on implicitly recursive enums deep-clones tails (`O(N^2)` pop); use `Box<T>` (`.take()`) or a `Vec` index arena instead.
  - Use `provide { std.mem.Arena } { ... }` for short-lived scratch allocations (slices cannot escape the block).
  - Reuse buffers across iterations: `v.clear()` / `v.truncate(0)` preserve capacity; pre-size with `Vec.with_capacity<T>(n)`, `Bytes.with_capacity(n)`, `v.reserve(spare)`. (`Map`/`Set` `with_capacity` and `reserve` trap at `>= std.Map.MAX_LOAD`, `0xE000_0000`.)
  - Move big buffers instead of cloning. Avoid `Vec.remove(0)` in loops (O(n) shift); use `std.VecDeque.pop_front`, a cursor, or `for x in move v`.
  - Swap in place with `std.mem.take`, `std.mem.replace`, `Vec.replace`, `Vec.take`.
- Data layout:
  - Use `@derive(std.SoA)` to store struct fields in separate contiguous `Vec`s for cache-friendly hot loops.
  - `@derive(Eq, Ord)` compares enum tags first.
  - Pad cross-thread atomics with `@align(128)` or `std.sync.CachePadded<T>` to avoid false sharing.
  - On `dev` (`v0.0.29`+): `std.mem.offset_of<T: ?Discard>("field")` inspects struct field byte offsets (runtime and `const`), and `std.BTreeMap` supports `linear` values (`V: ?Discard`, `into_values`).

## 4. Bytes, Slices, Text & I/O

- Accept `[u8]` params (arrays, `str`, `Vec<T>`, `Bytes` auto-borrow with zero copy).
- Build hot output with `std.bytes.Bytes` (`push_byte`, `push_bytes(d[a..b])`, `push_str`, `push_u64`, `push_hex`), never byte-by-byte when a slice is available.
  - `write_spare` appends without zero-filling first.
  - Transfer zero-copy via `Bytes.from_vec(move v)` / `b.into_vec()` / `Bytes.into_str(move b)` (validates UTF-8 in place).
- Repeated `s.byte(i)` on an owned `str` checks SSO/heap representation every call; bind `let b: [u8] = s` once before the loop.
- Use `std.bytes.next_line(src, mut at)` for zero-alloc line scanning; `std.bytes.validate_utf8(d)` uses SIMD with zero alloc.
- Use `std.bytes.Reader.new(src)` for zero-alloc `Copy` binary parsing; for binary writing and in-place framing use `Vec.with_capacity<u8>(cap)` or `Bytes` with `push_u{16,32,64}_{le,be}` and `put_u{16,32,64}_{le,be}(at, x)` (within `0..len()`). Use `b.consume(count)` to drop a consumed prefix (`O(1)` when consuming all).
- For byte-slice map keys: `Map<Vec<u8>, V>` + `m.index_of_slice(data[a..b])?`; use `std.SecureMap<Vec<u8>, V>` for untrusted keys.
- Avoid repeated linear scans in loops: build a `Map`/`Set` or sort once at the end.
- OS I/O:
  - `std.sys.Poll` maps to `epoll` (Linux), `kqueue` (macOS), and `WSAPoll` (Windows).
  - On Linux, prefer `std.sys.Uring.open` with fallback to `Poll` when `io_uring` is unavailable; use `std.sys.Net.connect_start` for non-blocking connects.
  - `std.os.SyncMode.Stable` requests the strongest flush; `.Ordered` is faster on Linux/macOS (on macOS it only preserves write order).
  - Use `std.sys.Fs.mmap_ro_os` / `mmap_ro_fd` only for immutable files; use `mmap_shm_ro_fd` for memory another process may modify.
  - Prefer `std.sys.Fs.read_into(path, mut data)?` (reusing `data` after `data.clear()`).
  - Probe optional kernel features at runtime with `std.sys.caps_snapshot()` (needs `std.sys.Caps`, not in `Host`) instead of checking OS version numbers.

## 5. Inlining, SIMD, Parallelism & Build Tuning

- Hints: `@inline` (hint), `@inline(always)` (force), `@inline(never)` (keep out of line). Split a tiny `@inline` fast path from a `@cold` slow path — **never put both on one function**.
- SIMD: `std.simd.*.load_slice` / `store_slice`.
  - On `x86-64-v3`, prefer two `u8x32` with `boolx32.bitmask()` over `u8x64`.
  - Avoid `pdep`/`pext` without checking CPU support (slow on AMD Zen 1/2).
- Parallel CPU work (`needs { std.tasks.Tasks }`, provide `std.tasks.PoolTasks`):
  - `par_map` (order-preserving), `par_for`.
  - `par_map_dynamic(items, chunk_len, f)` (work-stealing).
  - `par_for_chunks_mut(items, chunk_len, f)` (disjoint `mut` slices; `chunk_len == 0` traps).
  - Runtime concurrency limit: `std.tasks.for_n_bounded` / `for_n_unordered` (max 64 workers). `PoolTasks` workers get `8 MiB` stacks, and loops, joins, and scope exits may also run jobs on the calling thread (size host stacks accordingly).
  - Workers reach only `shareable` services (including `shareable extern service` for thread-safe C bindings) and `Shareable` state. Channels, locks, and most `std.sys` I/O lend the worker slot while threads remain; most `std.os`, `Bytes.read_from_fd`, and C calls do not.
  - Prefer inline zero-heap `std.sync.Atomic<T>` and `std.sync.Mutex<T>` across scoped `fork`s instead of heap-allocated `Shared<T>` when state does not escape the scope.
  - Use `Channel.new(cap)` with explicit bound for backpressure, and `WaitFlag` when signaling without an fd.
- Build flags & env vars:
  - `--opt 3`, `--lto thin` (Linux target needs `ld.lld`), or two-step PGO (`--pgo generate`, merge `.profraw` with a matching host `llvm-profdata` — not shipped; use `xcrun llvm-profdata` for Apple Clang and `BLOOD_LLVM_BIN` for `blood profile --profdata` — then `--pgo use=merged.profdata`). Re-profile after changes.
  - On `wasm32`, use `--wasm-stack-size BYTES` (default `1 MiB`, multiple of `16`, `16..=4294901760`) to size the shadow stack on `blood build`.
  - `BLOOD_CPU=native` when building for the local machine (`generic` / `none` for portable binaries, or a Clang CPU name like `apple-m4`; default is `x86-64-v3` on x86-64, `apple-m1` on Apple Silicon).
  - `BLOOD_THREADS` (`1..=4096`) sets the `PoolTasks` `Tasks.width()` dynamic target (up to `Tasks.carrier_limit()`) and disables CPU-hog loans on Linux/macOS (sleep loans for unannounced blocking calls still apply; Windows currently skips both; Linux PSI memory pressure suppresses CPU-hog loans). `BLOOD_JOBS` controls compiler workers; `BLOOD_OBJ_CACHE=0` disables the object cache.

## 6. Review Checklist

Before finishing a performance-critical change:
1. Baseline and after numbers captured with `blood profile` / `blood bench` (`--save`/`--compare`), stdout verified.
2. Zero accidental clones (`Vec.get`, `Map.get`, `str.byte(i)` in loops, `Vec.remove(0)`).
3. Buffers reused (`.clear()`, `with_capacity`, `Bytes.into_vec` / `into_str`, `Arena` for scratch).
4. Hot-path zero-alloc/zero-copy assertions verified with `@budget` in a private test wrapper or `heap_allocs()` / `buffer_copies()`.
5. No false sharing on shared atomics (`@align(128)` / `CachePadded<T>`), no `@inline` + `@cold` on the same function.
