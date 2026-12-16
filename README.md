# let-go-lab

Experiments on [let-go](https://github.com/nooga/let-go) — sixel graphics,
terminal UI, wasm-in-the-browser — decoupled from any one client app.

**▶ Live in your browser, no install** (let-go compiled to WASM):
every demo is on [the lab's index page](https://matt.parrett.us/let-go-lab/):
[mandelbrot](https://matt.parrett.us/let-go-lab/mandelbrot/) ·
[pathtrace](https://matt.parrett.us/let-go-lab/pathtrace/) ·
[ptcanvas](https://matt.parrett.us/let-go-lab/ptcanvas/) ·
[microgpt sampler](https://matt.parrett.us/let-go-lab/microgpt/).
Every page runs the program lowered to Go with `lg compile -w`, built with
TinyGo. The canvas and sixel pages each link a stock-Go build, and mandelbrot
also links a build on the bytecode VM (`mandelbrot/vm/`) for comparison.

![Mandelbrot demo running in the browser, drawn to a canvas](docs/img/mandelbrot-browser.png)

## Quick start

```sh
just play            # native TUI (sixel, or kitty graphics in Ghostty/kitty)
just serve           # build + serve in the browser; open the printed URL
```

Both default to the `mandelbrot` demo and to the lg in the symlinked checkout
(`./let-go`) — use the let-go commit pinned in
[`config/let-go-browser.ref`](config/let-go-browser.ref). See
[CLAUDE.md](CLAUDE.md) for the lg requirement, cert setup for LAN/phone serving,
and how to add a demo.

To compile a complete demo to a native executable:

```sh
just native mandelbrot       # also: pathtrace, ptcanvas, microgpt
dist/native/mandelbrot
```

This optional build caches the audited let-go SHA from
[`config/let-go-native.sha`](config/let-go-native.sha). Browser CI and Pages
use [`config/let-go-browser.ref`](config/let-go-browser.ref). See [native builds](docs/native-builds.md) for requirements,
measurements, and compiler limitations.
[Profiling, October 2026](docs/profiling-2026-10.md) has where each demo spent its
time natively and in the browser on the bytecode VM, before the pages were lowered.

## Demos

- **mandelbrot** — an escape-time Mandelbrot. In the browser it draws to a
  `<canvas>` (`surface/present`), sized to the window; in a terminal it draws
  sixel graphics. Interactive zoom / pan / maxiter, tap-to-recenter (a central
  tap zooms, an edge tap pans), a dim-while-computing cue, live phase timing,
  and a sixel encoder that works from the coarse grid.

  Controls: `+/-` zoom · `hjkl` / arrows pan · `,/.` maxiter · `[/]` grid
  resolution, 80×60 to 640×480 (canvas page and kitty graphics; sixel stays
  160×120) · `r` reset · `q` quit · wheel to zoom. Click/tap to recenter — a central tap zooms in, an
  edge tap only pans (shift+click zooms out) —
  exact in the browser (taps map straight to the canvas), and native too where
  the terminal's cell size can be measured (under tmux, or a terminal that
  answers the xterm window-ops), with keyboard pan/zoom as the fallback. The
  browser page adds buttons for touch. The same program also runs in the
  browser as sixel in xterm.js (`demos/mandelbrot-sixel`, at
  `/mandelbrot-sixel/` on Pages).

  The same `.lg` runs natively (`just play`) in any sixel-capable terminal, and
  in Ghostty and kitty through kitty graphics (`MB_GFX=kitty|sixel` forces one):

  ![Mandelbrot demo zoomed in, running natively in iTerm2](docs/img/mandelbrot-native-zoom.png)

  A link or flags can set the starting view, e.g.
  [`?x=-0.745&y=0.11&zoom=50`](https://matt.parrett.us/let-go-lab/mandelbrot/?x=-0.745&y=0.11&zoom=50)
  or `just play mandelbrot --zoom 50 --x -0.745 --y 0.11` (also `maxiter`).

- **[pathtrace](demos/pathtrace)** — a small progressive Monte Carlo path tracer
  that draws to a `<canvas>` in the browser. In a terminal it speaks the kitty
  graphics protocol in Ghostty and kitty (raw RGBA, no PNG encode) and the
  iTerm2 inline-image protocol elsewhere; `PT_GFX=kitty|iip` forces one. Each pass adds a sample per pixel, so the
  noise visibly settles. Controls: `hjkl` / arrows orbit · `n` next scene ·
  `r` reset · `q` quit; `--scene N` / `?scene=N` picks the starting scene.
  Headless runs render 32 samples/pixel and write `out.png`.
- **[ptcanvas](demos/ptcanvas)** — a scalar path tracer (no vector objects,
  scene as flat arrays, per-depth scratch), ported from a JS original to test whether manual
  unboxing helps the let-go VM. Draws to a `<canvas>` in the browser
  (`just serve ptcanvas`); a non-TTY native run prints M paths/s.
- **[mandelbrot-aot](demos/mandelbrot-aot)** — the mandelbrot `escape` kernel
  lowered from `.lg` to native Go with `lg compile`, driven by a Go terminal
  renderer: same output as the VM, about 72× faster.

## Experiments

- **[aot](experiments/aot)** — the mandelbrot kernel lowered to native Go through
  `lg compile`, against the VM and a hand-written Go port.
- **[microgpt](experiments/microgpt)** — Karpathy's scalar GPT in one let-go
  file: train on the VM or natively, sample in the browser, and check numerical
  agreement with Python. Includes trained weights and reproducible timings.
- **[cueplay](experiments/cueplay)** — intro-then-gapless-loop cue player on
  oto, with no cgo: the prototype for let-go's native audio binding (nooga/let-go#255).
