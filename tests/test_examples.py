"""Run every numbered example (examples/NN_*.py) as a user would, so that they
keep working as the library changes (#39).

Each example names its extras on a "Needs:" line of its docstring, e.g.
``Needs: pip install "pyshape-particles[analysis,mesh]"``; the example is skipped when
the packages of those extras are not installed. Output files go to
examples/output/, which git ignores.
"""
import ast
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = sorted((ROOT / "examples").glob("[0-9][0-9]_*.py"))
#: The modules that each extra installs (only those the examples use).
EXTRA_MODULES = {
    "analysis": ["scipy"],
    "mesh": ["trimesh", "manifold3d"],
    "voxel": ["skimage", "tifffile", "scipy"],
}


def docstring(path: Path) -> str:
    return ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) or ""


def needed_extras(path: Path) -> list[str]:
    match = re.search(r'^Needs:\s+pip install "pyshape-particles\[([a-z,]+)\]"', docstring(path), re.M)
    assert match, f"{path.name}: no 'Needs: pip install \"pyshape-particles[...]\"' line"
    return match.group(1).split(",")


def test_examples_found():
    assert len(EXAMPLES) >= 8


@pytest.mark.parametrize("path", EXAMPLES, ids=[p.stem for p in EXAMPLES])
def test_example_has_description(path):
    text = docstring(path)
    for field in ("Data:", "Needs:", "Run:", "Output:"):
        assert re.search(rf"^{field}", text, re.M), f"{path.name}: no '{field}' line"
    assert f"Run:      python examples/{path.name}" in text
    assert path.name in (ROOT / "examples" / "README.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("path", EXAMPLES, ids=[p.stem for p in EXAMPLES])
def test_example_runs(path):
    for extra in needed_extras(path):
        for module in EXTRA_MODULES[extra]:
            if importlib.util.find_spec(module) is None:
                pytest.skip(f"needs {module} (pyshape-particles[{extra}])")
    env = dict(os.environ, PYTHONUTF8="1")  # units such as mm³ on any console
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT), env.get("PYTHONPATH")]))
    run = subprocess.run([sys.executable, str(path.relative_to(ROOT))], cwd=ROOT, env=env,
                         capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert run.returncode == 0, f"{path.name} failed:\n{run.stdout}\n{run.stderr}"
    assert run.stdout.strip(), f"{path.name} printed nothing"
    assert "Traceback" not in run.stderr
