# Full native demo builds

`just native mandelbrot`, `just native pathtrace`, `just native ptcanvas`, and
`just native microgpt` compile the existing `.lg` programs with `lg compile`. Executables and generated
Go live in `dist/native/`. These are complete programs; the separate
`demos/mandelbrot-aot` experiment still uses a lowered kernel and a Go terminal
driver.

The native compiler is pinned by [`config/let-go-native.sha`](../config/let-go-native.sha)
to `9a1416fc2001d66123923cd82df08af2e1602e46`. The first build fetches that SHA
into `.cache/let-go-native/<sha>` and runs upstream's `make build`, including its
smoke gates. It needs Git, Make, Go 1.27.1 or newer, and network access for the
first runtime/module downloads. Microgpt also fetches its hash-checked reference
using its existing fetch script. `just` is optional: run
`scripts/build-native.sh <demo>` directly.

To reuse an existing checkout of the pinned SHA:

```sh
LETGO_NATIVE=/path/to/pinned-let-go just native pathtrace
dist/native/pathtrace
```

Builds verify the checkout's HEAD against the pin. `LETGO_NATIVE` is separate
from the `LETGO` used by VM/browser recipes. Browser CI and Pages use
`config/let-go-browser.ref`; a separate native CI job uses the SHA pin.

Every invocation runs upstream's `make build`, including its smoke gates, even
when `bin/lg` exists. Go's build cache avoids unchanged compilation, while the
gates verify the candidate before promotion. With `LETGO_NATIVE`, this writes `build/` and
`bin/lg` inside that checkout. Run native recipes sequentially: they share the
runtime cache and generated build outputs.

Mandelbrot draws with sixel, or kitty graphics in Ghostty and kitty
(`MB_GFX=kitty|sixel` overrides); the kitty image fills the cells a sixel
would, so native click-to-zoom maps the same. Pathtrace uses the
kitty graphics protocol in Ghostty and kitty, and the iTerm2 inline-image
protocol elsewhere (`PT_GFX=kitty|iip` overrides the choice). On 2026-12-15 at
let-go `9a1416fc`, the native build encoded a kitty frame in 5 ms against
143 ms for the PNG it sends to iTerm2, with matching pixels (the kitty frame
uses the canvas path's gamma table, within 1 of the PNG's exact gamma). Piped/headless runs execute each demo's benchmark.
Microgpt reads its data
and weights relative to the working directory:

```sh
just native microgpt
cd experiments/microgpt
../../dist/native/microgpt 0 weights.txt
```

## What changed at the previous pin (`49858bd`, 2026-10-09)

This section and [native-mandelbrot-results.json](native-mandelbrot-results.json)
were measured at `49858bd` and not re-run for the current pin.

That compiler's trampoline-result unboxing fix
([#1044](https://github.com/nooga/let-go/pull/1044)) lets the full Mandelbrot and
pathtrace programs build without patching generated Go. The `^double` coordinate
hints on **both** `escape` and its caller `compute-grid` keep Mandelbrot's hot
loop native. Hinting only `escape` leaves `compute-grid` on a VM fallback.
Type hints are Clojure metadata; they were already supported before this pin.
The newer working full-program build is what makes them useful here.

Pathtrace needs the same treatment. Unhinted, let-go infers `hit-sphere`'s
six float ray components as `int64` (nooga/let-go#551), so its lowered caller
guards for integers, the guard fails on every call, and each intersection test
falls back to the VM. Pathtrace now hints them `^double`, and passes its scratch
arrays as `^doubles` parameters instead of reading the globals, whose array kind
the lowering does not carry. On 2026-12-14 at let-go `9a1416fc` (Apple M2, light
load), the native 32-pass run fell from about 15.5 s, no faster than the VM's
16 s, to about 2 s, with a byte-identical PNG.

On Apple M2 / macOS 26.7.1 / Go 1.27.1, three interleaved native runs of the
20-frame home-view benchmark gave these medians:

| Full native Mandelbrot | Before coordinate hints | With coordinate hints |
|---|---:|---:|
| Whole run | 3.266 s | 1.262 s |
| Compute per frame | 107 ms | 8 ms |
| Sixel encoding per frame | 55 ms | 55 ms |

All frames retained `450584` iterations and `27695` encoded bytes. (Since #59,
2026-11-14, the demo skips cardioid and bulb points and counts `120824` for the
same frame, so these timings predate that.) These are
local workload measurements, not universal performance promises. Run results are
in [native-mandelbrot-results.json](native-mandelbrot-results.json).

The preceding runtime audit found no meaningful VM speed improvement from
v1.13.0 to this tip. Its 4-sample/pixel pathtrace test ran about 2.8× faster
natively than on the tip VM and produced a byte-identical PNG. CI uses the
normal 32-sample workload and compares the actual PNG bytes, not timings.

## Checks and remaining limitations

The native CI job builds every demo `scripts/build-native.sh` accepts, checks Mandelbrot's frame count,
iteration counts and actual sixel bytes, compares pathtrace PNG bytes, compares
ptcanvas's scalar and vec3 checksums and a full RGBA frame, and checks
microgpt's pretrained samples and all 4,192 weights after three training steps
within a maximum absolute tolerance of `1e-12`.
It also runs the existing microgpt comparison with Python. For a local check:

```sh
scripts/build-native.sh mandelbrot
scripts/build-native.sh pathtrace
scripts/build-native.sh ptcanvas
scripts/build-native.sh microgpt
PIN=$(cat config/let-go-native.sha)
python3 test/native_demo_test.py --lg ".cache/let-go-native/$PIN/bin/lg" \
  --letgo-src ".cache/let-go-native/$PIN"
```

When using `LETGO_NATIVE`, pass its binary with `--lg` and its checkout directory
with `--letgo-src`. The test refuses optimized Python execution because `-O`
would disable its parity assertions.

Ptcanvas builds natively since this pin; the previous pin (`49858bd`) emitted an
invalid type assertion at two native closure call sites. Until 2026-12-14 its
scalar path gained little natively (2026-11-13, Apple M2: 3.9 s vs 4.1 s on the
VM, against 6.5 s vs 14.4 s for the allocating vec3 path): `radiance`'s six ray
components lowered as `int64`, so its caller invoked it through the VM. They are
now hinted `^double` and the scene arrays are `^doubles` params, and two changes
skip work without touching the random sequence: the depth cutoff comes before
the intersection loop, and a sphere with `b <= 0` is rejected before its
`sqrt`. On 2026-12-14 at let-go `9a1416fc` the native scalar benchmark fell from
9.9 s to 0.74 s under load, with the same checksums and an identical 4-pass
RGBA frame on the VM and natively. Math intrinsics (`sqrt`, `sin`, `cos`) and
`rand` still go through the runtime (nooga/let-go#562). Microgpt's explicit loops, type hints,
plain-number inference branches, text weights, and profiling hook still address
open upstream limitations and remain in place.

The new Go build tag `lg_no_json` drops unused JSON/Transit support. In the audit,
it reduced Mandelbrot's standalone browser HTML by about 5%, but microgpt's by
only 0.36% because its host-eval bridge retains JSON support. The browser pin
has it since 2026-11-14, but Pages does not enable it yet: no one has measured
it on the Pages build, and the audit found no model speed gain. New caller-module and `-import` features support custom Go packages;
these demos do not need extra bindings.

To update the native pin, choose a full upstream SHA, match CI's Go version to
its go.mod, rebuild every native demo, and run the parity checks. Move
`config/let-go-browser.ref` to the same SHA and run `scripts/ci.sh` against it,
so the browser and native demos stay on one let-go.
