# Blood ThreeJS (`bthree`)

**A pure-[Blood](https://blood-lang.org/) remake of [Three.js](https://threejs.org/) — 100% `std`-only, zero external dependencies, zero network, zero native FFI, compiling to both multi-core native executables and a zero-import WebAssembly 3D engine.**

| PBR TorusKnot Studio | Cornell Box (3x3 PCF Shadows) |
| :---: | :---: |
| ![TorusKnot PBR Render](./assets/torusknot.png) | ![Cornell Box Render](./assets/cornell.png) |

| Blood Emblem | Articulated Robot (`examples/robot.json`) |
| :---: | :---: |
| ![Blood Emblem Render](./assets/blood.png) | ![Articulated Robot Render](./assets/robot.png) |

*(Every image above was rendered directly from pure Blood with 2x2 SSAA — zero WebGL, zero C libraries, zero JS Three.js.)*

---

## Features & Three.js Parity

| Three.js Subsystem | Blood ThreeJS (`bthree`) Implementation | File |
| :--- | :--- | :--- |
| **Math** | Right-handed Y-up `Vec2`, `Vec3`, `Vec4`, column-major `Mat3`/`Mat4` (`compose`, `decompose`, `look_at`, `make_perspective`, `make_orthographic`, `invert`, `normal_matrix`), `Quat` (`slerp`, axis-angle), 6-order `Euler` (`XYZ`..`XZY`), linear/sRGB `Color` (hex, HSL, named CSS colors), `Box3`, `Sphere`, `Plane`, `Frustum`, `Ray`, `Spherical` | [`math.blood`](./math.blood) |
| **Geometries & Model I/O** | `BufferGeometry` + 13 procedural generators (`Box`, `Sphere`, `Plane`, `Cylinder`, `Cone`, `Torus`, `TorusKnot`, `Tetrahedron`, `Octahedron`, `Icosahedron`, `Dodecahedron`, `Circle`, `Ring`), `GridHelper`, `AxesHelper`, Wavefront `.obj` parser/exporter, ASCII & binary `.stl` parser | [`geometry.blood`](./geometry.blood) |
| **Materials & Textures** | 9 material types (`Basic`, `Normal`, `Depth`, `Lambert`, `Phong`, Cook-Torrance GGX PBR `Standard`, `Toon`, `LineBasic`, `Points`) + pre-linearized RGBA `Texture` (`Repeat`/`ClampToEdge`/`MirroredRepeat`, `Linear`/`Nearest`) + 7 procedural `DataTexture`s (`checker`, `grid`, `gradient`, `brick`, `marble`, `wood`, `uv`) | [`material.blood`](./material.blood) |
| **Scene Graph, Cameras, Lights, Raycaster** | Hierarchical `Object3D` tree (`Group`, `Mesh`, `LineSegments`, `Points`, recursive `update_matrix_world`), `PerspectiveCamera` & `OrthographicCamera`, `OrbitControls`, 5 light types (`Ambient`, `Hemisphere`, `Directional` w/ shadow maps, `Point`, `Spot`), `Fog`/`FogExp2`, Möller–Trumbore `Raycaster`, standards-compliant **glTF 2.0** exporter | [`scene.blood`](./scene.blood) |
| **Renderer & Encoders** | Multi-core parallel PBR software rasterizer (`std.tasks.par_map`), 3x3 PCF soft shadow maps with texel-scaled normal-offset bias, homogeneous Sutherland–Hodgman near/far clipping, perspective-correct Z-buffered rasterization, depth-sorted alpha blending, `2x2` SSAA, `ACESFilmic`/`Reinhard`/`Linear` tone mapping, pure-`std` RGBA PNG (`deflate_zlib` + `crc32`) & PPM encoders, vector `SVGRenderer`, 24-bit ANSI terminal preview | [`renderer.blood`](./renderer.blood), [`png.blood`](./png.blood) |
| **Declarative JSON & CLI** | Declarative Three.js-style JSON scene loader, direct `.obj`/`.stl` auto-framed studio renderer, 6 animated showcase demos (`torusknot`, `cornell`, `solar`, `materials`, `primitives`, `blood`), turntable `frames`, `export`, `raycast`, `inspect`, `bench` | [`loader.blood`](./loader.blood), [`main.blood`](./main.blood) |
| **WebAssembly Studio** | Zero-import `wasm32-unknown-unknown` cdylib (`bthree.wasm`, ~698 KB) + interactive offline HTML5 `<canvas>` 3D Studio (drag to orbit, scroll to zoom, click for 3D raycast picking, live JSON editor, HD SSAA PNG snapshot, glTF 2.0 export) | [`wasm/`](./wasm) |

---

## Quick Start

Requires the [Blood `v0.0.25`](https://github.com/anomalyco/blood/releases/tag/v0.0.25) compiler (`clang` + `lld` on Linux/macOS/Windows; `wasm-ld` for WebAssembly).

```sh
# 1. Check, run Blood unit tests, and build native optimized binary (dist/bthree)
bash scripts/build.sh

# 2. Render built-in showcase scenes to PNG, SVG, PPM, or 24-bit ANSI terminal
./dist/bthree demo torusknot -o torusknot.png --width 800 --height 600 --ssaa 2
./dist/bthree demo cornell   -o cornell.png   --width 800 --height 600 --ssaa 2
./dist/bthree demo torusknot -o torusknot.svg --width 640 --height 480
./dist/bthree demo blood     --ansi

# 3. Render a declarative Three.js JSON scene or any .obj / .stl 3D model
./dist/bthree render examples/robot.json -o robot.png --ssaa 2
./dist/bthree render model.obj -o model.png --yaw 35 --pitch -10

# 4. Render a 360-degree turntable frame sequence (ready for ffmpeg)
./dist/bthree frames demo:blood -o frames/ --frames 36 --orbit 360 --width 640 --height 480

# 5. Export any scene to glTF 2.0 or Wavefront OBJ
./dist/bthree export demo:torusknot -o torusknot.gltf
./dist/bthree export demo:primitives -o primitives.obj

# 6. Run 3D Möller-Trumbore raycasting from NDC or world rays
./dist/bthree raycast demo:torusknot --ndc 0,0
./dist/bthree inspect examples/robot.json

# 7. Benchmark native multi-core rendering FPS on your CPU
./dist/bthree bench --demo solar --width 640 --height 480 --frames 20
```

### Build the Zero-Import WebAssembly Studio

```sh
# Compile bthree.wasm (wasm32-unknown-unknown --emit cdylib, zero JS imports)
bash scripts/build.sh --wasm dist/bthree.wasm

# Or bundle a single self-contained offline HTML 3D Studio (embeds bthree.wasm)
bash scripts/build.sh --viewer dist/blood-threejs-studio.html
```

Open `dist/blood-threejs-studio.html` in any browser — no server or CDN required. Every pixel and every 3D click raycast is computed live by Blood compiled to WebAssembly, achieving bit-for-bit parity (`max_diff = 0`) with the native x86_64 binary.

---

## Benchmarks (Linux x64, 4 CPU Workers, 640×480)

| Scene | Triangles | Shading & Effects | Median Frame Time | Throughput |
| :--- | ---: | :--- | ---: | ---: |
| `solar` | 3,396 | Hierarchical `Object3D` graph, 2 procedural textures, starfield `Points`, orbit `LineSegments`, PBR | **9.2 ms** | **108.5 FPS** |
| `cornell` | 1,260 | Cook-Torrance GGX PBR, 512×512 3×3 PCF soft shadows, 5 lights, ACES Filmic | **60.2 ms** | **16.6 FPS** |
| `torusknot` | 5,772 | Metallic PBR `TorusKnot`, checkerboard floor, transparent glass orb, 512×512 soft shadows, 4 lights | **69.6 ms** | **14.4 FPS** |
| `torusknot.svg` | 5,772 | Vector `SVGRenderer` (painter's algorithm, 640×480) | **25.8 ms** | **38.8 FPS** |

---

## Security & Capabilities

Blood's typed effect system enforces strict offline isolation at compile time in [`package.blood`](./package.blood):

```blood
Package {
    name: "bthree"
    entry: "bthree.main"
    toolchain: "0.0.25"
    caps: [.Clock, .Env, .Fs, .Scheduler, .Stdio]
    test_caps: [.Scheduler]
}
```

- **Zero network capability** (no `.Net`)
- **Zero subprocess capability** (no `.Process`)
- **Zero native FFI or `std.Unsafe`** in the native CLI/library
- **Zero external package dependencies** (`std`-only; builds 100% offline with `BLOOD_OFFLINE=1`)
- Designed to pass every [BloodBag](https://github.com/ItIsCuthNotCup/bloodbag) 7-Gate security & provenance check.

---

## Testing

```sh
# Pure-Blood unit tests (math, 13 geometries, OBJ/STL, scene graph, raycaster, Z-buffer, alpha, shadows, JSON, PNG/SVG/glTF)
blood check && blood lint && blood test

# Independent Python stdlib oracle & WebAssembly pixel-parity test suite
bash scripts/build.sh --to /tmp/bthree
bash scripts/build.sh --wasm /tmp/bthree.wasm
python3 tests/verify.py /tmp/bthree /tmp/bthree.wasm
```

## License

MIT License — see [`LICENSE`](./LICENSE).
