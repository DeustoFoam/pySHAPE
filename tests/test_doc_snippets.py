"""The Python examples of the README and docs/ run (issue #59).

Each page's ```python blocks run in order, in one namespace, in a temporary folder
that holds the files the examples name: ``particle.stl`` (a closed 3:2:1 ellipsoid)
and ``particles/`` (a few closed meshes). A block preceded by a line
``<!-- snippet: skip (reason) -->`` is not run, e.g. when it needs a real scan.
docs/python-api.md is left out: its blocks are signatures, not code.
"""
import re
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC = ROOT / "examples" / "assets" / "synthetic"
PAGES = [ROOT / "README.md",
         *sorted(p for p in (ROOT / "docs").glob("*.md") if p.name != "python-api.md")]
BLOCK = re.compile(r"(<!-- snippet: skip[^>]*-->\s*\n)?```python\n(.*?)```", re.S)

pytestmark = pytest.mark.skipif(not SYNTHETIC.exists(), reason="not a source checkout")


def blocks(page):
    return [(code, bool(skip)) for skip, code in BLOCK.findall(page.read_text(encoding="utf-8"))]


@pytest.mark.parametrize("page", [p for p in PAGES if any(not skip for _, skip in blocks(p))],
                         ids=lambda p: p.name)
def test_python_examples_run(page, tmp_path, monkeypatch):
    shutil.copy(SYNTHETIC / "ellipsoid_3_2_1.stl", tmp_path / "particle.stl")
    (tmp_path / "particles").mkdir()
    for name in ("ellipsoid_3_2_1.stl", "sphere.stl", "rough_particle.stl"):
        shutil.copy(SYNTHETIC / name, tmp_path / "particles" / name)
    monkeypatch.chdir(tmp_path)
    namespace = {"__name__": "__main__"}
    for number, (code, skip) in enumerate(blocks(page), 1):
        if skip:
            continue
        try:
            exec(compile(code, f"{page.name}, example {number}", "exec"), namespace)
        except Exception as error:  # report which example failed, with its code
            pytest.fail(f"{page.name}, example {number} failed: {error!r}\n{code}")
