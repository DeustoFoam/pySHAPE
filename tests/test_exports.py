"""The names exported from pyshape, and the helpers demoted from it (issue #70)."""
import importlib

import pytest

import pyshape

DEMOTED = {
    "minimal_box": "bounding",
    "match_properties": "simplify",
    "mesh_moments": "simplify",
}


def test_every_exported_name_exists():
    assert [name for name in pyshape.__all__ if not hasattr(pyshape, name)] == []


@pytest.mark.parametrize("name,module", sorted(DEMOTED.items()))
def test_demoted_helpers_are_not_exported(name, module):
    assert name not in pyshape.__all__
    assert name not in dir(pyshape)
    assert hasattr(importlib.import_module(f"pyshape.{module}"), name)


@pytest.mark.parametrize("name,module", sorted(DEMOTED.items()))
def test_old_top_level_access_warns_and_still_works(name, module):
    with pytest.warns(DeprecationWarning, match=f"pyshape.{module}"):
        found = getattr(pyshape, name)
    assert found is getattr(importlib.import_module(f"pyshape.{module}"), name)


def test_unknown_attribute_still_raises():
    with pytest.raises(AttributeError):
        pyshape.no_such_function
