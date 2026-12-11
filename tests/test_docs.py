"""The documentation: the generated reference is current and the links work."""
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PAGES = [ROOT / "README.md", *sorted(DOCS.glob("*.md"))]

REPOSITORY_FILE = (r"^https://(github\.com/DeustoFoam/pySHAPE/blob|"
                   r"raw\.githubusercontent\.com/DeustoFoam/pySHAPE)/main/")

pytestmark = pytest.mark.skipif(not (ROOT / "tools" / "make_reference.py").exists(),
                                reason="not a source checkout")


def test_readme_links_are_absolute():
    """PyPI shows README.md without the other files: a relative link breaks there."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert [t for t in re.findall(r"\]\(([^)\s]+)\)", text) if not re.match(r"https?:|#", t)] == []


def test_result_key_reference_is_current():
    run = subprocess.run([sys.executable, str(ROOT / "tools" / "make_reference.py"), "--check"],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stdout


def test_every_public_name_is_in_the_python_api_page():
    import pyshape
    page = (DOCS / "python-api.md").read_text(encoding="utf-8")
    assert [n for n in pyshape.__all__ if f"### `{n}`" not in page] == []
    assert "(no description)" not in page, "a public name has no docstring"


def test_every_command_line_option_is_in_the_cli_page():
    pytest.importorskip("fastapi")
    page = (DOCS / "cli.md").read_text(encoding="utf-8")
    for module in ("batch", "repair", "voxel", "web"):
        source = (ROOT / "pyshape" / f"{module}.py").read_text(encoding="utf-8")
        for flag in re.findall(r'add_argument\(\s*"(--[a-z-]+)"', source):
            assert flag in page, f"{module}: {flag} (run tools/make_reference.py)"


def test_every_endpoint_is_in_the_endpoint_page():
    pytest.importorskip("fastapi")
    from pyshape.web import create_app
    page = (DOCS / "http-endpoints.md").read_text(encoding="utf-8")
    for path in create_app().openapi()["paths"]:
        assert f"`{path}`" in page, f"{path} (run tools/make_reference.py)"


def _anchors(path):
    found = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"#{1,6} (.*)", line)
        if m:
            found.add(re.sub(r"[^\w\- ]", "", m.group(1).lower()).replace(" ", "-"))
    return found


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_relative_links_resolve(page):
    text = page.read_text(encoding="utf-8")
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        # README.md is also the PyPI page, so it links the repository's files by URL.
        local = re.sub(REPOSITORY_FILE, "", target)
        if re.match(r"[a-z]+:", local):
            continue
        path, _, anchor = local.partition("#")
        base = ROOT if local != target else page.parent
        dest = (base / path).resolve() if path else page
        assert dest.exists(), f"{page.name}: {target}"
        if anchor and dest.suffix == ".md":
            assert anchor in _anchors(dest), f"{page.name}: {target}"


@pytest.mark.parametrize("page", sorted(DOCS.glob("*.md")), ids=lambda p: p.name)
def test_links_stay_in_the_site(page):
    """docs/ is published as a site (mkdocs.yml): a relative link must stay inside docs/;
    a file elsewhere in the repository is linked by its GitHub URL."""
    text = re.sub(r"```.*?```", "", page.read_text(encoding="utf-8"), flags=re.S)
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if re.match(r"[a-z]+:", target) or target.startswith("#"):
            continue
        dest = (page.parent / target.partition("#")[0]).resolve()
        assert DOCS.resolve() in dest.parents, f"{page.name}: {target} is outside docs/"


def test_install_commands_name_the_current_release():
    """The install commands name a release tag (archive URL or git+...@tag): it must be
    the version of the package, so a release updates them with __version__."""
    from pyshape import __version__
    tags = set()
    for page in PAGES:
        text = page.read_text(encoding="utf-8")
        tags |= set(re.findall(r"refs/tags/v([\d.]+)\.zip", text))
        tags |= set(re.findall(r"pySHAPE\.git@v([\d.]+)", text))
        tags |= set(re.findall(r"pySHAPE-([\d.]+)\.zip\[", text))
    assert tags == {__version__}, f"install commands name {sorted(tags)}, package is {__version__}"
