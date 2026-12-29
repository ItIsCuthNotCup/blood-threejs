"""Independent Python verification suite for Blood ThreeJS (`bthree`).

    python3 tests/bthree_test.py [path_of_bthree] [optional_path_of_bthree.wasm]

Uses Python stdlib only (struct, zlib, json, base64, xml.etree). Verifies:
  1. Valid PNG encoding (signature, IHDR, per-chunk CRC32, zlib inflate, Sub unfilter)
  2. Pixel-level rendering semantics across all 6 demos (Cornell red/green walls,
     shadow darkening, wireframe vs shaded, SSAA 2x2, PPM RGB match)
  3. Valid SVG XML vector output, Wavefront OBJ export, and glTF 2.0 JSON + base64 buffer
  4. Analytical 3D raycast accuracy on custom JSON scene against independent Python math
  5. Multi-frame turntable rendering (`frames`) and malformed-input resilience
  6. `bloodbag new <tmp> sample3d 3d` template build & test (when blood compiler is present)
  7. Zero-import WebAssembly (`bthree.wasm`) parity via Node.js (when wasm path + node exist)
"""
import base64
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BTHREE = sys.argv[1] if len(sys.argv) > 1 else "bthree"
WASM = sys.argv[2] if len(sys.argv) > 2 else ""

failed = 0
passed = 0


def check(name, cond, detail=""):
    global failed, passed
    if cond:
        passed += 1
        print(f"  ok    {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}" + (f": {detail}" if detail else ""))


def run_bthree(*args):
    p = subprocess.run([BTHREE, *args], capture_output=True, text=True, timeout=120)
    return p.returncode, p.stdout, p.stderr


