#!/usr/bin/env python3
"""Builds a self-contained single-file HTML Blood ThreeJS WebAssembly Studio.

Usage:
    python3 wasm/bundle_viewer.py [OUT.html]

Compiles Blood ThreeJS to zero-import wasm32-unknown-unknown via scripts/build.sh --wasm
and embeds the resulting WebAssembly module into wasm/viewer.html.
"""
import base64
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILD_SH = HERE.parent / "scripts" / "build.sh"
TEMPLATE = HERE / "viewer.html"
MARKER = "<!-- __BTHREE_WASM_INJECT__ -->"


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("dist/blood-threejs-studio.html")
    with tempfile.TemporaryDirectory(prefix="bthree-wasm-") as td:
        wasm_path = Path(td) / "bthree.wasm"
        r = subprocess.run(["bash", str(BUILD_SH), "--wasm", str(wasm_path)], check=False)
        if r.returncode != 0:
            return r.returncode
        wasm_bytes = wasm_path.read_bytes()
    b64 = base64.b64encode(wasm_bytes).decode("ascii")
    html = TEMPLATE.read_text(encoding="utf-8")
    if MARKER not in html:
        print("viewer.html missing injection marker", file=sys.stderr)
        return 1
    inject = f'<script>window.__BTHREE_WASM_B64__ = "{b64}";</script>'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html.replace(MARKER, inject, 1), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size:,} bytes; embedded bthree.wasm={len(wasm_bytes):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
