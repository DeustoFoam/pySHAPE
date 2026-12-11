"""The extras declared in pyproject.toml."""
import tomllib
from pathlib import Path

import pytest
from packaging.requirements import Requirement

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"

pytestmark = pytest.mark.skipif(not PYPROJECT.exists(), reason="not a source checkout")


def test_full_extra_is_every_extra_but_dev():
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]
    extras = project["optional-dependencies"]
    (own,) = (Requirement(r) for r in extras["full"])
    assert own.name == project["name"]
    assert own.extras == set(extras) - {"full", "dev"}
