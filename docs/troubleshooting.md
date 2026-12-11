# Troubleshooting

Common problems with the installation and the analysis, and what to do about
them. Each entry links to the page that explains the topic in full.

## Installation

**`error: externally-managed-environment` when installing.** On Debian, Ubuntu
and other systems whose Python is managed by the system (PEP 668), `pip install`
outside a virtual environment is refused. Create one once and activate it in
every new terminal before using pySHAPE:

```bash
python3 -m venv .venv          # may need: sudo apt install python3-full
. .venv/bin/activate           # Windows: .venv\Scripts\activate
python -m pip install "pyshape-particles[web,mesh,analysis,voxel]"
```

See [Installation](installation.md#with-python-one-command).

**`pip install pyshape` installed something else.** On PyPI pySHAPE is
`pyshape-particles`; `pyshape` is an unrelated project. Remove it (`python -m pip uninstall
pyshape`) and install `pyshape-particles`, as above (add `--force-reinstall --no-deps` if
pySHAPE was already installed).

**`pyshape-web` (or another command) is not found; pip warned that its
`Scripts` folder "is not on PATH".** The commands are shortcuts that pip puts
in that folder. Either add the folder to PATH, or run the same programs
through Python, which always works:

```bash
python -m pyshape.web          # pyshape-web
python -m pyshape.batch        # pyshape-batch
python -m pyshape.repair       # pyshape-repair
python -m pyshape.voxel        # pyshape-voxel
```

See [Command-line tools](cli.md).

**`attempted relative import with no known parent package`.** A file of the
package was run directly (`python pyshape/web.py`). Use
`python -m pyshape.web` instead, from any folder.

**A package of the `web` extra is missing.** The command names the package
and prints the line that installs it into the Python that ran it.

**Without installing Python (Windows, Linux).** Each
[release](https://github.com/DeustoFoam/pySHAPE/releases) has a portable archive
with Python and every extra; see [Installation](installation.md#portable-archive-windows-or-linux-no-python).

## Python 3.15 and particles of several shells

On Python 3.15, `manifold3d`, the solid-union backend of the `mesh` and `web`
extras, has no binary wheel yet. Everything else works. A particle made of
several closed shells that are unioned (multi-sphere particles, clumps; the
default `cavities="fill"`) then fails with:

```text
ImportError: Multi-component solid union requires pyshape-particles[mesh]; install with: pip install 'pyshape-particles[mesh]'
```

Use Python 3.12 to 3.14 for such particles for now. Particles of a single
closed shell and open meshes do not need the union, nor does a solid with
separate cavities analysed with `cavities="keep"`: there, only shells of the
same nesting level that overlap are unioned (see
[Input and result contract](results.md)).

## `UnicodeEncodeError` on Windows

Printing `metric.unit` (`mm³`, `mm⁵`, `µm`) can fail on Windows when Python's
output goes to a file or a pipe instead of a terminal: it is then encoded in
cp1252, which has no `⁵`. Run Python in UTF-8 mode (`python -X utf8 ...`, or
`set PYTHONUTF8=1` beforehand; the default from Python 3.15), or print
`metric.unit_ascii` (`mm^3`, `mm^5`, `um`), which any console accepts. The CSV
files always use the ASCII units. See
[Analysing particles](analysis.md#analyze-a-file).

## Open meshes: no volume

When a mesh is open (an edge used by one triangle) or non-manifold (an edge
used by more than two), the volume and every result that depends on it are
unavailable, and the result carries a warning saying whether the openings look
like small gaps left by export or rounding, or like holes. pySHAPE never repairs
a mesh during the analysis; small gaps can be closed by `pyshape-repair`, which
writes a new file:

```bash
pyshape-repair --check particle.stl    # only report
pyshape-repair particle.stl            # writes particle_repaired.stl and a report
```

Holes are not filled: use a dedicated tool (MeshLab, PyMeshFix, Blender's
3D-Print toolbox). See [Open meshes and `pyshape-repair`](open-meshes.md).

## Large scans and memory

The segmentation of a scan needs about 30 bytes per voxel at its peak (25
without the watershed), far more than the scan itself. A region that does not
fit in the memory budget (by default half of the free memory) is segmented in
blocks automatically, with the labels kept in a file on disk. If the machine
runs short of memory, or other programs need it:

- lower the budget: `pyshape-voxel ... --memory GB`, or *Memory limit* under
  **Performance** on the Scan page;
- remember that with several processes the budget is shared: each process
  holds its own block, so more processes mean smaller blocks and more work in
  their margins;
- analyse a region first (`--crop`, or the region step of the Scan page) to
  choose the settings before the whole scan.

The Scan page keeps its temporary files (uploaded slices, labels) in
`.pyshape-temp` in the folder where `pyshape-web` was started, or in the folder
given with `pyshape-web --work-dir`: start it where there is enough disk space.
See [µCT scans and labelled images](scans.md#from-ct-to-pyshape-scans-and-labelled-images).

## Something else

Open an [issue](https://github.com/DeustoFoam/pySHAPE/issues) with the pySHAPE
version (`python -c "import pyshape; print(pyshape.__version__)"`), the Python
version, the extras installed, the full error message and, if possible, a
sample file.
