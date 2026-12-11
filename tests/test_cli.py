"""The ``pyshape`` command: the list of tools, and starting one by name."""
import subprocess
import sys

import pytest

from pyshape import __version__, cli


def run(*args):
    return subprocess.run([sys.executable, "-m", "pyshape", *args], capture_output=True,
                          text=True, encoding="utf-8")


@pytest.mark.parametrize("args", [(), ("-h",), ("--help",), ("help",)])
def test_lists_the_tools(args, capsys):
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    for tool in cli.TOOLS:
        assert f"pyshape-{tool}" in out or f"  {tool} " in out
    assert out.isascii()  # a console in another encoding must not fail on it


def test_version(capsys):
    assert cli.main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"pySHAPE {__version__}"


def test_unknown_tool_is_named_with_the_list(capsys):
    assert cli.main(["--hrlp"]) == 2
    err = capsys.readouterr().err
    assert "'--hrlp' is not a tool" in err and "batch" in err


def test_every_tool_is_a_command_of_its_own():
    import tomllib
    from pathlib import Path
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    if not pyproject.exists():
        pytest.skip("not a source checkout")
    scripts = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["scripts"]
    assert scripts["pyshape"] == "pyshape.cli:main"
    assert {f"pyshape-{tool}" for tool in cli.TOOLS} <= set(scripts)


def test_a_tool_runs_under_its_own_name():
    run_ = run("batch", "--help")
    assert run_.returncode == 0
    assert run_.stdout.startswith("usage: pyshape-batch")


def test_python_dash_m_pyshape_lists_the_tools():
    assert "usage: pyshape TOOL" in run().stdout
