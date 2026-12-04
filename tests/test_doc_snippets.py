"""The Python examples of the README and docs/ run (issue #59).

Each page's ```python blocks run in order, in one namespace, in a temporary folder
that holds the files the examples name: ``particle.stl`` (a closed 3:2:1 ellipsoid),
``particles/`` (a few closed meshes) and ``scan/`` (a copy of
examples/assets/synthetic_scan: ``labels.npy`` and ``scan_slices/``). A block preceded
by a line ``<!-- snippet: skip (reason) -->`` is not run, e.g. when it needs a real scan.
A page with a line ``<!-- snippets need: module, ... -->`` is skipped when one of
those modules cannot be imported (e.g. the ``voxel`` extra).
docs/python-api.md is left out: its blocks are signatures, not code.
"""
import re
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC = ROOT / "examples" / "assets" / "synthetic"
SCAN = ROOT / "examples" / "assets" / "synthetic_scan"
PAGES = [ROOT / "README.md",
         *sorted(p for p in (ROOT / "docs").glob("*.md") if p.name != "python-api.md")]
BLOCK = re.compile(r"(<!-- snippet: skip[^>]*-->\s*\n)?```python\n(.*?)```", re.S)
NEEDS = re.compile(r"<!-- snippets need: ([^>]*?) -->")

pytestmark = pytest.mark.skipif(not SYNTHETIC.exists(), reason="not a source checkout")


def blocks(page):
    return [(code, bool(skip)) for skip, code in BLOCK.findall(page.read_text(encoding="utf-8"))]


@pytest.mark.parametrize("page", [p for p in PAGES if any(not skip for _, skip in blocks(p))],
                         ids=lambda p: p.name)
def test_python_examples_run(page, tmp_path, monkeypatch):
    for needs in NEEDS.findall(page.read_text(encoding="utf-8")):
        for module in needs.split(","):
            pytest.importorskip(module.strip())
    shutil.copy(SYNTHETIC / "ellipsoid_3_2_1.stl", tmp_path / "particle.stl")
    (tmp_path / "particles").mkdir()
    for name in ("ellipsoid_3_2_1.stl", "sphere.stl", "rough_particle.stl"):
        shutil.copy(SYNTHETIC / name, tmp_path / "particles" / name)
    shutil.copytree(SCAN, tmp_path / "scan")
    monkeypatch.chdir(tmp_path)
    namespace = {"__name__": "__main__"}
    for number, (code, skip) in enumerate(blocks(page), 1):
        if skip:
            continue
        try:
            exec(compile(code, f"{page.name}, example {number}", "exec"), namespace)
        except Exception as error:  # report which example failed, with its code
            pytest.fail(f"{page.name}, example {number} failed: {error!r}\n{code}")
