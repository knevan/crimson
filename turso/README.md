# Optional TursoDB Driver (`crimson.turso`)

This directory isolates the optional native **TursoDB** (`tursodatabase/turso`, `v0.9.0-pre.11`) C-ABI binding (`ffi.blood` and `native.blood`) from the default pure-Blood `crimson` package (`bsqlite`).

Keeping it separate lets default `blood check`, `blood test`, and `blood build` run with zero native database libraries, zero Rust/Cargo prerequisites, and full `blood test` verdict caching.

## Static Library in CI

Both `.github/workflows/release.yml` and `.github/workflows/benchmark.yml` build and cache the `turso_sqlite3` static library into `turso/vendor/lib/` using:

- `CARGO_PROFILE_RELEASE_OPT_LEVEL=3`
- `CARGO_PROFILE_RELEASE_LTO=fat`
- `CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1`
- `CARGO_PROFILE_RELEASE_DEBUG=0`
- `CARGO_PROFILE_RELEASE_STRIP=symbols`

And upload it as the `turso-staticlib-<target>` artifact (target-qualified filenames in `release.yml`).

Once both `workspace.blood` and `turso/src/main.blood` (entry `crimson.turso.main`) are present at the repo root, `.github/workflows/release.yml` automatically builds and publishes the additional `crimson-turso-*` portable and `BLOOD_CPU=native` binaries (`--release --opt 3 --lto full`) reusing the cached `turso/vendor/lib/` static library.

Note: On Ubuntu glibc runners targeting `x86_64-unknown-linux-musl`, linking `libturso_sqlite3.a` requires a musl-compatible unwind library rather than host GCC 12+'s `libgcc_eh.a` (which depends on glibc's `_dl_find_object`). `release.yml` uses a `BLOOD_CC` wrapper (`BLOOD_DIRECT_LD=0`) that appends Rust's `x86_64-unknown-linux-musl` `libunwind.a` before Clang's implicit `-lgcc_eh`. If you download `libturso_sqlite3-linux-x86_64-musl.a` and link it yourself on a glibc host, supply Rust's `self-contained/libunwind.a` (or link inside Alpine Linux).

## Using in a Blood Workspace

Blood requires `.Path` dependencies (such as `Dep { name: "crimson", source: .Path { path: ".." } }`) to share a common `workspace.blood` ancestor. To check or link `crimson.turso` locally:

1. Place `turso_sqlite3.lib` (Windows) or `libturso_sqlite3.a` (Linux) inside `turso/vendor/lib/`.
2. Add a temporary or dedicated `workspace.blood` at the repo root with `members: [".", "turso"]`.
3. Run `blood check` / `blood test` against `crimson.turso`.
