#!/usr/bin/env bash
# Optional portable PGO build pipeline for Crimson (`--opt 3 --lto full`).
# Requires `llvm-profdata` alongside Clang 16+.
set -euo pipefail

OUT="${1:-dist/crimson-pgo}"
PROF_DIR="${2:-/tmp/crimson-pgo-prof}"
TARGET="${3:-}"

mkdir -p "$PROF_DIR" "$(dirname "$OUT")"

TARGET_FLAG=()
if [ -n "$TARGET" ]; then
  TARGET_FLAG=(--target "$TARGET")
fi

echo "[1/3] Building instrumented binary (--pgo generate)..."
blood build --release --opt 3 --lto full --pgo "generate=$PROF_DIR" "${TARGET_FLAG[@]}" -o "${OUT}.gen"

echo "[2/3] Running representative OTLP/HTTP + query training workload..."
python3 scripts/stress_flood.py --bin "${OUT}.gen" --clients 16 --duration-s 5 --shards 4

PROFDATA="$PROF_DIR/merged.profdata"
if command -v llvm-profdata >/dev/null 2>&1; then
  llvm-profdata merge -output="$PROFDATA" "$PROF_DIR"/*.profraw
else
  echo "error: llvm-profdata not found in PATH" >&2
  exit 1
fi

echo "[3/3] Building final PGO-optimized portable binary..."
blood build --release --opt 3 --lto full --pgo "use=$PROFDATA" "${TARGET_FLAG[@]}" -o "$OUT"
rm -f "${OUT}.gen"
ls -lh "$OUT"
