"""Screenshots of the browser interface for the documentation (docs/images/), from the
synthetic particles and the synthetic scan in examples/assets/ only.

    python -m pip install playwright && python -m playwright install firefox
    python tools/capture_screenshots.py            # Firefox; PYSHAPE_BROWSER=chrome for Chrome
    python tools/capture_screenshots.py simplify   # only the named pages

Starts a local pySHAPE server on port 8767, drives the four pages in a headless browser
and writes web-single.png, web-batch.png, web-scan.png, web-scan-charts.png and
web-simplify.png. ``tutorial`` writes the steps of docs/tutorial-scan.md
(tutorial-scan-1-load.png ... tutorial-scan-8-charts.png) and prints the texts the page
shows at each step, from which the numbers of the tutorial are taken; ``particles`` does
the same for docs/tutorial-particles.md (the Single particle and Batch pages,
tutorial-particles-1-load.png ... tutorial-particles-9-zingg.png). ``guide`` writes
the pictures of docs/simplify.md (guide-simplify-settings.png, guide-simplify-results.png,
guide-simplify-comparison.png) and prints the values the Simplify page shows.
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


def _box(page, selector):
    box = page.locator(selector).first.bounding_box()
    scroll = page.evaluate("[window.scrollX, window.scrollY]")
    return box["x"] + scroll[0], box["y"] + scroll[1], box["width"], box["height"]


def crop(page, name, *selectors, until=None, pad=8, palette=False):
    """Screenshot of the union of the elements (or from the first one down to ``until``).

    ``palette`` stores it with 256 colours (needs Pillow), about a third of the size for
    pictures of the interface."""
    boxes = [_box(page, s) for s in selectors]
    left = min(b[0] for b in boxes) - pad
    top = min(b[1] for b in boxes) - pad
    right = max(b[0] + b[2] for b in boxes) + pad
    bottom = (_box(page, until)[1] - 2) if until else max(b[1] + b[3] for b in boxes) + pad
    page.screenshot(path=str(OUT / name), full_page=True,
                    clip={"x": max(left, 0), "y": max(top, 0), "width": right - left,
                          "height": bottom - top})
    if palette:
        from PIL import Image
        image = Image.open(OUT / name).convert("RGB")
        image.quantize(colors=256, method=Image.Quantize.MEDIANCUT,
                       dither=Image.Dither.NONE).save(OUT / name, optimize=True)


def step_heading(number):
    return f"#scan-form h2:text-matches('^{number}\\\\.')"


def on_section(page, a, b):
    """Viewport point of voxel (row a, column b) of the preview section."""
    page.locator("#section").scroll_into_view_if_needed()
    return page.evaluate("""([a, b]) => {
        const box = document.getElementById("section").getBoundingClientRect();
        return [box.left + (b / section.step + 0.5) * box.width / section.w,
                box.top + (a / section.step + 0.5) * box.height / section.h];
    }""", [a, b])


def text(page, selector):
    return " ".join(page.locator(selector).inner_text().split())


def tutorial(browser):
    """docs/tutorial-scan.md: the synthetic scan, step by step."""
    page = browser.new_page(viewport={"width": 1400, "height": 1150}, device_scale_factor=1.25,
                            locale="en-US")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    show = lambda label, value: print(f"[{label}] {value}")  # noqa: E731
    page.goto(BASE + "/scan")
    # 1. Load: the folder of slices.
    page.set_input_files("#folder", str(ASSETS / "synthetic_scan" / "scan_slices"))
    page.click("#load")
    page.wait_for_function("document.getElementById('status').textContent.startsWith('Greyscale scan')",
                           timeout=120_000)
    page.select_option("#axis", "x")  # every object of the synthetic scan is centred at x = 40
    set_value(page, "#position-number", 40)
    page.wait_for_timeout(800)
    show("load status", text(page, "#status"))
    show("suggested class", page.evaluate("JSON.stringify(classes)"))
    show("display range", [page.input_value("#window-low"), page.input_value("#window-high")])
    crop(page, "tutorial-scan-1-load.png", step_heading(1), "#status", until=step_heading(2))
    # 2. Voxel size.
    set_value(page, "#voxel-xy", 6.2)
    page.select_option("#units", "um")
    show("voxel notes", text(page, "#voxel-notes") or "(none)")
    crop(page, "tutorial-scan-2-voxel-size.png", step_heading(2), until="#classes-step")
    # 3. Classes: read the grey values on the image, then set the classes.
    page.select_option("#pick", "off")
    for name, (z, y) in {"pore": (40, 50), "light grain 2": (52, 30),
                         "heavy grain 3": (55, 65), "oxide 4": (20, 70)}.items():
        x, y_ = on_section(page, z, y)
        page.mouse.click(x, y_)
        page.wait_for_timeout(200)
        show(f"area on {name}", text(page, "#status"))
    page.evaluate("""() => {
        classes = [
          { name: "light", low: 17501, high: 32000, role: "particle" },
          { name: "heavy", low: 32001, high: 50000, role: "particle" },
          { name: "oxide", low: 50001, high: null, role: "ignore" },
          { name: "wall", low: 13000, high: 17000, role: "ignore" }];
        active = 0; renderClasses(); changed();
    }""")
    page.wait_for_timeout(800)
    page.mouse.move(*on_section(page, 52, 30))  # the readout names the class under the pointer
    page.wait_for_timeout(300)
    show("readout with classes", text(page, "#readout"))
    crop(page, "tutorial-scan-3-classes.png", "#classes-step", "#section", "#histogram",
         ".legend")
    # 4. Segmentation (whole volume).
    set_value(page, "#min-region", 27)
    set_value(page, "#h", 2)
    set_value(page, "#seg-min-voxels", 50)
    show("region", text(page, "#region-size"))
    page.click("#segment")
    page.wait_for_function("/grains in .* s/.test(document.getElementById('status').textContent)",
                           timeout=300_000)
    page.wait_for_timeout(1000)
    show("segmentation status", text(page, "#status"))
    crop(page, "tutorial-scan-4-segment.png", "#segment-step", "#status", until=step_heading(6))
    # 5. Check on the preview: grain outlines, and the readout over each grain.
    page.check("#show-grains")
    page.wait_for_timeout(800)
    for name, (z, y) in {"grain 1": (25, 30), "grain 2": (52, 30), "grain 3": (55, 65),
                         "oxide": (20, 70)}.items():
        x, y_ = on_section(page, z, y)
        page.mouse.move(x, y_)
        page.wait_for_timeout(200)
        show(f"readout over {name}", text(page, "#readout"))
    x, y_ = on_section(page, 52, 30)
    page.mouse.move(x, y_)
    page.wait_for_timeout(300)
    crop(page, "tutorial-scan-5-check.png", "#preview-heading", "#section", "#readout")
    # 6. Meshing.
    page.select_option("#meshing", "grey")
    crop(page, "tutorial-scan-6-meshing.png", step_heading(6), until=step_heading(7))
    # 7. Analysis.
    page.select_option("#axes", "min_volume")
    if page.locator("#save-folder").is_visible():  # only browsers that can write to a folder
        page.uncheck("#save-folder")
    page.click("#analyse")
    page.wait_for_function("document.querySelectorAll('#results tr').length > 1 && "
                           "!/Analysing|Meshing/.test(document.getElementById('status').textContent)",
                           timeout=300_000)
    page.wait_for_timeout(800)
    show("analysis status", text(page, "#status"))
    show("metadata", text(page, "#metadata"))
    show("results header", text(page, "#result-panel-table thead"))
    for row in page.locator("#results tr").all():
        show("results row", " | ".join(" ".join(c.split()) for c in row.locator("td, th").all_inner_texts()))
    page.evaluate("window.scrollTo(0, 0)")
    crop(page, "tutorial-scan-7-analysis.png", "#results-heading", "#result-panel-table")
    # 8. Charts: histogram of the equivalent diameter (the Zingg diagram is web-scan-charts.png).
    page.click("#result-tab-histogram")
    page.select_option("#result-metric", label="Equivalent diameter (sphere of equal volume) (µm)")
    page.wait_for_timeout(800)
    show("histogram readout", text(page, "#result-histogram-readout"))
    show("histogram stats", text(page, "#result-histogram-stats"))
    show("cumulative readout", text(page, "#result-cumulative-readout"))
    crop(page, "tutorial-scan-8-charts.png", "#result-tabs", "#result-panel-histogram")
    page.click("#result-tab-zingg")
    page.wait_for_timeout(800)
    show("zingg stats", text(page, "#result-zingg-stats"))
    page.close()
    if errors:
        raise RuntimeError("; ".join(errors))


def simplify_guide(browser):
    """docs/simplify.md: the settings, the results and the comparison of the Simplify page."""
    page = browser.new_page(viewport={"width": 1300, "height": 1100}, device_scale_factor=1.25,
                            locale="en-US")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    show = lambda label, value: print(f"[{label}] {value}")  # noqa: E731
    page.goto(BASE + "/simplify")
    names = ["rough_particle", "ellipsoid_3_2_1", "torus_3_1"]
    page.set_input_files("#files", [str(ASSETS / "synthetic" / f"{n}.stl") for n in names])
    set_value(page, "#target-faces", 500)
    page.click("#simplify-form details.more summary")  # show the largest surface error
    page.wait_for_timeout(300)
    crop(page, "guide-simplify-settings.png", "#simplify-form h2.step", "#run")
    page.click("#run")
    page.wait_for_selector("#status:has-text('files simplified')", timeout=120_000)
    show("status", text(page, "#status"))
    for row in page.locator("#files-table tr").all():
        show("row", " | ".join(" ".join(c.split()) for c in row.locator("td, th").all_inner_texts()))
    page.click("#files-table tr:first-child")
    page.uncheck("#rotate")
    page.wait_for_timeout(800)
    show("detail", text(page, "#detail-info"))
    for row in page.locator("#comparison tr").all():
        show("compare", " | ".join(" ".join(c.split()) for c in row.locator("td, th").all_inner_texts()))
    page.evaluate("window.scrollTo(0, 0)")
    crop(page, "guide-simplify-results.png", "#results-heading", ".pair.views")
    # The comparison down to the size and mass properties (rows 1-14 of the table).
    crop(page, "guide-simplify-comparison.png", "h3[data-help='comparison']", "#detail-info",
         until="#comparison tr:nth-child(15)")
def particles(browser):
    """docs/tutorial-particles.md: the Single particle and Batch pages, step by step."""
    import zipfile
    page = browser.new_page(viewport={"width": 1300, "height": 1100}, device_scale_factor=1.25,
                            locale="en-US", accept_downloads=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    show = lambda label, value: print(f"[{label}] {value}")  # noqa: E731
    heading = lambda form, name: f"#{form} h2:text-is('{name}')"  # noqa: E731
    synthetic = ASSETS / "synthetic"

    def rows(selector):
        for row in page.locator(selector).all():
            cells = row.locator("td, th").all_inner_texts()
            yield " | ".join(" ".join(c.split()) for c in cells)

    def analyse_single(name, axes):
        page.set_input_files("#file", str(synthetic / name))
        page.select_option("#axes", axes)
        page.click("#analyze")
        page.wait_for_function("/Analysis complete|unavailable|rror/.test("
                               "document.getElementById('status').textContent)", timeout=120_000)
        page.wait_for_timeout(500)
        return {r.split(" | ")[1]: r.split(" | ")[2:] for r in rows("#results tr:not(.group)")}

    # Single particle page. 1. Load: a file and its units.
    page.goto(BASE + "/")
    page.set_input_files("#file", str(synthetic / "rough_particle.stl"))
    page.select_option("#units", "mm")
    crop(page, "tutorial-particles-1-load.png", heading("analyze-form", "Load geometry"),
         until=heading("analyze-form", "Surface"), palette=True)
    # 2. Settings: surface, measurement, output.
    page.click("#analyze-form details.more summary")
    page.select_option("#axes", "geometric_ellipsoid")
    page.select_option("#output-units", "mm")
    show("output units", page.input_value("#output-units"))
    crop(page, "tutorial-particles-2-settings.png", heading("analyze-form", "Surface"), "#analyze", palette=True)
    # 3. Analyse and read the table.
    page.click("#analyze")
    page.wait_for_selector("#status:has-text('Analysis complete')", timeout=120_000)
    page.uncheck("#rotate")
    page.wait_for_timeout(500)
    show("status", text(page, "#status"))
    show("metadata", text(page, "#metadata"))
    show("preview info", text(page, "#preview-info"))
    for row in rows("#results tr"):
        show("row", row)
    page.evaluate("window.scrollTo(0, 0)")
    crop(page, "tutorial-particles-3-results.png", "#results-heading", "#result-panel-table",
         until="#results th[data-group^='Form, surface']", palette=True)
    # 4. The preview.
    crop(page, "tutorial-particles-4-preview.png", ".preview-panel", palette=True)
    # 5. The Zingg diagram.
    page.click("#result-tab-zingg")
    page.wait_for_timeout(500)
    show("zingg readout", text(page, "#result-zingg-readout"))
    crop(page, "tutorial-particles-5-zingg.png", "#result-panel-zingg", palette=True)
    # Download: a few results only.
    page.click("#result-tab-table")
    page.click("#select-none")
    for key in ("volume", "surface_area", "sphericity_wadell", "axis_S", "axis_I", "axis_L",
                "zingg_SI", "zingg_IL"):
        page.check(f"#results input[value='{key}']")
    with page.expect_download() as info:
        page.click("#download")
    download = info.value
    show("csv name", download.suggested_filename)
    show("csv", pathlib_text(download.path()))
    # The same cuboid, S, I, L by three methods.
    for axes in ("pca", "min_volume", "geometric_ellipsoid", "fitted_ellipsoid"):
        values = analyse_single("cuboid_4_2_1.stl", axes)
        show(f"cuboid {axes}", {k: values[k] for k in values if k.startswith(("Short", "Intermediate", "Long", "Zingg"))})
        show(f"cuboid {axes} status", text(page, "#status"))
    page.close()

    # Batch page. 6. A folder.
    page = browser.new_page(viewport={"width": 1300, "height": 1100}, device_scale_factor=1.25,
                            locale="en-US", accept_downloads=True)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(BASE + "/batch")
    page.set_input_files("#folder", str(synthetic))
    page.select_option("#cavities", "keep")
    page.select_option("#axes", "min_volume")
    page.select_option("#csv-output", "both")
    show("selection", text(page, "#selection"))
    show("csv options", page.locator("#csv-output option").all_inner_texts())
    crop(page, "tutorial-particles-6-folder.png", heading("batch-form", "Choose particles"),
         until=heading("batch-form", "Surface"), palette=True)
    # 7. Run, and the table of files.
    page.click("#run")
    page.wait_for_selector("#status:has-text('Finished')", timeout=300_000)
    page.wait_for_timeout(500)
    show("status", text(page, "#status"))
    show("metadata", text(page, "#metadata"))
    for row in rows("#files-table tr"):
        show("file", row)
    page.evaluate("window.scrollTo(0, 0)")
    crop(page, "tutorial-particles-7-table.png", "#results-heading", "#result-panel-table", palette=True)
    # 8. Histograms and cumulative curve.
    page.click("#result-tab-histogram")
    show("metrics", page.locator("#result-metric option").all_inner_texts())
    show("weights", page.locator("#result-weight option").all_inner_texts())
    page.select_option("#result-metric", label="Sphericity (Wadell)")
    page.wait_for_timeout(800)
    show("histogram readout", text(page, "#result-histogram-readout"))
    show("cumulative readout", text(page, "#result-cumulative-readout"))
    for row in rows("#result-histogram-stats tr"):
        show("histogram stats", row)
    crop(page, "tutorial-particles-8-histogram.png", "#result-tabs", "#result-panel-histogram", palette=True)
    # 9. Zingg diagram with the classes.
    page.click("#result-tab-zingg")
    page.wait_for_timeout(800)
    show("zingg readout", text(page, "#result-zingg-readout"))
    for row in rows("#result-zingg-stats tr"):
        show("zingg stats", row)
    crop(page, "tutorial-particles-9-zingg.png", "#result-panel-zingg", palette=True)
    # Download the zip.
    with page.expect_download() as info:
        page.click("#download-all")
    download = info.value
    show("zip name", download.suggested_filename)
    with zipfile.ZipFile(download.path()) as archive:
        show("zip files", archive.namelist())
        show("settings", archive.read("pyshape_settings.txt").decode())
        summary = archive.read("pyshape_summary.csv").decode()
        show("summary header", summary.splitlines()[0])
        show("summary rows", len(summary.splitlines()) - 1)
        import csv
        for record in csv.DictReader(summary.splitlines()):
            picked = {key: value for key, value in record.items()
                      if key.split(" [")[0] in ("source_file", "volume", "sphericity_wadell",
                                                "zingg_SI", "zingg_IL", "form_class")}
            show("summary", picked)
    page.close()
    if errors:
        raise RuntimeError("; ".join(errors))


def pathlib_text(path):
    return Path(path).read_text(encoding="utf-8")


STEPS = {"single": single, "batch": batch, "scan": scan, "simplify": simplify,
         "tutorial": tutorial, "guide": simplify_guide, "particles": particles}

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
