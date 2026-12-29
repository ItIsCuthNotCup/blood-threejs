#!/bin/bash
# Checks, tests, and builds Blood ThreeJS (`bthree`) offline.
#   scripts/build.sh               checks, runs unit tests, and builds dist/bthree
#   scripts/build.sh --to FILE     checks, runs unit tests, and writes native binary to FILE
#   scripts/build.sh --wasm FILE   compiles zero-import wasm32-unknown-unknown cdylib to FILE
#   scripts/build.sh --viewer FILE builds a self-contained single-file HTML WebAssembly 3D Studio
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
if [ -n "${BLOOD:-}" ] && [ -x "$BLOOD" ]; then
  blood="$BLOOD"
elif command -v blood >/dev/null 2>&1; then
  blood=$(command -v blood)
elif [ -x "$HOME/.blood/default/blood" ]; then
  blood="$HOME/.blood/default/blood"
elif [ -x "$HOME/.blood/toolchains/v0.0.25/blood" ]; then
  blood="$HOME/.blood/toolchains/v0.0.25/blood"
else
  echo "build.sh: Blood compiler not found. Install Blood v0.0.25 first (or set BLOOD=/path/to/blood)." >&2
  exit 1
fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

case "${1:-}" in
  --viewer)
    out=${2:?"usage: scripts/build.sh --viewer OUT.html"}
    python3 "$root/wasm/bundle_viewer.py" "$out"
    ;;
  --wasm)
    out=${2:?"usage: scripts/build.sh --wasm OUT.wasm"}
    case "$out" in /*) ;; *) out="$PWD/$out" ;; esac
    for f in math.blood geometry.blood material.blood scene.blood png.blood renderer.blood loader.blood; do
      cp "$root/$f" "$tmp/$f"
    done
    cp "$root/wasm/package.blood" "$tmp/package.blood"
    cp "$root/wasm/wasm_api.blood" "$tmp/wasm_api.blood"
    cd "$tmp"
    export BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1
    "$blood" check >&2
    "$blood" build bthree --release --target wasm32-unknown-unknown --emit cdylib -o "$tmp/bthree.wasm" >&2
    mkdir -p "$(dirname "$out")"
    cat "$tmp/bthree.wasm" > "$out"
    echo "built wasm: $out ($(wc -c < "$out") bytes)"
    ;;
  --to)
    out=${2:?"usage: scripts/build.sh --to OUT"}
    case "$out" in /*) ;; *) out="$PWD/$out" ;; esac
    cp "$root"/*.blood "$tmp"
    cd "$tmp"
    export BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1
    if [ "$(uname -m)" = "x86_64" ]; then
      export BLOOD_CPU="${BLOOD_CPU:-generic}"
    fi
    "$blood" check >&2
    "$blood" test >&2
    "$blood" build bthree.main --release -o "$tmp/bthree" >&2
    mkdir -p "$(dirname "$out")"
    cat "$tmp/bthree" > "$out"
    chmod +x "$out"
    echo "built native: $out"
    ;;
  *)
    out="$root/dist/bthree"
    cp "$root"/*.blood "$tmp"
    cd "$tmp"
    export BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1
    if [ "$(uname -m)" = "x86_64" ]; then
      export BLOOD_CPU="${BLOOD_CPU:-generic}"
    fi
    "$blood" check >&2
    "$blood" test >&2
    "$blood" build bthree.main --release -o "$tmp/bthree" >&2
    mkdir -p "$(dirname "$out")"
    cat "$tmp/bthree" > "$out"
    chmod +x "$out"
    "$out" --version
    ;;
esac
