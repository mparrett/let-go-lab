#!/usr/bin/env python3
"""The mandelbrot canvas page previews each input before its frame arrives.

For every kind of input the page sends (central tap, edge tap, shift-click,
wheel, +/- keys, arrow keys, a non-view key, resolution up and down) this checks
that the view the page
predicts, window.__mbPredicted(), equals the view the program then reports in
its next frame (window.__mbStatus), and that the resolution keys change the
frame's size while a tap at another resolution still maps. It also checks that a frame finishing in
under 150 ms never dims the canvas (the dim is for slow frames, and a dim on
every fast frame reads as a pulse), and that the preview transform is cleared
once every input has rendered.

Needs a running server for the canvas page: pass the URL as argv[1] (default
http://localhost:8250/). Exits 77 when playwright isn't importable.
"""
import sys

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("preview: playwright not installed", file=sys.stderr)
    sys.exit(77)

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8250/"
TOL = 1e-3

# Each action runs in the page and returns the prediction taken synchronously
# after the input is sent, before any frame can arrive.
ACTIONS = [
    ("central tap", "tap(0.55, 0.45, false)"),
    ("edge tap", "tap(0.1, 0.8, false)"),
    ("shift-click", "tap(0.6, 0.4, true)"),
    ("wheel in", "wheel(-100)"),
    ("wheel out", "wheel(100)"),
    ("+ key", "key('+')"),
    ("- key", "key('-')"),
    ("right arrow", "key('ArrowRight')"),
    ("up arrow", "key('ArrowUp')"),
    ("more detail", "key('.')"),
    ("res +", "key(']')"),
    ("tap at 320x240", "tap(0.3, 0.3, false)"),
    ("res -", "key('[')"),
]
# The frame size each action should leave, where it changes.
SIZE_AFTER = {"res +": (320, 240), "res -": (160, 120)}

HELPERS = """
window.__t = {
  tap(fx, fy, shift) {
    const v = document.getElementById('mb-view'), r = v.getBoundingClientRect();
    v.dispatchEvent(new MouseEvent('click', {bubbles: true, shiftKey: shift,
      clientX: r.left + fx * r.width, clientY: r.top + fy * r.height}));
    return window.__mbPredicted();
  },
  wheel(dy) {
    document.getElementById('mb-view').dispatchEvent(
      new WheelEvent('wheel', {deltaY: dy, bubbles: true, cancelable: true}));
    return window.__mbPredicted();
  },
  key(k) {
    window.dispatchEvent(new KeyboardEvent('keydown', {key: k, bubbles: true, cancelable: true}));
    return window.__mbPredicted();
  },
};
"""


def main():
    fails = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URL)
        # An input sent before the startup frame must survive that frame's
        # status: the startup frame renders no input, so it pops nothing.
        page.wait_for_function("document.getElementById('mb-view') && window.__mbPredicted", timeout=120000)
        early = page.evaluate("""() => {
          window.__atStatus = [];
          const host = window.LetGoHost, emit = host._emit.bind(host);
          host._emit = (n, d) => {
            const r = emit(n, d);
            if (n === 'status') window.__atStatus.push(window.__mbPredicted().w);
            return r;
          };
          const before = window.__mbFrames || 0;
          window.dispatchEvent(new KeyboardEvent('keydown', {key: '+', bubbles: true, cancelable: true}));
          return before;
        }""")
        page.wait_for_function("window.__mbFrames >= 2", timeout=120000)
        at = page.evaluate("window.__atStatus")
        if early:
            print(f"SKIP early input: the startup frame landed first ({early} frame(s))")
        elif abs(at[0] - 0.7) > TOL or abs(at[1] - 1) > TOL:
            fails += 1
            print(f"FAIL early input: predicted zoom after each frame {at[:2]}, want [0.7, 1]")
        else:
            print("PASS early input: still pending after the startup frame, cleared by its own")
        page.evaluate(HELPERS)
        # Time each frame (busy -> status) and each dim, on the page's clock.
        page.evaluate("""() => {
          window.__frames = []; window.__dimAt = [];
          const host = window.LetGoHost, emit = host._emit.bind(host);
          let start = null;
          host._emit = (n, d) => {
            if (n === 'busy') start = performance.now();
            else if (n === 'status' && start !== null) window.__frames.push([start, performance.now()]);
            return emit(n, d);
          };
          const c = document.getElementById('mb-canvas');
          new MutationObserver(() => { if (c.classList.contains('busy')) window.__dimAt.push(performance.now()); })
            .observe(c, {attributes: true, attributeFilter: ['class']});
        }""")
        for label, call in ACTIONS:
            s0 = page.evaluate("window.__mbStatus")
            n0 = page.evaluate("window.__mbFrames")
            pred = page.evaluate(f"window.__t.{call}")
            page.wait_for_function(f"window.__mbFrames > {n0}", timeout=60000)
            page.wait_for_timeout(50)
            s1 = page.evaluate("window.__mbStatus")
            vw0, vh0 = s0["vw"], s0["vw"] * 120 / 160
            got = {"cx": (s1["x"] - s0["x"]) / vw0 + 0.5,
                   "cy": (s1["y"] - s0["y"]) / vh0 + 0.5,
                   "w": s1["vw"] / vw0}
            bad = [k for k in got if abs(got[k] - pred[k]) > TOL]
            want = SIZE_AFTER.get(label)
            if want and (s1["w"], s1["h"]) != want:
                bad.append(f"size {s1['w']}x{s1['h']}, want {want[0]}x{want[1]}")
            if bad:
                fails += 1
                print(f"FAIL {label}: predicted {pred}, program went to {got}")
            else:
                print(f"PASS {label}: predicted view matches the next frame")
        page.wait_for_timeout(300)
        transform = page.evaluate("document.getElementById('mb-canvas').style.transform")
        frames = page.evaluate("window.__frames")
        dim_at = page.evaluate("window.__dimAt")
        # A dim belongs to the frame whose busy..status window contains it.
        fast = [(a, b) for a, b in frames if b - a < 150]
        dims = sum(1 for t in dim_at for a, b in fast if a <= t <= b)
        slow = len(frames) - len(fast)
        if transform:
            fails += 1
            print(f"FAIL preview transform left after the last frame: {transform!r}")
        if dims:
            fails += 1
            print(f"FAIL canvas dimmed on {dims} frame(s) that took under 150 ms")
        else:
            print(f"PASS no dim on the {len(fast)} frame(s) under 150 ms "
                  f"({slow} slower ones may dim), transform cleared")
        if errors:
            fails += 1
            print("FAIL page errors:", errors[:3])
        browser.close()
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
