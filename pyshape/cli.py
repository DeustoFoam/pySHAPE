"""The ``pyshape`` command: lists the command-line tools, and starts one by name.

``pyshape``, ``pyshape --help`` and ``python -m pyshape`` print the list;
``pyshape batch FOLDER`` is ``pyshape-batch FOLDER``, and likewise ``repair``, ``voxel``
and ``web``. Only the tool that is started is imported, so the list works with just NumPy.
"""
from __future__ import annotations

import importlib
import sys
from typing import Optional, Sequence

from . import __version__

TOOLS = {
    "batch": "Analyse every particle file in a folder.",
    "repair": "Close small gaps in open meshes (writes a copy).",
    "voxel": "Grains of a micro-CT scan or a labelled 3D image.",
    "web": "Start the browser interface and the HTTP API.",
}


def usage() -> str:
    lines = [
        "pySHAPE: SHape Analyser for Particle Engineering",
        "",
        "usage: pyshape TOOL [options]    (pyshape TOOL --help for the options of a tool)",
        "",
        "tools (each is also a command of its own, pyshape-TOOL):",
    ]
    lines += [f"  {name:<8}{summary}" for name, summary in TOOLS.items()]
    lines += [
        "",
        "In Python: import pyshape; pyshape.analyze_file('particle.stl')",
        "Documentation: https://deustofoam.github.io/pySHAPE/",
    ]
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print(usage())
        return 0
    if args[0] in ("-V", "--version", "version"):
        print(f"pySHAPE {__version__}")
        return 0
    name = args[0]
    if name not in TOOLS:
        print(f"pyshape: '{name}' is not a tool; the tools are {', '.join(TOOLS)}.\n",
              file=sys.stderr)
        print(usage(), file=sys.stderr)
        return 2
    # As if started by its own command: argparse prints that name, and pyshape-web
    # checks its packages (and names the missing ones) when it is imported.
    sys.argv = [f"pyshape-{name}", *args[1:]]
    result = importlib.import_module(f"pyshape.{name}").main(args[1:])
    return result if isinstance(result, int) else 0


if __name__ == "__main__":
    sys.exit(main())
