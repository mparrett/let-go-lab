#!/usr/bin/env python3
"""Collect a demo's own per-frame timings from its browser page.

The mandelbrot, pathtrace and ptcanvas shells receive one `status` event per
frame or pass through LetGoHost.onEmit. An init script wraps the host's
internal emit so every status event is recorded in the page, and this script
reads that list, so a frame that finishes between two reads, or repeats the
previous frame's timings, is still counted. A page with no status events
(the sixel terminal page) falls back to polling the visible timing line every
500 ms; that sample can miss frames, and the output marks it "sampled".
mandelbrot draws one frame per key, so --rekey presses "r" after each frame,
or after 5 s without one.

  python3 scripts/browser-timing.py URL [--seconds 60] [--rekey]

Prints one JSON object: the URL, whether the page was cross-origin isolated,
page errors, how frames were collected, and the frames with their timings and
medians. Needs a server with COOP/COEP (scripts/serve.py) and the playwright
pip package; exits 77 when playwright isn't importable.
"""
import argparse
import json
import re
import statistics
import sys
import time

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("browser-timing: playwright not installed", file=sys.stderr)
    sys.exit(77)

TIMING = re.compile(r"compute (\d+)ms · (emit|encode|present) (\d+)ms")
FIELDS = ("compute", "present", "emit", "encode")

# LetGoHost is assigned once by the bundle's host core; catch the assignment and
# wrap _emit, which every status event passes through, whichever shell sink is
# registered.
CAPTURE = """
window.__lgTimings = [];
let host;
Object.defineProperty(window, "LetGoHost", {
  configurable: true,
  get() { return host; },
  set(h) {
    host = h;
    const emit = h._emit && h._emit.bind(h);
    if (emit) h._emit = (name, d) => {
      if (name === "status") window.__lgTimings.push({ at: performance.now(), d });
      return emit(name, d);
    };
  },
});
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("url")
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--rekey", action="store_true", help='press "r" after each frame')
    a = ap.parse_args()

    frames, errors, sampled, last_text = [], [], [], None
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script(CAPTURE)
        t0 = time.monotonic()
        last_frame = t0

        def rekey():
            page.evaluate("document.querySelector('.xterm-helper-textarea')?.focus()")
            page.keyboard.press("r")

        page.goto(a.url, wait_until="domcontentloaded")
        while time.monotonic() - t0 < a.seconds:
            page.wait_for_timeout(500)
            got = page.evaluate("(n) => (window.__lgTimings || []).slice(n)", len(frames))
            for ev in got:
                d = ev["d"]
                frames.append({"t": round(ev["at"] / 1000, 2),
                               **{k: d[k] for k in FIELDS if isinstance(d.get(k), (int, float))}})
            if not got and not frames:
                m = TIMING.search(page.evaluate("document.body.innerText"))
                if m and m.group(0) != last_text:
                    last_text = m.group(0)
                    sampled.append({"t": round(time.monotonic() - t0, 1),
                                    "compute": int(m.group(1)), m.group(2): int(m.group(3))})
                    got = [m]
            if got:
                last_frame = time.monotonic()
            if a.rekey and (got or time.monotonic() - last_frame > 5):
                last_frame = time.monotonic()
                rekey()
        isolated = page.evaluate("self.crossOriginIsolated")
        browser.close()

    source = "status-events" if frames else "sampled"
    frames = frames or sampled
    medians = {}
    for k in FIELDS:
        vals = [f[k] for f in frames if k in f]
        if vals:
            medians[k] = statistics.median(vals)
    print(json.dumps({"url": a.url, "isolated": isolated, "errors": errors[:3],
                      "source": source, "frames": frames, "median_ms": medians}))
    return 0 if frames and not errors else 1


if __name__ == "__main__":
    sys.exit(main())
