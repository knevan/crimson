# Crimson

## Toolchain

- **Always use `blooddev`, NOT `blood`.**
  - `blooddev` runs the `dev` branch compiler (`D:\blood\installed\bin\blood.exe`).
  - `blood` points to the older stable release (`0.0.26`) and must not be used for this repo.
- Guides: `blooddev guide`, `blooddev guide std`, `blooddev guide perf`, `blooddev guide ui`, `blooddev guide list`.
- Workflow:
  - Check: `blooddev check`
  - Test: `blooddev test`
  - Run app: `blooddev run`
  - Lint: `blooddev lint`
  - Guide: `blooddev guide`
  - Profile/bench: `blooddev profile ...`, `blooddev bench`
- Both `blooddev check` and `blooddev test` auto-sync disk edits.
- When adding first-party Blood packages (`http`, `ratelimit`, `bsqlite`, `sql`, `ui`, etc.) from a `dev` source build, check `blooddev guide packages`: if `.Blood` fails due to `std` drift from the release tag, pin the package with `.Git { url: "https://github.com/anomalyco/blood.git", rev: "<full-40-hex-sha>", path: "pkg/<name>" }`.

## Project Skills

Local skills live in `.opencode/skills/`:
- `blood` — syntax, stdlib, ownership, error codes, and traps.
- `blood-perf` — zero-alloc/zero-copy hot paths, `@budget`, profiling, SIMD, parallelism, and review checklist.

Load the relevant skill(s) before writing or modifying `.blood` code.