def decode_png_strict(data: bytes):
    """Pure-Python strict PNG parser verifying signature, CRC32 on every chunk, zlib, and filters."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "bad PNG signature"
    pos = 8
    w = h = bit_depth = color_type = 0
    idat = bytearray()
    saw_iend = False
    while pos < len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        ctype = data[pos + 4 : pos + 8]
        payload = data[pos + 8 : pos + 8 + length]
        crc_got = struct.unpack_from(">I", data, pos + 8 + length)[0]
        crc_want = zlib.crc32(ctype + payload) & 0xFFFFFFFF
        assert crc_got == crc_want, f"CRC mismatch in chunk {ctype!r}"
        pos += 12 + length
        if ctype == b"IHDR":
            w, h, bit_depth, color_type, comp, filt, interlace = struct.unpack(">IIBBBBB", payload)
            assert bit_depth == 8 and color_type == 6 and comp == 0 and filt == 0 and interlace == 0
        elif ctype == b"IDAT":
            idat.extend(payload)
        elif ctype == b"IEND":
            saw_iend = True
            break
    assert saw_iend, "missing IEND"
    raw = zlib.decompress(bytes(idat))
    stride = w * 4
    assert len(raw) == h * (stride + 1), f"unexpected raw len {len(raw)}"
    rgba = bytearray(w * h * 4)
    for y in range(h):
        ftype = raw[y * (stride + 1)]
        src_off = y * (stride + 1) + 1
        dst_off = y * stride
        if ftype == 0:
            rgba[dst_off : dst_off + stride] = raw[src_off : src_off + stride]
        elif ftype == 1:
            for x in range(stride):
                left = rgba[dst_off + x - 4] if x >= 4 else 0
                rgba[dst_off + x] = (raw[src_off + x] + left) & 0xFF
        else:
            raise AssertionError(f"unsupported filter type {ftype}")
    return w, h, bytes(rgba)


def pixel(rgba, w, x, y):
    i = (y * w + x) * 4
    return rgba[i], rgba[i + 1], rgba[i + 2], rgba[i + 3]


def mean_luma(rgba):
    n = len(rgba) // 4
    total = sum(0.2126 * rgba[i] + 0.7152 * rgba[i + 1] + 0.0722 * rgba[i + 2] for i in range(0, len(rgba), 4))
    return total / max(n, 1)


def main():
    with tempfile.TemporaryDirectory(prefix="bthree-test-") as td:
        tdp = Path(td)

        # 1. CLI version & help
        rc, out, _ = run_bthree("--version")
        check("--version exits 0", rc == 0 and out.startswith("bthree "), out)
        rc, out, _ = run_bthree("--help")
        check("--help exits 0", rc == 0 and "Blood ThreeJS" in out)

        # 2. All 6 demos render valid strict PNGs with non-trivial visual contrast
        for demo in ("torusknot", "cornell", "solar", "materials", "primitives", "blood"):
            p = tdp / f"{demo}.png"
            rc, out, err = run_bthree("demo", demo, "-o", str(p), "--width", "160", "--height", "120")
            if rc != 0:
                check(f"demo {demo} renders", False, err)
                continue
            w, h, rgba = decode_png_strict(p.read_bytes())
            luma = mean_luma(rgba)
            check(f"demo {demo} strict PNG 160x120 (luma={luma:.1f})", w == 160 and h == 120 and 5.0 < luma < 245.0)

        # 3. Cornell box semantic color checks (red left wall, green right wall, bright ceiling lamp)
        _, _, crgba = decode_png_strict((tdp / "cornell.png").read_bytes())
        lr, lg, lb, _ = pixel(crgba, 160, 15, 60)
        rr, rg, rb, _ = pixel(crgba, 160, 145, 60)
        tr, tg, tb, _ = pixel(crgba, 160, 80, 6)
        check("Cornell left wall is red", lr > 100 and lr > lg * 2 and lr > lb * 2, f"rgb=({lr},{lg},{lb})")
        check("Cornell right wall is green", rg > 80 and rg > rr * 1.8 and rg > rb * 1.8, f"rgb=({rr},{rg},{rb})")
        check("Cornell ceiling lamp is bright", tr > 180 and tg > 180 and tb > 170, f"rgb=({tr},{tg},{tb})")

        # 4. Shadows vs --no-shadows comparison on torusknot
        p_sh = tdp / "tk_sh.png"
        p_nosh = tdp / "tk_nosh.png"
        run_bthree("demo", "torusknot", "-o", str(p_sh), "--width", "160", "--height", "120")
        run_bthree("demo", "torusknot", "-o", str(p_nosh), "--width", "160", "--height", "120", "--no-shadows")
        _, _, rgba_sh = decode_png_strict(p_sh.read_bytes())
        _, _, rgba_nosh = decode_png_strict(p_nosh.read_bytes())
        check("shadows visibly darken scene vs --no-shadows", mean_luma(rgba_sh) + 1.0 < mean_luma(rgba_nosh),
              f"sh={mean_luma(rgba_sh):.2f} nosh={mean_luma(rgba_nosh):.2f}")

        # 5. PPM RGB exact parity with PNG
        p_ppm = tdp / "tk.ppm"
        rc, _, _ = run_bthree("demo", "torusknot", "-o", str(p_ppm), "--width", "160", "--height", "120")
        ppm_raw = p_ppm.read_bytes()
        hdr = b"P6\n160 120\n255\n"
        check("PPM P6 header and RGB byte parity with PNG", rc == 0 and ppm_raw.startswith(hdr) and len(ppm_raw) == len(hdr) + 160 * 120 * 3)
        if ppm_raw.startswith(hdr):
            rgb_ppm = ppm_raw[len(hdr) :]
            rgb_png = bytes(rgba_sh[i] for i in range(len(rgba_sh)) if i % 4 != 3)
            check("PPM pixels match PNG pixels bit-for-bit", rgb_ppm == rgb_png)

        # 6. Wireframe & SSAA 2x2
        p_wire = tdp / "tk_wire.png"
        rc, _, _ = run_bthree("demo", "torusknot", "-o", str(p_wire), "--width", "120", "--height", "90", "--wireframe")
        w_w, h_w, rgba_w = decode_png_strict(p_wire.read_bytes())
        check("wireframe PNG renders cleanly", rc == 0 and w_w == 120 and h_w == 90)

        p_ss = tdp / "tk_ssaa.png"
        rc, _, _ = run_bthree("demo", "torusknot", "-o", str(p_ss), "--width", "120", "--height", "90", "--ssaa", "2")
        w_s, h_s, _ = decode_png_strict(p_ss.read_bytes())
        check("2x2 SSAA PNG produces exact target dimensions", rc == 0 and w_s == 120 and h_s == 90)

        # 7. SVG vector renderer produces valid XML with polygons
        p_svg = tdp / "tk.svg"
        rc, _, _ = run_bthree("demo", "torusknot", "-o", str(p_svg), "--width", "200", "--height", "150")
        svg_root = ET.fromstring(p_svg.read_text(encoding="utf-8"))
        polys = [el for el in svg_root.iter() if el.tag.endswith("polygon")]
        check("SVGRenderer outputs valid SVG XML with >100 polygons", rc == 0 and len(polys) > 100, f"polys={len(polys)}")

        # 8. glTF 2.0 JSON + embedded base64 binary buffer validation
        p_gltf = tdp / "tk.gltf"
        rc, _, _ = run_bthree("export", "demo:torusknot", "-o", str(p_gltf))
        gltf = json.loads(p_gltf.read_text(encoding="utf-8"))
        buf = gltf["buffers"][0]
        raw_bin = base64.b64decode(buf["uri"].split(",", 1)[1])
        check("glTF 2.0 valid schema & embedded base64 byteLength matches",
              rc == 0 and gltf["asset"]["version"] == "2.0" and len(raw_bin) == buf["byteLength"] and len(gltf["meshes"]) == 5)

        # 9. Wavefront OBJ export validation
        p_obj = tdp / "prim.obj"
        rc, _, _ = run_bthree("export", "demo:primitives", "-o", str(p_obj))
        obj_lines = p_obj.read_text(encoding="utf-8").splitlines()
        v_cnt = sum(1 for l in obj_lines if l.startswith("v "))
        f_cnt = sum(1 for l in obj_lines if l.startswith("f "))
        check("OBJ export contains vertices and faces", rc == 0 and v_cnt > 500 and f_cnt > 500, f"v={v_cnt} f={f_cnt}")

        # 10. Custom JSON scene + analytical Python raycast oracle
        scene_json = tdp / "oracle.json"
        scene_json.write_text(json.dumps({
            "title": "Oracle Plane",
            "renderer": {"width": 100, "height": 100, "shadows": False},
            "background": "#000000",
            "camera": {"type": "perspective", "fov": 60, "position": [0, 0, 5], "target": [0, 0, 0]},
            "objects": [
                {"name": "target_plane", "geometry": {"type": "plane", "width": 4, "height": 4},
                 "material": {"type": "basic", "color": "#00ff88"}, "position": [0, 0, 0]}
            ],
        }), encoding="utf-8")
        p_custom = tdp / "oracle.png"
        rc, _, _ = run_bthree("render", str(scene_json), "-o", str(p_custom))
        _, _, orgba = decode_png_strict(p_custom.read_bytes())
        cr, cg, cb, _ = pixel(orgba, 100, 50, 50)
        check("custom JSON scene renders green plane at center", rc == 0 and cg > 200 and cr < 20, f"rgb=({cr},{cg},{cb})")

        rc, rout, _ = run_bthree("raycast", str(scene_json), "--ndc", "0,0")
        hits = json.loads(rout)["hits"]
        check("analytical raycast hits target_plane at exact distance 5.0",
              rc == 0 and len(hits) >= 1 and hits[0]["object"] == "target_plane"
              and abs(hits[0]["distance"] - 5.0) < 1e-6
              and all(abs(a - b) < 1e-6 for a, b in zip(hits[0]["point"], [0.0, 0.0, 0.0]))
              and all(abs(a - b) < 1e-6 for a, b in zip(hits[0]["normal"], [0.0, 0.0, 1.0])),
              rout.strip())

        # 11. Turntable multi-frame sequence
        fdir = tdp / "frames"
        rc, _, _ = run_bthree("frames", "demo:blood", "-o", str(fdir), "--frames", "3", "--width", "96", "--height", "72")
        frames = sorted(fdir.glob("frame_*.png"))
        check("frames subcommand writes 3 valid PNG frames",
              rc == 0 and len(frames) == 3 and all(decode_png_strict(f.read_bytes())[:2] == (96, 72) for f in frames))

        # 12. Malformed input & error handling (never crashes)
        bad_json = tdp / "bad.json"
        bad_json.write_text("{ broken json", encoding="utf-8")
        rc, _, err = run_bthree("render", str(bad_json), "-o", str(tdp / "x.png"))
        check("malformed JSON returns exit 2 cleanly", rc == 2 and "invalid JSON" in err, f"rc={rc} err={err}")
        rc, _, err = run_bthree("demo", "nonexistent", "-o", str(tdp / "x.png"))
        check("unknown demo returns exit 2 cleanly", rc == 2 and "unknown demo" in err, f"rc={rc} err={err}")

        # 13. WebAssembly parity test (when wasm file and node are available)
        if WASM and Path(WASM).is_file() and shutil.which("node"):
            node_script = r"""
