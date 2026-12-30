#!/usr/bin/env bash
set -euo pipefail

MUSL_LIBDIR="$(rustc --print target-libdir --target x86_64-unknown-linux-musl)"
WRAP_DIR="/tmp/crimson-musl-cc"
mkdir -p "$WRAP_DIR"
UNWIND_LIB="$WRAP_DIR/libunwind.a"

if [ -f "$MUSL_LIBDIR/self-contained/libunwind.a" ]; then
  cp "$MUSL_LIBDIR/self-contained/libunwind.a" "$UNWIND_LIB"
else
  FOUND=""
  for candidate in "$MUSL_LIBDIR"/libunwind*.a "$MUSL_LIBDIR"/self-contained/libunwind*.a; do
    if [ -f "$candidate" ]; then
      FOUND="$candidate"
      break
    fi
  done
  if [ -n "$FOUND" ]; then
    cp "$FOUND" "$UNWIND_LIB"
  else
    RLIB=""
    for candidate in "$MUSL_LIBDIR"/libunwind-*.rlib; do
      if [ -f "$candidate" ]; then
        RLIB="$candidate"
        break
      fi
    done
    if [ -z "$RLIB" ]; then
      echo "error: could not locate musl libunwind under $MUSL_LIBDIR" >&2
      ls -la "$MUSL_LIBDIR" "$MUSL_LIBDIR/self-contained" 2>&1 || true
      exit 1
    fi
    EXTRACT_DIR="$WRAP_DIR/unwind-objs"
    rm -rf "$EXTRACT_DIR"
    mkdir -p "$EXTRACT_DIR"
    (cd "$EXTRACT_DIR" && ar x "$RLIB" && rm -f ./*.rmeta)
    ar rcs "$UNWIND_LIB" "$EXTRACT_DIR"/*.o
  fi
fi

nm -g --defined-only "$UNWIND_LIB" > "$WRAP_DIR/unwind-defined.txt"
grep -q ' _Unwind_Resume$' "$WRAP_DIR/unwind-defined.txt"
nm -u "$UNWIND_LIB" > "$WRAP_DIR/unwind-undef.txt"
if grep -q ' _dl_find_object$' "$WRAP_DIR/unwind-undef.txt"; then
  echo "error: selected libunwind.a unexpectedly references _dl_find_object" >&2
  exit 1
fi

REAL_CLANG="$(command -v clang-22 || command -v clang)"
if [ -z "$REAL_CLANG" ]; then
  echo "error: could not locate clang-22 or clang" >&2
  exit 1
fi

CLANG_MAJOR="$("$REAL_CLANG" --version | sed -n 's/.*clang version \([0-9][0-9]*\).*/\1/p' | head -n 1 || true)"
REAL_LLD=""
for cand in \
  "/usr/lib/llvm-${CLANG_MAJOR}/bin/ld.lld" \
  "$(command -v "ld.lld-${CLANG_MAJOR}" || true)" \
  "$(command -v ld.lld || true)"; do
  if [ -n "$cand" ] && [ -x "$cand" ]; then
    REAL_LLD="$cand"
    break
  fi
done
if [ -n "$REAL_LLD" ]; then
  ln -sf "$REAL_LLD" "$WRAP_DIR/ld.lld"
fi

WRAP_CC="$WRAP_DIR/x86_64-unknown-linux-musl-clang"
cat > "$WRAP_CC" <<EOF
#!/bin/sh
set -eu
add_unwind=1
for arg in "\$@"; do
  case "\$arg" in
    -c|-S|-E|-M|-MM|-dumpmachine|-dumpversion|--version|-v|-###|-print-*)
      add_unwind=0
      break
      ;;
  esac
done
if [ "\$add_unwind" -eq 1 ]; then
  exec "$REAL_CLANG" "\$@" "$UNWIND_LIB"
fi
exec "$REAL_CLANG" "\$@"
EOF
chmod +x "$WRAP_CC"

echo "BLOOD_CC=$WRAP_CC" >> "$GITHUB_ENV"
echo "BLOOD_DIRECT_LD=0" >> "$GITHUB_ENV"
echo "Using BLOOD_CC=$WRAP_CC wrapping $REAL_CLANG (lld: ${REAL_LLD:-none}) with $UNWIND_LIB"
"$REAL_CLANG" --version | head -n 1
if [ -n "$REAL_LLD" ]; then
  "$REAL_LLD" --version | head -n 1
fi
