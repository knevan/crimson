# Optional TursoDB Driver (`crimson.turso`)

This directory isolates the optional native **TursoDB** (`tursodatabase/turso`, `v0.9.0-pre.11`) C-ABI binding (`ffi.blood` and `native.blood`) from the default pure-Blood `crimson` package (`bsqlite`).

Keeping it separate lets default `blood check`, `blood test`, and `blood build` run with zero native database libraries, zero Rust/Cargo prerequisites, and full `blood test` verdict caching.

## Static Library in CI

Both `.github/workflows/release.yml` and `.github/workflows/benchmark.yml` build and cache the smallest-size `turso_sqlite3` static library into `turso/vendor/lib/` using:

- `CARGO_PROFILE_RELEASE_OPT_LEVEL=z`
- `CARGO_PROFILE_RELEASE_LTO=fat`
- `CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1`
- `CARGO_PROFILE_RELEASE_DEBUG=0`
- `CARGO_PROFILE_RELEASE_STRIP=symbols`

And upload it as the `turso-staticlib-<target>` artifact.

## Using in a Blood Workspace

Blood requires `.Path` dependencies (such as `Dep { name: "crimson", source: .Path { path: ".." } }`) to share a common `workspace.blood` ancestor. To check or link `crimson.turso` locally:

1. Place `turso_sqlite3.lib` (Windows) or `libturso_sqlite3.a` (Linux) inside `turso/vendor/lib/`.
2. Add a temporary or dedicated `workspace.blood` at the repo root with `members: [".", "turso"]`.
3. Run `blood check` / `blood test` against `crimson.turso`.