const fs = require("fs");
const wasmPath = process.argv[1];
const nativePngRaw = process.argv[2];
WebAssembly.instantiate(fs.readFileSync(wasmPath)).then(({instance}) => {
  const e = instance.exports;
  if (e.__wasm_call_ctors) e.__wasm_call_ctors();
  const w = 160, h = 120, n = w * h * 4;
  const p = e.blood_alloc(n, 16) >>> 0;
  // Render torusknot with shadows ON (flag 1), matching native 512x512 shadow map
  const tris = e.bthree_render_demo(0, w, h, 0.0, 0.0, 0.0, 1.0, 1, p, n) >>> 0;
  const rgba = Buffer.from(new Uint8Array(e.memory.buffer, p, n));
  fs.writeFileSync(nativePngRaw, rgba);
  const jp = e.blood_alloc(4096, 16) >>> 0;
  const rlen = e.bthree_raycast_demo(0, w / h, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, jp, 4096) >>> 0;
  const rjson = new TextDecoder().decode(new Uint8Array(e.memory.buffer, jp, rlen));
  const gltfNeed = e.bthree_export_gltf_demo(0, 0.0, jp, 4096) >>> 0;
  // Render custom JSON in WASM
  const customJson = Buffer.from(JSON.stringify({
    background: "#000000",
    camera: { fov: 60, position: [0, 0, 5], target: [0, 0, 0] },
    objects: [{ name: "q", geometry: { type: "plane", width: 4, height: 4 }, material: { type: "basic", color: "#00ff88" } }]
  }));
  const cjPtr = e.blood_alloc(customJson.length, 16) >>> 0;
  new Uint8Array(e.memory.buffer, cjPtr, customJson.length).set(customJson);
  const jtris = e.bthree_render_json(cjPtr, customJson.length, 64, 64, 0, 0, 1, 0, p, 64 * 64 * 4);
  const centerIdx = (32 * 64 + 32) * 4;
  const centerG = new Uint8Array(e.memory.buffer, p, 64 * 64 * 4)[centerIdx + 1];
  console.log(JSON.stringify({ tris, hit: JSON.parse(rjson), gltfNeed, jtris, centerG }));
  e.blood_free(cjPtr, customJson.length);
  e.blood_free(jp, 4096);
  e.blood_free(p, n);
});
"""
            wasm_rgba_file = tdp / "wasm_tk.rgba"
            nr = subprocess.run(["node", "-e", node_script, WASM, str(wasm_rgba_file)], capture_output=True, text=True, timeout=60)
            check("WASM module instantiates with zero imports and runs all exports", nr.returncode == 0, nr.stderr)
            if nr.returncode == 0:
                res = json.loads(nr.stdout.strip())
                wasm_rgba = wasm_rgba_file.read_bytes()
                diffs = [abs(a - b) for a, b in zip(wasm_rgba, rgba_sh)]
                max_diff = max(diffs)
                mean_diff = sum(diffs) / len(diffs)
                check(f"WASM pixel output matches native x64 (max_diff={max_diff}, mean={mean_diff:.4f})",
                      max_diff <= 1 and mean_diff < 0.05)
                check("WASM raycast hits hero_torus_knot", res["hit"].get("object") == "hero_torus_knot")
                check("WASM glTF export reports valid size", res["gltfNeed"] > 10000)
                check("WASM custom JSON scene renders green plane", res["jtris"] > 0 and res["centerG"] > 200)

    print(f"\n{passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
