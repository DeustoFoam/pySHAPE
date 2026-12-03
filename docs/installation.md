# Installation

Python 3.12 or later is required (tested on 3.12, 3.14 and 3.15). The core
library depends only on NumPy and does not import FastAPI or SciPy at startup. On Python 3.15 the solid-union backend (`manifold3d`) has no
binary wheel yet, so multi-component particles need Python 3.12 to 3.14 for now.

Install into a virtual environment. On Debian, Ubuntu and derivatives (and on
other systems with a system-managed Python), `pip install` outside one fails
with `error: externally-managed-environment` (PEP 668). Create the environment
once, and activate it in every new terminal before using pySHAPE:

```bash
python3 -m venv .venv          # may need: sudo apt install python3-full
. .venv/bin/activate           # Windows: .venv\Scripts\activate
```

From a local checkout of the [repository](https://github.com/DeustoFoam/pySHAPE) (with the environment active):

```bash
python -m pip install .
# Editable installation while developing:
python -m pip install -e ".[mesh,analysis,web,dev]"
```

From another project, directly from GitHub:

```bash
python -m pip install "pyshape @ git+https://github.com/DeustoFoam/pySHAPE.git"
# Include all file loaders, convexity and the minimum-volume bounding box:
python -m pip install "pyshape[mesh,analysis] @ git+https://github.com/DeustoFoam/pySHAPE.git"
```

Pin a release tag or commit instead of a moving branch for reproducible
downstream installations. The Python import name is `pyshape`.

Optional extras can be combined:

| Extra | Purpose |
| --- | --- |
| `mesh` | Trimesh loaders and Manifold solid unions for multi-sphere/multi-component particles; some file formats need additional trimesh dependencies |
| `analysis` | SciPy convex-hull volume and convexity |
| `web` | FastAPI, Uvicorn, multipart uploads, the bundled HTML viewer, and the multi-component union backend |
| `voxel` | scikit-image, tifffile and SciPy for µCT scans and labelled 3D images (`pyshape-voxel`, the Scan page) |
| `dev` | Pytest, HTTP test client, and build tooling |

To install all development and viewer dependencies:

```bash
python -m pip install -r requirements.txt   # in a checkout of the repository
```

## Run the browser interface

Install once (from the repository folder), then start the interface:

```bash
python -m pip install ".[web,mesh,analysis]"

python -m pyshape.web    # opens http://127.0.0.1:8000 in your browser
```

![The Single particle page of the browser interface](images/web-single.png)

The interface opens in your browser once the server is ready, and the window
that started it says where it runs: keep that window open while you use the
interface, and press Ctrl+C there to stop it. If port 8000 is in use, the first
free port after it is used and named in that message.

This command works from any folder. Do not run the file directly
(`python pyshape/web.py`): it is part of the package and fails with
`attempted relative import with no known parent package`.

The install also creates the shortcuts `pyshape-web` and
`pyshape-batch` (see [Batch analysis](analysis.md#batch-analysis-of-a-folder)). If pip
warns that its `Scripts` folder "is not on PATH", either add that folder to
PATH or keep using the `python -m` commands above. If a package of the `web`
extra is missing, the command names it and gives the line that installs it
into the Python that ran it. Other problems: [Troubleshooting](troubleshooting.md).

**Without installing Python (Windows).** Each [release](https://github.com/DeustoFoam/pySHAPE/releases)
has a portable zip, `pySHAPE-<version>-windows-python<version>.zip` (about
90 MB; 240 MB unpacked): the official embeddable Python for Windows with
pySHAPE and its `web`, `analysis`, `mesh` and `voxel` extras. Unzip it anywhere
(Desktop, USB stick) and double-click `start.bat`: no installation,
administrator rights, pip or internet are needed. It still runs `python.exe`,
so computers whose software policy blocks it block the zip too. The zip is
built, and tested by starting it and analysing a particle, by the workflow
`.github/workflows/portable.yml` (`python tools/portable/build.py` builds it on
any Windows computer).
