"""Screenshots of the browser interface for the documentation (docs/images/), from the
synthetic particles and the synthetic scan in examples/assets/ only.

    python -m pip install playwright && python -m playwright install firefox
    python tools/capture_screenshots.py            # Firefox; PYSHAPE_BROWSER=chrome for Chrome
    python tools/capture_screenshots.py simplify   # only the named pages

Starts a local pySHAPE server on port 8767, drives the four pages in a headless browser
and writes web-single.png, web-batch.png, web-scan.png, web-scan-charts.png and
web-simplify.png.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs" / "images"
ASSETS = ROOT / "examples" / "assets"
PORT = 8767
VIEWPORT = {"width": 1300, "height": 900}

work = tempfile.mkdtemp(prefix="pyshape-capture-")
os.environ["PYSHAPE_WORK_DIR"] = work

import uvicorn  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from pyshape.web import create_app  # noqa: E402

server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=PORT, log_level="warning"))
threading.Thread(target=server.run, daemon=True).start()
while not server.started:
    time.sleep(0.1)
BASE = f"http://127.0.0.1:{PORT}"


def set_value(page, selector, value):
    page.fill(selector, str(value))
    page.dispatch_event(selector, "input")
    page.dispatch_event(selector, "change")


def launch(p):
    choice = os.environ.get("PYSHAPE_BROWSER", "firefox")
    if choice == "firefox":
        return p.firefox.launch(headless=True)
    return p.chromium.launch(channel=choice, headless=True, args=["--lang=en-US"])


def single(browser):
    page = browser.new_page(viewport={"width": 1300, "height": 1250}, device_scale_factor=1.5,
                            locale="en-US")
    page.goto(BASE + "/")
    page.set_input_files("#file", str(ASSETS / "synthetic" / "two_spheres_overlapping.stl"))
    page.select_option("#axes", "min_volume")
    page.click("#analyze")
    page.wait_for_selector("#status:has-text('Analysis complete')", timeout=120_000)
    page.uncheck("#rotate")
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / "web-single.png"))
    page.close()


def batch(browser):
    page = browser.new_page(viewport=VIEWPORT, device_scale_factor=1.5, locale="en-US")
    page.goto(BASE + "/batch")
    names = ["sphere", "ellipsoid_3_2_1", "cuboid_4_2_1", "torus_3_1", "rough_particle",
             "regular_tetrahedron"]
    page.set_input_files("#files", [str(ASSETS / "synthetic" / f"{n}.stl") for n in names])
    page.click("#run")
    page.wait_for_function("document.querySelectorAll('#files-table tr').length >= %d && "
                           "![...document.querySelectorAll('#files-table tr')].some(r => /calculating/.test(r.textContent))" % len(names),
                           timeout=120_000)
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / "web-batch.png"), full_page=True)
    page.close()


def scan(browser):
    page = browser.new_page(viewport={"width": 1400, "height": 1150}, device_scale_factor=1.5,
                            locale="en-US")
    page.on("pageerror", lambda e: print("page error:", e))
    page.goto(BASE + "/scan")
    page.set_input_files("#folder", str(ASSETS / "synthetic_scan" / "scan_slices"))
    page.click("#load")
    page.wait_for_function("document.getElementById('status').textContent.startsWith('Greyscale scan')",
                           timeout=120_000)
    set_value(page, "#voxel-xy", 6.2)
    set_value(page, "#voxel-z", 6.2)
    page.select_option("#units", "um")
    page.evaluate("""() => {
        classes = [
          { name: "light", low: 17501, high: 32000, role: "particle" },
          { name: "heavy", low: 32001, high: 50000, role: "particle" },
          { name: "oxide", low: 50001, high: null, role: "ignore" },
          { name: "wall", low: 13000, high: 17000, role: "ignore" }];
        active = 0; renderClasses(); changed();
    }""")
    set_value(page, "#min-region", 27)
    set_value(page, "#h", 2)
    set_value(page, "#seg-min-voxels", 50)
    page.click("#segment")
    page.wait_for_function("/grains in .* s/.test(document.getElementById('status').textContent)",
                           timeout=300_000)
    page.check("#show-grains")
    page.evaluate("window.scrollTo(0, 0)")  # clicking Segment scrolled the settings into view
    page.wait_for_timeout(1500)
    page.screenshot(path=str(OUT / "web-scan.png"))
    page.select_option("#axes", "min_volume")
    page.select_option("#meshing", "grey")  # the recommended meshing for a scan segmented by pySHAPE
    if page.locator("#save-folder").is_visible():  # only browsers that can write to a folder
        page.uncheck("#save-folder")
    page.click("#analyse")
    page.wait_for_function("document.querySelectorAll('#results tr').length > 1 && "
                           "!/Analysing|Meshing/.test(document.getElementById('status').textContent)",
                           timeout=300_000)
    page.click("#result-tab-zingg")
    page.wait_for_timeout(800)
    page.locator("#result-panel-zingg").screenshot(path=str(OUT / "web-scan-charts.png"))
    page.close()


def simplify(browser):
    page = browser.new_page(viewport={"width": 1300, "height": 1000}, device_scale_factor=1.5,
                            locale="en-US")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(BASE + "/simplify")
    names = ["rough_particle", "sphere", "ellipsoid_3_2_1"]
    page.set_input_files("#files", [str(ASSETS / "synthetic" / f"{n}.stl") for n in names])
    set_value(page, "#target-faces", 500)
    page.click("#run")
    page.wait_for_selector("#status:has-text('files simplified')", timeout=120_000)
    page.click("#files-table tr:first-child")
    page.uncheck("#rotate")
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / "web-simplify.png"))
    page.close()
    if errors:
        raise RuntimeError("; ".join(errors))


STEPS = {"single": single, "batch": batch, "scan": scan, "simplify": simplify}

with sync_playwright() as p:
    browser = launch(p)
    for step in [STEPS[name] for name in sys.argv[1:]] or STEPS.values():
        try:
            step(browser)
            print("saved", step.__name__)
        except Exception as error:  # keep going: report which page failed
            print(f"{step.__name__} failed: {str(error)[:600]}")
    browser.close()
server.should_exit = True
shutil.rmtree(work, ignore_errors=True)
