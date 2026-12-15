#!/usr/bin/env python3
"""Smoke-test the assembled Pages site at a project subpath on a header-free server.

Usage: python3 test/pages_site_test.py _site
Needs Playwright + Chromium. Checks the index (images, links, layout, the redirect
for old root start-view links) and that every demo page isolates through its own
service worker and boots without page errors. microgpt has its own deeper test
(test/microgpt_pages_test.py); here it only gets the same boot check.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import sys
import tempfile
import threading
from urllib.request import urlopen

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("Playwright is required for the Pages site smoke test")
    sys.exit(77)

DEMOS = ["mandelbrot", "mandelbrot-sixel", "pathtrace", "ptcanvas", "microgpt"]
# Build variants under each demo's directory (scripts/build-pages.sh): every
# page but microgpt has a stock-Go build, and mandelbrot a VM build too.
VARIANTS = {"mandelbrot": ["go", "vm"], "mandelbrot-sixel": ["go"],
            "pathtrace": ["go"], "ptcanvas": ["go"]}


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def copyfile(self, source, outputfile):
        # The isolation bootstrap deliberately reloads the first navigation.
        try:
            super().copyfile(source, outputfile)
        except (BrokenPipeError, ConnectionResetError):
            pass


def check_index(browser, base):
    for label, viewport in [("desktop", {"width": 1280, "height": 900}),
                            ("mobile", {"width": 390, "height": 844})]:
        page = browser.new_page(viewport=viewport)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base, wait_until="networkidle")
        broken = page.evaluate("[...document.images].filter(i => !i.naturalWidth).map(i => i.src)")
        assert not broken, f"index images failed to load: {broken}"
        links = page.evaluate("[...document.querySelectorAll('.mosaic a')].map(a => a.href)")
        for href in [h for h in links if h.startswith(base)]:
            with urlopen(href) as response:
                assert response.status == 200, href
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "horizontal overflow"
        assert not errors, errors
        page.close()
        print(f"PASS: index {label}: {len(links)} tiles, images load, local links resolve, no overflow")

    page = browser.new_page()
    page.goto(base + "?x=-0.745&y=0.11&zoom=50")
    page.wait_for_url(base + "mandelbrot/?x=-0.745&y=0.11&zoom=50")
    page.close()
    print("PASS: index redirects old root start-view links to mandelbrot/")


def check_demo(browser, base, demo, device=None):
    url = f"{base}{demo}/"
    engine = browser.browser_type.name
    context = browser.new_context(**(device or {"viewport": {"width": 1280, "height": 900}}))
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    page.wait_for_function("crossOriginIsolated", timeout=60000)
    worker = page.evaluate("navigator.serviceWorker.controller.scriptURL")
    assert worker == f"{url}coi-serviceworker.js", worker
    page.wait_for_timeout(5000)   # let the program boot and draw
    assert not errors, errors
    switch = ""
    if demo.split("/")[0] in VARIANTS:
        links = page.evaluate("""[...document.querySelectorAll('#lab-variants a')]
            .map(a => [a.href, a.hasAttribute('aria-current')])""")
        top = demo.split("/")[0]
        assert len(links) == 1 + len(VARIANTS[top]), links
        assert [h for h, current in links if current] == [url], links
        for href, _ in links:
            with urlopen(href) as response:
                assert response.status == 200, href
        switch = f", switcher links {len(links)} variants"
    context.close()
    print(f"PASS: {demo} ({engine}): isolated by its own service worker, boots without page errors{switch}")


def main():
    source = Path(sys.argv[1] if len(sys.argv) > 1 else "_site").resolve()
    with tempfile.TemporaryDirectory(prefix="pages-site-") as directory:
        root = Path(directory)
        shutil.copytree(source, root / "let-go-lab")
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(root)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://localhost:{server.server_port}/let-go-lab/"
        try:
            with urlopen(base) as response:
                assert not response.headers.get("Cross-Origin-Opener-Policy")
            with sync_playwright() as playwright:
                # WebKit as an iPhone too: it activates the service worker slowly
                # enough that a page which boots before its isolation reload can
                # starve it, which a phone hit and a desktop run missed.
                for engine, device in ((playwright.chromium, None),
                                       (playwright.webkit, playwright.devices["iPhone 15"])):
                    browser = engine.launch(headless=True)
                    try:
                        if engine is playwright.chromium:
                            check_index(browser, base)
                        for demo in DEMOS:
                            check_demo(browser, base, demo, device)
                            for variant in VARIANTS.get(demo, []):
                                check_demo(browser, base, f"{demo}/{variant}", device)
                    finally:
                        browser.close()
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main()
